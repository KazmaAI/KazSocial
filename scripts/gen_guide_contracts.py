"""Write the contract tables the developer guide prints, from the code.

Both guides carry the same markers, for example ``<!-- contract:connection -->``
opening and ``<!-- /contract:connection -->`` closing. The rows are the code's
dataclass fields, enum members and method signatures. ``--check`` fails when a guide is
behind; ``--write`` updates both.

    python scripts/gen_guide_contracts.py --write
"""

from __future__ import annotations

import inspect
import sys
from dataclasses import MISSING, fields, is_dataclass
from enum import StrEnum
from pathlib import Path

from kazsocial.modules.channels.ports import (
    Button,
    Capability,
    ChannelConnection,
    ChannelLinkStore,
    ChannelPort,
    IncomingMessage,
    OutgoingCard,
)
from kazsocial.modules.conversations.ports import (
    ConnectedAccount,
    NetworkDeletion,
    NetworkPort,
    OutgoingContent,
    ReceivedInteraction,
)
from kazsocial.modules.effects.ports import EffectRecord

ROOT = Path(__file__).resolve().parents[1]
GUIDES = {
    "en": ROOT / "docs" / "10-developer-guide.md",
    "ar": ROOT / "docs" / "10-developer-guide.ar.md",
}

#: Column titles per language. The rows are the same in both guides.
HEADERS = {
    "en": {
        "field": ("Field", "Type", "Default"),
        "member": ("Member", "Value"),
        "parameter": ("Parameter", "Type", "Default"),
    },
    "ar": {
        "field": ("الحقل", "النوع", "الافتراضي"),
        "member": ("العضو", "القيمة"),
        "parameter": ("الوسيطة", "النوع", "الافتراضي"),
    },
}


def _cell(text: str) -> str:
    """Text for one table cell: a pipe would end it, so it is escaped."""
    return str(text).replace("|", "\\|")


def _default(item) -> str:
    if item.default is not MISSING:
        value = item.default
        if isinstance(value, StrEnum):
            return f"{type(value).__name__}.{value.name}"
        if is_dataclass(value):
            return f"{type(value).__name__}()"
        return repr(value)
    if item.default_factory is not MISSING:  # type: ignore[comparison-overlap]
        name = item.default_factory.__name__
        # A lambda has no name to call: show what it makes.
        return repr(item.default_factory()) if name == "<lambda>" else f"{name}()"
    return "-"


def _field_table(cls, lang: str, *, titled: bool = False) -> list[str]:
    header = HEADERS[lang]["field"]
    lines = []
    if titled:
        lines.extend([f"`{cls.__name__}`", ""])
    lines.extend([f"| {header[0]} | {header[1]} | {header[2]} |", "|---|---|---|"])
    for item in fields(cls):
        lines.append(f"| `{item.name}` | `{_cell(item.type)}` | `{_default(item)}` |")
    return lines


def _member_table(enum, lang: str) -> list[str]:
    header = HEADERS[lang]["member"]
    lines = [f"| {header[0]} | {header[1]} |", "|---|---|"]
    for member in enum:
        lines.append(f"| `{member.name}` | `{member.value}` |")
    return lines


def _parameter_table(function, lang: str) -> list[str]:
    header = HEADERS[lang]["parameter"]
    parameters = {
        name: parameter
        for name, parameter in inspect.signature(function).parameters.items()
        if name != "self"
    }
    shown = ", ".join(
        name if parameter.default is inspect.Parameter.empty
        else f"{name}={parameter.default!r}"
        for name, parameter in parameters.items()
    )
    lines = [
        f"`{function.__name__}({shown})`",
        "",
        f"| {header[0]} | {header[1]} | {header[2]} |",
        "|---|---|---|",
    ]
    for name, parameter in parameters.items():
        annotation = parameter.annotation
        if not isinstance(annotation, str):
            annotation = getattr(annotation, "__name__", str(annotation))
        default = "-" if parameter.default is inspect.Parameter.empty else repr(parameter.default)
        lines.append(f"| `{name}` | `{_cell(annotation)}` | `{default}` |")
    return lines


