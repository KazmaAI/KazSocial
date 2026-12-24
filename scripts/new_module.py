"""Copy a network or staff-channel starter and fill in the platform name.

The starter stays in this repository. The copy is the developer's package.
The two starters do not share a prefix or a profile id. A channel copy's
default prefix is ``<name>ch.``, so it can be installed beside a network
copy of the same name.

Run it from the KazSocial repository:

    python scripts/new_module.py network river --title-ar نهر --into river-network
    python scripts/new_module.py channel river --title-ar نهر --into river-channel

List the module ids and prefixes that are taken:

    python scripts/new_module.py --taken

Install the copy with uv when ``python -m pip`` is missing:

    uv pip install --python .venv/Scripts/python.exe --no-deps river-network
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import sys
import tomllib
import uuid
from importlib.metadata import distributions, entry_points
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_NAME = re.compile(r"[a-z](?:[a-z0-9]|_[a-z0-9])*")
_PREFIX = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*\.")
_TABLE_PREFIX = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*_")
_ARABIC = re.compile("[ء-ي]")
_SAMPLE_UUID = "00000000-0000-7000-8000-00000000f101"
#: The developer's Arabic title, held aside while the sample names are replaced.
_TITLE_SLOT = "\x00title\x00"
_RESERVED = frozenset({
    "place", "desk", "network", "channel", "port", "adapter",
})
_SAMPLES = {
    "network": {"token": "place", "cls": "Place", "en": "Place", "ar": "مكان"},
    "channel": {"token": "desk", "cls": "Desk", "en": "Desk channel", "ar": "قناة مكان"},
}


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(2)


def _title(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in name.split("_"))


def _default_prefix(kind: str, name: str) -> str:
    """A channel prefix does not sit under a network prefix of the same name."""
    if kind == "channel":
        return f"{name}ch."
    return f"{name}."


def _table_prefix(prefix: str) -> str:
    """The table prefix of a module whose id prefix is *prefix*.

    The module id (the prefix and the kind), the collision check, the manifest
    and the migrations all use what these two say.
    """
    table = prefix.replace(".", "_")
    if _TABLE_PREFIX.fullmatch(table) is None:
        _fail(
            f"the prefix {prefix} does not make a valid table prefix. "
            f"البادئة {prefix} لا تعطي بادئة جداول صالحة.")
    return table


def _check_name(name: str) -> None:
    if name in _RESERVED or _NAME.fullmatch(name) is None:
        _fail(
            "the platform name must be lowercase words, such as river. "
            "It cannot be the sample name, end with _, contain __, "
            "or be a port base (network, channel, port, adapter). "
            "اسم المنصة كلمات لاتينية صغيرة، مثل river.")
    if _TABLE_PREFIX.fullmatch(name + "_") is None:
        _fail("the name does not make a valid table prefix")


def _check_title(title_ar: str, token: str) -> None:
    if not title_ar or _ARABIC.search(title_ar) is None:
        _fail(
            "the Arabic title must contain an Arabic letter. "
            "العنوان العربي يجب أن يحوي حرفا عربيا.")
    if any(char in title_ar for char in "\"'\\`\n\r"):
        _fail(
            "the Arabic title cannot contain a quote or a backslash. "
            "العنوان العربي لا يحوي علامة اقتباس.")
    if re.search(rf"(?i)(?<![A-Za-z0-9_-]){token}(?![A-Za-z0-9_-])", title_ar):
        _fail(
            "the Arabic title cannot contain the sample name. "
            "العنوان العربي لا يحوي اسم العينة.")


def _check_prefix(prefix: str) -> str:
    if not prefix.endswith("."):
        prefix += "."
    if _PREFIX.fullmatch(prefix) is None:
        _fail("the prefix must be lowercase and end with a dot, such as river.")
    return prefix


def _rewrite(
    text: str, kind: str, name: str, prefix: str, title_ar: str, private_uuid: str,
) -> str:
    """Replace sample tokens. A hyphenated token such as ``x-place-secret`` stays.

    Only whole tokens change. A class name holding the sample at a CamelCase
    boundary (``SimulatedPlaceNetwork``) changes; ``replace_all``, ``workplace.``
    and ``Placeholder`` stay.
    """
    sample = _SAMPLES[kind]
    token = sample["token"]
    title = _title(name)
    old_en = sample["en"]
    en = title if kind == "network" else f"{title} channel"
    old_ar = sample["ar"]
    text = text.replace(f'B("{old_en}", "{old_ar}")', f'B("{en}", "{_TITLE_SLOT}")')
    text = text.replace(f'"{old_en}", "{old_ar}"', f'"{en}", "{_TITLE_SLOT}"')
    text = text.replace(f'title_en = "{old_en}"', f'title_en = "{en}"')
    text = text.replace(f'title_ar = "{old_ar}"', f'title_ar = "{_TITLE_SLOT}"')
    text = re.sub(
        rf"(?:(?<![A-Za-z0-9])|(?<=[a-z0-9])){sample['cls']}(?![a-z])",
        title,
        text,
    )
    text = text.replace(f"kazsocial-{token}-", f"kazsocial-{name}-")
    text = text.replace(f"kazsocial_{token}_", f"kazsocial_{name}_")
    text = re.sub(rf"(?<![A-Za-z0-9_]){token}_", _table_prefix(prefix), text)
    text = re.sub(rf"(?<![A-Za-z0-9]){token}\.", prefix, text)
    text = re.sub(
        rf"(?<![A-Za-z0-9_-]){token}(?![A-Za-z0-9_-])",
        name,
        text,
    )
    text = text.replace(_SAMPLE_UUID, private_uuid)
    return text.replace(_TITLE_SLOT, title_ar)


def _ignore(path: str, names: list[str]) -> set[str]:
    del path
    return {name for name in names if name == "__pycache__" or name.endswith((".pyc", ".egg-info"))}


def _taken() -> list[tuple[str, str, object]]:
    """Every module a new copy must not overlap: its id, where it is, its manifest.

    The modules KazSocial ships, those installed here, and those under examples/.
    """
    if str(_ROOT / "src") not in sys.path:
        sys.path.append(str(_ROOT / "src"))
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.loader import MODULES_GROUP, find_builtin, find_plugins
    from kazsocial.kernel.manifest import load_manifest

    found: dict[str, tuple[str, object]] = {}
    for module in find_builtin():
        found.setdefault(module.id, ("shipped / مشحونة", module.manifest))
    for path in sorted(_ROOT.glob("examples/*/*/module.toml")):
        try:
            manifest = load_manifest(path)
        except ConfigError:
            continue
        found.setdefault(manifest.id, ("example / مثال", manifest))
    for entry in entry_points(group=MODULES_GROUP):
        try:
            modules = find_plugins((entry,))
        except (ConfigError, ImportError, OSError):
            continue  # a broken install owns nothing that can be read
        for module in modules:
            found.setdefault(module.id, ("installed / مثبتة", module.manifest))
    return [(module_id, *found[module_id]) for module_id in sorted(found)]


def _normal(distribution: str) -> str:
    """A distribution's name as the installer compares it."""
    return re.sub(r"[-_.]+", "-", distribution).lower()


