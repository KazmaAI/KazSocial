"""S3 and S3-compatible object stores: Amazon S3, MinIO and Cloudflare R2."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.storage.ports import ObjectInfo, ObjectStorePort, PutOptions


class S3ObjectStore(Adapter, ObjectStorePort):
    """Amazon S3. Stub: every method raises NotWired.

    The S3 API through aioboto3; Object Lock for retention and legal holds; SSE-KMS encryption; presigned
    URLs (SigV4).
    """

    option_id = "objects.s3"

    async def put(self, ctx: Context, key: str, data: bytes, options: PutOptions | None = None) -> ObjectInfo:
        self._not_wired()

    async def put_stream(
        self, ctx: Context, key: str, chunks: AsyncIterator[bytes], options: PutOptions | None = None
    ) -> ObjectInfo:
        self._not_wired()

    async def get(self, ctx: Context, key: str) -> bytes:
        self._not_wired()

    async def get_stream(
        self, ctx: Context, key: str, *, byte_range: tuple[int, int] | None = None
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def head(self, ctx: Context, key: str) -> ObjectInfo | None:
        self._not_wired()

    async def list_objects(
        self, ctx: Context, prefix: str = "", *, limit: int = 1000, after: str | None = None
    ) -> list[ObjectInfo]:
        self._not_wired()

    async def copy(self, ctx: Context, source: str, target: str) -> ObjectInfo:
        self._not_wired()

    async def delete(self, ctx: Context, key: str) -> bool:
        self._not_wired()

    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        self._not_wired()

    async def presign_get(self, ctx: Context, key: str, *, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def presign_put(self, ctx: Context, key: str, *, content_type: str, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def set_retention(
        self, ctx: Context, key: str, *, retain_until: datetime | None, legal_hold: bool
    ) -> None:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class MinioObjectStore(Adapter, ObjectStorePort):
    """MinIO. Stub: every method raises NotWired.

    MinIO's S3-compatible API; object locking on buckets created with it; fits offline installs.
    """

    option_id = "objects.minio"

    async def put(self, ctx: Context, key: str, data: bytes, options: PutOptions | None = None) -> ObjectInfo:
        self._not_wired()

    async def put_stream(
        self, ctx: Context, key: str, chunks: AsyncIterator[bytes], options: PutOptions | None = None
    ) -> ObjectInfo:
        self._not_wired()

    async def get(self, ctx: Context, key: str) -> bytes:
        self._not_wired()

    async def get_stream(
        self, ctx: Context, key: str, *, byte_range: tuple[int, int] | None = None
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def head(self, ctx: Context, key: str) -> ObjectInfo | None:
        self._not_wired()

    async def list_objects(
        self, ctx: Context, prefix: str = "", *, limit: int = 1000, after: str | None = None
    ) -> list[ObjectInfo]:
        self._not_wired()

    async def copy(self, ctx: Context, source: str, target: str) -> ObjectInfo:
        self._not_wired()

    async def delete(self, ctx: Context, key: str) -> bool:
        self._not_wired()

    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        self._not_wired()

    async def presign_get(self, ctx: Context, key: str, *, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def presign_put(self, ctx: Context, key: str, *, content_type: str, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def set_retention(
        self, ctx: Context, key: str, *, retain_until: datetime | None, legal_hold: bool
    ) -> None:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class R2ObjectStore(Adapter, ObjectStorePort):
    """Cloudflare R2. Stub: every method raises NotWired.

    Cloudflare R2's S3-compatible API (region auto); jurisdictional buckets for data residency.
    """

    option_id = "objects.r2"

    async def put(self, ctx: Context, key: str, data: bytes, options: PutOptions | None = None) -> ObjectInfo:
        self._not_wired()

    async def put_stream(
        self, ctx: Context, key: str, chunks: AsyncIterator[bytes], options: PutOptions | None = None
    ) -> ObjectInfo:
        self._not_wired()

    async def get(self, ctx: Context, key: str) -> bytes:
        self._not_wired()

    async def get_stream(
        self, ctx: Context, key: str, *, byte_range: tuple[int, int] | None = None
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def head(self, ctx: Context, key: str) -> ObjectInfo | None:
        self._not_wired()

    async def list_objects(
        self, ctx: Context, prefix: str = "", *, limit: int = 1000, after: str | None = None
    ) -> list[ObjectInfo]:
        self._not_wired()

    async def copy(self, ctx: Context, source: str, target: str) -> ObjectInfo:
        self._not_wired()

    async def delete(self, ctx: Context, key: str) -> bool:
        self._not_wired()

    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        self._not_wired()

    async def presign_get(self, ctx: Context, key: str, *, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def presign_put(self, ctx: Context, key: str, *, content_type: str, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def set_retention(
        self, ctx: Context, key: str, *, retain_until: datetime | None, legal_hold: bool
    ) -> None:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()
