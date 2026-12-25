"""What every memory statement shares: the database, the lock, the gates and the rows."""

from __future__ import annotations

from kazsocial.kernel.errors import ConfigError, NotWired, RefusedBeforeEffect
from kazsocial.kernel.text import fold
from kazsocial.modules.memory.adapters.sensitive import find_in
from kazsocial.modules.memory.ports import (
    Episode,
    EpisodeKind,
    Fact,
    FactStatus,
    FactTopic,
    Polarity,
    Provenance,
    Speaker,
)
from kazsocial.modules.memory.words import keyed, ledger_digest, phrases

#: The most rows one search or scan reads.
MAX_SCAN = 2000

#: What a refusal says, by its reason.
_REFUSALS = {
    "no_person": "This person's memory cannot be used. لا يمكن استخدام ذاكرة هذا الشخص.",
    "no_consent": "There is no valid consent, so nothing was kept. لا توجد موافقة سارية، فلم يُحفظ شيء.",
    "restricted": "This person's memory is restricted. ذاكرة هذا الشخص مقيّدة.",
    "forgotten": "This was forgotten or deleted and is not kept again. "
                 "حُذف هذا أو نُسي، ولن يُحفظ من جديد.",
    "sensitive": "Sensitive traits are never kept. السمات الحساسة لا تُحفظ أبدًا.",
    "speaker": "The words are not attributed to who said them. لم يُنسب القول إلى قائله.",
    "not_stated": "A like or dislike is kept only as the person said it. "
                  "لا يُحفظ التفضيل أو النفور إلا كما قاله الشخص.",
    "not_found": "There is no such memory. لا توجد ذاكرة بهذا المعرّف.",
    "not_a_member": "Only a member may do this, under their own name. "
                    "لا يقوم بهذا إلا عضو وباسمه.",
    "sources_changed": "The memory changed while this was written. تغيّرت الذاكرة أثناء الكتابة.",
    "ambiguous": "This id belongs to people on more than one network. "
                 "هذا المعرّف يعود لأشخاص على أكثر من منصة.",
}


