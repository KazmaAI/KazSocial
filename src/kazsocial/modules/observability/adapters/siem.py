"""SIEM forwarders for the audit log and security events."""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.modules.audit.ports import AuditRecord, SiemForwarderPort
from kazsocial.kernel.base import Adapter


class SplunkHecForwarder(Adapter, SiemForwarderPort):
    """Splunk (HTTP Event Collector). Stub: every method raises NotWired.

    Splunk HEC /services/collector/event with a HEC token from the vault.
    """

    option_id = "audit.siem.splunk"

    async def forward(self, ctx: Context, records: Sequence[AuditRecord]) -> int:
        self._not_wired()

    async def test_connection(self, ctx: Context) -> bool:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class ElasticForwarder(Adapter, SiemForwarderPort):
    """Elastic Security. Stub: every method raises NotWired.

    The Elasticsearch _bulk API into an ECS-formatted data stream.
    """

    option_id = "audit.siem.elastic"

    async def forward(self, ctx: Context, records: Sequence[AuditRecord]) -> int:
        self._not_wired()

    async def test_connection(self, ctx: Context) -> bool:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class SentinelForwarder(Adapter, SiemForwarderPort):
    """Microsoft Sentinel. Stub: every method raises NotWired.

    The Azure Monitor Logs Ingestion API (a data collection rule) with Entra ID credentials.
    """

    option_id = "audit.siem.sentinel"

    async def forward(self, ctx: Context, records: Sequence[AuditRecord]) -> int:
        self._not_wired()

    async def test_connection(self, ctx: Context) -> bool:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class SyslogForwarder(Adapter, SiemForwarderPort):
    """Syslog (RFC 5424 over TLS). Stub: every method raises NotWired.

    RFC 5424 messages over TLS (RFC 5425) with octet-counted framing.
    """

    option_id = "audit.siem.syslog"

    async def forward(self, ctx: Context, records: Sequence[AuditRecord]) -> int:
        self._not_wired()

    async def test_connection(self, ctx: Context) -> bool:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class QRadarForwarder(Adapter, SiemForwarderPort):
    """IBM QRadar. Stub: every method raises NotWired.

    LEEF 2.0 over syslog TLS to a QRadar event collector.
    """

    option_id = "audit.siem.qradar"

    async def forward(self, ctx: Context, records: Sequence[AuditRecord]) -> int:
        self._not_wired()

    async def test_connection(self, ctx: Context) -> bool:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class ChronicleForwarder(Adapter, SiemForwarderPort):
    """Google Security Operations (Chronicle). Stub: every method raises NotWired.

    The Chronicle Ingestion API as UDM events.
    """

    option_id = "audit.siem.chronicle"

    async def forward(self, ctx: Context, records: Sequence[AuditRecord]) -> int:
        self._not_wired()

    async def test_connection(self, ctx: Context) -> bool:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()
