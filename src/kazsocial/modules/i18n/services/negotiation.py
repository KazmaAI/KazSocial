"""Which language a person reads.

The order: the member's own preference, then the language their chat app or
browser reports (``Accept-Language``), then the organisation's default, then
English. A language KazSocial does not speak is skipped, never guessed.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Locale


def parse_accept_language(header: str) -> list[tuple[str, float]]:
    """The language ranges of an ``Accept-Language`` header, best first."""
    out: list[tuple[str, float]] = []
    for position, part in enumerate(header.split(",")):
        piece = part.strip()
        if not piece:
            continue
        tag, _, params = piece.partition(";")
        quality = 1.0
        params = params.strip()
        if params.startswith("q="):
            try:
                quality = float(params[2:])
            except ValueError:
                quality = 0.0
        out.append((tag.strip().lower(), quality - position * 1e-6))
    return [(tag, q) for tag, q in sorted(out, key=lambda item: item[1], reverse=True) if q > 0]


def negotiate(
    accept_language: str = "",
    preferred: Locale | None = None,
    hint: Locale | None = None,
    default: Locale = Locale.EN,
) -> Locale:
    """The language to answer in: *preferred*, then *hint* (a chat app's), then the header, then *default*."""
    if preferred is not None:
        return preferred
    if hint is not None:
        return hint
    supported = {locale.value: locale for locale in Locale}
    for tag, _ in parse_accept_language(accept_language):
        primary = tag.split("-", 1)[0]
        if primary in supported:
            return supported[primary]
    return default
