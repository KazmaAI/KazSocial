"""The erasers that must be there, and what a person's privacy request reads."""

from __future__ import annotations

import importlib
from dataclasses import replace

from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.conversations.ports import Visibility
from kazsocial.modules.knowledge.adapters.postgres import PostgresKnowledgeStore
from kazsocial.modules.profiles.ports import operation_open
from kazsocial.kernel.options import Status
from kazsocial.modules.audit.adapters.audit import PostgresAuditLog
from kazsocial.modules.channels.adapters.subjects import ChannelSubjects
from kazsocial.modules.conversations.adapters.subjects import ConversationSubjects
from kazsocial.modules.governor.adapters.subjects import GovernorSubjects
from kazsocial.modules.memory.adapters.postgres import PostgresMemoryStore
from kazsocial.modules.memory.services.forget import ForgetService
from kazsocial.modules.moderation.adapters.subjects import ModerationSubjects
from kazsocial.modules.privacy.adapters.privacy import PostgresPrivacyStore
from kazsocial.modules.privacy.ports import DataSubject, ErasurePort, SubjectKind
from kazsocial.modules.privacy.services.consent import ConsentService
from kazsocial.modules.privacy.services.retention import RetentionService
from kazsocial.modules.privacy.services.subjects import DataSubjectService
from kazsocial.modules.privacy.words import question, read_answer, read_request
from kazsocial.modules.security.adapters.cipher import AesGcmEnvelopeCipher
from kazsocial.composition.needs import RuntimeNeeds


#: The wired erasers a request about a person reaches, by option id.
_ERASER_MODULES = (
    "channels", "conversations", "flows", "governor", "knowledge", "memory", "moderation",
)


#: With the question, a reply stays within the shortest limit of a private message.
_REPLY_ROOM = 1000


#: How far back the message that carried the question is looked for.


def _check_erasers(modules, erasers) -> None:
    """Refuse to start when a wired eraser is left out: a request would miss its data."""
    given = {eraser.option_id for eraser in erasers}
    left = []
    for module in modules:
        try:
            options = importlib.import_module(f"{module.package}.options").OPTIONS
        except ModuleNotFoundError:
            continue
        for option in options:
            path, _, name = option.anchor.removeprefix("py:").partition(":")
            if option.status is not Status.WIRED or ".adapters" not in path or "." in name:
                continue
            found = getattr(importlib.import_module(path), name)
            if issubclass(found, ErasurePort) and option.id not in given:
                left.append(option.id)
    if left:
        names = ", ".join(sorted(left))
        raise ConfigError(
            f"These erasers are not composed: {names}. أدوات المحو هذه غير مركبة: {names}.")


class _Privacy:
    """What is done about a person's consent and requests, message by message."""

    def __init__(self, database, conversations, flows, store, consent, requests) -> None:
        self._database = database
        self._conversations = conversations
        self._flows = flows
        self._store = store
        self._consent = consent
        self._requests = requests

    async def _subject(self, ctx, item) -> DataSubject:
        person = await self._conversations.get_person(ctx, item.person_id)
        return DataSubject(
            SubjectKind.AUDIENCE_PERSON, f"{item.network}:{person.external_user_id}")

    async def _asked_in(self, ctx, item):
        """The draft that carried the question to this person and was sent, or None.

        A sent reply's words may be erased by now: then the note is what is known.
        """
        found = await self._conversations.consent_question_sent(ctx, item.person_id)
        if found is None:
            return None
        draft, words = found
        if words and question().en not in words and question().ar not in words:
            return None  # a person took the question out before it was sent
        return draft

    async def read(self, ctx, item) -> None:
        """Before the agent sees a private message. The words are never logged."""
        if item.visibility is not Visibility.PRIVATE or item.person_id is None or not item.text:
            return
        subject = await self._subject(ctx, item)
        asked = None
        if read_answer(item.text) is not None:
            asked = await self._asked_in(ctx, item)
        await self._consent.answer(
            ctx, subject, item.text, private=True,
            question_ref="" if asked is None else str(asked), answer_ref=str(item.id))
        wanted = read_request(item.text)
        if wanted is not None:
            await self._requests.receive(
                ctx, wanted, subject, channel="private_message", source_ref=item.id)

    async def ask(self, ctx, request, output):
        """Add the question to the reply of a person's first private message, once.

        Only where the organisation turned memory on and nothing about consent
        is recorded for the person.
        """
        if request.account_id is None or not request.outside:
            return output
        item = await self._conversations.interaction_by_external_id(
            ctx, request.account_id, request.outside[0].origin)
        if item is None or item.visibility is not Visibility.PRIVATE or item.person_id is None:
            return output
        if not await operation_open(self._database, ctx, "memory", "memory.store.postgres"):
            return output
        if await self._conversations.person_interactions(
                ctx, item.person_id, frozenset({item.kind})) != 1:
            return output
        if await self._store.consents(ctx, await self._subject(ctx, item)):
            return output
        words = question()
        asked = words.ar if str(output.language or "").startswith("ar") else words.en
        text = f"{output.text}\n\n{asked}"
        if len(text) > _REPLY_ROOM:
            return output
        await self._conversations.mark_consent_asked(ctx, item.id)
        return replace(output, text=text)


def _privacy_parts(
    needs: RuntimeNeeds, conversations, flow_store,
) -> dict[str, object]:
    """Consent, requests, retention and forgetting over one set of erasers."""
    base = {"database": needs.database}
    cipher = None
    if needs.master_key_file:
        cipher = AesGcmEnvelopeCipher({**base, "master_key_path": needs.master_key_file})
    subjects = ConversationSubjects({**base, "cipher": cipher})
    memory = PostgresMemoryStore({**base, "cipher": cipher, "people": conversations})
    store = PostgresPrivacyStore({
        **base, "digest": subjects.digest, "audit": PostgresAuditLog(base)})
    erasers = (
        subjects, flow_store, GovernorSubjects(base), ModerationSubjects(base),
        ChannelSubjects(base), memory, PostgresKnowledgeStore(base),
    )
    _check_erasers(
        [module for module in needs.modules if module.id in _ERASER_MODULES], erasers)
    if cipher is None:
        return {}
    return {
        "store": store,
        "consent": ConsentService(store),
        "memory": memory,
        "requests": DataSubjectService(store, erasers),
        "retention": RetentionService(store, erasers),
        "forget": ForgetService(memory, memory, memory, store, cipher=cipher),
    }
