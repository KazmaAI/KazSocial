"""An option requirement and an adapter import name the file and the line."""

from __future__ import annotations

from kazsocial.kernel.gates import adapter_import_problems, option_requires_problems


def test_a_required_module_and_an_adapter_import_name_the_line(sample_tree) -> None:
    """requires names a module the manifest omits. A method imports another adapter."""
    pkg = sample_tree.package
    sample_tree.add("governor")
    sample_tree.add("other", files={
        "adapters/__init__.py": '"""Adapters."""\n',
        "adapters/client.py": '"""Client."""\n',
    })
    river = sample_tree.add("river.network", files={
        "options.py": (
            '"""Options."""\n'
            "from kazsocial.kernel.options import Option\n"
            "from kazsocial.kernel.i18n import Bilingual\n"
            "OPTIONS = (\n"
            "    Option(\n"
            '        "river.network", "river.network", Bilingual("River", "نهر"),\n'
            '        "py:river:Net", requires=("governor",),\n'
            "    ),\n"
            ")\n"
        ),
        "adapters/__init__.py": '"""Adapters."""\n',
        "adapters/net.py": (
            '"""Network."""\n'
            "class Net:\n"
            "    async def send(self):\n"
            "        import importlib\n"
            f'        importlib.import_module("{pkg}.other.adapters.client")\n'
        ),
    })
    modules = sample_tree.modules()
    requires = option_requires_problems(modules)
    options = (river / "options.py").read_text(encoding="utf-8").splitlines()
    line = next(i for i, text in enumerate(options, 1) if "governor" in text)
    assert any(
        f"options.py:{line}" in item and "governor" in item for item in requires
    ), requires
    imports = adapter_import_problems(modules)
    body = (river / "adapters" / "net.py").read_text(encoding="utf-8").splitlines()
    imported = next(i for i, text in enumerate(body, 1) if "import_module" in text)
    assert any(
        f"adapters.net:{imported}" in item and "other.adapters" in item for item in imports
    ), imports
