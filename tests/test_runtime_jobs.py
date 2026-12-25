"""Periodic jobs: one at a time, fair, failures stay their own, nothing for a closed organisation."""

from __future__ import annotations

import asyncio
from uuid import uuid4

from kazsocial.kernel.jobs import Job
from kazsocial.modules.runtime.services.jobs import JobRunner, discover

run = asyncio.run
A, B = uuid4(), uuid4()


class _Schedule:
    """What the database would hold: a claim for each job and organisation."""

    def __init__(self, held=()):
        self.held, self.finished = set(held), []

    async def claim(self, ctx, job):
        key = (ctx.tenant_id, job.name)
        if key in self.held:
            return None
        self.held.add(key)
        return ""

    async def finish(self, ctx, job, bookmark, error):
        self.finished.append((ctx.tenant_id, job.name, bookmark, error))


def _runner(jobs, schedule=None, active=(A, B), **extra):
    async def tenants():
        return (A, B)

    async def is_active(ctx):
        return ctx.tenant_id in active

    return JobRunner(jobs, {}, tenants=tenants, active=is_active,
                     schedule=schedule or _Schedule(), **extra)


def test_a_failing_job_is_reported_and_the_others_still_run() -> None:
    ran = []

    async def bad(ctx, job_run):
        raise ValueError("secret words")

    async def good(ctx, job_run):
        ran.append(ctx.tenant_id)
        job_run.bookmark = "7"

    schedule = _Schedule()
    run(_runner([Job("bad", 60, bad), Job("good", 60, good)], schedule).run_once())
    assert sorted(map(str, ran)) == sorted(map(str, (A, B)))
    errors = [item[3] for item in schedule.finished if item[1] == "bad"]
    assert errors == ["ValueError", "ValueError"]
    assert [item[2] for item in schedule.finished if item[1] == "good"] == ["7", "7"]


def test_nothing_starts_for_an_organisation_that_is_not_active() -> None:
    ran = []

    async def step(ctx, job_run):
        ran.append(ctx.tenant_id)

    run(_runner([Job("j", 60, step)], active=(B,)).run_once())
    assert ran == [B]


def test_a_job_another_worker_holds_is_left_alone() -> None:
    ran = []

    async def step(ctx, job_run):
        ran.append(ctx.tenant_id)

    run(_runner([Job("j", 60, step)], _Schedule({(A, "j")})).run_once())
    assert ran == [B]


def test_a_step_that_hangs_is_cut_off() -> None:
    async def hang(ctx, job_run):
        await asyncio.sleep(10)

    schedule = _Schedule()
    run(_runner([Job("j", 60, hang)], schedule, step_timeout_s=0.01).run_once())
    assert [item[3] for item in schedule.finished] == ["TimeoutError", "TimeoutError"]


def test_the_modules_declare_their_jobs_without_the_core_naming_them() -> None:
    from kazsocial.kernel.loader import find_builtin

    names = {job.name for job in discover(find_builtin())}
    assert {
        "channels.deliver_due", "notify.events", "notify.digests", "notify.escalate",
        "knowledge.expire", "x.sign_in.expire", "x.tokens.refresh",
    } <= names


def test_x_states_its_weighted_limit_of_280() -> None:
    import inspect

    from kazsocial.modules.networks.x.adapters import network

    source = inspect.getsource(network)
    assert "max_text_length=280" in source or "max_text_length = 280" in source
    assert "def text_length" in source