def refused(reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(_REFUSALS[reason], reason=reason)


#: Provenances of the person's own words, and of the organisation's own.
PERSON_PROVENANCE = frozenset({
    Provenance.NETWORK_POST, Provenance.NETWORK_REPLY, Provenance.NETWORK_MENTION,
    Provenance.NETWORK_QUOTE, Provenance.PRIVATE_MESSAGE, Provenance.NETWORK_PROFILE,
})
ORG_PROVENANCE = frozenset({
    Provenance.ORG_POST, Provenance.MEMBER_NOTE, Provenance.DOCUMENT, Provenance.IMPORT,
    Provenance.TICKET, Provenance.CRM,
})
DM_KINDS = frozenset({EpisodeKind.DM_IN, EpisodeKind.DM_OUT})

#: Which rows of each table hold private words.
EPISODE_PRIVATE = "({a}.provenance = 'private_message' or {a}.kind in ('dm_in', 'dm_out'))"
FACT_PRIVATE = "({a}.provenance = 'private_message')"


def usable(alias: str, private: str = "false") -> str:
    """The rows of *alias* that consent lets memory use now."""
    return (
        f"({alias}.person_id is null or kazsocial_memory_may_use("
        f"{alias}.tenant_id, {alias}.person_id, {private.format(a=alias)}))"
    )


def db(adapter):
    found = adapter.config.get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


async def run(adapter, ctx, work):
    return await db(adapter).transaction(ctx, work)


async def write_lock(session, ctx) -> None:
    """First statement of a write: no erasure runs beside it."""
    await session.execute("select kazsocial_memory_write_lock(%s)", (ctx.tenant_id,))


async def erase_lock(session, ctx) -> None:
    await session.execute("select kazsocial_memory_erase_lock(%s)", (ctx.tenant_id,))


def digest(ctx, kind: str, value: object) -> bytes:
    return ledger_digest(ctx.tenant_id, kind, value)


def sql_digest(kind: str, column: str) -> str:
    return f"sha256(convert_to(tenant_id::text || ':{kind}:' || {column}::text, 'UTF8'))"


def content_key(person_digest: bytes, predicate: str, value: str) -> bytes:
    """What a forgotten fact said, keyed by the person's own keyed digest."""
    return keyed(person_digest, f"fact|{fold(predicate)}|{fold(value)}")


async def phrase_key(adapter, ctx) -> bytes | None:
    """The tenant's key for forgotten words, or None when there is no cipher."""
    cipher = adapter.config.get("cipher")
    if cipher is None:
        return None
    try:
        return await cipher.blind_index(ctx, "forget_ledger", "keys", "phrase")
    except NotWired:
        return None


async def refuse_forgotten_words(session, ctx, key: bytes | None, account_id, texts) -> None:
    """Refuse words a forget by text reached. With no key to compare, nothing is written."""
    if not await session.fetch_value(
        "select exists (select 1 from forget_ledger where tenant_id = %s and scope = 'text')",
        (ctx.tenant_id,),
    ):
        return
    if key is None:
        raise refused("forgotten")
    hashes = [keyed(key, phrase) for text in texts for phrase in phrases(text)]
    rows = await session.fetch_all(
        "select keys from forget_ledger where tenant_id = %s and scope = 'text' and keys && %s",
        (ctx.tenant_id, hashes),
    )
    for row in rows:
        accounts = {bytes(item) for item in row["keys"] if len(bytes(item)) == 16}
        if not accounts or account_id is None or account_id.bytes in accounts:
            raise refused("forgotten")


async def admit(session, ctx, person_id, private: bool, said_at=None):
    """The account of a person whose memory may be written now, or a refusal."""
    account = await session.fetch_value(
        "select kazsocial_person_account(%s, %s)", (ctx.tenant_id, person_id))
    if account is None:
        raise refused("no_person")
    if not await session.fetch_value(
        "select kazsocial_memory_may_use(%s, %s, %s, %s)",
        (ctx.tenant_id, person_id, private, said_at),
    ):
        raise refused("no_consent")
    if await session.fetch_value(
        "select exists (select 1 from memory_facts "
        "where tenant_id = %s and person_id = %s and restricted)",
        (ctx.tenant_id, person_id),
    ):
        raise refused("restricted")
    return account


async def refuse_gone(session, ctx, account_id, source_id: str) -> None:
    """Refuse content deleted on its network, erased here, or forgotten."""
    if await session.fetch_value(
        "select kazsocial_content_gone(%s, %s, %s)", (ctx.tenant_id, account_id, source_id)
    ) or await session.fetch_value(
        "select exists (select 1 from forget_ledger where tenant_id = %s and keys && %s)",
        (ctx.tenant_id, [digest(ctx, "network_post", source_id)]),
    ):
        raise refused("forgotten")


def screen(*texts: str) -> None:
    """The floor under every guard: a sensitive trait is never written."""
    if any(find_in(text) for text in texts):
        raise refused("sensitive")


def episode(row) -> Episode:
    return Episode(
        id=row["id"], person_id=row["person_id"], kind=EpisodeKind(row["kind"]),
        text=row["body"] or "", provenance=Provenance(row["provenance"]),
        speaker=Speaker(row["speaker_kind"]), said_at=row["occurred_at"],
        content_id=row["source_id"], conversation_id=row["conversation_id"],
        language=row["language"], account_id=row["account_id"],
    )


def fact(row) -> Fact:
    return Fact(
        id=row["id"], person_id=row["person_id"], topic=FactTopic(row["topic"]),
        subject=row["subject"], predicate=row["predicate"], value=row["object"],
        provenance=Provenance(row["provenance"]), speaker=Speaker(row["speaker_kind"]),
        recorded_at=row["created_at"], source_ref=row["source_ref"], quote=row["quote"],
        confidence=1.0 if row["confidence"] is None else float(row["confidence"]),
        valid_from=row["valid_from"], valid_to=row["valid_to"], status=FactStatus(row["status"]),
        polarity=Polarity(row["polarity"]) if row["polarity"] else None,
        language=row["language"],
    )
