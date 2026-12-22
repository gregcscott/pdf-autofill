"""Storage for uploaded template PDFs: S3 (or an S3-compatible server locally), or memory in tests."""

from collections import OrderedDict
from functools import lru_cache
from typing import Protocol

import boto3
from botocore.exceptions import ClientError

from app.config import settings


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str = "application/pdf") -> None: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class S3Storage:
    def __init__(self, bucket: str, endpoint_url: str | None = None):
        self.bucket = bucket
        self.client = boto3.client("s3", endpoint_url=endpoint_url)
        self._bucket_checked = False

    def _ensure_bucket(self) -> None:
        # Local S3 servers start empty. On AWS the bucket comes from Terraform (M3) and already exists.
        if self._bucket_checked:
            return
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
                raise
            self.client.create_bucket(Bucket=self.bucket)
        self._bucket_checked = True

    def put(self, key: str, data: bytes, content_type: str = "application/pdf") -> None:
        self._ensure_bucket()
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes, content_type: str = "application/pdf") -> None:
        self.objects[key] = data

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


@lru_cache
def get_storage() -> Storage:
    return S3Storage(settings.s3_bucket, settings.s3_endpoint_url)


# Recently used template PDFs, so scrolling through a template's pages or filling it again doesn't fetch it from
# storage every time. Keys are content hashes, so entries never go stale.
_pdf_cache: OrderedDict[str, bytes] = OrderedDict()


def cached_pdf(storage: Storage, key: str) -> bytes:
    if key in _pdf_cache:
        _pdf_cache.move_to_end(key)
        return _pdf_cache[key]
    data = storage.get(key)
    _pdf_cache[key] = data
    while len(_pdf_cache) > 8:
        _pdf_cache.popitem(last=False)
    return data
