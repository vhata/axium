"""Home-base player policy, executed exclusively by the production owner."""

from collections.abc import Iterable
from typing import cast

from pydantic import ValidationError

from axium_engine import TickEvent
from axium_persistence import OperationConflict, Store
from axium_persistence.codec import canonical
from axium_protocol import JsonValue, encode_json
from axium_rules.combat import STRUCTURE, WRECKAGE
from axium_rules.controller import controller_capabilities, observe
from axium_rules.spatial import POSITION
from axium_runtime import Deployment
from axium_server.models import OperationError
from axium_server.player_models import (
    BacklogEntry,
    BacklogList,
    BacklogRequest,
    DeploymentList,
    DeploymentReceipt,
    DeploymentRequest,
    HomeObservation,
    Label,
    PositionValue,
    PublishRequest,
    SoftwareList,
    SoftwareRef,
    Target,
    Targets,
    WireModel,
)
from axium_server.player_store import PlayerStore


class _BacklogLookup(WireModel):
    entry_id: Label


class _BacklogWrite(_BacklogLookup):
    entry: BacklogRequest


def _parse_request[T: WireModel](model: type[T], payload: str) -> T:
    # Restrict the catch to incoming commands. Bad persisted receipts and
    # invalid output models still signal a real world failure.
    try:
        return model.model_validate_json(payload)
    except ValidationError as error:
        raise OperationError("invalid_request", 422) from error


