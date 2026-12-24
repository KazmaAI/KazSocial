"""Golden sets: cases written by people, imported, exported, grown from approved work, and sealed."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.evals.ports import EvalKind, EvalStorePort, EvalSuiteId
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.privacy.ports import PseudonymiserPort


class GoldenSets:
    """Keeps the tenant's own golden sets."""

    def __init__(self, store: EvalStorePort, pseudonyms: PseudonymiserPort) -> None:
        self._store = store
        self._pseudonyms = pseudonyms

    async def import_set(self, ctx: Context, file: MediaRef, kind: EvalKind) -> EvalSuiteId:
        """A golden set from a JSON Lines or CSV file."""
        not_wired("eval.golden.import")

    async def export_set(self, ctx: Context, suite_id: EvalSuiteId) -> MediaRef:
        """A golden set as a JSON Lines file; a sealed set exports its inputs only to its owners."""
        not_wired("eval.golden.export")

    async def from_approved_drafts(self, ctx: Context, since: datetime, limit: int) -> int:
        """Turn drafts people approved unchanged into cases, pseudonymised; the count added."""
        not_wired("eval.golden.from_production")

    async def seal(self, ctx: Context, suite_id: EvalSuiteId) -> None:
        """Seal a suite: never shown to a model or put in a prompt, only scored."""
        not_wired("eval.golden.seal")
