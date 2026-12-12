"""Explicit management wire values; no authoritative objects cross this boundary."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

from axium_protocol import Observation, ProtocolError, validate_response
from axium_server.models import OperationError

Label = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
EntityID = Annotated[int, Field(ge=1, le=9007199254740991)]


class WireModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SoftwareRef(WireModel):
    identity: Label
    version: Label


class InitialInstallation(SoftwareRef):
    entity_id: EntityID


class SoftwareInfo(SoftwareRef):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    memory_schema: Label
    protocol_version: Literal[5] = 5


class PublishRequest(SoftwareRef):
    memory_schema: Label
    source_base64: str


class SoftwareList(WireModel):
    software: list[SoftwareInfo]


class DeploymentRequest(WireModel):
    operation_id: Label
    action: Literal["install", "replace", "remove"]
    entity_id: EntityID
    identity: Label | None = None
    version: Label | None = None
    memory_mode: Literal["reset", "retain"]
    memory: JsonValue = None

    @field_validator("memory", mode="before")
    @classmethod
    def validate_memory(cls, value: object) -> object:
        # Check the protocol envelope before Pydantic recurses into JsonValue.
        # The owner's JSON decoder has a different nesting limit from HTTP.
        try:
            validate_response({"protocol_version": 5, "actions": [], "memory": value})
        except ProtocolError as error:
            raise OperationError("invalid_memory", 422) from error
        return value

    @model_validator(mode="after")
    def validate_intent(self) -> Self:
        if self.action == "remove":
            if self.identity is not None or self.version is not None:
                raise ValueError("remove does not name software")
            if self.memory_mode != "reset" or "memory" in self.model_fields_set:
                raise ValueError("remove discards memory")
        elif self.identity is None or self.version is None:
            raise ValueError("installation requires software")
        if self.memory_mode == "retain":
            if self.action != "replace" or "memory" in self.model_fields_set:
                raise ValueError("retain requires replacement without initial memory")
        return self


class DeploymentReceipt(WireModel):
    operation_id: str
    revision: int
    committed_tick: int
    entity_id: EntityID
    action: Literal["install", "replace", "remove"]
    software: SoftwareRef | None
    memory_mode: Literal["reset", "retain"]


class DeploymentList(WireModel):
    records: list[DeploymentReceipt]


class PositionValue(WireModel):
    x: int
    y: int


class Target(WireModel):
    entity_id: EntityID
    position: PositionValue
    software: SoftwareRef | None


class Targets(WireModel):
    tick: int
    home_entity_id: EntityID
    service_range: Literal[1] = 1
    targets: list[Target]


class HomeObservation(WireModel):
    tick: int
    home_entity_id: EntityID
    capabilities: list[str]
    # The existing protocol validator is the authoritative field allowlist.
    observation: Observation


class BacklogRequest(WireModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    status: Literal["open", "closed"] = "open"
    references: list[Annotated[str, Field(max_length=200)]] = Field(
        default_factory=list, max_length=32
    )


class BacklogEntry(BacklogRequest):
    entry_id: Label
    created_tick: int
    updated_tick: int


class BacklogList(WireModel):
    entries: list[BacklogEntry]
