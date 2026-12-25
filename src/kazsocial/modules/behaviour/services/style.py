"""Style: reply styles, templates, brand voice, emoji, hashtag and link rules, disclaimers, occasions.

The checks are plain reading of the text: they call no model. A link's safety
is moderation's check, and nothing here lets a draft past moderation.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from urllib.parse import urlsplit

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.text import fold
from kazsocial.modules.behaviour import defaults
from kazsocial.modules.behaviour.ports import (
    BehaviourProfile,
    BehaviourStorePort,
    BrandVoice,
    DraftKind,
    EmojiPolicy,
    HashtagPolicy,
    LinkPolicy,
    OccasionKind,
    ReplyLength,
    ReplyStyle,
    ResponseTemplateId,
    ReviewFinding,
    ReviewFindingKind,
    TemplateKind,
)
from kazsocial.modules.behaviour.words import mentions
from kazsocial.modules.models.ports import ChatModelPort

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B50\u2B55]")
_HASHTAG = re.compile(r"[#＃]([^\s#＃@.,!?؟،؛:;()\[\]{}\"']+)")
_LINK = re.compile(r"https?://\S+|(?<![\w@.-])(?:[\w-]+\.)+[^\W\d_]{2,}(?:/\S*)?", re.IGNORECASE)
_BLANK = re.compile(r"\{(\w+)\}")
_MOST_VALUE = 200


def _finding(message: str, severity: str = "medium", span: tuple[int, int] | None = None) -> ReviewFinding:
    return ReviewFinding(ReviewFindingKind.OFF_BRAND, message, severity, span)


def _allowed(link: str, sites: tuple[str, ...]) -> bool:
    if "\\" in link:
        return False
    try:
        host = urlsplit(link if "://" in link else "//" + link).hostname or ""
    except ValueError:
        return False
    host = host.rstrip(".,)،؟!").casefold()
    return any(host == site or host.endswith("." + site)
               for site in (s.strip().casefold() for s in sites) if site)


async def occasion_variant(
    ctx: Context, store: BehaviourStorePort, profile: BehaviourProfile
) -> BrandVoice | None:
    """The voice for the confirmed occasion of the profile's day; mourning comes first."""
    day = profile.at.date()
    kinds = sorted(
        (o.kind for o in profile.occasions if o.confirmed and o.start <= day <= o.end),
        key=lambda kind: kind is not OccasionKind.MOURNING)
    if not kinds:
        return profile.voice
    written = await store.brand_voices(ctx)
    for kind in kinds:
        for voice in written:
            if voice.occasion is kind and not voice.archived:
                return voice
    if kinds[0] is OccasionKind.MOURNING and profile.voice is not None:
        return replace(profile.voice, emoji=EmojiPolicy.NONE, hashtags=HashtagPolicy.NONE)
    return profile.voice


class StyleService:
    """Shapes a draft to the account's voice and rules."""

    def __init__(self, store: BehaviourStorePort, models: ChatModelPort) -> None:
        self._store = store
        self._models = models

    async def choose_style(self, ctx: Context, profile: BehaviourProfile, kind: DraftKind) -> ReplyStyle:
        """The reply style for this kind of draft: the workspace's, the organisation's, or the default."""
        length = ReplyLength.SHORT
        if kind is DraftKind.THREAD:
            length = ReplyLength.THREAD
        elif kind in (DraftKind.DM, DraftKind.STAFF_ANSWER):
            length = ReplyLength.MEDIUM
        return next(
            s for s in (*profile.reply_styles, *defaults.styles())
            if s.length is length and not s.archived)

    async def fill_template(
        self, ctx: Context, template_id: ResponseTemplateId, variables: Mapping[str, str], locale: Locale
    ) -> str:
        """A template's text in *locale*, with its blanks filled once.

        A value may come from a person: it cannot mention, tag or open a blank.
        """
        written = await self._store.response_templates(ctx, None)
        template = next((t for t in (*written, *defaults.templates()) if t.id == template_id), None)
        if template is None:
            raise RefusedBeforeEffect("There is no such template. لا يوجد قالب كهذا.", reason="not_found")
        text = template.text.text(locale)
        if any(name not in template.variables or name not in variables for name in _BLANK.findall(text)):
            raise RefusedBeforeEffect(
                "Fill every blank of the template. املأ كل فراغات القالب.", reason="blank_not_filled")

        def value(found: re.Match) -> str:
            given = re.sub(r"[@＠#＃{}]", "", str(variables[found.group(1)]))
            return " ".join(given.split())[:_MOST_VALUE]

        return _BLANK.sub(value, text)

    async def check_voice(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """The words the voice avoids that *text* holds."""
        return tuple(
            _finding(f"An avoided word: {word}. كلمة ينبغي تجنبها: {word}.")
            for word in voice.avoided_words if mentions(text, word))

    async def check_emoji(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """Whether *text*'s emoji follow the voice's emoji rule; a few means two at most."""
        most = {EmojiPolicy.NONE: 0, EmojiPolicy.SPARING: 2}.get(voice.emoji)
        if most is None or len(_EMOJI.findall(text)) <= most:
            return ()
        return (_finding("Too many emoji for this voice. رموز تعبيرية أكثر من المسموح."),)

    async def check_hashtags(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """Whether *text*'s hashtags are allowed (folded comparison)."""
        if voice.hashtags is HashtagPolicy.FREE:
            return ()
        approved = set()
        if voice.hashtags is HashtagPolicy.APPROVED_ONLY:
            approved = {fold(tag.lstrip("#＃")) for tag in voice.approved_hashtags}
        return tuple(
            _finding("A hashtag that is not allowed. وسم غير مسموح.", span=found.span())
            for found in _HASHTAG.finditer(text) if fold(found.group(1)) not in approved)

    async def check_links(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """Whether *text*'s links are allowed by the voice; their safety is moderation's check."""
        if voice.links is LinkPolicy.ANY_SAFE:
            return ()
        sites = voice.link_allowlist if voice.links is LinkPolicy.ALLOWLIST_ONLY else ()
        return tuple(
            _finding("A link that is not allowed. رابط غير مسموح.", "high", found.span())
            for found in _LINK.finditer(text) if not _allowed(found.group(), sites))

    async def add_disclaimer(self, ctx: Context, text: str, kind: TemplateKind, locale: Locale) -> str:
        """*text* with the organisation's template of *kind*; unchanged when none is written."""
        for template in await self._store.response_templates(ctx, kind):
            return f"{text}\n{template.text.text(locale)}"
        return text

    async def occasion_voice(self, ctx: Context, profile: BehaviourProfile) -> BrandVoice | None:
        """The voice variant for today's occasion (Ramadan, Eid, a national day, mourning)."""
        return await occasion_variant(ctx, self._store, profile)