def port_methods(port: type) -> list[str]:
    """The names a port declares abstract, in the order it declares them.

    ``NetworkPort.text_length`` has a working default, so it is not abstract,
    and the contract still names it.
    """
    names = [
        name for name, value in vars(port).items()
        if getattr(value, "__isabstractmethod__", False)
    ]
    if port.__name__ == "NetworkPort" and "text_length" in vars(port):
        if "capabilities" in names:
            names.insert(names.index("capabilities") + 1, "text_length")
        else:
            names.append("text_length")
    return names


def _signature(function) -> str:
    """``name(parameter: type, ...) -> type`` without ``self``, as the source writes it."""
    signature = inspect.signature(function)
    shown = []
    for name, parameter in signature.parameters.items():
        if name == "self":
            continue
        text = name
        if parameter.annotation is not inspect.Parameter.empty:
            text += f": {parameter.annotation}"
        if parameter.default is not inspect.Parameter.empty:
            text += f" = {parameter.default!r}"
        shown.append(text)
    returns = ""
    if signature.return_annotation is not inspect.Signature.empty:
        returns = f" -> {signature.return_annotation}"
    return f"{function.__name__}({', '.join(shown)}){returns}"


def _method_blocks() -> list[str]:
    """Every method of the three ports, one signature a line."""
    lines: list[str] = []
    for port in (ChannelPort, ChannelLinkStore, NetworkPort):
        lines.extend([f"`{port.__name__}`", "", "```text"])
        lines.extend(_signature(getattr(port, name)) for name in port_methods(port))
        lines.extend(["```", ""])
    return lines[:-1]


def _blocks(lang: str) -> dict[str, list[str]]:
    return {
        "connection": _field_table(ChannelConnection, lang),
        "capabilities": _member_table(Capability, lang),
        "card": _field_table(OutgoingCard, lang, titled=True) + [""] + _field_table(
            Button, lang, titled=True,
        ),
        "parsed-message": _field_table(IncomingMessage, lang),
        "deletion": _field_table(NetworkDeletion, lang),
        "acknowledge": _parameter_table(ChannelPort.acknowledge, lang),
        "methods": _method_blocks(),
        "received": _field_table(ReceivedInteraction, lang),
        "outgoing": _field_table(OutgoingContent, lang),
        "account": _field_table(ConnectedAccount, lang),
        "journal-record": _field_table(EffectRecord, lang),
    }


def block(name: str, lang: str, newline: str = "\n") -> str:
    """One generated block, markers included, as the guide prints it."""
    body = newline.join(_blocks(lang)[name])
    return f"<!-- contract:{name} -->{newline}{body}{newline}<!-- /contract:{name} -->"


def _read(path: Path) -> str:
    """The guide as it is on disk, newlines kept, so a write changes only the blocks."""
    return path.read_bytes().decode("utf-8")


def guide_with_blocks(text: str, lang: str) -> str:
    """*text* with every marked block replaced by the current code's."""
    newline = "\r\n" if "\r\n" in text else "\n"
    for name in _blocks(lang):
        start = f"<!-- contract:{name} -->"
        end = f"<!-- /contract:{name} -->"
        before, found, rest = text.partition(start)
        if not found:
            raise SystemExit(f"{lang}: no {start} marker")
        _, closed, after = rest.partition(end)
        if not closed:
            # The first write: the marker is there and the block is not yet.
            after = rest
        text = before + block(name, lang, newline) + after
    return text


def main(argv: list[str]) -> int:
    write = "--write" in argv
    changed = []
    for lang, path in GUIDES.items():
        text = _read(path)
        wanted = guide_with_blocks(text, lang)
        if wanted != text:
            changed.append(path.name)
            if write:
                path.write_bytes(wanted.encode("utf-8"))
    if changed and not write:
        print("The guide contract tables are behind the code: " + ", ".join(changed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
