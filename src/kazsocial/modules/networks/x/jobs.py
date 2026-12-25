"""X's periodic jobs: close stale sign-ins and refresh tokens that are about to end."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.modules.networks.x.ports import XAuthKind

logger = logging.getLogger(__name__)

_WITHIN = timedelta(minutes=15)
_AT_ONCE = 20


async def _expire_sign_ins(ctx, run: JobRun) -> None:
    records = run.parts.get("x_records")
    if records is not None:
        await records.expire_auth_attempts(ctx, datetime.now(timezone.utc))


async def _refresh(ctx, run: JobRun) -> None:
    records, sign_in = run.parts.get("x_records"), run.parts.get("x_sign_in")
    if records is None or sign_in is None:
        return
    # A refresh goes to X, so the stop switch is asked first. No answer is a stop.
    stopped = run.parts.get("stopped")
    if stopped is None or await stopped(ctx, "x.tokens.refresh"):
        return
    due = [
        token for token in await records.tokens_expiring(ctx, datetime.now(timezone.utc) + _WITHIN)
        if token.kind == XAuthKind.OAUTH2_USER and token.refresh_ref is not None
    ]
    for token in due[:_AT_ONCE]:
        try:
            await sign_in.oauth2_refresh(ctx, token.account_id)
        except Exception as exc:  # one account never keeps the next
            logger.warning("A token was not refreshed: %s", type(exc).__name__)


JOBS: tuple[Job, ...] = (
    Job("x.sign_in.expire", 300, _expire_sign_ins),
    Job("x.tokens.refresh", 300, _refresh, "x.auth.oauth2_pkce"),
)