class Player:
    def __init__(self, store: Store, metadata: PlayerStore) -> None:
        self.store = store
        self.metadata = metadata
        self.owned = set(metadata.owned)
        self.track(store.committed_events())

    def track(self, events: Iterable[TickEvent]) -> None:
        for event in events:
            if event.event.kind == "manufactured":
                fields = dict(event.event.fields)
                if fields.get("base") == self.metadata.home:
                    created = fields.get("entity")
                    if type(created) is int:
                        self.owned.add(created)

    def observation(self) -> HomeObservation:
        session = self.store.session
        world = session.snapshot.world
        home = world.data.get_entity(self.metadata.home)
        if home is None or home.get_component(WRECKAGE) is not None:
            raise OperationError("home_unavailable")
        view = observe(world, home.id, session.previous_events)
        return HomeObservation(
            tick=world.tick,
            home_entity_id=home.id,
            capabilities=list(controller_capabilities(home)),
            observation=view,
        )

    def targets(self) -> Targets:
        view = self.observation()
        session = self.store.session
        world = session.snapshot.world.data
        home = world.get_entity(self.metadata.home)
        assert home is not None
        origin = home.get_component(POSITION)
        visible = {home.id}
        camera = view.observation.get("camera")
        if isinstance(camera, dict):
            entities = camera.get("entities")
            if isinstance(entities, list):
                for item in entities:
                    if isinstance(item, dict):
                        identity = item.get("entity_id")
                        if type(identity) is int:
                            visible.add(identity)
        targets = []
        for identity in sorted(visible & self.owned):
            entity = world.get_entity(identity)
            if entity is None or entity.get_component(WRECKAGE) is not None:
                continue
            position = entity.get_component(POSITION)
            if origin is None or position is None:
                continue
            if abs(origin.x - position.x) + abs(origin.y - position.y) > 1:
                continue
            if (
                entity.get_component(STRUCTURE) is not None
                and entity.get_operational_component(STRUCTURE) is None
            ):
                continue
            current = next((d for d in session.deployments if d.entity_id == identity), None)
            software = (
                None
                if current is None
                else SoftwareRef(
                    identity=current.software.identity, version=current.software.version
                )
            )
            targets.append(
                Target(
                    entity_id=identity,
                    position=PositionValue(x=position.x, y=position.y),
                    software=software,
                )
            )
        return Targets(tick=view.tick, home_entity_id=home.id, targets=targets)

    def records(self) -> DeploymentList:
        # Initial installation and acknowledged requests are player knowledge.
        # Never filter these records by current remote existence or retirement.
        records = [
            DeploymentReceipt(
                # ':' is outside caller operation-ID syntax, so genesis
                # knowledge cannot collide with a player's retry receipt.
                operation_id=f"initial:{item.entity_id}",
                revision=0,
                committed_tick=0,
                entity_id=item.entity_id,
                action="install",
                software=SoftwareRef(identity=item.identity, version=item.version),
                memory_mode="reset",
            )
            for item in self.metadata.initial
        ]
        records.extend(
            DeploymentReceipt.model_validate_json(receipt.result_json).model_copy(
                update={
                    "operation_id": receipt.operation_id,
                    "revision": receipt.revision,
                    "committed_tick": receipt.committed_tick,
                }
            )
            for receipt in self.store.operations
        )
        return DeploymentList(records=records)

    def deploy(self, request: DeploymentRequest) -> DeploymentReceipt:
        # Canonicalize the whole intent, including supplied initial memory.
        # The immutable catalog fixes content/schema for each identity/version.
        try:
            initial_memory = encode_json(request.memory)
            intent = request.model_dump(exclude={"memory"})
            # Retain exact normalized memory as JSON text, as Deployment does.
            # Wrapping it in journal metadata must not consume its depth budget.
            intent["memory_json"] = initial_memory
            request_json = canonical(cast(JsonValue, intent))
        except (ValueError, RecursionError) as error:
            raise OperationError("invalid_memory", 422) from error
        try:
            previous = self.store.operation(request.operation_id, request_json)
        except OperationConflict as error:
            raise OperationError("operation_id_conflict") from error
        if previous is not None:
            return DeploymentReceipt.model_validate_json(previous.result_json).model_copy(
                update={"revision": previous.revision, "committed_tick": previous.committed_tick}
            )
        if request.entity_id not in {target.entity_id for target in self.targets().targets}:
            raise OperationError("deployment_target_unavailable")
        deployments = self.store.session.deployments
        old = next((d for d in deployments if d.entity_id == request.entity_id), None)
        if request.action == "install" and old is not None:
            raise OperationError("deployment_exists")
        if request.action == "replace" and old is None:
            raise OperationError("deployment_missing")
        replacement = None
        software_ref = None
        if request.action != "remove":
            assert request.identity is not None and request.version is not None
            info, software = self.metadata.software(request.identity, request.version)
            if request.memory_mode == "retain":
                assert old is not None
                old_info, _ = self.metadata.software(old.software.identity, old.software.version)
                if info.memory_schema != old_info.memory_schema:
                    raise OperationError("incompatible_memory")
                memory = old.memory_json
            else:
                memory = initial_memory
            replacement = Deployment(request.entity_id, software, memory)
            software_ref = SoftwareRef(identity=info.identity, version=info.version)
        roster = tuple(d for d in deployments if d.entity_id != request.entity_id)
        if replacement is not None:
            roster += (replacement,)
        result = DeploymentReceipt(
            operation_id=request.operation_id,
            revision=self.store.revision + 1,
            committed_tick=self.store.session.snapshot.world.tick,
            entity_id=request.entity_id,
            action=request.action,
            software=software_ref,
            memory_mode=request.memory_mode,
        )
        receipt = self.store.manage(
            request.operation_id,
            request_json,
            roster,
            canonical(cast(JsonValue, result.model_dump())),
        )
        return result.model_copy(
            update={"revision": receipt.revision, "committed_tick": receipt.committed_tick}
        )

    def command(self, command: str, payload: str) -> WireModel:
        if command == "observation":
            return self.observation()
        if command == "targets":
            return self.targets()
        if command == "catalog":
            return SoftwareList(software=self.metadata.catalog())
        if command == "publish":
            return self.metadata.publish(_parse_request(PublishRequest, payload))
        if command == "deployments":
            return self.records()
        if command == "deploy":
            return self.deploy(_parse_request(DeploymentRequest, payload))
        if command == "backlog":
            return BacklogList(entries=self.metadata.backlog())
        if command == "backlog_get":
            entries = self.metadata.backlog(_parse_request(_BacklogLookup, payload).entry_id)
            if not entries:
                raise OperationError("backlog_not_found", 404)
            return entries[0]
        if command == "backlog_put":
            write = _parse_request(_BacklogWrite, payload)
            entry: BacklogEntry = self.metadata.put_backlog(
                write.entry_id,
                write.entry,
                self.store.session.snapshot.world.tick,
            )
            return entry
        raise OperationError("invalid_request", 422)
