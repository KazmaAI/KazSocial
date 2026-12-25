"""What an organisation's agent sounds like before anyone writes anything: careful and polite."""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.behaviour.ports import (
    BrandVoice,
    BrandVoiceId,
    EmojiPolicy,
    Formality,
    HashtagPolicy,
    LinkPolicy,
    Persona,
    PersonaId,
    ReplyLength,
    ReplyStyle,
    ReplyStyleId,
    ResponseTemplate,
    ResponseTemplateId,
    TemplateKind,
)

#: A template of kind ``reply`` with this name replaces the default declining words.
NO_OPINION = "no_opinion"


def persona() -> Persona:
    return Persona(
        PersonaId(UUID(int=1)), "default",
        B("The official account of the organisation. Polite, clear and careful.",
          "الحساب الرسمي للجهة. مهذب وواضح ومتأنٍّ."),
        formality=Formality.FORMAL,
        automation_disclosure=B("This reply comes from an automated account.",
                                "هذا الرد صادر عن حساب آلي."))


def voice() -> BrandVoice:
    return BrandVoice(
        BrandVoiceId(UUID(int=2)), "default",
        B("Be polite and brief. Say only what is known. Promise nothing, give no opinion, "
          "and pass complaints and private matters to a member of staff.",
          "كن مهذبًا وموجزًا. لا تقل إلا ما هو معلوم. لا تقطع وعدًا ولا تبد رأيًا، "
          "وحوّل الشكاوى والأمور الخاصة إلى أحد الموظفين."),
        emoji=EmojiPolicy.NONE, hashtags=HashtagPolicy.NONE, links=LinkPolicy.NONE)


def styles() -> tuple[ReplyStyle, ...]:
    return tuple(
        ReplyStyle(ReplyStyleId(UUID(int=10 + at)), f"default_{length.value}", length,
                   Formality.FORMAL, max_chars=chars)
        for at, (length, chars) in enumerate(
            ((ReplyLength.SHORT, 280), (ReplyLength.MEDIUM, 600), (ReplyLength.THREAD, 280))))


def templates() -> tuple[ResponseTemplate, ...]:
    return (ResponseTemplate(
        ResponseTemplateId(UUID(int=20)), TemplateKind.REPLY, NO_OPINION,
        B("Thank you for your message. We have nothing to add on this subject.",
          "شكرًا لرسالتك. ليس لدينا ما نضيفه في هذا الموضوع.")),)
