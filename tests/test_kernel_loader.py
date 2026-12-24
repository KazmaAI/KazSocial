"""Finding modules, built in and from plugins, and ordering them by their dependencies."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import SampleTree, manifest_text

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.loader import dependency_order, find_builtin, find_modules, find_plugins


def test_no_modules_folder_means_no_modules(tmp_path: Path) -> None:
    assert find_builtin(tmp_path / "absent", "absent") == ()


def test_built_in_modules_are_found_at_any_depth(sample_tree: SampleTree) -> None:
    sample_tree.add("memory")
    sample_tree.add("networks.x", layer=6)
    found = {m.manifest.id: m for m in sample_tree.modules()}
    assert sorted(found) == ["memory", "networks.x"]
    x = found["networks.x"]
    assert x.package == f"{sample_tree.package}.networks.x"
    assert x.path == sample_tree.root / "networks" / "x"
    assert x.builtin is True


def test_a_module_whose_id_does_not_match_its_folder_is_refused(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", manifest=manifest_text("memories"))
    with pytest.raises(ConfigError) as caught:
        sample_tree.modules()
    assert "memories" in caught.value.safe_message and "memory" in caught.value.safe_message


def test_a_plugin_module_is_found_through_its_entry_point(sample_tree: SampleTree) -> None:
    folder = sample_tree.base / "kx_plugin_instagram"
    folder.mkdir()
    (folder / "__init__.py").write_text('"""Plugin."""\n', encoding="utf-8")
    (folder / "module.toml").write_text(manifest_text("networks.instagram", layer=6), encoding="utf-8")
    found = find_plugins([SimpleNamespace(name="networks.instagram", value="kx_plugin_instagram")])
    assert [(m.manifest.id, m.package, m.builtin) for m in found] == [
        ("networks.instagram", "kx_plugin_instagram", False)]


def test_a_plugin_entry_point_whose_package_is_missing_is_refused() -> None:
    with pytest.raises(ConfigError):
        find_plugins([SimpleNamespace(name="ghost", value="kx_no_such_package_here")])


def test_the_same_module_id_twice_is_refused(sample_tree: SampleTree) -> None:
    sample_tree.add("memory")
    folder = sample_tree.base / "kx_plugin_memory"
    folder.mkdir()
    (folder / "__init__.py").write_text('"""Plugin."""\n', encoding="utf-8")
    (folder / "module.toml").write_text(manifest_text("memory"), encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        find_modules(sample_tree.root, sample_tree.package,
                     [SimpleNamespace(name="memory", value="kx_plugin_memory")])
    assert "memory" in caught.value.safe_message


def test_dependencies_come_before_the_modules_that_need_them(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", requires=["memory", "models"])
    sample_tree.add("memory", requires=["conversations"])
    sample_tree.add("models", layer=4)
    sample_tree.add("conversations", layer=3)
    sample_tree.add("flows", layer=5, requires=["agent"], optional=["analytics"])
    order = [m.manifest.id for m in dependency_order(sample_tree.modules())]
    assert order == ["conversations", "memory", "models", "agent", "flows"]


def test_an_optional_dependency_that_is_present_still_comes_first(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", optional=["memory"])
    sample_tree.add("memory", layer=4)
    order = [m.manifest.id for m in dependency_order(sample_tree.modules())]
    assert order == ["memory", "agent"]


def test_a_dependency_loop_is_refused_and_named(sample_tree: SampleTree) -> None:
    sample_tree.add("a", requires=["b"])
    sample_tree.add("b", requires=["c"])
    sample_tree.add("c", requires=["a"])
    with pytest.raises(ConfigError) as caught:
        dependency_order(sample_tree.modules())
    assert "a -> b -> c -> a" in caught.value.safe_message


def test_a_missing_required_module_is_refused(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", requires=["memory"])
    with pytest.raises(ConfigError) as caught:
        dependency_order(sample_tree.modules())
    assert "memory" in caught.value.safe_message
