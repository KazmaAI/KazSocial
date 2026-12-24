"""Module manifests: what a module is, what it needs and what it owns (``module.toml``).

Every module carries one, next to its ``ports.py`` (docs/08-modules.md, "What a
module is"). An unknown key is refused, so a misspelt key never passes silently.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.versions import parse_version, satisfies

MANIFEST_FILE: Final = "module.toml"

#: Layer 0 is the kernel itself; modules live in layers 1 to 7.
MIN_LAYER: Final = 1
MAX_LAYER: Final = 7
#: A network and a channel live here. Layer 7 is the runtime, not a platform.
PLATFORM_LAYER: Final = 6

MODULE_ID = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*")
_PREFIX = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*\.")
_TABLE_PREFIX = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*_")
_TABLE = re.compile(r"[a-z][a-z0-9_]*")
_SDK = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SEMVER = re.compile(r"\d+\.\d+\.\d+")

_REQUIRED: Final = ("id", "version", "title_en", "title_ar", "layer", "kernel")
_LISTS: Final = ("requires", "optional", "prefixes", "table_prefixes", "table_names", "global_tables",
                  "sdk_homes")
_OTHER: Final = ("contract", "contract_fingerprint", "contract_decision")
_KNOWN: Final = frozenset(_REQUIRED + _LISTS + _OTHER)


class ContractStatus(StrEnum):
    """Whether a module's ports may still change freely."""

    DRAFT = "draft"  # no working path runs through it yet
    FROZEN = "frozen"  # its ports change only through a decision in docs/04-decisions.md


@dataclass(frozen=True, slots=True)
class ModuleManifest:
    """The contents of one ``module.toml``."""

    id: str
    version: str
    title: Bilingual
    layer: int
    kernel: str
    requires: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    #: Prefixes of every id the module registers: options, events, permissions and so on.
    prefixes: tuple[str, ...] = ()
    #: Prefixes of the tables it creates.
    table_prefixes: tuple[str, ...] = ()
    #: Tables it owns by exact name, when no prefix fits them (such as ``jobs``).
    table_names: tuple[str, ...] = ()
    #: Its tables that carry no tenant and need no row security.
    global_tables: tuple[str, ...] = ()
    #: Outside SDKs only this module's adapters may import.
    sdk_homes: tuple[str, ...] = ()
    contract: ContractStatus = ContractStatus.DRAFT
    contract_fingerprint: str = ""
    #: The decision that froze or last changed the contract.
    contract_decision: int = 0


def _fail(field: str, why: str) -> ConfigError:
    return ConfigError(f"module.toml: '{field}' {why}")


def _text(data: Mapping[str, object], key: str) -> str:
    value = data.get(key, "")
    if not isinstance(value, str):
        raise _fail(key, "must be text")
    return value


def _strings(data: Mapping[str, object], key: str, pattern: re.Pattern[str] | None) -> tuple[str, ...]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise _fail(key, "must be a list of text")
    if pattern is not None:
        for item in value:
            if not pattern.fullmatch(item):
                raise _fail(key, f"has a malformed entry {item!r}")
    return tuple(value)


def _int(data: Mapping[str, object], key: str, default: int) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _fail(key, "must be a whole number")
    return value


def parse_manifest(text: str) -> ModuleManifest:
    """Read and check one manifest; ``ConfigError`` names what is wrong."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"module.toml is not valid TOML: {exc}") from None
    unknown = sorted(set(data) - _KNOWN)
    if unknown:
        raise _fail(unknown[0], "is not a manifest key")
    for key in _REQUIRED:
        if key not in data:
            raise _fail(key, "is missing")

    module_id = _text(data, "id")
    if not MODULE_ID.fullmatch(module_id):
        raise _fail("id", "must be dotted lowercase words, such as 'memory' or 'networks.x'")
    version = _text(data, "version")
    if not _SEMVER.fullmatch(version):
        raise _fail("version", "must be MAJOR.MINOR.PATCH, such as '0.1.0'")
    parse_version(version)
    layer = _int(data, "layer", 0)
    if not MIN_LAYER <= layer <= MAX_LAYER:
        raise _fail("layer", f"must be between {MIN_LAYER} and {MAX_LAYER}")
    try:
        title = Bilingual(_text(data, "title_en"), _text(data, "title_ar"))
    except ValueError as exc:
        raise _fail("title_en/title_ar", f"is not a valid title pair: {exc}") from None
    kernel = _text(data, "kernel")
    try:
        satisfies("0.0.0", kernel)
    except ValueError:
        raise _fail("kernel", "must be a version spec, such as '>=0.1,<1'") from None

    contract_value = data.get("contract", ContractStatus.DRAFT.value)
    if contract_value not in {c.value for c in ContractStatus}:
        raise _fail("contract", "must be 'draft' or 'frozen'")
    contract = ContractStatus(contract_value)
    fingerprint = _text(data, "contract_fingerprint")
    decision = _int(data, "contract_decision", 0)
    if contract is ContractStatus.FROZEN and not fingerprint:
        raise _fail("contract_fingerprint", "is needed when the contract is frozen")
    if contract is ContractStatus.FROZEN and decision <= 0:
        raise _fail("contract_decision", "must name the decision that froze the contract")

    last = module_id.split(".")[-1]
    prefixes = _strings(data, "prefixes", _PREFIX) or (module_id + ".",)
    table_prefixes = _strings(data, "table_prefixes", _TABLE_PREFIX) or (last + "_",)
    return ModuleManifest(
        id=module_id, version=version, title=title, layer=layer, kernel=kernel,
        requires=_strings(data, "requires", MODULE_ID),
        optional=_strings(data, "optional", MODULE_ID),
        prefixes=prefixes, table_prefixes=table_prefixes,
        table_names=_strings(data, "table_names", _TABLE),
        global_tables=_strings(data, "global_tables", _TABLE),
        sdk_homes=_strings(data, "sdk_homes", _SDK),
        contract=contract, contract_fingerprint=fingerprint, contract_decision=decision,
    )


def load_manifest(path: Path) -> ModuleManifest:
    """Read the manifest at *path*; a ``ConfigError`` names the file."""
    try:
        return parse_manifest(path.read_text(encoding="utf-8"))
    except ConfigError as exc:
        raise ConfigError(f"{path}: {exc.safe_message}") from None
