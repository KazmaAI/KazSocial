"""Topic clustering.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.analytics.ports import TopicCluster, TopicModelPort
from kazsocial.kernel.base import Adapter


class BertopicTopics(Adapter, TopicModelPort):
    """BERTopic clustering. Stub: every method raises NotWired.

    BERTopic over the tenant's embeddings, with Arabic stop words.
    """

    option_id = "analytics.topics.bertopic"

    async def cluster_topics(
        self, ctx: Context, texts: tuple[str, ...], language: str | None, max_topics: int
    ) -> tuple[TopicCluster, ...]:
        self._not_wired()


class ModelTopics(Adapter, TopicModelPort):
    """Topics by a model. Stub: every method raises NotWired.

    The tenant's summarisation route (a ChatModelPort given by wiring) names the clusters.
    """

    option_id = "analytics.topics.model"

    async def cluster_topics(
        self, ctx: Context, texts: tuple[str, ...], language: str | None, max_topics: int
    ) -> tuple[TopicCluster, ...]:
        self._not_wired()