def _package_taken(kind: str, name: str) -> str:
    """Where the copy's distribution or import package name is already in use, or ""."""
    distribution = f"kazsocial-{name}-{kind}".replace("_", "-")
    package = f"kazsocial_{name}_{kind}"
    for found in distributions():
        if _normal(str(found.metadata["Name"] or "")) == distribution:
            return "an installed distribution / توزيعة مثبتة"
    if importlib.util.find_spec(package) is not None:
        return "an importable package / حزمة قابلة للاستيراد"
    for entry in entry_points(group="kazsocial.modules"):
        if entry.value.split(":", 1)[0].split(".", 1)[0] == package:
            return "an installed module / وحدة مثبتة"
    for path in sorted(_ROOT.glob("examples/*/pyproject.toml")):
        project = tomllib.loads(path.read_text(encoding="utf-8")).get("project", {})
        if _normal(str(project.get("name", ""))) == distribution or (path.parent / package).is_dir():
            return f"examples/{path.parent.name}"
    return ""


def _check_free(kind: str, name: str, prefix: str) -> None:
    """Refuse a copy whose id, prefix or table prefix another module owns."""
    wanted = prefix + kind
    # The package and the distribution are named for ``name``, whatever the prefix.
    package = f"{name}.{kind}"
    tables = _table_prefix(prefix)
    for module_id, where, manifest in _taken():
        clash = [f"id {module_id}"] if module_id in (wanted, package) else []
        for label, mine, theirs in (
            ("prefix", prefix, manifest.prefixes),
            ("table prefix", tables, manifest.table_prefixes),
        ):
            clash += [
                f"{label} {mine}" for owned in theirs
                if mine.startswith(owned) or owned.startswith(mine)
            ]
        if clash:
            said = ", ".join(clash)
            _fail(
                f"{said}: already owned by {module_id} ({where}). Choose another name or "
                f"--prefix, or use {module_id} itself. See what is taken with --taken.\n"
                f"{said}: تملكه الوحدة {module_id} من قبل. اختر اسما آخر أو --prefix آخر، "
                f"أو استعمل الوحدة {module_id} نفسها. اعرض المحجوز بـ --taken.")
    # Last, so that a module that owns the name is the one named above.
    used = _package_taken(kind, name)
    if used:
        said = f"kazsocial-{name}-{kind} (kazsocial_{name}_{kind})"
        _fail(
            f"{said}: the distribution or package name is taken by {used}. Choose another name; "
            f"--prefix does not change it.\n"
            f"{said}: اسم التوزيعة أو الحزمة محجوز: {used}. اختر اسما آخر، فالخيار --prefix "
            f"لا يغيّر الحزمة.")


