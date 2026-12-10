"""Options of the platform: storage, vectors, objects, cache, secrets and security, jobs,
scheduling, effects, privacy, audit, events, observability, metering, config, deployment
and plugins.

Each adapter option is anchored to its adapter class; every other option is anchored to the
service method, port method, value type, setting or table that is the capability.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.options.model import Area, Option, Status

OPTIONS: tuple[Option, ...] = (
    # --- storage --------------------------------------------------------------------------------------------
    Option(
        "storage.auth.aws_iam", Area.STORAGE,
        B("AWS IAM database authentication", "مصادقة قاعدة البيانات عبر AWS IAM"),
        "py:kazmax.ports.storage:DatabaseAuth.AWS_IAM",
    ),
    Option(
        "storage.auth.azure_entra", Area.STORAGE,
        B("Microsoft Entra database authentication", "مصادقة قاعدة البيانات عبر Microsoft Entra"),
        "py:kazmax.ports.storage:DatabaseAuth.AZURE_ENTRA",
    ),
    Option(
        "storage.auth.client_certificate", Area.STORAGE,
        B("Database sign-in by client certificate", "الدخول إلى قاعدة البيانات بشهادة العميل"),
        "py:kazmax.ports.storage:DatabaseAuth.CLIENT_CERTIFICATE",
    ),
    Option(
        "storage.auth.gcp_iam", Area.STORAGE,
        B("Google Cloud SQL IAM authentication", "مصادقة Cloud SQL عبر IAM من Google"),
        "py:kazmax.ports.storage:DatabaseAuth.GCP_IAM",
    ),
    Option(
        "storage.auth.password", Area.STORAGE,
        B("Database password from the vault", "كلمة مرور قاعدة البيانات من الخزنة"),
        "py:kazmax.ports.storage:DatabaseAuth.PASSWORD",
    ),
    Option(
        "storage.copy_export", Area.STORAGE, B("Bulk export with COPY", "تصدير جماعي عبر COPY"),
        "py:kazmax.ports.storage:DatabasePort.copy_out",
    ),
    Option(
        "storage.dispatcher_role", Area.STORAGE,
        B("Dispatcher role for cross-tenant claims", "دور الموزّع لاستلام العمل عبر الجهات"),
        "py:kazmax.ports.storage:DatabasePort.dispatcher_transaction",
        notes=(
            "A role with BYPASSRLS that may only run the claim functions and hands out (tenant_id, id) pairs."
        ),
    ),
    Option(
        "storage.listen_notify", Area.STORAGE,
        B("Wake-ups with LISTEN and NOTIFY", "التنبيه الفوري عبر LISTEN وNOTIFY"),
        "py:kazmax.ports.storage:DatabasePort.listen",
    ),
    Option(
        "storage.migrations.files", Area.STORAGE,
        B("Ordered migration files with checksums", "ملفات ترحيل مرتبة مع بصماتها"),
        "py:kazmax.db.runner:discover",
        status=Status.WIRED,
    ),
    Option(
        "storage.migrations.postgres", Area.STORAGE,
        B("Schema migrations for Postgres", "ترحيلات المخطط لبوستغريس"),
        "py:kazmax.adapters.storage.postgres:PostgresMigrator",
        requires=("storage.postgres",),
    ),
    Option(
        "storage.migrations.runner", Area.STORAGE, B("Migration runner", "مشغّل الترحيلات"),
        "py:kazmax.db.runner:MigrationRunner.upgrade",
        requires=("storage.migrations.postgres",),
    ),
    Option(
        "storage.partitioning.time", Area.STORAGE,
        B("Time partitions for append-heavy tables", "تقسيم زمني للجداول كثيرة الإضافة"),
        "py:kazmax.db.registry:PARTITION_CANDIDATES",
        notes="Monthly partitions in a later migration; retention then detaches whole partitions.",
    ),
    Option(
        "storage.pool.builtin", Area.STORAGE, B("Built-in connection pool", "مجمّع الاتصالات المدمج"),
        "py:kazmax.ports.storage:PoolMode.BUILTIN",
    ),
    Option(
        "storage.pool.pgbouncer", Area.STORAGE,
        B("PgBouncer in transaction mode", "PgBouncer في وضع المعاملات"),
        "py:kazmax.ports.storage:PoolMode.PGBOUNCER_TRANSACTION",
        notes="Safe because the tenant is bound per transaction.",
    ),
    Option(
        "storage.pool.rds_proxy", Area.STORAGE, B("Amazon RDS Proxy", "وكيل Amazon RDS"),
        "py:kazmax.ports.storage:PoolMode.RDS_PROXY",
    ),
    Option(
        "storage.postgres", Area.STORAGE,
        B("PostgreSQL with row-level security", "بوستغريس مع أمان على مستوى الصفوف"),
        "py:kazmax.adapters.storage.postgres:PostgresDatabase",
        notes="The default store, and the only one for production; needs the pgvector extension.",
    ),
    Option(
        "storage.postgres.read_replicas", Area.STORAGE, B("Postgres read replicas", "نسخ القراءة لبوستغريس"),
        "py:kazmax.adapters.storage.postgres:PostgresReadReplicas",
        requires=("storage.postgres",),
    ),
    Option(
        "storage.row_security", Area.STORAGE,
        B("Row-level security on every tenant table", "أمان الصفوف في كل جداول الجهات"),
        "py:kazmax.db.registry:tenant_tables",
        status=Status.WIRED,
        notes="Every non-global table has row security enabled and forced, with one tenant policy.",
    ),
    Option(
        "storage.schema_migrations", Area.STORAGE, B("Applied-migration records", "سجلات الترحيلات المطبّقة"),
        "table:schema_migrations",
    ),
    Option(
        "storage.sqlite_dev", Area.STORAGE, B("SQLite for development only", "SQLite للتطوير فقط"),
        "py:kazmax.adapters.storage.sqlite_dev:SqliteDevDatabase",
        notes="Development only: there is no row-level security, so it must never hold real data.",
    ),
    Option(
        "storage.table_register", Area.STORAGE, B("Register of every table", "سجل بجميع الجداول"),
        "py:kazmax.db.registry:TABLES",
        status=Status.WIRED,
        notes="Group, data class and personal-data flag of every table; tests hold it to the migrations.",
    ),
    Option(
        "storage.tenant_routes", Area.STORAGE,
        B("Routes to organisations for work that arrives first", "توجيه العمل الوارد قبل معرفة الجهة"),
        "table:tenant_routes",
        notes="The only global table that names a tenant: (kind, key, tenant_id), unique on (kind, key).",
    ),
    Option(
        "storage.tenant_routes.kinds", Area.STORAGE, B("Kinds of routed keys", "أنواع المفاتيح الموجَّهة"),
        "py:kazmax.ports.storage:RouteKind",
    ),
    Option(
        "storage.tenant_routes.postgres", Area.STORAGE,
        B("Tenant routes in Postgres", "توجيه المفاتيح الخارجية إلى الجهات في بوستغريس"),
        "py:kazmax.adapters.storage.tenant_routes:PostgresTenantRoutes",
        requires=("storage.postgres",),
    ),
    Option(
        "storage.tenant_routes.register", Area.STORAGE,
        B("Route a key to an organisation", "توجيه مفتاح إلى جهة"),
        "py:kazmax.ports.storage:TenantRoutesPort.add",
    ),
    Option(
        "storage.tenant_routes.resolve", Area.STORAGE,
        B("Find the organisation of an outside key", "تحديد الجهة من مفتاح خارجي"),
        "py:kazmax.ports.storage:TenantRoutesPort.resolve",
        requires=("storage.tenant_routes.postgres",),
    ),
    Option(
        "storage.tenant_transactions", Area.STORAGE, B("Tenant-bound transactions", "معاملات مقيّدة بالجهة"),
        "py:kazmax.db.repository:Repository.transaction",
        requires=("storage.postgres",),
        notes="Binds kazmax.tenant_id with set_config(..., true) before any statement.",
    ),
    # --- vector ---------------------------------------------------------------------------------------------
    Option(
        "vector.azure_ai_search", Area.STORAGE, B("Azure AI Search", "خدمة البحث بالذكاء الاصطناعي من Azure"),
        "py:kazmax.adapters.vectors.azure_ai_search:AzureAiSearchStore",
    ),
    Option(
        "vector.chroma", Area.STORAGE, B("Chroma", "قاعدة المتجهات Chroma"),
        "py:kazmax.adapters.vectors.chroma:ChromaStore",
    ),
    Option(
        "vector.elasticsearch", Area.STORAGE,
        B("Elasticsearch dense vectors", "المتجهات الكثيفة في Elasticsearch"),
        "py:kazmax.adapters.vectors.elasticsearch:ElasticsearchStore",
    ),
    Option(
        "vector.forget_by_filter", Area.STORAGE,
        B("Delete vectors by filter (forget path)", "حذف المتجهات بالتصفية (مسار النسيان)"),
        "py:kazmax.ports.vectors:VectorPort.delete_where",
    ),
    Option(
        "vector.hybrid_search", Area.STORAGE,
        B("Hybrid search (meaning and words)", "بحث هجين (بالمعنى وبالكلمات)"),
        "py:kazmax.ports.vectors:VectorPort.hybrid_query",
    ),
    Option(
        "vector.milvus", Area.STORAGE, B("Milvus", "قاعدة المتجهات Milvus"),
        "py:kazmax.adapters.vectors.milvus:MilvusStore",
    ),
    Option(
        "vector.opensearch", Area.STORAGE, B("OpenSearch k-NN", "البحث المتجهي في OpenSearch"),
        "py:kazmax.adapters.vectors.opensearch:OpenSearchStore",
    ),
    Option(
        "vector.pgvector", Area.STORAGE, B("pgvector in Postgres", "المتجهات داخل بوستغريس (pgvector)"),
        "py:kazmax.adapters.vectors.pgvector:PgVectorStore",
        requires=("storage.postgres",),
        notes="The default: forget and retention act in one place.",
    ),
    Option(
        "vector.pinecone", Area.STORAGE, B("Pinecone", "قاعدة المتجهات Pinecone"),
        "py:kazmax.adapters.vectors.pinecone:PineconeStore",
        notes="A hosted service: data leaves the install, so check the tenant's residency first.",
    ),
    Option(
        "vector.qdrant", Area.STORAGE, B("Qdrant", "قاعدة المتجهات Qdrant"),
        "py:kazmax.adapters.vectors.qdrant:QdrantStore",
    ),
    Option(
        "vector.redis", Area.STORAGE, B("Redis vector search", "البحث المتجهي في Redis"),
        "py:kazmax.adapters.vectors.redis:RedisVectorStore",
    ),
    Option(
        "vector.weaviate", Area.STORAGE, B("Weaviate", "قاعدة المتجهات Weaviate"),
        "py:kazmax.adapters.vectors.weaviate:WeaviateStore",
    ),
    # --- objects --------------------------------------------------------------------------------------------
    Option(
        "objects.azure_blob", Area.STORAGE, B("Azure Blob Storage", "تخزين Azure Blob"),
        "py:kazmax.adapters.objects.azure_blob:AzureBlobObjectStore",
    ),
    Option(
        "objects.gcs", Area.STORAGE, B("Google Cloud Storage", "التخزين السحابي من Google"),
        "py:kazmax.adapters.objects.gcs:GcsObjectStore",
    ),
    Option(
        "objects.local", Area.STORAGE, B("Local file system", "نظام الملفات المحلي"),
        "py:kazmax.adapters.objects.local:LocalObjectStore",
        notes="For single-server installs; back the folder up with the database.",
    ),
    Option(
        "objects.media_records", Area.STORAGE, B("Media object records", "سجلات ملفات الوسائط"),
        "table:media_objects",
    ),
    Option(
        "objects.minio", Area.STORAGE, B("MinIO", "خادم التخزين MinIO"),
        "py:kazmax.adapters.objects.s3:MinioObjectStore",
    ),
    Option(
        "objects.presigned_urls", Area.STORAGE,
        B("Short-lived download and upload addresses", "عناوين تنزيل ورفع قصيرة الأجل"),
        "py:kazmax.ports.objects:ObjectStorePort.presign_get",
    ),
    Option(
        "objects.r2", Area.STORAGE, B("Cloudflare R2", "تخزين Cloudflare R2"),
        "py:kazmax.adapters.objects.s3:R2ObjectStore",
    ),
    Option(
        "objects.retention_lock", Area.STORAGE,
        B("Object lock and legal holds", "قفل الكائنات والحفظ القانوني"),
        "py:kazmax.ports.objects:ObjectStorePort.set_retention",
    ),
    Option(
        "objects.s3", Area.STORAGE, B("Amazon S3", "خدمة التخزين Amazon S3"),
        "py:kazmax.adapters.objects.s3:S3ObjectStore",
    ),
    Option(
        "objects.scan.clamav", Area.STORAGE, B("ClamAV malware scanning", "فحص البرمجيات الخبيثة عبر ClamAV"),
        "py:kazmax.adapters.objects.scanners:ClamAvScanner",
    ),
    Option(
        "objects.scan.icap", Area.STORAGE, B("ICAP antivirus gateway", "بوابة مكافحة الفيروسات عبر ICAP"),
        "py:kazmax.adapters.objects.scanners:IcapScanner",
    ),
    Option(
        "objects.scan.none", Area.STORAGE,
        B("No malware scanning (development)", "دون فحص للبرمجيات الخبيثة (للتطوير)"),
        "py:kazmax.adapters.objects.scanners:NullScanner",
        notes="Development only.",
    ),
    Option(
        "objects.scan_policy", Area.STORAGE,
        B("Uploads unusable until scanned clean", "الملفات المرفوعة محجوبة حتى يثبت خلوها"),
        "py:kazmax.ports.objects:ScanPolicy",
    ),
    Option(
        "objects.server_side_encryption", Area.STORAGE,
        B("Encryption at rest in the object store", "التشفير أثناء التخزين في مخزن الكائنات"),
        "py:kazmax.ports.objects:ServerSideEncryption",
    ),
    # --- cache ----------------------------------------------------------------------------------------------
    Option(
        "cache.memcached", Area.STORAGE, B("Memcached", "خادم Memcached"),
        "py:kazmax.adapters.cache.memcached:MemcachedCache",
    ),
    Option(
        "cache.memory", Area.STORAGE, B("In-process cache", "ذاكرة تخزين مؤقت داخل العملية"),
        "py:kazmax.adapters.cache.memory:InProcessCache",
    ),
    Option(
        "cache.none", Area.STORAGE, B("No cache", "دون ذاكرة تخزين مؤقت"),
        "py:kazmax.adapters.cache.null:NullCache",
    ),
    Option(
        "cache.redis", Area.STORAGE, B("Redis", "خادم Redis"),
        "py:kazmax.adapters.cache.redis:RedisCache",
    ),
    Option(
        "cache.tenant_namespacing", Area.STORAGE,
        B("Tenant-namespaced cache keys", "مفاتيح تخزين مؤقت ضمن نطاق الجهة"),
        "py:kazmax.ports.cache:tenant_key",
        status=Status.WIRED,
    ),
    Option(
        "cache.valkey", Area.STORAGE, B("Valkey", "خادم Valkey"),
        "py:kazmax.adapters.cache.redis:ValkeyCache",
    ),
    # --- secrets --------------------------------------------------------------------------------------------
    Option(
        "secrets.aws_secrets_manager", Area.SECURITY, B("AWS Secrets Manager", "مدير الأسرار في AWS"),
        "py:kazmax.adapters.secrets.aws:AwsSecretsManager",
    ),
    Option(
        "secrets.azure_key_vault", Area.SECURITY, B("Azure Key Vault secrets", "أسرار Azure Key Vault"),
        "py:kazmax.adapters.secrets.azure:AzureKeyVaultSecrets",
    ),
    Option(
        "secrets.encryption_keys", Area.SECURITY, B("Key versions", "إصدارات المفاتيح"),
        "table:encryption_keys",
        notes="Versions and wrapped keys only; never key material in clear.",
    ),
    Option(
        "secrets.env", Area.SECURITY, B("Environment variables (development)", "متغيرات البيئة (للتطوير)"),
        "py:kazmax.adapters.secrets.env:EnvironmentSecrets",
        notes="Development only.",
    ),
    Option(
        "secrets.envelope.aes_gcm", Area.SECURITY,
        B("Envelope encryption with AES-256-GCM", "التشفير المغلّف بخوارزمية AES-256-GCM"),
        "py:kazmax.adapters.secrets.cipher:AesGcmEnvelopeCipher",
    ),
    Option(
        "secrets.files", Area.SECURITY, B("Mounted secret files", "ملفات أسرار مركّبة"),
        "py:kazmax.adapters.secrets.env:MountedFileSecrets",
    ),
    Option(
        "secrets.gcp_secret_manager", Area.SECURITY, B("Google Secret Manager", "مدير الأسرار في Google"),
        "py:kazmax.adapters.secrets.gcp:GcpSecretManager",
    ),
    Option(
        "secrets.hashicorp_vault", Area.SECURITY, B("HashiCorp Vault", "خزنة HashiCorp Vault"),
        "py:kazmax.adapters.secrets.hashicorp:HashiCorpVault",
    ),
    Option(
        "secrets.kms.aws", Area.SECURITY, B("AWS KMS", "خدمة إدارة المفاتيح AWS KMS"),
        "py:kazmax.adapters.secrets.aws:AwsKms",
    ),
    Option(
        "secrets.kms.azure_key_vault", Area.SECURITY, B("Azure Key Vault keys", "مفاتيح Azure Key Vault"),
        "py:kazmax.adapters.secrets.azure:AzureKeyVaultKeys",
    ),
    Option(
        "secrets.kms.gcp", Area.SECURITY, B("Google Cloud KMS", "خدمة إدارة المفاتيح في Google"),
        "py:kazmax.adapters.secrets.gcp:GcpKms",
    ),
    Option(
        "secrets.kms.local", Area.SECURITY, B("Local master key", "مفتاح رئيسي محلي"),
        "py:kazmax.adapters.secrets.kms_local:LocalMasterKey",
        notes="For single-server and offline installs; keep the key file out of backups of the data.",
    ),
    Option(
        "secrets.kms.pkcs11", Area.SECURITY,
        B("Hardware security module (PKCS#11)", "وحدة أمان مادية (PKCS#11)"),
        "py:kazmax.adapters.secrets.pkcs11:Pkcs11Hsm",
    ),
    Option(
        "secrets.kms.rotation", Area.SECURITY,
        B("Key rotation and re-wrapping", "تدوير المفاتيح وإعادة تغليفها"),
        "py:kazmax.ports.secrets:KeyManagementPort.rotate",
    ),
    Option(
        "secrets.kms.vault_transit", Area.SECURITY,
        B("HashiCorp Vault Transit keys", "مفاتيح Transit في HashiCorp Vault"),
        "py:kazmax.adapters.secrets.hashicorp:VaultTransitKeys",
    ),
    Option(
        "secrets.kubernetes", Area.SECURITY, B("Kubernetes Secrets", "أسرار Kubernetes"),
        "py:kazmax.adapters.secrets.kubernetes:KubernetesSecrets",
    ),
    Option(
        "secrets.reference_uri", Area.SECURITY,
        B("secret:// references in settings", "مراجع secret:// في الإعدادات"),
        "py:kazmax.ports.secrets:parse_secret_uri",
        status=Status.WIRED,
    ),
    Option(
        "secrets.refs", Area.SECURITY, B("Secret references", "مراجع الأسرار"),
        "table:secret_refs",
    ),
    Option(
        "secrets.rotation", Area.SECURITY, B("Secret rotation", "تدوير الأسرار"),
        "py:kazmax.ports.secrets:SecretStorePort.rotate",
    ),
    Option(
        "secrets.value_wrapper", Area.SECURITY,
        B("Secret values that never print", "قيم سرية لا تُطبع أبدًا"),
        "py:kazmax.ports.secrets:SecretValue",
        status=Status.WIRED,
    ),
    Option(
        "secrets.vault.builtin", Area.SECURITY, B("Built-in encrypted vault", "الخزنة المشفرة المدمجة"),
        "py:kazmax.adapters.secrets.vault:BuiltinVault",
        requires=("storage.postgres", "secrets.envelope.aes_gcm"),
    ),
    Option(
        "secrets.vault_storage", Area.SECURITY, B("Encrypted vault rows", "صفوف الخزنة المشفرة"),
        "table:vault_secrets",
    ),
    # --- security -------------------------------------------------------------------------------------------
    Option(
        "security.blind_index", Area.SECURITY,
        B("Searching encrypted columns (blind index)", "البحث في الأعمدة المشفرة (فهرس أعمى)"),
        "py:kazmax.ports.secrets:CipherPort.blind_index",
    ),
    Option(
        "security.column_encryption", Area.SECURITY,
        B("Column encryption at rest", "تشفير الأعمدة أثناء التخزين"),
        "py:kazmax.ports.secrets:CipherPort.encrypt_column",
        requires=("secrets.envelope.aes_gcm",),
    ),
    Option(
        "security.crypto.aes_siv", Area.SECURITY,
        B("Deterministic encryption (AES-SIV)", "التشفير الحتمي (AES-SIV)"),
        "py:kazmax.adapters.secrets.cipher:AesSivCipher",
    ),
    Option(
        "security.csp", Area.SECURITY, B("Content Security Policy", "سياسة أمان المحتوى"),
        "py:kazmax.config.security:ContentSecurityPolicy",
    ),
    Option(
        "security.csrf", Area.SECURITY, B("CSRF protection", "الحماية من تزوير الطلبات عبر المواقع"),
        "py:kazmax.ports.secrets:WebGuardPort.verify_csrf",
    ),
    Option(
        "security.dependency_pinning", Area.SECURITY,
        B("Pinned, hash-checked dependencies", "اعتماديات مثبّتة الإصدار ومفحوصة البصمة"),
        "py:kazmax.plugins.supply_chain:verify_pins",
    ),
    Option(
        "security.events", Area.SECURITY, B("Security event records", "سجلات الأحداث الأمنية"),
        "table:security_events",
    ),
    Option(
        "security.events.postgres", Area.SECURITY,
        B("Security events in Postgres", "الأحداث الأمنية في بوستغريس"),
        "py:kazmax.adapters.secrets.security_events:PostgresSecurityEvents",
        requires=("storage.postgres",),
    ),
    Option(
        "security.headers", Area.SECURITY,
        B("Security headers on every response", "ترويسات الأمان في كل استجابة"),
        "py:kazmax.ports.secrets:WebGuardPort.security_headers",
    ),
    Option(
        "security.http.egress_proxy", Area.SECURITY, B("HTTP through an egress proxy", "HTTP عبر وكيل خروج"),
        "py:kazmax.adapters.secrets.http:EgressProxyHttpClient",
    ),
    Option(
        "security.http.pinned", Area.SECURITY,
        B("HTTP client pinned to checked addresses", "عميل HTTP مثبّت على عناوين مفحوصة"),
        "py:kazmax.adapters.secrets.http:PinnedHttpClient",
        notes="Port of Kazma's ssrf, ssrf_pin and pinned_request design.",
    ),
    Option(
        "security.image_signing", Area.SECURITY, B("Signed container images", "صور حاويات موقّعة"),
        "py:kazmax.plugins.supply_chain:verify_image_signature",
        notes="Sigstore cosign signatures and attestations.",
    ),
    Option(
        "security.ip_allowlist", Area.SECURITY, B("IP allowlist enforcement", "فرض قائمة عناوين IP المسموحة"),
        "py:kazmax.ports.secrets:WebGuardPort.check_ip",
        notes="Lists live in ip_allowlists; this is the one place that enforces them.",
    ),
    Option(
        "security.masking.by_key", Area.SECURITY,
        B("Masking secrets by key name", "إخفاء الأسرار حسب اسم المفتاح"),
        "py:kazmax.ports.secrets:key_is_secret",
        notes="Port of Kazma's config_mask.",
    ),
    Option(
        "security.masking.by_value", Area.SECURITY,
        B("Masking secrets by their shape", "إخفاء الأسرار حسب شكلها"),
        "py:kazmax.ports.secrets:mask_tokens",
        notes="Port of Kazma's token_shapes.",
    ),
    Option(
        "security.masking.deep", Area.SECURITY,
        B("Masking nested settings and payloads", "إخفاء الأسرار في البيانات المتداخلة"),
        "py:kazmax.ports.secrets:mask_deep",
    ),
    Option(
        "security.mtls.inbound", Area.SECURITY,
        B("Mutual TLS for API clients", "مصادقة TLS المتبادلة لعملاء الواجهة البرمجية"),
        "py:kazmax.ports.secrets:WebGuardPort.verify_client_certificate",
    ),
    Option(
        "security.mtls.outbound", Area.SECURITY,
        B("Client certificates on outbound calls", "شهادات العميل في الاتصالات الصادرة"),
        "py:kazmax.ports.secrets:ClientCertificate",
    ),
    Option(
        "security.rate_limit.api", Area.SECURITY, B("API rate limits", "حدود معدل الواجهة البرمجية"),
        "py:kazmax.config.security:ApiRateLimits",
    ),
    Option(
        "security.rate_limit.memory", Area.SECURITY, B("In-process rate limiter", "محدِّد معدل داخل العملية"),
        "py:kazmax.adapters.secrets.rate_limit:InProcessRateLimiter",
    ),
    Option(
        "security.rate_limit.redis", Area.SECURITY,
        B("Rate limiter on Redis or Valkey", "محدِّد معدل على Redis أو Valkey"),
        "py:kazmax.adapters.secrets.rate_limit:RedisRateLimiter",
    ),
    Option(
        "security.rate_limit.sign_in", Area.SECURITY, B("Sign-in rate limits", "حدود معدل تسجيل الدخول"),
        "py:kazmax.config.security:SignInRateLimits",
    ),
    Option(
        "security.sbom", Area.SECURITY,
        B("Software bill of materials (SBOM)", "قائمة مكونات البرمجيات (SBOM)"),
        "py:kazmax.plugins.supply_chain:generate_sbom",
        notes="CycloneDX 1.6 or SPDX 2.3 for the image and the wheel.",
    ),
    Option(
        "security.secret_scan.builtin", Area.SECURITY, B("Built-in secret scanner", "ماسح الأسرار المدمج"),
        "py:kazmax.adapters.secrets.secret_scan:BuiltinSecretScanner",
        notes="Port of Kazma's token_shapes and secret_scan.",
    ),
    Option(
        "security.secret_scan.gitleaks", Area.SECURITY, B("Gitleaks secret scanner", "ماسح الأسرار Gitleaks"),
        "py:kazmax.adapters.secrets.secret_scan:GitleaksScanner",
    ),
    Option(
        "security.secret_scan.repository", Area.SECURITY,
        B("Secret scanning of the code and images", "فحص الشيفرة وصور الحاويات بحثًا عن أسرار"),
        "py:kazmax.plugins.supply_chain:scan_repository",
    ),
    Option(
        "security.signing.ed25519", Area.SECURITY, B("Ed25519 signatures", "توقيعات Ed25519"),
        "py:kazmax.adapters.secrets.signing:Ed25519Signer",
    ),
    Option(
        "security.signing.hmac_sha256", Area.SECURITY, B("HMAC-SHA256 signatures", "توقيعات HMAC-SHA256"),
        "py:kazmax.adapters.secrets.signing:HmacSha256Signer",
    ),
    Option(
        "security.signing.verify", Area.SECURITY,
        B("Verifying signed requests", "التحقق من الطلبات الموقّعة"),
        "py:kazmax.ports.secrets:RequestSignerPort.verify",
    ),
    Option(
        "security.ssrf.address_check", Area.SECURITY,
        B("Refusing private and metadata addresses", "رفض العناوين الداخلية وعناوين البيانات الوصفية"),
        "py:kazmax.ports.secrets:HttpClientPort.check_address",
    ),
    Option(
        "security.tls", Area.SECURITY, B("TLS settings", "إعدادات بروتوكول TLS"),
        "py:kazmax.config.security:TlsSettings",
    ),
    Option(
        "security.trusted_proxies", Area.SECURITY,
        B("Client address behind trusted proxies", "عنوان العميل خلف وكلاء موثوقين"),
        "py:kazmax.ports.secrets:WebGuardPort.client_ip",
    ),
    Option(
        "security.vulnerability_scan", Area.SECURITY,
        B("Dependency vulnerability scanning", "فحص الاعتماديات بحثًا عن الثغرات"),
        "py:kazmax.plugins.supply_chain:audit_dependencies",
        notes="pip-audit or OSV-Scanner against the lock file.",
    ),
    Option(
        "security.web_guard.behind_proxy", Area.SECURITY,
        B("Request guard behind a reverse proxy", "حارس الطلبات خلف وكيل عكسي"),
        "py:kazmax.adapters.secrets.web_guard:ProxyAwareWebGuard",
    ),
    Option(
        "security.web_guard.builtin", Area.SECURITY, B("Built-in request guard", "حارس الطلبات المدمج"),
        "py:kazmax.adapters.secrets.web_guard:BuiltinWebGuard",
    ),
    # --- jobs -----------------------------------------------------------------------------------------------
    Option(
        "jobs.attempt_history", Area.JOBS, B("Job attempt history", "سجل محاولات المهام"),
        "table:job_attempts",
    ),
    Option(
        "jobs.cancel", Area.JOBS, B("Cancel a job", "إلغاء مهمة"),
        "py:kazmax.ports.jobs:JobQueuePort.cancel",
    ),
    Option(
        "jobs.dead_letters", Area.JOBS, B("Dead letters", "قائمة المهام المتعثرة"),
        "table:dead_letters",
    ),
    Option(
        "jobs.dead_letters.requeue", Area.JOBS, B("Requeue a dead job", "إعادة جدولة مهمة متعثرة"),
        "py:kazmax.ports.jobs:JobQueuePort.requeue_dead",
    ),
    Option(
        "jobs.fairness", Area.JOBS, B("Per-tenant fairness", "العدالة بين الجهات"),
        "py:kazmax.ports.jobs:FairnessPolicy",
    ),
    Option(
        "jobs.graceful_release", Area.JOBS, B("Release jobs on shutdown", "إرجاع المهام عند الإيقاف"),
        "py:kazmax.ports.jobs:JobQueuePort.release",
    ),
    Option(
        "jobs.heartbeats", Area.JOBS, B("Job heartbeats", "نبضات المهام الجارية"),
        "py:kazmax.ports.jobs:JobQueuePort.heartbeat",
    ),
    Option(
        "jobs.idempotency", Area.JOBS, B("Idempotent enqueueing", "إدراج المهام دون تكرار"),
        "py:kazmax.ports.jobs:JobQueuePort.enqueue",
    ),
    Option(
        "jobs.leader_election", Area.JOBS, B("Leader election", "انتخاب القائد"),
        "py:kazmax.ports.jobs:LeasePort.acquire_leader",
    ),
    Option(
        "jobs.leases", Area.JOBS, B("Leases for singleton work", "أقفال مؤقتة للأعمال المنفردة"),
        "table:leases",
    ),
    Option(
        "jobs.leases.kubernetes", Area.JOBS, B("Kubernetes leases", "أقفال Kubernetes المؤقتة"),
        "py:kazmax.adapters.jobs.kubernetes:KubernetesLeases",
    ),
    Option(
        "jobs.leases.postgres", Area.JOBS, B("Leases in Postgres", "أقفال مؤقتة في بوستغريس"),
        "py:kazmax.adapters.jobs.postgres:PostgresLeases",
        requires=("storage.postgres",),
    ),
    Option(
        "jobs.leases.redis", Area.JOBS, B("Leases on Redis", "أقفال مؤقتة على Redis"),
        "py:kazmax.adapters.jobs.redis:RedisLeases",
    ),
    Option(
        "jobs.memory", Area.JOBS, B("In-process job queue (tests)", "قائمة مهام داخل العملية (للاختبارات)"),
        "py:kazmax.adapters.jobs.memory:InProcessJobQueue",
        notes="Tests and the simulator only.",
    ),
    Option(
        "jobs.postgres", Area.JOBS,
        B("Postgres job queue (SKIP LOCKED)", "قائمة مهام في بوستغريس (SKIP LOCKED)"),
        "py:kazmax.adapters.jobs.postgres:PostgresJobQueue",
        requires=("storage.postgres",),
        notes="The default: no extra service to run.",
    ),
    Option(
        "jobs.priority_lanes", Area.JOBS, B("Priority lanes", "مسارات الأولوية"),
        "py:kazmax.ports.jobs:Lane",
    ),
    Option(
        "jobs.rabbitmq", Area.JOBS, B("RabbitMQ job queue", "قائمة مهام على RabbitMQ"),
        "py:kazmax.adapters.jobs.rabbitmq:RabbitMqJobQueue",
    ),
    Option(
        "jobs.reaper", Area.JOBS, B("Requeue jobs of dead workers", "إعادة جدولة مهام العمّال المتوقفين"),
        "py:kazmax.ports.jobs:JobQueuePort.reap_expired",
    ),
    Option(
        "jobs.redis", Area.JOBS, B("Redis job queue", "قائمة مهام على Redis"),
        "py:kazmax.adapters.jobs.redis:RedisJobQueue",
    ),
    Option(
        "jobs.retries", Area.JOBS, B("Retries with backoff", "إعادة المحاولة مع مهلة متزايدة"),
        "py:kazmax.ports.jobs:RetryPolicy",
    ),
    Option(
        "jobs.supervisor.asyncio", Area.JOBS, B("Background task supervisor", "مشرف المهام الخلفية"),
        "py:kazmax.adapters.jobs.supervisor:AsyncioSupervisor",
    ),
    # --- schedule -------------------------------------------------------------------------------------------
    Option(
        "schedule.blackouts", Area.SCHEDULING,
        B("Respect blackouts, quiet hours and holidays", "احترام فترات الحظر وساعات الهدوء والعطل"),
        "py:kazmax.services.scheduling.service:SchedulingService.blocked_by",
    ),
    Option(
        "schedule.calendar.gregorian", Area.SCHEDULING, B("Gregorian calendar", "التقويم الميلادي"),
        "py:kazmax.adapters.jobs.calendars:GregorianCalendar",
    ),
    Option(
        "schedule.calendar.hijri_announced", Area.SCHEDULING,
        B("Hijri calendar as announced (moon sighting)", "التقويم الهجري المعلن (رؤية الهلال)"),
        "py:kazmax.adapters.jobs.calendars:AnnouncedHijriCalendar",
        requires=("schedule.calendar.umm_al_qura", "schedule.holidays.table"),
    ),
    Option(
        "schedule.calendar.hijri_civil", Area.SCHEDULING,
        B("Hijri calendar (arithmetic, civil epoch)", "التقويم الهجري الحسابي (الحقبة المدنية)"),
        "py:kazmax.adapters.jobs.calendars:CivilHijriCalendar",
    ),
    Option(
        "schedule.calendar.hijri_tabular", Area.SCHEDULING,
        B("Hijri calendar (arithmetic, astronomical epoch)", "التقويم الهجري الحسابي (الحقبة الفلكية)"),
        "py:kazmax.adapters.jobs.calendars:TabularHijriCalendar",
    ),
    Option(
        "schedule.calendar.umm_al_qura", Area.SCHEDULING,
        B("Hijri calendar (Umm al-Qura)", "التقويم الهجري (أم القرى)"),
        "py:kazmax.adapters.jobs.calendars:UmmAlQuraCalendar",
    ),
    Option(
        "schedule.calendars", Area.SCHEDULING, B("Holiday calendars", "تقويمات العطل"),
        "table:calendars",
    ),
    Option(
        "schedule.campaigns", Area.SCHEDULING, B("Campaigns", "الحملات"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.create",
    ),
    Option(
        "schedule.campaigns.cancel", Area.SCHEDULING, B("Cancel a campaign", "إلغاء حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.cancel",
    ),
    Option(
        "schedule.campaigns.finish", Area.SCHEDULING, B("Finish a campaign", "إنهاء حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.finish",
    ),
    Option(
        "schedule.campaigns.pause", Area.SCHEDULING, B("Pause a campaign", "إيقاف حملة مؤقتًا"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.pause",
    ),
    Option(
        "schedule.campaigns.resume", Area.SCHEDULING, B("Resume a campaign", "استئناف حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.resume",
    ),
    Option(
        "schedule.campaigns.start", Area.SCHEDULING, B("Start a campaign", "بدء حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.start",
    ),
    Option(
        "schedule.cancel", Area.SCHEDULING, B("Cancel a schedule", "إلغاء جدول"),
        "py:kazmax.services.scheduling.service:SchedulingService.cancel",
    ),
    Option(
        "schedule.dual_calendar", Area.SCHEDULING,
        B("Dates in Hijri and Gregorian", "التواريخ بالهجري والميلادي"),
        "py:kazmax.services.scheduling.service:SchedulingService.describe_date",
        requires=("schedule.calendar.umm_al_qura",),
    ),
    Option(
        "schedule.holidays.ae", Area.SCHEDULING,
        B("United Arab Emirates holidays", "عطل الإمارات العربية المتحدة"),
        "py:kazmax.services.scheduling.holidays:UNITED_ARAB_EMIRATES",
    ),
    Option(
        "schedule.holidays.bh", Area.SCHEDULING, B("Bahrain holidays", "عطل البحرين"),
        "py:kazmax.services.scheduling.holidays:BAHRAIN",
    ),
    Option(
        "schedule.holidays.ics", Area.SCHEDULING,
        B("Holidays from an iCalendar feed", "العطل من موجز iCalendar"),
        "py:kazmax.adapters.jobs.holidays:IcsHolidaySource",
    ),
    Option(
        "schedule.holidays.kw", Area.SCHEDULING, B("Kuwait holidays", "عطل الكويت"),
        "py:kazmax.services.scheduling.holidays:KUWAIT",
    ),
    Option(
        "schedule.holidays.om", Area.SCHEDULING, B("Oman holidays", "عطل سلطنة عُمان"),
        "py:kazmax.services.scheduling.holidays:OMAN",
    ),
    Option(
        "schedule.holidays.python_holidays", Area.SCHEDULING,
        B("Holidays from the holidays package", "العطل من حزمة holidays"),
        "py:kazmax.adapters.jobs.holidays:PythonHolidaysSource",
        notes="Moon-sighted holidays move by a day or two: confirm them in the table source.",
    ),
    Option(
        "schedule.holidays.qa", Area.SCHEDULING, B("Qatar holidays", "عطل قطر"),
        "py:kazmax.services.scheduling.holidays:QATAR",
    ),
    Option(
        "schedule.holidays.sa", Area.SCHEDULING, B("Saudi Arabia holidays", "عطل المملكة العربية السعودية"),
        "py:kazmax.services.scheduling.holidays:SAUDI_ARABIA",
    ),
    Option(
        "schedule.holidays.table", Area.SCHEDULING,
        B("Holidays entered by the organisation", "عطل تُدخلها الجهة"),
        "py:kazmax.adapters.jobs.holidays:TableHolidaySource",
    ),
    Option(
        "schedule.next_allowed", Area.SCHEDULING, B("Next allowed posting time", "أقرب وقت مسموح فيه بالنشر"),
        "py:kazmax.services.scheduling.service:SchedulingService.next_allowed_time",
    ),
    Option(
        "schedule.once", Area.SCHEDULING, B("One-off scheduled posts", "منشورات مجدولة لمرة واحدة"),
        "py:kazmax.services.scheduling.service:SchedulingService.schedule_once",
    ),
    Option(
        "schedule.pause", Area.SCHEDULING, B("Pause a schedule", "إيقاف جدول مؤقتًا"),
        "py:kazmax.services.scheduling.service:SchedulingService.pause",
    ),
    Option(
        "schedule.recurrence.cron", Area.SCHEDULING, B("Cron schedules", "جداول cron الزمنية"),
        "py:kazmax.adapters.jobs.recurrence:CronRecurrence",
    ),
    Option(
        "schedule.recurrence.rrule", Area.SCHEDULING, B("Recurrence rules (RRULE)", "قواعد التكرار (RRULE)"),
        "py:kazmax.adapters.jobs.recurrence:RRuleRecurrence",
    ),
    Option(
        "schedule.recurring", Area.SCHEDULING, B("Recurring schedules", "جداول متكررة"),
        "py:kazmax.services.scheduling.service:SchedulingService.schedule_recurring",
    ),
    Option(
        "schedule.reschedule", Area.SCHEDULING, B("Move a scheduled post", "تغيير موعد منشور مجدول"),
        "py:kazmax.services.scheduling.service:SchedulingService.reschedule",
    ),
    Option(
        "schedule.resume", Area.SCHEDULING, B("Resume a schedule", "استئناف جدول"),
        "py:kazmax.services.scheduling.service:SchedulingService.resume",
    ),
    Option(
        "schedule.slots", Area.SCHEDULING, B("Posting slot queues", "طوابير مواعيد النشر"),
        "py:kazmax.services.scheduling.service:SchedulingService.define_slots",
    ),
    Option(
        "schedule.slots.fill", Area.SCHEDULING, B("Fill the next free slot", "ملء أقرب موعد شاغر"),
        "py:kazmax.services.scheduling.service:SchedulingService.fill_next_slot",
    ),
    Option(
        "schedule.store.postgres", Area.SCHEDULING,
        B("Schedules and campaigns in Postgres", "الجداول الزمنية والحملات في بوستغريس"),
        "py:kazmax.adapters.storage.scheduling:PostgresScheduleStore",
        requires=("storage.postgres",),
    ),
    Option(
        "schedule.tick", Area.SCHEDULING, B("Fire due schedules", "تنفيذ الجداول المستحقة"),
        "py:kazmax.services.scheduling.service:SchedulingService.fire_due",
        requires=("jobs.leader_election",),
    ),
    Option(
        "schedule.time_zones", Area.SCHEDULING,
        B("Time zones per schedule and member", "المناطق الزمنية لكل جدول وعضو"),
        "py:kazmax.services.scheduling.service:SchedulingService.local_time",
    ),
    Option(
        "schedule.weekends", Area.SCHEDULING,
        B("Weekend rules per country", "قواعد عطلة نهاية الأسبوع لكل دولة"),
        "py:kazmax.services.scheduling.holidays:CountryHolidays",
    ),
    # --- effects --------------------------------------------------------------------------------------------
    Option(
        "effects.api_idempotency", Area.EFFECTS,
        B("Idempotency-Key on the API", "مفتاح منع التكرار في الواجهة البرمجية"),
        "py:kazmax.services.effects.idempotency:IdempotencyService.run",
        requires=("effects.idempotency.postgres",),
    ),
    Option(
        "effects.idempotency.postgres", Area.EFFECTS,
        B("Idempotency keys in Postgres", "مفاتيح منع التكرار في بوستغريس"),
        "py:kazmax.adapters.storage.effects:PostgresIdempotencyStore",
        requires=("storage.postgres",),
    ),
    Option(
        "effects.idempotency_records", Area.EFFECTS,
        B("Stored idempotency keys", "مفاتيح منع التكرار المخزنة"),
        "table:idempotency_keys",
    ),
    Option(
        "effects.journal.postgres", Area.EFFECTS,
        B("Effect journal in Postgres", "دفتر الإجراءات الخارجية في بوستغريس"),
        "py:kazmax.adapters.storage.effects:PostgresEffectJournal",
        requires=("storage.postgres",),
    ),
    Option(
        "effects.journal_records", Area.EFFECTS, B("Effect journal records", "سجلات دفتر الإجراءات"),
        "table:effect_journal",
    ),
    Option(
        "effects.outbox", Area.EFFECTS,
        B("Run recorded actions after commit", "تنفيذ الإجراءات المسجّلة بعد الحفظ"),
        "py:kazmax.services.effects.service:EffectService.dispatch_pending",
    ),
    Option(
        "effects.perform", Area.EFFECTS, B("One door for every outward action", "باب واحد لكل إجراء خارجي"),
        "py:kazmax.services.effects.service:EffectService.perform",
        requires=("effects.journal.postgres",),
        notes="Asks approvals' KillSwitchPort.engaged_for before acting, then journals the action.",
    ),
    Option(
        "effects.reconcile", Area.EFFECTS, B("Reconcile unknown outcomes", "حسم النتائج غير المعروفة"),
        "py:kazmax.services.effects.service:EffectService.reconcile_unknown",
        notes="Checks the other side; never retries blindly.",
    ),
    Option(
        "effects.resolve_by_person", Area.EFFECTS,
        B("A person decides an unknown outcome", "شخص يحسم نتيجة غير معروفة"),
        "py:kazmax.services.effects.service:EffectService.resolve_by_person",
    ),
    # --- privacy --------------------------------------------------------------------------------------------
    Option(
        "privacy.breach.notify", Area.PRIVACY,
        B("Breach notification within the legal deadline", "الإبلاغ عن الخرق ضمن المهلة القانونية"),
        "py:kazmax.services.privacy.breaches:BreachService.notify_authority",
    ),
    Option(
        "privacy.breach.record", Area.PRIVACY, B("Record a breach", "تسجيل خرق للبيانات"),
        "py:kazmax.services.privacy.breaches:BreachService.record",
    ),
    Option(
        "privacy.breach.register", Area.PRIVACY, B("Breach register", "سجل خروقات البيانات"),
        "table:breach_records",
    ),
    Option(
        "privacy.consent.check", Area.PRIVACY,
        B("Check consent before use", "التحقق من الموافقة قبل الاستخدام"),
        "py:kazmax.services.privacy.consent:ConsentService.has_consent",
    ),
    Option(
        "privacy.consent.grant", Area.PRIVACY, B("Record consent", "تسجيل الموافقة"),
        "py:kazmax.services.privacy.consent:ConsentService.grant",
    ),
    Option(
        "privacy.consent.records", Area.PRIVACY, B("Consent records", "سجلات الموافقات"),
        "table:consent_records",
    ),
    Option(
        "privacy.consent.withdraw", Area.PRIVACY, B("Withdraw consent", "سحب الموافقة"),
        "py:kazmax.services.privacy.consent:ConsentService.withdraw",
    ),
    Option(
        "privacy.deletion_receipts", Area.PRIVACY, B("Deletion receipts", "إيصالات الحذف"),
        "table:deletion_receipts",
    ),
    Option(
        "privacy.dsr.access", Area.PRIVACY, B("Right of access", "حق الاطلاع"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.access",
    ),
    Option(
        "privacy.dsr.deadlines", Area.PRIVACY, B("Request deadlines per law", "مهل الطلبات حسب القانون"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.due_date",
    ),
    Option(
        "privacy.dsr.delete", Area.PRIVACY, B("Right to erasure", "حق المحو"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.erase",
    ),
    Option(
        "privacy.dsr.export", Area.PRIVACY, B("Data portability export", "تصدير البيانات لنقلها"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.export",
    ),
    Option(
        "privacy.dsr.object", Area.PRIVACY, B("Right to object", "حق الاعتراض"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.object_to_processing",
    ),
    Option(
        "privacy.dsr.receive", Area.PRIVACY, B("Receive a data subject request", "استلام طلب صاحب البيانات"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.receive",
    ),
    Option(
        "privacy.dsr.records", Area.PRIVACY, B("Data subject request records", "سجلات طلبات أصحاب البيانات"),
        "table:data_subject_requests",
    ),
    Option(
        "privacy.dsr.rectify", Area.PRIVACY, B("Right to rectification", "حق التصحيح"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.rectify",
    ),
    Option(
        "privacy.dsr.restrict", Area.PRIVACY, B("Right to restrict processing", "حق تقييد المعالجة"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.restrict",
    ),
    Option(
        "privacy.dsr.verify_identity", Area.PRIVACY, B("Verify the requester", "التحقق من هوية مقدّم الطلب"),
        "py:kazmax.services.privacy.subjects:DataSubjectService.verify_identity",
    ),
    Option(
        "privacy.erasure.tables", Area.PRIVACY,
        B("Register-driven erasure of Postgres tables", "محو بيانات جداول بوستغريس وفق سجل الجداول"),
        "py:kazmax.adapters.storage.privacy:PostgresTableEraser",
        requires=("storage.postgres", "privacy.store.postgres"),
    ),
    Option(
        "privacy.law.ae_pdpl", Area.PRIVACY,
        B("UAE Personal Data Protection Law", "قانون حماية البيانات الشخصية في الإمارات"),
        "py:kazmax.services.privacy.law_profiles:UAE_PDPL",
        notes="Federal Decree-Law No. 45 of 2021. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.bh_pdpl", Area.PRIVACY,
        B("Bahrain Personal Data Protection Law", "قانون حماية البيانات الشخصية في البحرين"),
        "py:kazmax.services.privacy.law_profiles:BAHRAIN_PDPL",
        notes="Law No. 30 of 2018. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.custom", Area.PRIVACY, B("A custom law profile", "ملف قانوني مخصّص"),
        "py:kazmax.services.privacy.law_profiles:LawProfile",
    ),
    Option(
        "privacy.law.eg_pdpl", Area.PRIVACY,
        B("Egypt Personal Data Protection Law", "قانون حماية البيانات الشخصية في مصر"),
        "py:kazmax.services.privacy.law_profiles:EGYPT_PDPL",
        notes="Law No. 151 of 2020. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.gdpr", Area.PRIVACY,
        B("EU General Data Protection Regulation", "اللائحة العامة لحماية البيانات في الاتحاد الأوروبي"),
        "py:kazmax.services.privacy.law_profiles:GDPR",
        notes="Regulation (EU) 2016/679. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.jo_pdpl", Area.PRIVACY,
        B("Jordan Personal Data Protection Law", "قانون حماية البيانات الشخصية في الأردن"),
        "py:kazmax.services.privacy.law_profiles:JORDAN_PDPL",
        notes="Law No. 24 of 2023. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.kw_dppr", Area.PRIVACY,
        B("Kuwait Data Privacy Protection Regulation", "لائحة حماية خصوصية البيانات في الكويت"),
        "py:kazmax.services.privacy.law_profiles:KUWAIT_DPPR",
        notes="Issued by CITRA. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.om_pdpl", Area.PRIVACY,
        B("Oman Personal Data Protection Law", "قانون حماية البيانات الشخصية في سلطنة عُمان"),
        "py:kazmax.services.privacy.law_profiles:OMAN_PDPL",
        notes="Royal Decree No. 6/2022. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.qa_pdppl", Area.PRIVACY,
        B("Qatar Personal Data Privacy Protection Law", "قانون حماية خصوصية البيانات الشخصية في قطر"),
        "py:kazmax.services.privacy.law_profiles:QATAR_PDPPL",
        notes="Law No. 13 of 2016. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.sa_pdpl", Area.PRIVACY,
        B("Saudi Personal Data Protection Law", "نظام حماية البيانات الشخصية في السعودية"),
        "py:kazmax.services.privacy.law_profiles:SAUDI_PDPL",
        notes="Overseen by SDAIA. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.legal_holds", Area.PRIVACY, B("Legal hold records", "سجلات الحفظ القانوني"),
        "table:legal_holds",
    ),
    Option(
        "privacy.legal_holds.place", Area.PRIVACY, B("Place a legal hold", "فرض حفظ قانوني"),
        "py:kazmax.services.privacy.holds:LegalHoldService.place",
    ),
    Option(
        "privacy.legal_holds.precedence", Area.PRIVACY,
        B("Hold or deletion: which wins", "الحفظ أم الحذف: أيهما يغلب"),
        "py:kazmax.services.privacy.holds:LegalHoldService.decide",
        notes="Set per data class; every decision is written to the audit log.",
    ),
    Option(
        "privacy.legal_holds.release", Area.PRIVACY, B("Release a legal hold", "رفع الحفظ القانوني"),
        "py:kazmax.services.privacy.holds:LegalHoldService.release",
    ),
    Option(
        "privacy.no_sensitive_inference", Area.PRIVACY,
        B("No inference of sensitive traits", "منع استنتاج السمات الحساسة"),
        "py:kazmax.services.privacy.sensitive:SensitiveInferenceGuard.check",
        notes=(
            "Health, religion, politics and the other categories in SENSITIVE_CATEGORIES are never inferred."
        ),
    ),
    Option(
        "privacy.offboarding.erase", Area.PRIVACY, B("Erase an organisation's data", "محو بيانات جهة"),
        "py:kazmax.services.privacy.offboarding:OffboardingService.erase_tenant",
        notes="Legal holds still apply; a receipt is written.",
    ),
    Option(
        "privacy.offboarding.export", Area.PRIVACY,
        B("Export everything when an organisation leaves", "تصدير كل البيانات عند مغادرة الجهة"),
        "py:kazmax.services.privacy.offboarding:OffboardingService.export_all",
    ),
    Option(
        "privacy.pseudonymise.hmac", Area.PRIVACY,
        B("Keyed pseudonyms (HMAC-SHA256)", "أسماء مستعارة بمفتاح (HMAC-SHA256)"),
        "py:kazmax.adapters.secrets.pseudonym:HmacPseudonymiser",
    ),
    Option(
        "privacy.residency.enforce", Area.PRIVACY,
        B("Refuse transfers outside the region", "رفض نقل البيانات خارج المنطقة"),
        "py:kazmax.services.privacy.residency:ResidencyService.check_destination",
    ),
    Option(
        "privacy.residency.region", Area.PRIVACY,
        B("Data residency per organisation", "إقامة البيانات لكل جهة"),
        "py:kazmax.services.privacy.residency:ResidencyService.region_of",
    ),
    Option(
        "privacy.retention.rules", Area.PRIVACY,
        B("Retention rules per data class", "قواعد الاحتفاظ لكل فئة بيانات"),
        "table:retention_policies",
    ),
    Option(
        "privacy.retention.set", Area.PRIVACY, B("Set a retention rule", "ضبط قاعدة احتفاظ"),
        "py:kazmax.services.privacy.retention:RetentionService.set_rule",
    ),
    Option(
        "privacy.retention.sweep", Area.PRIVACY, B("Apply retention", "تطبيق قواعد الاحتفاظ"),
        "py:kazmax.services.privacy.retention:RetentionService.sweep",
    ),
    Option(
        "privacy.ropa", Area.PRIVACY, B("Record of processing activities", "سجل أنشطة المعالجة"),
        "table:processing_records",
    ),
    Option(
        "privacy.ropa.export", Area.PRIVACY, B("Export the record of processing", "تصدير سجل أنشطة المعالجة"),
        "py:kazmax.services.privacy.ropa:ProcessingRecordService.export",
    ),
    Option(
        "privacy.store.postgres", Area.PRIVACY,
        B("Privacy records in Postgres", "سجلات الخصوصية في بوستغريس"),
        "py:kazmax.adapters.storage.privacy:PostgresPrivacyStore",
        requires=("storage.postgres",),
    ),
    # --- audit ----------------------------------------------------------------------------------------------
    Option(
        "audit.append_only", Area.AUDIT, B("Append-only audit log", "سجل تدقيق للإضافة فقط"),
        "table:audit_log",
        notes="A trigger refuses update, delete and truncate.",
    ),
    Option(
        "audit.export.csv", Area.AUDIT, B("Audit export as CSV", "تصدير سجل التدقيق بصيغة CSV"),
        "py:kazmax.services.audit.service:AuditService.export_csv",
    ),
    Option(
        "audit.export.json", Area.AUDIT, B("Audit export as JSON", "تصدير سجل التدقيق بصيغة JSON"),
        "py:kazmax.services.audit.service:AuditService.export_json",
    ),
    Option(
        "audit.from_events", Area.AUDIT,
        B("Audit entries from domain events", "قيود التدقيق من أحداث النظام"),
        "py:kazmax.services.audit.service:AuditService.record_event",
    ),
    Option(
        "audit.hash_chain", Area.AUDIT, B("Hash-chain verification", "التحقق من سلسلة التجزئة"),
        "py:kazmax.services.audit.service:AuditService.verify_chain",
    ),
    Option(
        "audit.log.postgres", Area.AUDIT,
        B("Hash-chained audit log in Postgres", "سجل تدقيق متسلسل بالتجزئة في بوستغريس"),
        "py:kazmax.adapters.storage.audit:PostgresAuditLog",
        requires=("storage.postgres",),
    ),
    Option(
        "audit.record", Area.AUDIT, B("Record an audit entry", "تسجيل قيد تدقيق"),
        "py:kazmax.services.audit.service:AuditService.record",
    ),
    Option(
        "audit.seal", Area.AUDIT, B("Signed checkpoints of the chain", "نقاط تحقق موقّعة للسلسلة"),
        "py:kazmax.services.audit.service:AuditService.seal",
    ),
    Option(
        "audit.search", Area.AUDIT, B("Search the audit log", "البحث في سجل التدقيق"),
        "py:kazmax.services.audit.service:AuditService.search",
    ),
    Option(
        "audit.siem.chronicle", Area.AUDIT,
        B("Google Security Operations (Chronicle)", "عمليات الأمن من Google (Chronicle)"),
        "py:kazmax.adapters.observability.siem:ChronicleForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.destinations", Area.AUDIT, B("SIEM destinations per organisation", "وجهات SIEM لكل جهة"),
        "table:siem_destinations",
    ),
    Option(
        "audit.siem.elastic", Area.AUDIT, B("Elastic Security", "منصة Elastic Security"),
        "py:kazmax.adapters.observability.siem:ElasticForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.forward", Area.AUDIT,
        B("Forward audit records to a SIEM", "إرسال قيود التدقيق إلى نظام SIEM"),
        "py:kazmax.services.audit.service:AuditService.forward",
    ),
    Option(
        "audit.siem.qradar", Area.AUDIT, B("IBM QRadar", "منصة IBM QRadar"),
        "py:kazmax.adapters.observability.siem:QRadarForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.sentinel", Area.AUDIT, B("Microsoft Sentinel", "منصة Microsoft Sentinel"),
        "py:kazmax.adapters.observability.siem:SentinelForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.splunk", Area.AUDIT, B("Splunk (HTTP Event Collector)", "منصة Splunk (مجمّع أحداث HTTP)"),
        "py:kazmax.adapters.observability.siem:SplunkHecForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.syslog", Area.AUDIT,
        B("Syslog (RFC 5424 over TLS)", "بروتوكول Syslog (RFC 5424 عبر TLS)"),
        "py:kazmax.adapters.observability.siem:SyslogForwarder",
        requires=("audit.log.postgres",),
    ),
    # --- events ---------------------------------------------------------------------------------------------
    Option(
        "events.bus.aws_eventbridge", Area.EVENTS, B("Amazon EventBridge", "خدمة Amazon EventBridge"),
        "py:kazmax.adapters.events.cloud:AwsEventBridgeBus",
    ),
    Option(
        "events.bus.azure_event_grid", Area.EVENTS, B("Azure Event Grid", "خدمة Azure Event Grid"),
        "py:kazmax.adapters.events.cloud:AzureEventGridBus",
    ),
    Option(
        "events.bus.gcp_pubsub", Area.EVENTS, B("Google Cloud Pub/Sub", "خدمة Google Cloud Pub/Sub"),
        "py:kazmax.adapters.events.cloud:GcpPubSubBus",
    ),
    Option(
        "events.bus.in_process", Area.EVENTS, B("In-process event bus", "ناقل أحداث داخل العملية"),
        "py:kazmax.adapters.events.in_process:InProcessEventBus",
    ),
    Option(
        "events.bus.kafka", Area.EVENTS, B("Apache Kafka", "منصة Apache Kafka"),
        "py:kazmax.adapters.events.kafka:KafkaEventBus",
    ),
    Option(
        "events.bus.nats", Area.EVENTS, B("NATS JetStream", "منصة NATS JetStream"),
        "py:kazmax.adapters.events.nats:NatsEventBus",
    ),
    Option(
        "events.bus.rabbitmq", Area.EVENTS, B("RabbitMQ", "وسيط الرسائل RabbitMQ"),
        "py:kazmax.adapters.events.rabbitmq:RabbitMqEventBus",
    ),
    Option(
        "events.bus.redis_streams", Area.EVENTS, B("Redis Streams", "تدفقات Redis"),
        "py:kazmax.adapters.events.redis_streams:RedisStreamsEventBus",
    ),
    Option(
        "events.catalog", Area.EVENTS, B("Catalogue of event types", "فهرس أنواع الأحداث"),
        "py:kazmax.events.catalog:EVENT_TYPES",
        status=Status.WIRED,
    ),
    Option(
        "events.dispatch", Area.EVENTS, B("Dispatch events", "توزيع الأحداث"),
        "py:kazmax.services.events.service:EventService.dispatch",
        requires=("jobs.leader_election",),
    ),
    Option(
        "events.emit", Area.EVENTS, B("Emit an event with its change", "إصدار حدث مع التغيير المسبّب له"),
        "py:kazmax.services.events.service:EventService.emit",
        requires=("events.outbox.postgres",),
    ),
    Option(
        "events.format.cloudevents", Area.EVENTS, B("CloudEvents format", "صيغة CloudEvents"),
        "py:kazmax.events.formats:to_cloudevent",
        notes="CloudEvents 1.0 structured JSON.",
    ),
    Option(
        "events.format.envelope", Area.EVENTS, B("KazmaX event envelope", "غلاف أحداث KazmaX"),
        "py:kazmax.events.formats:to_envelope",
    ),
    Option(
        "events.outbox.postgres", Area.EVENTS, B("Outbox in Postgres", "صندوق الصادر في بوستغريس"),
        "py:kazmax.adapters.events.postgres:PostgresOutbox",
        requires=("storage.postgres",),
    ),
    Option(
        "events.outbox_records", Area.EVENTS, B("Outbox records", "سجلات صندوق الصادر"),
        "table:domain_events",
    ),
    Option(
        "events.replay", Area.EVENTS, B("Replay events", "إعادة تشغيل الأحداث"),
        "py:kazmax.services.events.service:EventService.replay",
    ),
    Option(
        "events.subscribe", Area.EVENTS, B("Internal subscriptions", "الاشتراكات الداخلية"),
        "py:kazmax.services.events.service:EventService.subscribe",
    ),
    Option(
        "events.webhooks.deliveries", Area.EVENTS, B("Webhook delivery records", "سجلات تسليم خطافات الويب"),
        "table:webhook_deliveries",
    ),
    Option(
        "events.webhooks.disable", Area.EVENTS,
        B("Disable a webhook endpoint", "تعطيل نقطة استقبال خطاف ويب"),
        "py:kazmax.services.events.webhooks:WebhookService.disable",
    ),
    Option(
        "events.webhooks.enable", Area.EVENTS, B("Enable a webhook endpoint", "تفعيل نقطة استقبال خطاف ويب"),
        "py:kazmax.services.events.webhooks:WebhookService.enable",
    ),
    Option(
        "events.webhooks.endpoints", Area.EVENTS, B("Webhook endpoints", "نقاط استقبال خطافات الويب"),
        "table:webhook_endpoints",
    ),
    Option(
        "events.webhooks.health", Area.EVENTS,
        B("Webhook endpoint health", "سلامة نقاط استقبال خطافات الويب"),
        "py:kazmax.services.events.webhooks:WebhookService.health",
    ),
    Option(
        "events.webhooks.http", Area.EVENTS, B("Signed HTTP webhooks", "خطافات ويب HTTP موقّعة"),
        "py:kazmax.adapters.events.webhooks:HttpWebhookSender",
        requires=("security.http.pinned", "effects.journal.postgres"),
    ),
    Option(
        "events.webhooks.redeliver", Area.EVENTS, B("Redeliver a webhook", "إعادة تسليم خطاف ويب"),
        "py:kazmax.services.events.webhooks:WebhookService.redeliver",
    ),
    Option(
        "events.webhooks.register", Area.EVENTS,
        B("Register a webhook endpoint", "تسجيل نقطة استقبال خطاف ويب"),
        "py:kazmax.services.events.webhooks:WebhookService.register",
    ),
    Option(
        "events.webhooks.retries", Area.EVENTS,
        B("Webhook retries with backoff", "إعادة محاولة خطافات الويب مع مهلة متزايدة"),
        "py:kazmax.ports.events:WebhookRetryPolicy",
    ),
    Option(
        "events.webhooks.rotate_secret", Area.EVENTS,
        B("Rotate a webhook's signing secret", "تدوير سر توقيع خطاف الويب"),
        "py:kazmax.services.events.webhooks:WebhookService.rotate_secret",
    ),
    Option(
        "events.webhooks.store.postgres", Area.EVENTS,
        B("Webhook endpoints in Postgres", "نقاط استقبال خطافات الويب في بوستغريس"),
        "py:kazmax.adapters.events.postgres:PostgresWebhookStore",
        requires=("storage.postgres",),
    ),
    Option(
        "events.webhooks.test", Area.EVENTS, B("Send a test webhook", "إرسال خطاف ويب تجريبي"),
        "py:kazmax.services.events.webhooks:WebhookService.send_test",
    ),
    # --- observability --------------------------------------------------------------------------------------
    Option(
        "observability.alerts.catalogue", Area.OBSERVABILITY,
        B("Bilingual alert catalogue", "فهرس التنبيهات باللغتين"),
        "py:kazmax.ports.observability:ALERT_CATALOGUE",
        status=Status.WIRED,
    ),
    Option(
        "observability.alerts.firings", Area.OBSERVABILITY, B("Alert history", "سجل التنبيهات"),
        "table:alert_firings",
    ),
    Option(
        "observability.alerts.postgres", Area.OBSERVABILITY,
        B("Alert history in Postgres", "سجل التنبيهات في بوستغريس"),
        "py:kazmax.adapters.observability.alerts:PostgresAlerts",
        requires=("storage.postgres",),
    ),
    Option(
        "observability.errors.log", Area.OBSERVABILITY, B("Errors to the log only", "الأخطاء في السجل فقط"),
        "py:kazmax.adapters.observability.errors:LogOnlyErrorTracker",
    ),
    Option(
        "observability.errors.sentry", Area.OBSERVABILITY,
        B("Sentry error tracking", "تتبع الأخطاء عبر Sentry"),
        "py:kazmax.adapters.observability.errors:SentryErrorTracker",
    ),
    Option(
        "observability.health.builtin", Area.OBSERVABILITY,
        B("Health, readiness and liveness probes", "فحوص السلامة والجاهزية والحيوية"),
        "py:kazmax.adapters.observability.health:BuiltinHealthProbe",
    ),
    Option(
        "observability.health.liveness", Area.OBSERVABILITY, B("Liveness probe", "فحص الحيوية"),
        "py:kazmax.ports.observability:HealthProbePort.liveness",
    ),
    Option(
        "observability.health.readiness", Area.OBSERVABILITY, B("Readiness probe", "فحص الجاهزية"),
        "py:kazmax.ports.observability:HealthProbePort.readiness",
    ),
    Option(
        "observability.health.records", Area.OBSERVABILITY, B("Health check records", "سجلات فحوص السلامة"),
        "table:health_checks",
    ),
    Option(
        "observability.logs.json", Area.OBSERVABILITY, B("JSON logs", "سجلات بصيغة JSON"),
        "py:kazmax.adapters.observability.logs:JsonLogging",
    ),
    Option(
        "observability.logs.otlp", Area.OBSERVABILITY,
        B("OpenTelemetry logs (OTLP)", "سجلات OpenTelemetry (OTLP)"),
        "py:kazmax.adapters.observability.logs:OtlpLogging",
    ),
    Option(
        "observability.logs.text", Area.OBSERVABILITY,
        B("Plain-text logs (development)", "سجلات نصية (للتطوير)"),
        "py:kazmax.adapters.observability.logs:TextLogging",
    ),
    Option(
        "observability.metrics.endpoint", Area.OBSERVABILITY,
        B("The /metrics endpoint", "نقطة المقاييس /metrics"),
        "py:kazmax.ports.observability:MetricsPort.exposition",
    ),
    Option(
        "observability.metrics.none", Area.OBSERVABILITY, B("No metrics", "دون مقاييس"),
        "py:kazmax.adapters.observability.noop:NoMetrics",
    ),
    Option(
        "observability.metrics.otel", Area.OBSERVABILITY, B("OpenTelemetry metrics", "مقاييس OpenTelemetry"),
        "py:kazmax.adapters.observability.otel:OtelMetrics",
    ),
    Option(
        "observability.metrics.prometheus", Area.OBSERVABILITY,
        B("Prometheus metrics endpoint", "نقطة مقاييس Prometheus"),
        "py:kazmax.adapters.observability.prometheus:PrometheusMetrics",
    ),
    Option(
        "observability.trace_context", Area.OBSERVABILITY,
        B("Trace context propagation", "تمرير سياق التتبع"),
        "py:kazmax.ports.observability:TracingPort.inject",
    ),
    Option(
        "observability.traces.none", Area.OBSERVABILITY, B("No tracing", "دون تتبع"),
        "py:kazmax.adapters.observability.noop:NoTracing",
    ),
    Option(
        "observability.traces.otel", Area.OBSERVABILITY, B("OpenTelemetry traces", "تتبعات OpenTelemetry"),
        "py:kazmax.adapters.observability.otel:OtelTracing",
    ),
    # --- metering -------------------------------------------------------------------------------------------
    Option(
        "metering.billing.manual", Area.METERING, B("Manual invoicing", "الفوترة اليدوية"),
        "py:kazmax.adapters.metering.billing:ManualBilling",
    ),
    Option(
        "metering.billing.moyasar", Area.METERING, B("Moyasar", "بوابة الدفع ميسّر"),
        "py:kazmax.adapters.metering.billing:MoyasarBilling",
    ),
    Option(
        "metering.billing.myfatoorah", Area.METERING, B("MyFatoorah", "بوابة الدفع ماي فاتورة"),
        "py:kazmax.adapters.metering.billing:MyFatoorahBilling",
    ),
    Option(
        "metering.billing.paddle", Area.METERING, B("Paddle", "منصة الدفع Paddle"),
        "py:kazmax.adapters.metering.billing:PaddleBilling",
    ),
    Option(
        "metering.billing.stripe", Area.METERING, B("Stripe", "بوابة الدفع Stripe"),
        "py:kazmax.adapters.metering.billing:StripeBilling",
    ),
    Option(
        "metering.billing.sync", Area.METERING,
        B("Sync usage to the billing provider", "مزامنة الاستخدام مع مزوّد الفوترة"),
        "py:kazmax.services.metering.service:MeteringService.sync_billing",
    ),
    Option(
        "metering.billing.tap", Area.METERING, B("Tap Payments", "بوابة الدفع Tap"),
        "py:kazmax.adapters.metering.billing:TapBilling",
    ),
    Option(
        "metering.billing.webhooks", Area.METERING,
        B("Billing provider webhooks", "خطافات ويب مزوّد الفوترة"),
        "py:kazmax.services.metering.service:MeteringService.handle_billing_event",
    ),
    Option(
        "metering.e_invoicing", Area.METERING, B("Government e-invoicing", "الفوترة الإلكترونية الحكومية"),
        "py:kazmax.services.metering.service:MeteringService.submit_e_invoice",
        notes=(
            "Saudi ZATCA (FATOORA) clearance and reporting first; others by country. Verify the current rules"
            " before wiring."
        ),
    ),
    Option(
        "metering.export", Area.METERING, B("Usage export", "تصدير الاستخدام"),
        "py:kazmax.services.metering.service:MeteringService.export_usage",
    ),
    Option(
        "metering.invoices", Area.METERING, B("Invoices", "الفواتير"),
        "table:invoices",
    ),
    Option(
        "metering.invoices.issue", Area.METERING, B("Issue invoices", "إصدار الفواتير"),
        "py:kazmax.services.metering.service:MeteringService.issue_invoice",
    ),
    Option(
        "metering.period_close", Area.METERING, B("Close a billing period", "إقفال فترة الفوترة"),
        "py:kazmax.services.metering.service:MeteringService.close_period",
    ),
    Option(
        "metering.plans", Area.METERING, B("Plans", "الباقات"),
        "table:plans",
        notes="The install's catalogue of plans lives under the platform tenant.",
    ),
    Option(
        "metering.plans.assign", Area.METERING, B("Assign a plan", "تعيين باقة"),
        "py:kazmax.services.metering.service:MeteringService.assign_plan",
    ),
    Option(
        "metering.plans.change", Area.METERING, B("Change plan", "تغيير الباقة"),
        "py:kazmax.services.metering.service:MeteringService.change_plan",
    ),
    Option(
        "metering.plans.presets", Area.METERING, B("Preset plans", "باقات جاهزة"),
        "py:kazmax.services.metering.plans:DEFAULT_PLANS",
    ),
    Option(
        "metering.quota.check", Area.METERING, B("Check a quota", "فحص الحصة"),
        "py:kazmax.services.metering.service:MeteringService.check_quota",
    ),
    Option(
        "metering.quota.enforce", Area.METERING, B("Refuse over the hard limit", "رفض ما يتجاوز الحد الأقصى"),
        "py:kazmax.services.metering.service:MeteringService.enforce",
    ),
    Option(
        "metering.quota.near_limit", Area.METERING, B("Warn near a limit", "التنبيه عند الاقتراب من الحد"),
        "py:kazmax.services.metering.service:MeteringService.warn_near_limit",
    ),
    Option(
        "metering.quota.reserve", Area.METERING,
        B("Reserve before costly calls", "الحجز قبل الاستدعاءات المكلفة"),
        "py:kazmax.services.metering.service:MeteringService.reserve",
    ),
    Option(
        "metering.record", Area.METERING, B("Record usage", "تسجيل الاستخدام"),
        "py:kazmax.services.metering.service:MeteringService.record",
    ),
    Option(
        "metering.tenant_plans", Area.METERING, B("Organisation plans", "باقات الجهات"),
        "table:tenant_plans",
        notes="A copy of the plan's limits, so editing the catalogue moves no tenant.",
    ),
    Option(
        "metering.usage.api_calls", Area.METERING, B("Count API calls", "عدّ طلبات الواجهة البرمجية"),
        "py:kazmax.services.metering.service:MeteringService.record_api_call",
    ),
    Option(
        "metering.usage.counters", Area.METERING, B("Usage counters", "عدّادات الاستخدام"),
        "table:usage_counters",
    ),
    Option(
        "metering.usage.events", Area.METERING, B("Usage events", "أحداث الاستخدام"),
        "table:usage_events",
    ),
    Option(
        "metering.usage.model_tokens", Area.METERING, B("Count model tokens", "عدّ رموز النماذج"),
        "py:kazmax.services.metering.service:MeteringService.record_model_tokens",
    ),
    Option(
        "metering.usage.postgres", Area.METERING, B("Usage meter in Postgres", "عدّاد الاستخدام في بوستغريس"),
        "py:kazmax.adapters.metering.postgres:PostgresUsageMeter",
        requires=("storage.postgres",),
    ),
    Option(
        "metering.usage.posts", Area.METERING, B("Count posts", "عدّ المنشورات"),
        "py:kazmax.services.metering.service:MeteringService.record_post",
    ),
    Option(
        "metering.usage.storage", Area.METERING, B("Measure storage", "قياس التخزين"),
        "py:kazmax.services.metering.service:MeteringService.measure_storage",
    ),
    # --- config ---------------------------------------------------------------------------------------------
    Option(
        "config.defaults", Area.DEPLOYMENT, B("Shipped defaults", "القيم الافتراضية المضمّنة"),
        "py:kazmax.config.settings:defaults",
        status=Status.WIRED,
    ),
    Option(
        "config.effective", Area.DEPLOYMENT,
        B("Effective settings in layers", "الإعدادات الفعلية حسب الطبقات"),
        "py:kazmax.config.overrides:SettingsResolver.effective",
        notes="Defaults, then file, then environment, then organisation, then workspace.",
    ),
    Option(
        "config.env", Area.DEPLOYMENT,
        B("Settings from environment variables", "الإعدادات من متغيرات البيئة"),
        "py:kazmax.config.sources:from_environment",
        notes="KAZMAX_ prefix, __ between nested keys.",
    ),
    Option(
        "config.export", Area.DEPLOYMENT, B("Settings export and import", "تصدير الإعدادات واستيرادها"),
        "py:kazmax.config.sources:export_settings",
        notes="Secrets travel as references, never values.",
    ),
    Option(
        "config.feature_flags", Area.DEPLOYMENT, B("Feature flags", "مفاتيح الميزات"),
        "py:kazmax.config.flags:FeatureFlags.is_enabled",
    ),
    Option(
        "config.feature_flags.catalogue", Area.DEPLOYMENT,
        B("Catalogue of feature flags", "فهرس مفاتيح الميزات"),
        "py:kazmax.config.flags:FLAGS",
        status=Status.WIRED,
    ),
    Option(
        "config.file.toml", Area.DEPLOYMENT, B("Settings file (TOML)", "ملف الإعدادات (TOML)"),
        "py:kazmax.config.sources:from_toml",
    ),
    Option(
        "config.file.yaml", Area.DEPLOYMENT, B("Settings file (YAML)", "ملف الإعدادات (YAML)"),
        "py:kazmax.config.sources:from_yaml",
    ),
    Option(
        "config.reload", Area.DEPLOYMENT,
        B("Apply changed settings without a restart", "تطبيق الإعدادات المعدّلة دون إعادة تشغيل"),
        "py:kazmax.config.overrides:SettingsResolver.invalidate",
    ),
    Option(
        "config.schema", Area.DEPLOYMENT, B("Settings schema", "مخطط الإعدادات"),
        "py:kazmax.config.settings:Settings",
        status=Status.WIRED,
    ),
    Option(
        "config.secret_refs_only", Area.DEPLOYMENT,
        B("Secrets only as vault references", "الأسرار مراجع للخزنة فقط"),
        "py:kazmax.config.validation:literal_secrets",
        notes="A literal secret in settings is refused.",
    ),
    Option(
        "config.tenant_overrides", Area.DEPLOYMENT, B("Per-organisation settings", "إعدادات لكل جهة"),
        "py:kazmax.config.overrides:SettingsResolver.for_tenant",
    ),
    Option(
        "config.validation", Area.DEPLOYMENT, B("Settings validation", "التحقق من صحة الإعدادات"),
        "py:kazmax.config.validation:validate",
    ),
    Option(
        "config.workspace_overrides", Area.DEPLOYMENT, B("Per-workspace settings", "إعدادات لكل مساحة عمل"),
        "py:kazmax.config.overrides:SettingsResolver.for_workspace",
    ),
    # --- deploy ---------------------------------------------------------------------------------------------
    Option(
        "deploy.backup.objects", Area.DEPLOYMENT, B("Object store backups", "النسخ الاحتياطي لمخزن الكائنات"),
        "py:kazmax.db.backup:BackupRunner.copy_objects",
    ),
    Option(
        "deploy.backup.postgres", Area.DEPLOYMENT, B("Postgres backups", "النسخ الاحتياطي لبوستغريس"),
        "py:kazmax.db.backup:BackupRunner.dump_postgres",
    ),
    Option(
        "deploy.backup.records", Area.DEPLOYMENT,
        B("Backup and drill records", "سجلات النسخ الاحتياطي وتمارين الاستعادة"),
        "table:backup_runs",
    ),
    Option(
        "deploy.backup.restic", Area.DEPLOYMENT,
        B("Encrypted offsite backups with restic", "نسخ احتياطية مشفرة خارج الموقع عبر restic"),
        "py:kazmax.db.backup:BackupRunner.restic_snapshot",
    ),
    Option(
        "deploy.compose", Area.DEPLOYMENT, B("Docker Compose", "التشغيل عبر Docker Compose"),
        "py:kazmax.config.deployment:DeploymentMode.COMPOSE",
    ),
    Option(
        "deploy.container_image", Area.DEPLOYMENT,
        B("Container image (non-root, Python 3.12)", "صورة حاوية (دون صلاحيات الجذر، Python 3.12)"),
        "py:kazmax.config.deployment:main",
    ),
    Option(
        "deploy.graceful_shutdown", Area.DEPLOYMENT, B("Graceful shutdown", "إيقاف سلس"),
        "py:kazmax.config.deployment:graceful_shutdown",
    ),
    Option(
        "deploy.ha", Area.DEPLOYMENT, B("Several app and worker replicas", "عدة نسخ من التطبيق والعمّال"),
        "py:kazmax.config.deployment:HighAvailability",
        requires=("jobs.leader_election",),
    ),
    Option(
        "deploy.helm", Area.DEPLOYMENT, B("Kubernetes with Helm", "التشغيل على Kubernetes عبر Helm"),
        "py:kazmax.config.deployment:DeploymentMode.KUBERNETES",
    ),
    Option(
        "deploy.offline", Area.DEPLOYMENT, B("Offline install bundle", "حزمة تثبيت دون اتصال بالإنترنت"),
        "py:kazmax.config.deployment:check_offline_bundle",
        notes="Images, wheels and signatures in one archive; nothing downloads at runtime.",
    ),
    Option(
        "deploy.restore", Area.DEPLOYMENT, B("Restore", "الاستعادة"),
        "py:kazmax.db.backup:BackupRunner.restore",
    ),
    Option(
        "deploy.restore_drill", Area.DEPLOYMENT, B("Restore drill", "تمرين الاستعادة"),
        "py:kazmax.db.backup:BackupRunner.restore_drill",
        notes="Restores the latest backup into a scratch database and checks it, on a schedule.",
    ),
    Option(
        "deploy.roles.api", Area.DEPLOYMENT, B("API process", "عملية الواجهة البرمجية"),
        "py:kazmax.config.deployment:ProcessRole.API",
    ),
    Option(
        "deploy.roles.dispatcher", Area.DEPLOYMENT, B("Event dispatcher process", "عملية موزّع الأحداث"),
        "py:kazmax.config.deployment:ProcessRole.DISPATCHER",
    ),
    Option(
        "deploy.roles.migrate", Area.DEPLOYMENT, B("Migration step", "خطوة الترحيل"),
        "py:kazmax.config.deployment:ProcessRole.MIGRATE",
    ),
    Option(
        "deploy.roles.scheduler", Area.DEPLOYMENT, B("Scheduler process", "عملية المُجدوِل"),
        "py:kazmax.config.deployment:ProcessRole.SCHEDULER",
    ),
    Option(
        "deploy.roles.worker", Area.DEPLOYMENT, B("Worker process", "عملية العامل"),
        "py:kazmax.config.deployment:ProcessRole.WORKER",
    ),
    Option(
        "deploy.systemd", Area.DEPLOYMENT, B("Linux systemd services", "خدمات systemd على لينكس"),
        "py:kazmax.config.deployment:DeploymentMode.SYSTEMD",
    ),
    Option(
        "deploy.upgrade.apply", Area.DEPLOYMENT, B("Rolling upgrade", "ترقية متدرجة"),
        "py:kazmax.config.deployment:UpgradePlanner.apply",
        requires=("storage.migrations.runner",),
    ),
    Option(
        "deploy.upgrade.check", Area.DEPLOYMENT, B("Upgrade check", "فحص الترقية"),
        "py:kazmax.config.deployment:UpgradePlanner.check",
    ),
    Option(
        "deploy.windows_service", Area.DEPLOYMENT, B("Windows service", "خدمة ويندوز"),
        "py:kazmax.config.deployment:install_windows_service",
    ),
    # --- plugins --------------------------------------------------------------------------------------------
    Option(
        "plugins.allowlist", Area.PLUGINS, B("Allowed plugins", "الإضافات المسموح بها"),
        "py:kazmax.plugins.manifest:is_allowed",
    ),
    Option(
        "plugins.compatibility", Area.PLUGINS, B("Version compatibility", "توافق الإصدارات"),
        "py:kazmax.plugins.compatibility:is_compatible",
    ),
    Option(
        "plugins.entry_points", Area.PLUGINS,
        B("Plugin discovery by entry points", "اكتشاف الإضافات عبر نقاط الدخول"),
        "py:kazmax.plugins.entry_points:discover",
        status=Status.WIRED,
    ),
    Option(
        "plugins.installations", Area.PLUGINS, B("Plugin installation records", "سجلات تثبيت الإضافات"),
        "table:plugin_installations",
    ),
    Option(
        "plugins.manifest", Area.PLUGINS, B("Plugin manifest", "بيان الإضافة"),
        "py:kazmax.ports.plugins:PluginManifest",
        status=Status.WIRED,
    ),
    Option(
        "plugins.manifest.load", Area.PLUGINS, B("Read a plugin's manifest", "قراءة بيان الإضافة"),
        "py:kazmax.plugins.manifest:load_manifest",
    ),
    Option(
        "plugins.options", Area.PLUGINS, B("Options declared by plugins", "خيارات تعلنها الإضافات"),
        "py:kazmax.plugins.entry_points:plugin_options",
    ),
    Option(
        "plugins.registry.postgres", Area.PLUGINS,
        B("Plugin installations in Postgres", "سجل تثبيت الإضافات في بوستغريس"),
        "py:kazmax.adapters.storage.plugins:PostgresPluginRegistry",
        requires=("storage.postgres",),
    ),
    Option(
        "plugins.signatures", Area.PLUGINS, B("Signed plugins", "إضافات موقّعة"),
        "py:kazmax.plugins.manifest:verify_signature",
    ),
    Option(
        "plugins.wiring", Area.PLUGINS, B("Option to adapter wiring", "ربط الخيارات بالمحوّلات"),
        "py:kazmax.plugins.wiring:adapter_class",
        status=Status.WIRED,
    ),
    Option(
        "plugins.wiring.build", Area.PLUGINS, B("Build a configured adapter", "إنشاء محوّل مُعدّ"),
        "py:kazmax.plugins.wiring:build_adapter",
        status=Status.WIRED,
    ),
)
