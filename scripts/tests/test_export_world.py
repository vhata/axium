"""Source bridge guards, independent of retaining an old runtime in CI.

The full source export runs separately with the pinned original installation;
these tests use current packages only for its stable managed-state helpers.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import cast
from unittest.mock import patch

from axium_persistence import PersistenceError, Store
from axium_persistence.codec import JSON, canonical
from axium_rules.combat import make_registry
from axium_server.ownership import WorldInUse, WorldLease
from axium_server.player import Player
from axium_server.player_models import DeploymentRequest, PublishRequest
from axium_server.player_store import PlayerStore
from axium_server.starter import initialize
from scripts.export_world import (
    _copy_file,
    _operations,
    _regular_bytes,
    _validate_bindings,
    _write_new,
    export_world,
    main,
    require_source,
)


class SourceExportTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.source = self.root / "source"
        self.source.mkdir()
        self.output = self.root / "output"

    def test_file_copy_is_exact_private_and_never_replaces_a_destination(self) -> None:
        self.output.mkdir()
        payload = b"exact bytes\n\x00\xff"
        (self.source / "managed.bin").write_bytes(payload)
        record = _copy_file(self.source, self.output, "managed.bin")
        self.assertEqual(
            record,
            {"path": "managed.bin", "sha256": hashlib.sha256(payload).hexdigest(), "size": 14},
        )
        self.assertEqual((self.output / "managed.bin").read_bytes(), payload)
        self.assertEqual((self.output / "managed.bin").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            _write_new(self.output / "managed.bin", b"replacement")
        self.assertEqual((self.output / "managed.bin").read_bytes(), payload)

    def test_artifacts_are_read_only_and_symlink_or_hardlink_sources_fail(self) -> None:
        (self.source / "artifacts").mkdir()
        (self.source / "artifacts" / "script.py").write_bytes(b"print('controller')\n")
        (self.output / "artifacts").mkdir(parents=True)
        _copy_file(self.source, self.output, "artifacts/script.py")
        self.assertEqual((self.output / "artifacts/script.py").stat().st_mode & 0o777, 0o400)
        linked = self.source / "linked.py"
        linked.symlink_to(self.source / "artifacts/script.py")
        with self.assertRaisesRegex(PersistenceError, "regular unaliased"):
            _regular_bytes(linked)
        linked.unlink()
        os.link(self.source / "artifacts/script.py", linked)
        with self.assertRaisesRegex(PersistenceError, "regular unaliased"):
            _regular_bytes(linked)

    def test_dangling_destination_is_not_followed(self) -> None:
        missing = self.root / "missing"
        self.output.symlink_to(missing)
        with self.assertRaises(FileExistsError):
            _write_new(self.output, b"private")
        self.assertFalse(missing.exists())
        self.assertTrue(self.output.is_symlink())

    def test_changed_source_identity_fails_before_creating_output(self) -> None:
        with patch(
            "scripts.export_world.implementation_identity",
            return_value={"python": "unknown", "implementation": "CPython", "sources": {}},
        ):
            with self.assertRaisesRegex(PersistenceError, "unsupported source implementation"):
                require_source()
            with self.assertRaisesRegex(PersistenceError, "unsupported source implementation"):
                export_world(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_running_owner_excludes_export_before_database_access(self) -> None:
        with (
            WorldLease(self.source),
            patch("scripts.export_world.require_source"),
            patch("scripts.export_world.Store.open", side_effect=AssertionError("opened database")),
        ):
            with self.assertRaises(WorldInUse):
                export_world(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_source_nested_destination_including_parent_alias_is_rejected(self) -> None:
        alias = self.root / "alias"
        alias.symlink_to(self.source, target_is_directory=True)
        with patch("scripts.export_world.require_source"):
            for output in (self.source / "bundle", alias / "bundle"):
                with (
                    self.subTest(output=output),
                    self.assertRaisesRegex(PersistenceError, "outside the source"),
                ):
                    export_world(self.source, output)
        self.assertFalse((self.source / "bundle").exists())

    def test_existing_path_diagnostic_names_output(self) -> None:
        diagnostics = io.StringIO()
        conflict = FileExistsError(17, "File exists", str(self.output))
        with (
            patch("scripts.export_world.export_world", side_effect=conflict),
            redirect_stderr(diagnostics),
        ):
            self.assertEqual(main(["--data-dir", "source", "--output", str(self.output)]), 1)
        self.assertEqual(
            diagnostics.getvalue(), f"axium-export: output path already exists: {self.output}\n"
        )

    def test_validation_diagnostics_do_not_echo_private_input(self) -> None:
        diagnostics = io.StringIO()
        with (
            patch("scripts.export_world.export_world", side_effect=ValueError("SECRET MEMORY")),
            redirect_stderr(diagnostics),
        ):
            self.assertEqual(main(["--data-dir", "source", "--output", "output"]), 1)
        self.assertNotIn("SECRET MEMORY", diagnostics.getvalue())
        self.assertIn("invalid source data", diagnostics.getvalue())


class ManagedBindingTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name).resolve() / "source"
        initialize(self.source)
        self.store = Store.open(self.source / "world.sqlite3", make_registry())
        self.addCleanup(self.store.close)
        self.metadata = PlayerStore(self.source)
        self.addCleanup(self.metadata.close)
        self.player = Player(self.store, self.metadata)
        self.metadata.publish(
            PublishRequest(
                identity="test-controller",
                version="1",
                memory_schema="retained-v1",
                source_base64=base64.b64encode(
                    b"raise RuntimeError('MUST NOT EXECUTE')\n"
                ).decode(),
            )
        )
        self.player.deploy(
            DeploymentRequest(
                operation_id="installation",
                action="replace",
                entity_id=self.metadata.home,
                identity="test-controller",
                version="1",
                memory_mode="reset",
                memory={"private": [1, "retained"]},
            )
        )

    def test_complete_managed_bindings_include_retired_pins_and_exact_operation(self) -> None:
        operations = _operations(self.store)
        _validate_bindings(self.source, self.store, self.metadata, operations)
        self.assertEqual(len(operations), 1)
        operation = cast(dict[str, JSON], cast(dict[str, JSON], operations[0])["operation"])
        self.assertEqual(operation["id"], "installation")
        request = cast(dict[str, JSON], operation["request"])
        self.assertEqual(
            json.loads(cast(str, request["memory_json"])), {"private": [1, "retained"]}
        )
        self.assertEqual(len(self.store._pins), 3)
        self.assertEqual(self.store.session.snapshot.world.tick, 0)

    def test_historical_identity_cannot_be_rebound_to_catalog_bytes(self) -> None:
        first = cast(dict[str, JSON], next(iter(self.store._pins.values())))
        first["script_sha256"] = "0" * 64
        with self.assertRaisesRegex(PersistenceError, "historical artifact binding"):
            _validate_bindings(self.source, self.store, self.metadata, _operations(self.store))

    def test_external_or_extra_argument_software_cannot_be_exported(self) -> None:
        first = cast(dict[str, JSON], next(iter(self.store._pins.values())))
        software = cast(dict[str, JSON], first["software"])
        command = cast(list[JSON], software["command"])
        command.append("unexpected")
        with self.assertRaisesRegex(PersistenceError, "historical artifact binding"):
            _validate_bindings(self.source, self.store, self.metadata, _operations(self.store))

    def test_lost_genesis_ownership_is_not_silently_reconstructed(self) -> None:
        self.metadata.owned.remove(2)
        with self.assertRaisesRegex(PersistenceError, "ownership provenance"):
            _validate_bindings(self.source, self.store, self.metadata, _operations(self.store))

    def test_ambiguous_genesis_owned_identifiers_are_rejected(self) -> None:
        row = self.store._connection.execute("SELECT payload FROM player_config").fetchone()
        config = json.loads(row[0])
        for owned in ([True, 2], [1, 2, 2]):
            config["owned"] = owned
            self.store._connection.execute(
                "UPDATE player_config SET payload=?", (canonical(config),)
            )
            self.store._connection.commit()
            with (
                self.subTest(owned=owned),
                self.assertRaisesRegex(PersistenceError, "ownership provenance"),
            ):
                _validate_bindings(self.source, self.store, self.metadata, _operations(self.store))

    def test_receipt_intent_and_revision_disagreement_are_rejected(self) -> None:
        for field, replacement in (("revision", 99), ("entity_id", 2)):
            operations = _operations(self.store)
            operation = cast(dict[str, JSON], cast(dict[str, JSON], operations[0])["operation"])
            result = cast(dict[str, JSON], operation["result"])
            result[field] = replacement
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(PersistenceError, "receipt disagrees"),
            ):
                _validate_bindings(self.source, self.store, self.metadata, operations)


if __name__ == "__main__":
    unittest.main()
