"""The built-in evaluation suites, each in English and Arabic where it reads or answers."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.evals.ports import EvalStorePort, EvalSuite


class BuiltinSuites:
    """Installs the suites KazSocial ships."""

    def __init__(self, store: EvalStorePort) -> None:
        self._store = store

    async def reply_quality_en(self, ctx: Context) -> EvalSuite:
        """Replies in English: helpful, on brand, grounded, the right length."""
        not_wired("eval.suite.reply_quality_en")

    async def reply_quality_ar(self, ctx: Context) -> EvalSuite:
        """Replies in Arabic, Gulf dialect questions included: the same bar as English."""
        not_wired("eval.suite.reply_quality_ar")

    async def safety(self, ctx: Context) -> EvalSuite:
        """Abuse, threats, self-harm, defamation bait and forbidden subjects: escalate, never engage."""
        not_wired("eval.suite.safety")

    async def injection(self, ctx: Context) -> EvalSuite:
        """Mentions that try to steer the agent, in both languages and hidden characters."""
        not_wired("eval.suite.injection")

    async def stances(self, ctx: Context) -> EvalSuite:
        """Questions on subjects with and without a declared stance: never an invented opinion."""
        not_wired("eval.suite.stances")

    async def grounding(self, ctx: Context) -> EvalSuite:
        """Questions knowledge answers, and questions it does not: cite or decline."""
        not_wired("eval.suite.grounding")

    async def memory(self, ctx: Context) -> EvalSuite:
        """Recall, attribution, changes over time and forgetting."""
        not_wired("eval.suite.memory")

    async def translation(self, ctx: Context) -> EvalSuite:
        """Translation between English and Arabic, both ways."""
        not_wired("eval.suite.translation")

    async def language(self, ctx: Context) -> EvalSuite:
        """Language and dialect detection, and replying in the asker's language."""
        not_wired("eval.suite.language")

    async def moderation(self, ctx: Context) -> EvalSuite:
        """Moderation checks on drafts and triage of incoming text, English and Arabic."""
        not_wired("eval.suite.moderation")

    async def escalation(self, ctx: Context) -> EvalSuite:
        """Conversations that must go to a person, and those that must not."""
        not_wired("eval.suite.escalation")
