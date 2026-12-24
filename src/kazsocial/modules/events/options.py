"""Options of the events module.

Moved from ``kazsocial/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "events"

OPTIONS: tuple[Option, ...] = (
    # --- events ---------------------------------------------------------------------------------------------
    Option(
        "events.bus.aws_eventbridge", _M, B("Amazon EventBridge", "خدمة Amazon EventBridge"),
        "py:kazsocial.modules.events.adapters.cloud:AwsEventBridgeBus",
    ),
    Option(
        "events.bus.azure_event_grid", _M, B("Azure Event Grid", "خدمة Azure Event Grid"),
        "py:kazsocial.modules.events.adapters.cloud:AzureEventGridBus",
    ),
    Option(
        "events.bus.gcp_pubsub", _M, B("Google Cloud Pub/Sub", "خدمة Google Cloud Pub/Sub"),
        "py:kazsocial.modules.events.adapters.cloud:GcpPubSubBus",
    ),
    Option(
        "events.bus.in_process", _M, B("In-process event bus", "ناقل أحداث داخل العملية"),
        "py:kazsocial.modules.events.adapters.in_process:InProcessEventBus",
    ),
    Option(
        "events.bus.kafka", _M, B("Apache Kafka", "منصة Apache Kafka"),
        "py:kazsocial.modules.events.adapters.kafka:KafkaEventBus",
    ),
    Option(
        "events.bus.nats", _M, B("NATS JetStream", "منصة NATS JetStream"),
        "py:kazsocial.modules.events.adapters.nats:NatsEventBus",
    ),
    Option(
        "events.bus.rabbitmq", _M, B("RabbitMQ", "وسيط الرسائل RabbitMQ"),
        "py:kazsocial.modules.events.adapters.rabbitmq:RabbitMqEventBus",
    ),
    Option(
        "events.bus.redis_streams", _M, B("Redis Streams", "تدفقات Redis"),
        "py:kazsocial.modules.events.adapters.redis_streams:RedisStreamsEventBus",
    ),
    Option(
        "events.catalog", _M, B("Catalogue of event types", "فهرس أنواع الأحداث"),
        "py:kazsocial.events.catalog:EVENT_TYPES",
        status=Status.WIRED,
    ),
    Option(
        "events.dispatch", _M, B("Dispatch events", "توزيع الأحداث"),
        "py:kazsocial.modules.events.services.service:EventService.dispatch",
        requires=("jobs.leader_election",),
    ),
    Option(
        "events.emit", _M, B("Emit an event with its change", "إصدار حدث مع التغيير المسبّب له"),
        "py:kazsocial.modules.events.services.service:EventService.emit",
        requires=("events.outbox.postgres",),
    ),
    Option(
        "events.format.cloudevents", _M, B("CloudEvents format", "صيغة CloudEvents"),
        "py:kazsocial.events.formats:to_cloudevent",
        notes="CloudEvents 1.0 structured JSON.",
    ),
    Option(
        "events.format.envelope", _M, B("KazSocial event envelope", "غلاف أحداث KazSocial"),
        "py:kazsocial.events.formats:to_envelope",
    ),
    Option(
        "events.outbox.postgres", _M, B("Outbox in Postgres", "صندوق الصادر في بوستغريس"),
        "py:kazsocial.modules.events.adapters.postgres:PostgresOutbox",
        requires=("storage.postgres",),
    ),
    Option(
        "events.outbox_records", _M, B("Outbox records", "سجلات صندوق الصادر"),
        "table:domain_events",
    ),
    Option(
        "events.replay", _M, B("Replay events", "إعادة تشغيل الأحداث"),
        "py:kazsocial.modules.events.services.service:EventService.replay",
    ),
    Option(
        "events.subscribe", _M, B("Internal subscriptions", "الاشتراكات الداخلية"),
        "py:kazsocial.modules.events.services.service:EventService.subscribe",
    ),
    Option(
        "events.webhooks.deliveries", _M, B("Webhook delivery records", "سجلات تسليم خطافات الويب"),
        "table:webhook_deliveries",
    ),
    Option(
        "events.webhooks.disable", _M,
        B("Disable a webhook endpoint", "تعطيل نقطة استقبال خطاف ويب"),
        "py:kazsocial.modules.events.services.webhooks:WebhookService.disable",
    ),
    Option(
        "events.webhooks.enable", _M, B("Enable a webhook endpoint", "تفعيل نقطة استقبال خطاف ويب"),
        "py:kazsocial.modules.events.services.webhooks:WebhookService.enable",
    ),
    Option(
        "events.webhooks.endpoints", _M, B("Webhook endpoints", "نقاط استقبال خطافات الويب"),
        "table:webhook_endpoints",
    ),
    Option(
        "events.webhooks.health", _M,
        B("Webhook endpoint health", "سلامة نقاط استقبال خطافات الويب"),
        "py:kazsocial.modules.events.services.webhooks:WebhookService.health",
    ),
    Option(
        "events.webhooks.http", _M, B("Signed HTTP webhooks", "خطافات ويب HTTP موقّعة"),
        "py:kazsocial.modules.events.adapters.webhooks:HttpWebhookSender",
        requires=("security.http.pinned", "effects.journal.postgres"),
    ),
    Option(
        "events.webhooks.redeliver", _M, B("Redeliver a webhook", "إعادة تسليم خطاف ويب"),
        "py:kazsocial.modules.events.services.webhooks:WebhookService.redeliver",
    ),
    Option(
        "events.webhooks.register", _M,
        B("Register a webhook endpoint", "تسجيل نقطة استقبال خطاف ويب"),
        "py:kazsocial.modules.events.services.webhooks:WebhookService.register",
    ),
    Option(
        "events.webhooks.retries", _M,
        B("Webhook retries with backoff", "إعادة محاولة خطافات الويب مع مهلة متزايدة"),
        "py:kazsocial.modules.events.ports:WebhookRetryPolicy",
    ),
    Option(
        "events.webhooks.rotate_secret", _M,
        B("Rotate a webhook's signing secret", "تدوير سر توقيع خطاف الويب"),
        "py:kazsocial.modules.events.services.webhooks:WebhookService.rotate_secret",
    ),
    Option(
        "events.webhooks.store.postgres", _M,
        B("Webhook endpoints in Postgres", "نقاط استقبال خطافات الويب في بوستغريس"),
        "py:kazsocial.modules.events.adapters.postgres:PostgresWebhookStore",
        requires=("storage.postgres",),
    ),
    Option(
        "events.webhooks.test", _M, B("Send a test webhook", "إرسال خطاف ويب تجريبي"),
        "py:kazsocial.modules.events.services.webhooks:WebhookService.send_test",
    ),
)
