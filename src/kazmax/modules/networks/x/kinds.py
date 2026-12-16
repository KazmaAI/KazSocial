"""What X registers: the network, its trigger, its floors and its metric.

A network id is dotted. ``x.network`` is the id. A bare ``x`` is not.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

QUOTA_USED = "x.quota_used"

NETWORKS = (
    Declaration("x.network", B("X", "إكس")),
)

FLOW_TRIGGERS = (
    Declaration("x.summon", B("A summon on X", "استدعاء على إكس"),
                "The account is asked, in public, to answer someone else's post."),
)

METRICS = (
    Declaration("x.quota_used", B("X quota used", "المستهلك من حصة إكس"),
                "Posts the account has published in the quota window. Not a shared metric."),
)

#: X's rules that no organisation setting can loosen. Read on docs.x.com on 16 Dec 2026.
FLOORS = (
    Declaration("x.floor.engaged_first", B("Reply only after the person engaged",
                                           "الرد فقط بعد أن يبدأ الشخص"),
                "A summon or a mention qualifies. A watch does not."),
    Declaration("x.floor.one_reply", B("One reply per interaction", "رد واحد لكل تفاعل")),
    Declaration("x.floor.no_uninvited_mention", B("No uninvited mention", "لا إشارة بدون دعوة")),
    Declaration("x.floor.private_after_contact", B("A private message only after they wrote",
                                                   "رسالة خاصة فقط بعد أن يكتب الشخص"),
                "The opt-out words stop every further message."),
    Declaration("x.floor.user_initiated_like", B("A like is done by the signed-in person",
                                                 "الإعجاب يفعله الشخص المسجّل"),
                "No auto-like, bulk like, or sold engagement."),
)
