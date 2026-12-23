"""What the module check needs to call the wired methods with no database. Made up."""

from __future__ import annotations

from types import SimpleNamespace

from kazmax.modules.security.ports import SecretValue

_REF = "00000000-0000-7000-8000-0000000000bb"


class _Session:
    async def execute(self, sql, args=()):
        del sql, args

    async def fetch_value(self, sql, args=()):
        del sql, args
        return _REF

    async def fetch_all(self, sql, args=()):
        del sql, args
        return []


class _Database:
    async def read(self, ctx, work):
        del ctx
        return await work(_Session())

    transaction = read


class _Store:
    async def get_account(self, ctx, account_id):
        del ctx, account_id
        return SimpleNamespace(external_id="200", webhook_secret_ref=None)


class _Vault:
    async def resolve(self, ctx, ref):
        del ctx, ref
        return SecretValue("made-up-token")


class _Http:
    """Answers a send as the Cloud API does. It opens no socket."""

    async def request(self, ctx, request):
        del ctx, request
        return SimpleNamespace(status=200, body=b'{"messages": [{"id": "wamid.made-up-2"}]}')


def stand_ins() -> dict[str, object]:
    return {
        "wacloud.database": _Database(), "wacloud.http": _Http(),
        "wacloud.store": _Store(), "wacloud.secrets": _Vault(),
    }
