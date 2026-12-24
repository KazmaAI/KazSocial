"""The settings schema: every setting of the install, with its shipped default.

A secret is never a value here. Fields ending in ``_ref`` hold ``secret://<uuid>`` references into the
vault. ``options`` chooses, per port, which option is active for the install; an organisation can
choose again for itself through its own settings.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from kazsocial.config.security import SecuritySettings


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    host: str = "localhost"
    port: int = 5432
    name: str = "kazsocial"
    user: str = "kazsocial_app"
    #: A bootstrap secret: a mounted file (Docker or Kubernetes secret, systemd credential). The built-in
    #: vault lives in the database, so the database's own password cannot come from it.
    password_file: str | None = None
    password_ref: str | None = None
    #: ``password``, ``client_certificate``, ``aws_iam``, ``azure_entra`` or ``gcp_iam``.
    auth: str = "password"
    sslmode: str = "verify-full"
    pool_mode: str = "builtin"
    pool_min: int = 1
    pool_max: int = 10
    statement_timeout_ms: int = 30_000
    replicas: tuple[str, ...] = ()
    replica_max_lag_s: float = 5.0
    #: The dispatcher role's password file: the role may only run the cross-tenant claims.
    dispatcher_password_file: str | None = None
    #: The migrate step only, which signs in as the owner: the application's role it prepares and the
    #: file of the password that role gets.
    app_user: str = "kazsocial_app"
    app_password_file: str | None = None


@dataclass(frozen=True, slots=True)
class CacheSettings:
    url: str | None = None
    password_ref: str | None = None
    default_ttl_s: float = 300.0


@dataclass(frozen=True, slots=True)
class ObjectSettings:
    bucket: str = "kazsocial"
    region: str | None = None
    endpoint: str | None = None
    credentials_ref: str | None = None
    local_root: str = "data/objects"
    max_upload_bytes: int = 100 * 1024 * 1024
    scan_required: bool = True


@dataclass(frozen=True, slots=True)
class VectorSettings:
    endpoint: str | None = None
    credentials_ref: str | None = None
    default_model: str | None = None


@dataclass(frozen=True, slots=True)
class SecretSettings:
    #: For the local master key: a file outside the data directory.
    master_key_path: str | None = None
    kms_key_id: str | None = None
    rotation_days: int = 90
    key_rotation_days: int = 365


@dataclass(frozen=True, slots=True)
class JobSettings:
    workers: int = 4
    queues: tuple[str, ...] = ("default",)
    lease_s: float = 60.0
    max_running_per_tenant: int = 4
    shutdown_grace_s: float = 30.0


@dataclass(frozen=True, slots=True)
class ObservabilitySettings:
    log_format: str = "json"
    log_level: str = "INFO"
    otlp_endpoint: str | None = None
    #: Off by default: a tenant label per metric multiplies series.
    tenant_labels: bool = False
    error_tracker_dsn_ref: str | None = None
    service_name: str = "kazsocial"


@dataclass(frozen=True, slots=True)
class PrivacySettings:
    law_profile: str | None = None
    data_region: str = "local"
    #: Days kept when an organisation has set no rule for a data class; ``None`` keeps.
    default_retention_days: int | None = None
    dsr_due_days: int = 30


@dataclass(frozen=True, slots=True)
class MeteringSettings:
    default_plan: str = "self_hosted"
    currency: str = "USD"
    billing_webhook_secret_ref: str | None = None


@dataclass(frozen=True, slots=True)
class DeploymentSettings:
    #: ``compose``, ``kubernetes``, ``systemd``, ``windows_service``, ``offline_bundle`` or ``development``.
    mode: str = "compose"
    public_url: str = "http://localhost:8080"
    data_dir: str = "data"
    #: Development mode allows the development-only options (SQLite, environment secrets, no scanning).
    development: bool = False
    offline: bool = False


#: The option each port uses by default (port name to option id).
DEFAULT_OPTIONS: dict[str, str] = {
    "DatabasePort": "storage.postgres",
    "MigrationPort": "storage.migrations.postgres",
    "TenantRoutesPort": "storage.tenant_routes.postgres",
    "VectorPort": "vector.pgvector",
    "ObjectStorePort": "objects.local",
    "MalwareScannerPort": "objects.scan.clamav",
    "CachePort": "cache.memory",
    "SecretStorePort": "secrets.vault.builtin",
    "KeyManagementPort": "secrets.kms.local",
    "CipherPort": "secrets.envelope.aes_gcm",
    "HttpClientPort": "security.http.pinned",
    "RateLimiterPort": "security.rate_limit.memory",
    "RequestSignerPort": "security.signing.hmac_sha256",
    "WebGuardPort": "security.web_guard.builtin",
    "SecurityEventPort": "security.events.postgres",
    "SecretScannerPort": "security.secret_scan.builtin",
    "JobQueuePort": "jobs.postgres",
    "LeasePort": "jobs.leases.postgres",
    "SupervisorPort": "jobs.supervisor.asyncio",
    "EffectJournalPort": "effects.journal.postgres",
    "IdempotencyStorePort": "effects.idempotency.postgres",
    "AuditLogPort": "audit.log.postgres",
    "PrivacyStorePort": "privacy.store.postgres",
    "PseudonymiserPort": "privacy.pseudonymise.hmac",
    "ScheduleStorePort": "schedule.store.postgres",
    "RecurrencePort": "jobs.recurrence.rrule",
    "CalendarStorePort": "jobs.calendar.store.postgres",
    "OutboxPort": "events.outbox.postgres",
    "WebhookStorePort": "events.webhooks.store.postgres",
    "WebhookSenderPort": "events.webhooks.http",
    "EventBusPort": "events.bus.in_process",
    "LoggingPort": "observability.logs.json",
    "TracingPort": "observability.traces.none",
    "MetricsPort": "observability.metrics.prometheus",
    "HealthProbePort": "observability.health.builtin",
    "AlertPort": "observability.alerts.postgres",
    "ErrorTrackerPort": "observability.errors.log",
    "UsageMeterPort": "metering.usage.postgres",
    "BillingProviderPort": "metering.billing.manual",
    "PluginRegistryPort": "plugins.registry.postgres",
}


@dataclass(frozen=True, slots=True)
class Settings:
    """Every setting of the install."""

    database: DatabaseSettings = field(default_factory=DatabaseSettings)
    cache: CacheSettings = field(default_factory=CacheSettings)
    objects: ObjectSettings = field(default_factory=ObjectSettings)
    vectors: VectorSettings = field(default_factory=VectorSettings)
    secrets: SecretSettings = field(default_factory=SecretSettings)
    jobs: JobSettings = field(default_factory=JobSettings)
    security: SecuritySettings = field(default_factory=SecuritySettings)
    observability: ObservabilitySettings = field(default_factory=ObservabilitySettings)
    privacy: PrivacySettings = field(default_factory=PrivacySettings)
    metering: MeteringSettings = field(default_factory=MeteringSettings)
    deployment: DeploymentSettings = field(default_factory=DeploymentSettings)
    #: Port name to option id; see :data:`DEFAULT_OPTIONS`.
    options: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_OPTIONS))
    #: Option id to that adapter's own config (values that are secrets are ``secret://`` references).
    adapter_config: dict[str, dict[str, object]] = field(default_factory=dict)
    #: Install-wide feature flag values (key to on or off); see ``kazsocial.config.flags``.
    features: dict[str, bool] = field(default_factory=dict)


def defaults() -> Settings:
    """The shipped defaults."""
    return Settings()
