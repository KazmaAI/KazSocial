"""Wiring, entry points, settings, secrets references and the platform's helper values.

No network, no database, no outside service.
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import pkgutil
from uuid import uuid4

import pytest

from kazsocial.modules.storage.adapters.cache.null import NullCache
from kazsocial.config.settings import DEFAULT_OPTIONS, Settings, defaults
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import TenantId
from kazsocial.options.registry import by_id
from kazsocial.options.model import Area, Option
from kazsocial.plugins.entry_points import discover
from kazsocial.plugins.wiring import adapter_class, build_adapter
from kazsocial.modules.storage.ports import tenant_key
from kazsocial.modules.security.ports import MASK, SecretRefId, SecretValue, parse_secret_uri

OWN = tuple(name for name in (
    "kazsocial.db", "kazsocial.modules.storage", "kazsocial.config", "kazsocial.events", "kazsocial.plugins",
    "kazsocial.modules.scheduling", "kazsocial.modules.effects", "kazsocial.modules.plugins",
    "kazsocial.modules.privacy.services",
) if importlib.util.find_spec(name) is not None)
BY_ID = by_id()


def _option(option_id: str, anchor: str) -> Option:
    return Option(option_id, Area.STORAGE, B("Probe", "اختبار"), anchor)


def test_every_platform_module_imports() -> None:
    for name in OWN:
        root = importlib.import_module(name)
        for info in pkgutil.walk_packages(root.__path__, prefix=f"{name}."):
            importlib.import_module(info.name)


def test_wiring_finds_the_adapter_through_its_anchor() -> None:
    options = {
        "cache.none": _option("cache.none", "py:kazsocial.modules.storage.adapters.cache.null:NullCache")}
    assert adapter_class("cache.none", options=options) is NullCache
    built = build_adapter("cache.none", {"ttl": 5}, options=options)
    assert isinstance(built, NullCache) and built.config == {"ttl": 5}


def test_wiring_refuses_a_mismatched_or_missing_adapter() -> None:
    wrong = {
        "cache.other": _option("cache.other", "py:kazsocial.modules.storage.adapters.cache.null:NullCache")}
    with pytest.raises(ConfigError):
        adapter_class("cache.other", options=wrong)
    table = {"cache.table": _option("cache.table", "table:jobs")}
    with pytest.raises(ConfigError):
        adapter_class("cache.table", options=table)
    with pytest.raises(ConfigError):
        adapter_class("cache.nowhere", options={})


def test_wiring_works_for_every_platform_adapter_option() -> None:
    """A class anchor is an adapter. A method anchor is not one, and is not asked."""
    checked = 0
    for opt in BY_ID.values():
        anchor = opt.anchor
        if not (anchor.startswith("py:kazsocial.adapters.") or (
                anchor.startswith("py:kazsocial.modules.") and ".adapters." in anchor)):
            continue
        name = anchor.partition(":")[2].rsplit(":", 1)[-1]
        if "." in name:
            continue
        assert adapter_class(opt.id, options=BY_ID).option_id == opt.id
        checked += 1
    assert checked > 0


def test_entry_point_discovery_loads_nothing() -> None:
    found = discover()
    assert isinstance(found, list)
    assert all(info.group in ("kazsocial.adapters", "kazsocial.options") for info in found)


def test_default_options_are_declared_and_implement_their_port() -> None:
    settings = defaults()
    assert isinstance(settings, Settings) and settings.options == DEFAULT_OPTIONS
    for port_name, option_id in DEFAULT_OPTIONS.items():
        cls = adapter_class(option_id, options=BY_ID)
        assert port_name in {base.__name__ for base in inspect.getmro(cls)}, (port_name, option_id)


def test_tenant_key_namespaces_by_tenant() -> None:
    tenant = TenantId(uuid4())
    ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")
    assert tenant_key(ctx, "x") == f"t:{tenant}:x"


def test_secret_references() -> None:
    ref_id = uuid4()
    ref = parse_secret_uri(f"secret://{ref_id}")
    assert ref.id == SecretRefId(ref_id) and ref.uri() == f"secret://{ref_id}"
    for bad in ("hunter2", "secret://not-a-uuid", "vault://x"):
        with pytest.raises(ConfigError):
            parse_secret_uri(bad)


def test_secret_values_never_print() -> None:
    value = SecretValue("s3cr3t-value")
    assert "s3cr3t" not in repr(value) and "s3cr3t" not in str(value) and MASK in repr(value)
    assert "s3cr3t" not in f"{value}" and value.reveal() == "s3cr3t-value"
    assert value != SecretValue("s3cr3t-value")
