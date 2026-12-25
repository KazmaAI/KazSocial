"""Text as the detectors read it: folded by the one normaliser, with its places kept."""

from __future__ import annotations

from kazsocial.kernel.text import fold


def shadow(text: str) -> tuple[str, list[int]]:
    """*text* folded character by character, and each folded character's place in *text*.

    What :func:`kazsocial.kernel.text.fold` drops (marks, invisible characters)
    is dropped here too, so it does not hide a number or a word. Runs of space
    become one.
    """
    found: list[str] = []
    places: list[int] = []
    for place, char in enumerate(text):
        folded = " " if char.isspace() else fold(char)
        for item in folded:
            if item == " " and found and found[-1] == " ":
                continue
            found.append(item)
            places.append(place)
    return "".join(found), places
