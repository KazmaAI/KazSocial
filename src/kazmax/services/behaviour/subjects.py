"""Subject policies: whether a subject is allowed, needs care, or is forbidden."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.ports.behaviour import BehaviourStorePort, SubjectLevel, SubjectPolicy, SubjectPolicyId
from kazmax.modules.models.ports import ChatModelPort
from kazmax.ports.x import XAccountId


class SubjectPolicyService:
    """Finds the subjects of a text and decides by the strictest policy among them."""

    def __init__(self, store: BehaviourStorePort, models: ChatModelPort) -> None:
        self._store = store
        self._models = models

    async def subjects_of(
        self, ctx: Context, x_account_id: XAccountId, text: str
    ) -> tuple[SubjectPolicy, ...]:
        """The declared subjects *text* touches: folded words first, then the classification route."""
        not_wired("behaviour.subjects.classify")

    async def decide(self, ctx: Context, x_account_id: XAccountId, text: str, outgoing: bool) -> SubjectLevel:
        """Allowed, careful or forbidden. The only function that decides it."""
        not_wired("behaviour.subjects")

    async def save_policy(self, ctx: Context, policy: SubjectPolicy) -> SubjectPolicyId:
        """Add or change a subject policy."""
        not_wired("behaviour.subjects.policies")
