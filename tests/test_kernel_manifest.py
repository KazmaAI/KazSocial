"""Module manifests (``module.toml``) and kernel versions."""

from __future__ import annotations

from pathlib import Path

import pytest

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.manifest import ContractStatus, load_manifest, parse_manifest
from kazsocial.kernel.versions import satisfies

FULL = """
id = "networks.x"
version = "0.1.0"
title_en = "X"
title_ar = "منصة إكس"
layer = 6
requires = ["conversations", "governor"]
optional = ["memory"]
prefixes = ["x.", "x_account."]
table_prefixes = ["x_"]
table_names = ["x_jobs"]
global_tables = []
sdk_homes = ["xdk"]
contract = "frozen"
contract_fingerprint = "abc123"
contract_decision = 10
kernel = ">=0.1,<1"
"""

MINIMAL = """
id = "memory"
version = "0.1.0"
title_en = "Memory"
title_ar = "الذاكرة"
layer = 4
kernel = ">=0.1,<1"
"""


@pytest.mark.parametrize(("version", "spec", "want"), [
    ("0.1.0", ">=0.1,<1", True),
    ("0.9.9", ">=0.1,<1", True),
    ("1.0.0", ">=0.1,<1", False),
    ("0.0.9", ">=0.1,<1", False),
    ("0.2.0", "==0.2", True),
    ("0.2.1", "==0.2", False),
    ("0.2.0", "!=0.2.0", False),
    ("0.3.0", ">0.2.9,<=0.3", True),
])
def test_kernel_version_matches_a_spec(version: str, spec: str, want: bool) -> None:
    assert satisfies(version, spec) is want


@pytest.mark.parametrize("spec", ["", "~=0.1", ">=a.b", ">=0.1,,<1", "0.1"])
def test_a_malformed_spec_is_refused(spec: str) -> None:
    with pytest.raises(ValueError):
        satisfies("0.1.0", spec)


def test_a_full_manifest_is_read() -> None:
    m = parse_manifest(FULL)
    assert m.id == "networks.x"
    assert m.title.ar == "منصة إكس"
    assert m.layer == 6
    assert m.requires == ("conversations", "governor")
    assert m.optional == ("memory",)
    assert m.prefixes == ("x.", "x_account.")
    assert m.table_names == ("x_jobs",)
    assert m.table_prefixes == ("x_",)
    assert m.sdk_homes == ("xdk",)
    assert m.contract is ContractStatus.FROZEN
    assert m.contract_fingerprint == "abc123"
    assert m.contract_decision == 10


def test_a_minimal_manifest_takes_its_defaults() -> None:
    m = parse_manifest(MINIMAL)
    assert m.requires == () and m.optional == () and m.sdk_homes == () and m.global_tables == ()
    assert m.table_names == ()
    assert m.prefixes == ("memory.",)
    assert m.table_prefixes == ("memory_",)
    assert m.contract is ContractStatus.DRAFT


def test_the_last_part_of_a_dotted_id_names_the_tables() -> None:
    m = parse_manifest(MINIMAL.replace('id = "memory"', 'id = "networks.instagram"'))
    assert m.prefixes == ("networks.instagram.",)
    assert m.table_prefixes == ("instagram_",)


@pytest.mark.parametrize(("change", "needle"), [
    (("", 'colour = "blue"\n'), "colour"),
    (('layer = 4\n', ''), "layer"),
    (('id = "memory"', 'id = "Memory"'), "id"),
    (('version = "0.1.0"', 'version = "0.1"'), "version"),
    (('layer = 4', 'layer = 0'), "layer"),
    (('layer = 4', 'layer = 8'), "layer"),
    (('layer = 4', 'layer = "4"'), "layer"),
    (('title_ar = "الذاكرة"', 'title_ar = "Memory"'), "title"),
    (('kernel = ">=0.1,<1"', 'kernel = "latest"'), "kernel"),
    (("", 'requires = "conversations"\n'), "requires"),
    (("", 'requires = [1]\n'), "requires"),
    (("", 'contract = "sealed"\n'), "contract"),
    (("", 'contract = "frozen"\n'), "contract_fingerprint"),
    (("", 'contract = "frozen"\ncontract_fingerprint = "abc"\n'), "contract_decision"),
    (("", 'prefixes = ["Memory."]\n'), "prefixes"),
    (("", 'table_prefixes = ["memory"]\n'), "table_prefixes"),
])
def test_a_broken_manifest_is_refused(change: tuple[str, str], needle: str) -> None:
    old, new = change
    text = MINIMAL + new if not old else MINIMAL.replace(old, new)
    with pytest.raises(ConfigError) as caught:
        parse_manifest(text)
    assert needle in caught.value.safe_message


def test_a_manifest_that_is_not_toml_is_refused() -> None:
    with pytest.raises(ConfigError):
        parse_manifest("id = ")


def test_a_manifest_file_error_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "module.toml"
    path.write_text(MINIMAL.replace("layer = 4", "layer = 9"), encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        load_manifest(path)
    assert str(path) in caught.value.safe_message
    path.write_text(MINIMAL, encoding="utf-8")
    assert load_manifest(path).id == "memory"