def _print_taken() -> None:
    for module_id, where, manifest in _taken():
        print(
            f"{module_id} ({where}): prefixes {' '.join(manifest.prefixes)}; "
            f"tables {' '.join(manifest.table_prefixes) or '-'}")


def fill(kind: str, name: str, dest: Path, prefix: str = "", title_ar: str = "") -> None:
    """Copy templates/<kind> to *dest* with *name*, *prefix* and *title_ar* filled in."""
    if kind not in _SAMPLES:
        _fail("kind must be network or channel")
    _check_name(name)
    _check_title(title_ar, _SAMPLES[kind]["token"])
    prefix = _check_prefix(prefix or _default_prefix(kind, name))
    _check_free(kind, name, prefix)
    source = _ROOT / "templates" / kind
    if not source.is_dir():
        _fail(f"missing starter: {source}")
    if dest.exists():
        _fail(f"{dest} already exists")
    private_uuid = str(uuid.uuid4())
    if private_uuid == _SAMPLE_UUID:
        _fail("the generated uuid collided with the sample")
    shutil.copytree(source, dest, ignore=_ignore)
    try:
        files = [path for path in dest.rglob("*") if path.is_file()]
        dirs = [path for path in dest.rglob("*") if path.is_dir()]
        for path in files:
            text = path.read_text(encoding="utf-8")
            text = _rewrite(text, kind, name, prefix, title_ar, private_uuid)
            if _SAMPLE_UUID in text:
                _fail("the sample private-kind uuid was still in the copy")
            path.write_text(text, encoding="utf-8", newline="\n")
        for path in sorted(files, key=lambda item: len(item.parts), reverse=True):
            _rename(path, kind, name, prefix, title_ar, private_uuid)
        for path in sorted(dirs, key=lambda item: len(item.parts), reverse=True):
            _rename(path, kind, name, prefix, title_ar, private_uuid)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise


def _rename(
    path: Path, kind: str, name: str, prefix: str, title_ar: str, private_uuid: str,
) -> None:
    renamed = _rewrite(path.name, kind, name, prefix, title_ar, private_uuid)
    if renamed != path.name:
        path.rename(path.with_name(renamed))


def _utf8_stdio() -> None:
    """Write UTF-8 even when the console encoding cannot hold Arabic."""
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")


def _environment_python() -> str:
    """The interpreter of this checkout's environment, or the one running this script.

    ``python`` on PATH can be another installation altogether.
    """
    for found in (_ROOT / ".venv" / "Scripts" / "python.exe", _ROOT / ".venv" / "bin" / "python"):
        if found.is_file():
            return str(found)
    return sys.executable


def _install_line(dest: Path) -> None:
    print(
        "Install with uv when python -m pip is missing. "
        "ثبّت بـ uv عندما لا توجد وحدة pip.\n"
        f'  uv pip install --python "{_environment_python()}" --no-deps "{dest}"'
    )


def main(argv: list[str] | None = None) -> int:
    """The command line. ``--into`` is the new folder."""
    _utf8_stdio()
    parser = argparse.ArgumentParser(description="Copy a KazSocial module starter.")
    parser.add_argument("kind", nargs="?", choices=("network", "channel"))
    parser.add_argument("name", nargs="?", help="lowercase platform name, such as river")
    parser.add_argument("--prefix", default="", help="id prefix; channel default is <name>ch.")
    parser.add_argument("--title-ar", help="Arabic title, with Arabic letters")
    parser.add_argument("--into", type=Path, help="new folder")
    parser.add_argument("--taken", action="store_true", help="list the ids and prefixes in use")
    args = parser.parse_args(argv)
    if args.taken:
        _print_taken()
        return 0
    if not (args.kind and args.name and args.title_ar and args.into):
        parser.error(
            "kind, name, --title-ar and --into are required. "
            "النوع والاسم و --title-ar و --into مطلوبة.")
    fill(args.kind, args.name, args.into, args.prefix, args.title_ar)
    _install_line(args.into)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
