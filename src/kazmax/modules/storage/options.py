"""Options of the storage module: databases, migrations, vectors, objects and the cache.

Moved from ``kazmax/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status

_M = "storage"

OPTIONS: tuple[Option, ...] = (
    # --- storage --------------------------------------------------------------------------------------------
    Option(
        "storage.auth.aws_iam", _M,
        B("AWS IAM database authentication", "مصادقة قاعدة البيانات عبر AWS IAM"),
        "py:kazmax.modules.storage.ports:DatabaseAuth.AWS_IAM",
    ),
    Option(
        "storage.auth.azure_entra", _M,
        B("Microsoft Entra database authentication", "مصادقة قاعدة البيانات عبر Microsoft Entra"),
        "py:kazmax.modules.storage.ports:DatabaseAuth.AZURE_ENTRA",
    ),
    Option(
        "storage.auth.client_certificate", _M,
        B("Database sign-in by client certificate", "الدخول إلى قاعدة البيانات بشهادة العميل"),
        "py:kazmax.modules.storage.ports:DatabaseAuth.CLIENT_CERTIFICATE",
    ),
    Option(
        "storage.auth.gcp_iam", _M,
        B("Google Cloud SQL IAM authentication", "مصادقة Cloud SQL عبر IAM من Google"),
        "py:kazmax.modules.storage.ports:DatabaseAuth.GCP_IAM",
    ),
    Option(
        "storage.auth.password", _M,
        B("Database password from the vault", "كلمة مرور قاعدة البيانات من الخزنة"),
        "py:kazmax.modules.storage.ports:DatabaseAuth.PASSWORD",
    ),
    Option(
        "storage.copy_export", _M, B("Bulk export with COPY", "تصدير جماعي عبر COPY"),
        "py:kazmax.modules.storage.ports:DatabasePort.copy_out",
    ),
    Option(
        "storage.dispatcher_role", _M,
        B("Dispatcher role for cross-tenant claims", "دور الموزّع لاستلام العمل عبر الجهات"),
        "py:kazmax.modules.storage.ports:DatabasePort.dispatcher_transaction",
        notes=(
            "A role with BYPASSRLS that may only run the claim functions and hands out (tenant_id, id) pairs."
        ),
    ),
    Option(
        "storage.listen_notify", _M,
        B("Wake-ups with LISTEN and NOTIFY", "التنبيه الفوري عبر LISTEN وNOTIFY"),
        "py:kazmax.modules.storage.ports:DatabasePort.listen",
    ),
    Option(
        "storage.migrations.files", _M,
        B("Ordered migration files with checksums", "ملفات ترحيل مرتبة مع بصماتها"),
        "py:kazmax.modules.storage.services.migrations:discover",
        status=Status.WIRED,
    ),
    Option(
        "storage.migrations.postgres", _M,
        B("Schema migrations for Postgres", "ترحيلات المخطط لبوستغريس"),
        "py:kazmax.modules.storage.adapters.postgres:PostgresMigrator",
        status=Status.WIRED,
        requires=("storage.postgres",),
    ),
    Option(
        "storage.migrations.runner", _M, B("Migration runner", "مشغّل الترحيلات"),
        "py:kazmax.modules.storage.services.migrations:MigrationRunner.upgrade",
        status=Status.WIRED,
        requires=("storage.migrations.postgres",),
    ),
    Option(
        "storage.partitioning.time", _M,
        B("Time partitions for append-heavy tables", "تقسيم زمني للجداول كثيرة الإضافة"),
        "py:kazmax.db.registry:PARTITION_CANDIDATES",
        notes="Monthly partitions in a later migration; retention then detaches whole partitions.",
    ),
    Option(
        "storage.pool.builtin", _M, B("Built-in connection pool", "مجمّع الاتصالات المدمج"),
        "py:kazmax.modules.storage.ports:PoolMode.BUILTIN",
        status=Status.WIRED,
        notes=(
            "One pool per event loop, bounded by the storage.pool settings; "
            "every connection is reset before reuse."
        ),
    ),
    Option(
        "storage.pool.pgbouncer", _M,
        B("PgBouncer in transaction mode", "PgBouncer في وضع المعاملات"),
        "py:kazmax.modules.storage.ports:PoolMode.PGBOUNCER_TRANSACTION",
        notes="Safe because the tenant is bound per transaction.",
    ),
    Option(
        "storage.pool.rds_proxy", _M, B("Amazon RDS Proxy", "وكيل Amazon RDS"),
        "py:kazmax.modules.storage.ports:PoolMode.RDS_PROXY",
    ),
    Option(
        "storage.postgres", _M,
        B("PostgreSQL with row-level security", "بوستغريس مع أمان على مستوى الصفوف"),
        "py:kazmax.modules.storage.adapters.postgres:PostgresDatabase",
        status=Status.WIRED,
        notes="The default store, and the only one for production; needs the pgvector extension.",
    ),
    Option(
        "storage.postgres.read_replicas", _M, B("Postgres read replicas", "نسخ القراءة لبوستغريس"),
        "py:kazmax.modules.storage.adapters.postgres:PostgresReadReplicas",
        requires=("storage.postgres",),
    ),
    Option(
        "storage.row_security", _M,
        B("Row-level security on every tenant table", "أمان الصفوف في كل جداول الجهات"),
        "py:kazmax.db.registry:tenant_tables",
        status=Status.WIRED,
        notes="Every non-global table has row security enabled and forced, with one tenant policy.",
    ),
    Option(
        "storage.schema_migrations", _M, B("Applied-migration records", "سجلات الترحيلات المطبّقة"),
        "table:schema_migrations",
    ),
    Option(
        "storage.sqlite_dev", _M, B("SQLite for development only", "SQLite للتطوير فقط"),
        "py:kazmax.modules.storage.adapters.sqlite_dev:SqliteDevDatabase",
        notes="Development only: there is no row-level security, so it must never hold real data.",
    ),
    Option(
        "storage.table_register", _M, B("Register of every table", "سجل بجميع الجداول"),
        "py:kazmax.db.registry:TABLES",
        status=Status.WIRED,
        notes="Group, data class and personal-data flag of every table; tests hold it to the migrations.",
    ),
    Option(
        "storage.tenant_routes", _M,
        B("Routes to organisations for work that arrives first", "توجيه العمل الوارد قبل معرفة الجهة"),
        "table:tenant_routes",
        notes="The only global table that names a tenant: (kind, key, tenant_id), unique on (kind, key).",
    ),
    Option(
        "storage.tenant_routes.kinds", _M, B("Kinds of routed keys", "أنواع المفاتيح الموجَّهة"),
        "py:kazmax.modules.storage.ports:RouteKind",
    ),
    Option(
        "storage.tenant_routes.postgres", _M,
        B("Tenant routes in Postgres", "توجيه المفاتيح الخارجية إلى الجهات في بوستغريس"),
        "py:kazmax.modules.storage.adapters.tenant_routes:PostgresTenantRoutes",
        status=Status.WIRED,
        requires=("storage.postgres",),
    ),
    Option(
        "storage.tenant_routes.register", _M,
        B("Route a key to an organisation", "توجيه مفتاح إلى جهة"),
        "py:kazmax.modules.storage.ports:TenantRoutesPort.add",
        status=Status.WIRED,
    ),
    Option(
        "storage.tenant_routes.resolve", _M,
        B("Find the organisation of an outside key", "تحديد الجهة من مفتاح خارجي"),
        "py:kazmax.modules.storage.ports:TenantRoutesPort.resolve",
        status=Status.WIRED,
        requires=("storage.tenant_routes.postgres",),
    ),
    Option(
        "storage.tenant_transactions", _M, B("Tenant-bound transactions", "معاملات مقيّدة بالجهة"),
        "py:kazmax.modules.storage.services.repository:Repository.transaction",
        requires=("storage.postgres",),
        notes="Binds kazmax.tenant_id with set_config(..., true) before any statement.",
    ),
    # --- vector ---------------------------------------------------------------------------------------------
    Option(
        "vector.azure_ai_search", _M, B("Azure AI Search", "خدمة البحث بالذكاء الاصطناعي من Azure"),
        "py:kazmax.modules.storage.adapters.vectors.azure_ai_search:AzureAiSearchStore",
    ),
    Option(
        "vector.chroma", _M, B("Chroma", "قاعدة المتجهات Chroma"),
        "py:kazmax.modules.storage.adapters.vectors.chroma:ChromaStore",
    ),
    Option(
        "vector.elasticsearch", _M,
        B("Elasticsearch dense vectors", "المتجهات الكثيفة في Elasticsearch"),
        "py:kazmax.modules.storage.adapters.vectors.elasticsearch:ElasticsearchStore",
    ),
    Option(
        "vector.forget_by_filter", _M,
        B("Delete vectors by filter (forget path)", "حذف المتجهات بالتصفية (مسار النسيان)"),
        "py:kazmax.modules.storage.ports:VectorPort.delete_where",
    ),
    Option(
        "vector.hybrid_search", _M,
        B("Hybrid search (meaning and words)", "بحث هجين (بالمعنى وبالكلمات)"),
        "py:kazmax.modules.storage.ports:VectorPort.hybrid_query",
    ),
    Option(
        "vector.milvus", _M, B("Milvus", "قاعدة المتجهات Milvus"),
        "py:kazmax.modules.storage.adapters.vectors.milvus:MilvusStore",
    ),
    Option(
        "vector.opensearch", _M, B("OpenSearch k-NN", "البحث المتجهي في OpenSearch"),
        "py:kazmax.modules.storage.adapters.vectors.opensearch:OpenSearchStore",
    ),
    Option(
        "vector.pgvector", _M, B("pgvector in Postgres", "المتجهات داخل بوستغريس (pgvector)"),
        "py:kazmax.modules.storage.adapters.vectors.pgvector:PgVectorStore",
        requires=("storage.postgres",),
        notes="The default: forget and retention act in one place.",
    ),
    Option(
        "vector.pinecone", _M, B("Pinecone", "قاعدة المتجهات Pinecone"),
        "py:kazmax.modules.storage.adapters.vectors.pinecone:PineconeStore",
        notes="A hosted service: data leaves the install, so check the tenant's residency first.",
    ),
    Option(
        "vector.qdrant", _M, B("Qdrant", "قاعدة المتجهات Qdrant"),
        "py:kazmax.modules.storage.adapters.vectors.qdrant:QdrantStore",
    ),
    Option(
        "vector.redis", _M, B("Redis vector search", "البحث المتجهي في Redis"),
        "py:kazmax.modules.storage.adapters.vectors.redis:RedisVectorStore",
    ),
    Option(
        "vector.weaviate", _M, B("Weaviate", "قاعدة المتجهات Weaviate"),
        "py:kazmax.modules.storage.adapters.vectors.weaviate:WeaviateStore",
    ),
    # --- objects --------------------------------------------------------------------------------------------
    Option(
        "objects.azure_blob", _M, B("Azure Blob Storage", "تخزين Azure Blob"),
        "py:kazmax.modules.storage.adapters.objects.azure_blob:AzureBlobObjectStore",
    ),
    Option(
        "objects.gcs", _M, B("Google Cloud Storage", "التخزين السحابي من Google"),
        "py:kazmax.modules.storage.adapters.objects.gcs:GcsObjectStore",
    ),
    Option(
        "objects.local", _M, B("Local file system", "نظام الملفات المحلي"),
        "py:kazmax.modules.storage.adapters.objects.local:LocalObjectStore",
        notes="For single-server installs; back the folder up with the database.",
    ),
    Option(
        "objects.media_records", _M, B("Media object records", "سجلات ملفات الوسائط"),
        "table:media_objects",
    ),
    Option(
        "objects.minio", _M, B("MinIO", "خادم التخزين MinIO"),
        "py:kazmax.modules.storage.adapters.objects.s3:MinioObjectStore",
    ),
    Option(
        "objects.presigned_urls", _M,
        B("Short-lived download and upload addresses", "عناوين تنزيل ورفع قصيرة الأجل"),
        "py:kazmax.modules.storage.ports:ObjectStorePort.presign_get",
    ),
    Option(
        "objects.r2", _M, B("Cloudflare R2", "تخزين Cloudflare R2"),
        "py:kazmax.modules.storage.adapters.objects.s3:R2ObjectStore",
    ),
    Option(
        "objects.retention_lock", _M,
        B("Object lock and legal holds", "قفل الكائنات والحفظ القانوني"),
        "py:kazmax.modules.storage.ports:ObjectStorePort.set_retention",
    ),
    Option(
        "objects.s3", _M, B("Amazon S3", "خدمة التخزين Amazon S3"),
        "py:kazmax.modules.storage.adapters.objects.s3:S3ObjectStore",
    ),
    Option(
        "objects.scan.clamav", _M, B("ClamAV malware scanning", "فحص البرمجيات الخبيثة عبر ClamAV"),
        "py:kazmax.modules.storage.adapters.objects.scanners:ClamAvScanner",
    ),
    Option(
        "objects.scan.icap", _M, B("ICAP antivirus gateway", "بوابة مكافحة الفيروسات عبر ICAP"),
        "py:kazmax.modules.storage.adapters.objects.scanners:IcapScanner",
    ),
    Option(
        "objects.scan.none", _M,
        B("No malware scanning (development)", "دون فحص للبرمجيات الخبيثة (للتطوير)"),
        "py:kazmax.modules.storage.adapters.objects.scanners:NullScanner",
        notes="Development only.",
    ),
    Option(
        "objects.scan_policy", _M,
        B("Uploads unusable until scanned clean", "الملفات المرفوعة محجوبة حتى يثبت خلوها"),
        "py:kazmax.modules.storage.ports:ScanPolicy",
    ),
    Option(
        "objects.server_side_encryption", _M,
        B("Encryption at rest in the object store", "التشفير أثناء التخزين في مخزن الكائنات"),
        "py:kazmax.modules.storage.ports:ServerSideEncryption",
    ),
    # --- cache ----------------------------------------------------------------------------------------------
    Option(
        "cache.memcached", _M, B("Memcached", "خادم Memcached"),
        "py:kazmax.modules.storage.adapters.cache.memcached:MemcachedCache",
    ),
    Option(
        "cache.memory", _M, B("In-process cache", "ذاكرة تخزين مؤقت داخل العملية"),
        "py:kazmax.modules.storage.adapters.cache.memory:InProcessCache",
    ),
    Option(
        "cache.none", _M, B("No cache", "دون ذاكرة تخزين مؤقت"),
        "py:kazmax.modules.storage.adapters.cache.null:NullCache",
    ),
    Option(
        "cache.redis", _M, B("Redis", "خادم Redis"),
        "py:kazmax.modules.storage.adapters.cache.redis:RedisCache",
    ),
    Option(
        "cache.tenant_namespacing", _M,
        B("Tenant-namespaced cache keys", "مفاتيح تخزين مؤقت ضمن نطاق الجهة"),
        "py:kazmax.modules.storage.ports:tenant_key",
        status=Status.WIRED,
    ),
    Option(
        "cache.valkey", _M, B("Valkey", "خادم Valkey"),
        "py:kazmax.modules.storage.adapters.cache.redis:ValkeyCache",
    ),
)
