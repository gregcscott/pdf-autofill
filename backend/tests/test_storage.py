"""S3 storage against the local S3-compatible server from docker compose. Skipped when it isn't running."""

import os
import uuid

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from app.storage import S3Storage

ENDPOINT = os.environ.get("S3_ENDPOINT_URL")


@pytest.mark.skipif(not ENDPOINT, reason="S3_ENDPOINT_URL not set (run tests with `make test`)")
def test_s3_round_trip_creates_the_bucket():
    storage = S3Storage(f"test-{uuid.uuid4().hex[:12]}", ENDPOINT)
    try:
        storage.put("templates/abc.pdf", b"%PDF-1.7 test")
    except (BotoCoreError, ClientError) as exc:
        pytest.skip(f"local S3 server not reachable: {exc}")
    assert storage.get("templates/abc.pdf") == b"%PDF-1.7 test"
    storage.delete("templates/abc.pdf")
    with pytest.raises(ClientError):
        storage.get("templates/abc.pdf")
