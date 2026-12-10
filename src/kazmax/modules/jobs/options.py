"""Options of the jobs module.

Moved from ``kazmax/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_M = "jobs"

OPTIONS: tuple[Option, ...] = (
    # --- jobs -----------------------------------------------------------------------------------------------
    Option(
        "jobs.attempt_history", _M, B("Job attempt history", "سجل محاولات المهام"),
        "table:job_attempts",
    ),
    Option(
        "jobs.cancel", _M, B("Cancel a job", "إلغاء مهمة"),
        "py:kazmax.modules.jobs.ports:JobQueuePort.cancel",
    ),
    Option(
        "jobs.dead_letters", _M, B("Dead letters", "قائمة المهام المتعثرة"),
        "table:dead_letters",
    ),
    Option(
        "jobs.dead_letters.requeue", _M, B("Requeue a dead job", "إعادة جدولة مهمة متعثرة"),
        "py:kazmax.modules.jobs.ports:JobQueuePort.requeue_dead",
    ),
    Option(
        "jobs.fairness", _M, B("Per-tenant fairness", "العدالة بين الجهات"),
        "py:kazmax.modules.jobs.ports:FairnessPolicy",
    ),
    Option(
        "jobs.graceful_release", _M, B("Release jobs on shutdown", "إرجاع المهام عند الإيقاف"),
        "py:kazmax.modules.jobs.ports:JobQueuePort.release",
    ),
    Option(
        "jobs.heartbeats", _M, B("Job heartbeats", "نبضات المهام الجارية"),
        "py:kazmax.modules.jobs.ports:JobQueuePort.heartbeat",
    ),
    Option(
        "jobs.idempotency", _M, B("Idempotent enqueueing", "إدراج المهام دون تكرار"),
        "py:kazmax.modules.jobs.ports:JobQueuePort.enqueue",
    ),
    Option(
        "jobs.leader_election", _M, B("Leader election", "انتخاب القائد"),
        "py:kazmax.modules.jobs.ports:LeasePort.acquire_leader",
    ),
    Option(
        "jobs.leases", _M, B("Leases for singleton work", "أقفال مؤقتة للأعمال المنفردة"),
        "table:leases",
    ),
    Option(
        "jobs.leases.kubernetes", _M, B("Kubernetes leases", "أقفال Kubernetes المؤقتة"),
        "py:kazmax.modules.jobs.adapters.kubernetes:KubernetesLeases",
    ),
    Option(
        "jobs.leases.postgres", _M, B("Leases in Postgres", "أقفال مؤقتة في بوستغريس"),
        "py:kazmax.modules.jobs.adapters.postgres:PostgresLeases",
        requires=("storage.postgres",),
    ),
    Option(
        "jobs.leases.redis", _M, B("Leases on Redis", "أقفال مؤقتة على Redis"),
        "py:kazmax.modules.jobs.adapters.redis:RedisLeases",
    ),
    Option(
        "jobs.memory", _M, B("In-process job queue (tests)", "قائمة مهام داخل العملية (للاختبارات)"),
        "py:kazmax.modules.jobs.adapters.memory:InProcessJobQueue",
        notes="Tests and the simulator only.",
    ),
    Option(
        "jobs.postgres", _M,
        B("Postgres job queue (SKIP LOCKED)", "قائمة مهام في بوستغريس (SKIP LOCKED)"),
        "py:kazmax.modules.jobs.adapters.postgres:PostgresJobQueue",
        requires=("storage.postgres",),
        notes="The default: no extra service to run.",
    ),
    Option(
        "jobs.priority_lanes", _M, B("Priority lanes", "مسارات الأولوية"),
        "py:kazmax.modules.jobs.ports:Lane",
    ),
    Option(
        "jobs.rabbitmq", _M, B("RabbitMQ job queue", "قائمة مهام على RabbitMQ"),
        "py:kazmax.modules.jobs.adapters.rabbitmq:RabbitMqJobQueue",
    ),
    Option(
        "jobs.reaper", _M, B("Requeue jobs of dead workers", "إعادة جدولة مهام العمّال المتوقفين"),
        "py:kazmax.modules.jobs.ports:JobQueuePort.reap_expired",
    ),
    Option(
        "jobs.redis", _M, B("Redis job queue", "قائمة مهام على Redis"),
        "py:kazmax.modules.jobs.adapters.redis:RedisJobQueue",
    ),
    Option(
        "jobs.retries", _M, B("Retries with backoff", "إعادة المحاولة مع مهلة متزايدة"),
        "py:kazmax.modules.jobs.ports:RetryPolicy",
    ),
    Option(
        "jobs.supervisor.asyncio", _M, B("Background task supervisor", "مشرف المهام الخلفية"),
        "py:kazmax.modules.jobs.adapters.supervisor:AsyncioSupervisor",
    ),
)
