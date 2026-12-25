"""Runs the ASGI application with uvicorn (optional group ``serve``).

uvicorn 0.58.0, BSD-3-Clause (https://pypi.org/pypi/uvicorn/json, read 2026-12-25).
"""

from __future__ import annotations

import sys

from kazsocial.kernel.errors import ConfigError


def serve(
    app, *, host: str = "127.0.0.1", port: int = 8000, certfile: str | None = None,
    keyfile: str | None = None,
) -> None:
    """Serve until stopped. It blocks.

    Its access log is off, since it would hold queries and webhook keys, and it
    reads no proxy header: the application does, for proxies it was told of.
    """
    try:
        import uvicorn
    except ImportError:
        raise ConfigError(
            "Serving needs: pip install 'kazsocial[serve]'. التشغيل يحتاج المجموعة serve."
        ) from None
    uvicorn.run(
        app, host=host, port=port, ssl_certfile=certfile, ssl_keyfile=keyfile,
        access_log=False, proxy_headers=False, server_header=False,
        # psycopg's async connections need the selector loop, which Windows does not default to.
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )
