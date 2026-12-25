"""What a person's own words say about consent and about their data, in English and Arabic.

Only a whole, clear yes is consent. Words that withdraw are read generously:
a wrong reading there costs a memory, and a missed one breaks a promise.
"""

from __future__ import annotations

import re

from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.text import fold
from kazsocial.modules.privacy.ports import DsrKind

#: The version of the question below; recorded with each answer to it.
QUESTION_VERSION = "consent-1"

_QUESTION = Bilingual(
    "May we remember what you tell us, including your private messages, to help you better? "
    "Reply YES to agree. Say \"forget me\" at any time and we stop.",
    "هل تسمح لنا أن نتذكر ما تخبرنا به، ومنه رسائلك الخاصة، لنخدمك أفضل؟ "
    "اكتب «نعم» للموافقة. وقل «انسني» في أي وقت فنتوقف.",
)

_WORD = re.compile(r"\w+")


def _plain(text: str) -> str:
    """The folded words of *text*, without punctuation or symbols."""
    return " ".join(_WORD.findall(fold(text)))


def _set(*phrases: str) -> frozenset[str]:
    return frozenset(_plain(phrase) for phrase in phrases)


_YES = _set(
    "yes", "yes please", "yes i agree", "yes i do", "yes you may", "i agree", "agreed",
    "i consent", "نعم", "نعم موافق", "نعم موافقة", "نعم أوافق", "موافق", "موافقة", "أوافق",
    "أنا موافق", "أنا موافقة")
_NO = _set("no", "no thanks", "no thank you", "i do not agree", "لا", "لا شكرا", "لا أوافق",
           "غير موافق", "غير موافقة", "مو موافق")
_WITHDRAW = re.compile(r"(?<!\w)(?:" + "|".join(sorted(_set(
    "forget me", "stop remembering", "delete my memory", "i withdraw my consent",
    "withdraw my consent", "revoke my consent", "انسني", "انسوني", "انساني", "لا تتذكرني",
    "لا تتذكروني", "لا تحفظوا", "لا تحفظ كلامي", "أسحب موافقتي", "ألغي موافقتي",
))) + r")(?!\w)")
_KEEP = re.compile(r"(?<!\w)(?:don t|dont|do not|never|لا) (?:forget|انساني)")
_DELETE = _set("delete my data", "erase my data", "delete everything about me", "امسح بياناتي",
               "احذف بياناتي", "احذفوا بياناتي", "امسحوا بياناتي")
_ACCESS = _set("send me my data", "what do you know about me", "show me my data",
               "a copy of my data", "أرسلوا لي بياناتي", "أرسل لي بياناتي", "ماذا تعرفون عني",
               "نسخة من بياناتي", "وش تعرفون عني")


def question() -> Bilingual:
    """The clear question to send, through the normal send path, before anything is kept."""
    return _QUESTION


def read_answer(text: str) -> bool | None:
    """True for a clear yes, False for a clear no, None for anything else."""
    said = _plain(text)
    if said in _YES:
        return True
    return False if said in _NO else None


def read_withdrawal(text: str) -> bool:
    """Whether *text* asks to be forgotten or stops the remembering."""
    said = _plain(text)
    return bool(_WITHDRAW.search(said)) and not _KEEP.search(said)


def read_request(text: str) -> DsrKind | None:
    """The request about their data that *text* makes, or None."""
    said = f" {_plain(text)} "
    if any(f" {phrase} " in said for phrase in _DELETE):
        return DsrKind.DELETE
    if any(f" {phrase} " in said for phrase in _ACCESS):
        return DsrKind.ACCESS
    return None
