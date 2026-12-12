"""Explicit same-implementation and trusted standalone-software identities."""

import hashlib
import platform
import sys
from pathlib import Path

import axium_engine
import axium_protocol
import axium_rules
import axium_runtime
from axium_persistence.codec import (
    JSON,
    PersistenceError,
    array,
    decode_software,
    digest,
    encode_software,
    obj,
    string,
)
from axium_rules import Registry, combat, radio, resources, spatial
from axium_runtime import Deployment, Software


class SoftwareUnavailable(PersistenceError):
    """Pinned software cannot be verified; no controllers are invoked."""


def check_registry(registry: Registry) -> None:
    builtins = tuple(
        factory()
        for factory in (
            spatial.make_registry,
            resources.make_registry,
            radio.make_registry,
            combat.make_registry,
        )
    )
    if not any(type(registry) is type(known) and registry == known for known in builtins):
        raise PersistenceError("durable sessions require an exact supported built-in registry")


def implementation_identity() -> JSON:
    """Fingerprint source bytes, not import paths or caller-provided labels.

    The trusted install and Python standard library must stay immutable for
    the process lifetime. This detects release differences, not host tampering
    or monkeypatching, and makes no binary-reproducibility claim.
    """
    sources: dict[str, JSON] = {}
    roots = [
        (module.__name__, Path(str(module.__file__)).parent)
        for module in (axium_engine, axium_protocol, axium_rules, axium_runtime)
    ]
    roots.append(("axium_persistence", Path(__file__).parent))
    for name, root in roots:
        for path in sorted(root.rglob("*.py")):
            sources[f"{name}/{path.relative_to(root).as_posix()}"] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return {
        "python": sys.version,
        "implementation": platform.python_implementation(),
        "sources": sources,
    }


def changed_components(saved: JSON, current: JSON) -> str:
    """Describe a failed exact comparison without printing unverified file names."""
    if not isinstance(saved, dict) or not isinstance(current, dict):
        return "invalid identity"
    before, after = saved.get("sources"), current.get("sources")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return "invalid source manifest"
    changed = set()
    if any(saved.get(key) != current[key] for key in ("python", "implementation")):
        changed.add("Python")
    packages = {path.partition("/")[0] for path in after}
    for path in before.keys() | after.keys():
        if path not in before or path not in after or before[path] != after[path]:
            package = path.partition("/")[0]
            changed.add(package if package in packages else "unknown package")
    return ", ".join(sorted(changed)) or "invalid identity"


def software_key(software: Software) -> str:
    return digest(encode_software(software))


def _paths(software: Software) -> tuple[Path, Path]:
    command = software.command
    if len(command) < 4 or command[1:3] != ("-I", "-S"):
        raise SoftwareUnavailable(
            "durable software requires standalone Python: absolute-python -I -S absolute-script"
        )
    executable, script = Path(command[0]), Path(command[3])
    if not executable.is_absolute() or not script.is_absolute() or script.suffix != ".py":
        raise SoftwareUnavailable(
            "durable software paths must be absolute Python executable and .py script"
        )
    try:
        if executable.resolve(strict=True) != Path(sys.executable).resolve(strict=True):
            raise SoftwareUnavailable("durable software must use the current Python interpreter")
    except OSError as error:
        raise SoftwareUnavailable("controller executable is missing") from error
    return executable, script


def pin(software: Software) -> JSON:
    executable, script = _paths(software)
    try:
        return {
            "software": encode_software(software),
            "executable_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
            "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
        }
    except OSError as error:
        raise SoftwareUnavailable("controller artifact is missing or unreadable") from error


def decode_pins(value: JSON) -> dict[str, JSON]:
    pins: dict[str, JSON] = {}
    keys = []
    for item in array(value):
        data = obj(item, "software executable_sha256 script_sha256")
        software = decode_software(data["software"])
        for name in ("executable_sha256", "script_sha256"):
            text = string(data[name])
            if len(text) != 64 or any(char not in "0123456789abcdef" for char in text):
                raise PersistenceError("invalid artifact digest")
        key = software_key(software)
        keys.append(key)
        pins[key] = data
    if keys != sorted(set(keys)):
        raise PersistenceError("artifact identities must be sorted and unique")
    return pins


def pins_value(pins: dict[str, JSON]) -> JSON:
    return [pins[key] for key in sorted(pins)]


def select_pins(deployments: tuple[Deployment, ...], pins: dict[str, JSON]) -> dict[str, JSON]:
    keys = {software_key(deployment.software) for deployment in deployments}
    if not keys <= pins.keys():
        raise PersistenceError("deployment has no pinned artifact")
    return {key: pins[key] for key in keys}


def verify_pins(deployments: tuple[Deployment, ...], pins: dict[str, JSON]) -> None:
    for deployment in deployments:
        expected = pins.get(software_key(deployment.software))
        if expected is None or pin(deployment.software) != expected:
            raise SoftwareUnavailable(
                "controller artifact changed; explicit new software identity/version required"
            )
