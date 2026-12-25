"""Options of the security module.

Moved from ``kazsocial/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "security"

OPTIONS: tuple[Option, ...] = (
    # --- secrets --------------------------------------------------------------------------------------------
    Option(
        "secrets.aws_secrets_manager", _M, B("AWS Secrets Manager", "مدير الأسرار في AWS"),
        "py:kazsocial.modules.security.adapters.aws:AwsSecretsManager",
    ),
    Option(
        "secrets.azure_key_vault", _M, B("Azure Key Vault secrets", "أسرار Azure Key Vault"),
        "py:kazsocial.modules.security.adapters.azure:AzureKeyVaultSecrets",
    ),
    Option(
        "secrets.encryption_keys", _M, B("Key versions", "إصدارات المفاتيح"),
        "table:encryption_keys",
        notes="Versions and wrapped keys only; never key material in clear.",
    ),
    Option(
        "secrets.env", _M, B("Environment variables (development)", "متغيرات البيئة (للتطوير)"),
        "py:kazsocial.modules.security.adapters.env:EnvironmentSecrets",
        notes="Development only.",
    ),
    Option(
        "secrets.envelope.aes_gcm", _M,
        B("Envelope encryption with AES-256-GCM", "التشفير المغلّف بخوارزمية AES-256-GCM"),
        "py:kazsocial.modules.security.adapters.cipher:AesGcmEnvelopeCipher",
        status=Status.WIRED,
    ),
    Option(
        "secrets.files", _M, B("Mounted secret files", "ملفات أسرار مركّبة"),
        "py:kazsocial.modules.security.adapters.env:MountedFileSecrets",
    ),
    Option(
        "secrets.gcp_secret_manager", _M, B("Google Secret Manager", "مدير الأسرار في Google"),
        "py:kazsocial.modules.security.adapters.gcp:GcpSecretManager",
    ),
    Option(
        "secrets.hashicorp_vault", _M, B("HashiCorp Vault", "خزنة HashiCorp Vault"),
        "py:kazsocial.modules.security.adapters.hashicorp:HashiCorpVault",
    ),
    Option(
        "secrets.kms.aws", _M, B("AWS KMS", "خدمة إدارة المفاتيح AWS KMS"),
        "py:kazsocial.modules.security.adapters.aws:AwsKms",
    ),
    Option(
        "secrets.kms.azure_key_vault", _M, B("Azure Key Vault keys", "مفاتيح Azure Key Vault"),
        "py:kazsocial.modules.security.adapters.azure:AzureKeyVaultKeys",
    ),
    Option(
        "secrets.kms.gcp", _M, B("Google Cloud KMS", "خدمة إدارة المفاتيح في Google"),
        "py:kazsocial.modules.security.adapters.gcp:GcpKms",
    ),
    Option(
        "secrets.kms.local", _M, B("Local master key", "مفتاح رئيسي محلي"),
        "py:kazsocial.modules.security.adapters.kms_local:LocalMasterKey",
        notes="For single-server and offline installs; keep the key file out of backups of the data.",
        status=Status.WIRED,
    ),
    Option(
        "secrets.kms.pkcs11", _M,
        B("Hardware security module (PKCS#11)", "وحدة أمان مادية (PKCS#11)"),
        "py:kazsocial.modules.security.adapters.pkcs11:Pkcs11Hsm",
    ),
    Option(
        "secrets.kms.rotation", _M,
        B("Key rotation and re-wrapping", "تدوير المفاتيح وإعادة تغليفها"),
        "py:kazsocial.modules.security.ports:KeyManagementPort.rotate",
    ),
    Option(
        "secrets.kms.vault_transit", _M,
        B("HashiCorp Vault Transit keys", "مفاتيح Transit في HashiCorp Vault"),
        "py:kazsocial.modules.security.adapters.hashicorp:VaultTransitKeys",
    ),
    Option(
        "secrets.kubernetes", _M, B("Kubernetes Secrets", "أسرار Kubernetes"),
        "py:kazsocial.modules.security.adapters.kubernetes:KubernetesSecrets",
    ),
    Option(
        "secrets.reference_uri", _M,
        B("secret:// references in settings", "مراجع secret:// في الإعدادات"),
        "py:kazsocial.modules.security.ports:parse_secret_uri",
        status=Status.WIRED,
    ),
    Option(
        "secrets.refs", _M, B("Secret references", "مراجع الأسرار"),
        "table:secret_refs",
    ),
    Option(
        "secrets.rotation", _M, B("Secret rotation", "تدوير الأسرار"),
        "py:kazsocial.modules.security.ports:SecretStorePort.rotate",
    ),
    Option(
        "secrets.value_wrapper", _M,
        B("Secret values that never print", "قيم سرية لا تُطبع أبدًا"),
        "py:kazsocial.modules.security.ports:SecretValue",
        status=Status.WIRED,
    ),
    Option(
        "secrets.vault.builtin", _M, B("Built-in encrypted vault", "الخزنة المشفرة المدمجة"),
        "py:kazsocial.modules.security.adapters.vault:BuiltinVault",
        requires=("storage.postgres", "secrets.envelope.aes_gcm"),
        status=Status.WIRED,
    ),
    Option(
        "secrets.vault_storage", _M, B("Encrypted vault rows", "صفوف الخزنة المشفرة"),
        "table:vault_secrets",
    ),
    # --- security -------------------------------------------------------------------------------------------
    Option(
        "security.blind_index", _M,
        B("Searching encrypted columns (blind index)", "البحث في الأعمدة المشفرة (فهرس أعمى)"),
        "py:kazsocial.modules.security.ports:CipherPort.blind_index",
    ),
    Option(
        "security.column_encryption", _M,
        B("Column encryption at rest", "تشفير الأعمدة أثناء التخزين"),
        "py:kazsocial.modules.security.ports:CipherPort.encrypt_column",
        requires=("secrets.envelope.aes_gcm",),
    ),
    Option(
        "security.crypto.aes_siv", _M,
        B("Deterministic encryption (AES-SIV)", "التشفير الحتمي (AES-SIV)"),
        "py:kazsocial.modules.security.adapters.cipher:AesSivCipher",
    ),
    Option(
        "security.csp", _M, B("Content Security Policy", "سياسة أمان المحتوى"),
        "py:kazsocial.config.security:ContentSecurityPolicy",
    ),
    Option(
        "security.csrf", _M, B("CSRF protection", "الحماية من تزوير الطلبات عبر المواقع"),
        "py:kazsocial.modules.security.ports:WebGuardPort.verify_csrf",
    ),
    Option(
        "security.dependency_pinning", _M,
        B("Pinned, hash-checked dependencies", "اعتماديات مثبّتة الإصدار ومفحوصة البصمة"),
        "py:kazsocial.plugins.supply_chain:verify_pins",
    ),
    Option(
        "security.events", _M, B("Security event records", "سجلات الأحداث الأمنية"),
        "table:security_events",
    ),
    Option(
        "security.events.postgres", _M,
        B("Security events in Postgres", "الأحداث الأمنية في بوستغريس"),
        "py:kazsocial.modules.security.adapters.security_events:PostgresSecurityEvents",
        requires=("storage.postgres",),
    ),
    Option(
        "security.headers", _M,
        B("Security headers on every response", "ترويسات الأمان في كل استجابة"),
        "py:kazsocial.modules.security.ports:WebGuardPort.security_headers",
    ),
    Option(
        "security.http.egress_proxy", _M, B("HTTP through an egress proxy", "HTTP عبر وكيل خروج"),
        "py:kazsocial.modules.security.adapters.http:EgressProxyHttpClient",
    ),
    Option(
        "security.http.pinned", _M,
        B("HTTP client pinned to checked addresses", "عميل HTTP مثبّت على عناوين مفحوصة"),
        "py:kazsocial.modules.security.adapters.http:PinnedHttpClient",
        status=Status.WIRED,
        notes=(
            "httpx 0.29.0 (BSD-3-Clause). The socket is pinned to the address check_address "
            "allowed. TLS is verified. A timeout is always set. Redirects are not followed "
            "unless asked. Bodies are bounded. A bot token in a URL path is masked."
        ),
    ),
    Option(
        "security.image_signing", _M, B("Signed container images", "صور حاويات موقّعة"),
        "py:kazsocial.plugins.supply_chain:verify_image_signature",
        notes="Sigstore cosign signatures and attestations.",
    ),
    Option(
        "security.ip_allowlist", _M, B("IP allowlist enforcement", "فرض قائمة عناوين IP المسموحة"),
        "py:kazsocial.modules.security.ports:WebGuardPort.check_ip",
        notes="Lists live in ip_allowlists; this is the one place that enforces them.",
    ),
    Option(
        "security.masking.by_key", _M,
        B("Masking secrets by key name", "إخفاء الأسرار حسب اسم المفتاح"),
        "py:kazsocial.modules.security.ports:key_is_secret",
        notes="Port of Kazma's config_mask.",
    ),
    Option(
        "security.masking.by_value", _M,
        B("Masking secrets by their shape", "إخفاء الأسرار حسب شكلها"),
        "py:kazsocial.modules.security.ports:mask_tokens",
        notes="Port of Kazma's token_shapes.",
    ),
    Option(
        "security.masking.deep", _M,
        B("Masking nested settings and payloads", "إخفاء الأسرار في البيانات المتداخلة"),
        "py:kazsocial.modules.security.ports:mask_deep",
    ),
    Option(
        "security.mtls.inbound", _M,
        B("Mutual TLS for API clients", "مصادقة TLS المتبادلة لعملاء الواجهة البرمجية"),
        "py:kazsocial.modules.security.ports:WebGuardPort.verify_client_certificate",
    ),
    Option(
        "security.mtls.outbound", _M,
        B("Client certificates on outbound calls", "شهادات العميل في الاتصالات الصادرة"),
        "py:kazsocial.modules.security.ports:ClientCertificate",
    ),
    Option(
        "security.rate_limit.api", _M, B("API rate limits", "حدود معدل الواجهة البرمجية"),
        "py:kazsocial.config.security:ApiRateLimits",
    ),
    Option(
        "security.rate_limit.memory", _M, B("In-process rate limiter", "محدِّد معدل داخل العملية"),
        "py:kazsocial.modules.security.adapters.rate_limit:InProcessRateLimiter", status=Status.WIRED,
    ),
    Option(
        "security.rate_limit.redis", _M,
        B("Rate limiter on Redis or Valkey", "محدِّد معدل على Redis أو Valkey"),
        "py:kazsocial.modules.security.adapters.rate_limit:RedisRateLimiter",
    ),
    Option(
        "security.rate_limit.sign_in", _M, B("Sign-in rate limits", "حدود معدل تسجيل الدخول"),
        "py:kazsocial.config.security:SignInRateLimits",
    ),
    Option(
        "security.sbom", _M,
        B("Software bill of materials (SBOM)", "قائمة مكونات البرمجيات (SBOM)"),
        "py:kazsocial.plugins.supply_chain:generate_sbom",
        notes="CycloneDX 1.6 or SPDX 2.3 for the image and the wheel.",
    ),
    Option(
        "security.secret_scan.builtin", _M, B("Built-in secret scanner", "ماسح الأسرار المدمج"),
        "py:kazsocial.modules.security.adapters.secret_scan:BuiltinSecretScanner",
        notes="Port of Kazma's token_shapes and secret_scan.",
    ),
    Option(
        "security.secret_scan.gitleaks", _M, B("Gitleaks secret scanner", "ماسح الأسرار Gitleaks"),
        "py:kazsocial.modules.security.adapters.secret_scan:GitleaksScanner",
    ),
    Option(
        "security.secret_scan.repository", _M,
        B("Secret scanning of the code and images", "فحص الشيفرة وصور الحاويات بحثًا عن أسرار"),
        "py:kazsocial.plugins.supply_chain:scan_repository",
    ),
    Option(
        "security.signing.ed25519", _M, B("Ed25519 signatures", "توقيعات Ed25519"),
        "py:kazsocial.modules.security.adapters.signing:Ed25519Signer",
        status=Status.WIRED,
        notes="Verifies with the public key read through the store; signing needs a private key.",
    ),
    Option(
        "security.signing.hmac_sha256", _M, B("HMAC-SHA256 signatures", "توقيعات HMAC-SHA256"),
        "py:kazsocial.modules.security.adapters.signing:HmacSha256Signer",
        status=Status.WIRED,
    ),
    Option(
        "security.signing.verify", _M,
        B("Verifying signed requests", "التحقق من الطلبات الموقّعة"),
        "py:kazsocial.modules.security.ports:RequestSignerPort.verify",
        status=Status.WIRED,
    ),
    Option(
        "security.ssrf.address_check", _M,
        B("Refusing private and metadata addresses", "رفض العناوين الداخلية وعناوين البيانات الوصفية"),
        "py:kazsocial.modules.security.ports:HttpClientPort.check_address",
    ),
    Option(
        "security.tls", _M, B("TLS settings", "إعدادات بروتوكول TLS"),
        "py:kazsocial.config.security:TlsSettings",
    ),
    Option(
        "security.trusted_proxies", _M,
        B("Client address behind trusted proxies", "عنوان العميل خلف وكلاء موثوقين"),
        "py:kazsocial.modules.security.ports:WebGuardPort.client_ip",
    ),
    Option(
        "security.vulnerability_scan", _M,
        B("Dependency vulnerability scanning", "فحص الاعتماديات بحثًا عن الثغرات"),
        "py:kazsocial.plugins.supply_chain:audit_dependencies",
        notes="pip-audit or OSV-Scanner against the lock file.",
    ),
    Option(
        "security.web_guard.behind_proxy", _M,
        B("Request guard behind a reverse proxy", "حارس الطلبات خلف وكيل عكسي"),
        "py:kazsocial.modules.security.adapters.web_guard:ProxyAwareWebGuard",
    ),
    Option(
        "security.web_guard.builtin", _M, B("Built-in request guard", "حارس الطلبات المدمج"),
        "py:kazsocial.modules.security.adapters.web_guard:BuiltinWebGuard",
    ),
    Option(
        "security.read_url.pinned",
        _M,
        B("Read a web page through the pinned fetch", "قراءة صفحة ويب عبر الجلب المثبّت"),
        "py:kazsocial.modules.security.adapters.http:PinnedPageReader",
        status=Status.WIRED,
        notes="Knowledge ingestion reads pages with it; no address is fetched before it is checked.",
    ),
)
