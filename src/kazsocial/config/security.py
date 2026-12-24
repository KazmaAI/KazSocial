"""Security settings: CSP, TLS, rate limits, CSRF, mutual TLS and trusted proxies."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ContentSecurityPolicy:
    """The Content Security Policy of every page. Scripts and styles need the per-response nonce."""

    default_src: tuple[str, ...] = ("'self'",)
    script_src: tuple[str, ...] = ("'self'", "'nonce-{nonce}'", "'strict-dynamic'")
    style_src: tuple[str, ...] = ("'self'", "'nonce-{nonce}'")
    img_src: tuple[str, ...] = ("'self'", "data:", "https://pbs.twimg.com")
    media_src: tuple[str, ...] = ("'self'", "https://video.twimg.com")
    connect_src: tuple[str, ...] = ("'self'",)
    font_src: tuple[str, ...] = ("'self'",)
    frame_ancestors: tuple[str, ...] = ("'none'",)
    form_action: tuple[str, ...] = ("'self'",)
    base_uri: tuple[str, ...] = ("'none'",)
    object_src: tuple[str, ...] = ("'none'",)
    upgrade_insecure_requests: bool = True
    report_to: str | None = None


@dataclass(frozen=True, slots=True)
class TlsSettings:
    min_version: str = "1.2"
    #: Empty: the library's modern defaults.
    ciphers: tuple[str, ...] = ()
    hsts_max_age_s: int = 63_072_000
    hsts_include_subdomains: bool = True
    hsts_preload: bool = False


@dataclass(frozen=True, slots=True)
class ApiRateLimits:
    """Limits on the public API, per key and per address."""

    per_key_per_minute: int = 600
    per_ip_per_minute: int = 1200
    burst: int = 100
    #: Writes that act outward (posting, sending) have their own, lower limit.
    outward_per_key_per_minute: int = 60


@dataclass(frozen=True, slots=True)
class SignInRateLimits:
    """Limits on sign-in, counted before the organisation is known."""

    per_account_per_15_minutes: int = 10
    per_ip_per_15_minutes: int = 50
    lockout_minutes: int = 15
    #: Slow every failed attempt by this much more than the one before.
    backoff_step_ms: int = 250


@dataclass(frozen=True, slots=True)
class CsrfSettings:
    header_name: str = "X-CSRF-Token"
    cookie_name: str = "__Host-kazsocial-csrf"
    same_site: str = "strict"
    #: Origins allowed on state-changing requests besides the install's own.
    allowed_origins: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MtlsSettings:
    """Mutual TLS for API clients, at the server or at a trusted proxy."""

    required: bool = False
    #: A ``secret://`` reference to the CA bundle clients are checked against.
    trusted_ca_ref: str | None = None
    #: When a proxy terminates TLS: the header that carries the verified client certificate.
    proxy_certificate_header: str | None = None


@dataclass(frozen=True, slots=True)
class TrustedProxies:
    """Addresses whose forwarding headers are believed. Empty: none are."""

    cidrs: tuple[str, ...] = ()
    #: ``forwarded`` (RFC 7239) or ``x-forwarded-for``.
    header: str = "forwarded"


@dataclass(frozen=True, slots=True)
class SecuritySettings:
    csp: ContentSecurityPolicy = field(default_factory=ContentSecurityPolicy)
    tls: TlsSettings = field(default_factory=TlsSettings)
    api_rate_limits: ApiRateLimits = field(default_factory=ApiRateLimits)
    sign_in_rate_limits: SignInRateLimits = field(default_factory=SignInRateLimits)
    csrf: CsrfSettings = field(default_factory=CsrfSettings)
    mtls: MtlsSettings = field(default_factory=MtlsSettings)
    trusted_proxies: TrustedProxies = field(default_factory=TrustedProxies)
    #: Outbound HTTP to private addresses is refused; only a listed host may be private (a local model).
    private_hosts_allowed: tuple[str, ...] = ()
    #: An egress proxy every outbound call goes through, when the organisation requires one.
    egress_proxy: str | None = None
