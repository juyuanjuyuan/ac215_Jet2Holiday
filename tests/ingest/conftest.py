"""Offline fixtures for src/ingest: an in-memory stand-in for the GCS bucket (create-only semantics included)."""
import sys
from pathlib import Path

import pytest
from google.api_core.exceptions import PreconditionFailed

INGEST = Path(__file__).resolve().parents[2] / "src" / "ingest"
if str(INGEST) not in sys.path:
    sys.path.insert(0, str(INGEST))


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name, self.metadata, self.data = bucket, name, None, None

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        if if_generation_match == 0 and self.name in self.bucket.objects:
            raise PreconditionFailed("exists")
        self.data = data if isinstance(data, bytes) else data.encode()
        self.bucket.objects[self.name] = self

    def upload_from_filename(self, filename, content_type=None):
        self.upload_from_string(Path(filename).read_bytes(), content_type)

    def exists(self):
        return self.name in self.bucket.objects


class FakeBucket:
    def __init__(self):
        self.objects: dict[str, FakeBlob] = {}

    def blob(self, name):
        return FakeBlob(self, name)

    def get_blob(self, name):
        return self.objects.get(name)

    def list_blobs(self, prefix=""):
        return [b for n, b in sorted(self.objects.items()) if n.startswith(prefix)]


class FakeClient:
    def __init__(self):
        self.the_bucket = FakeBucket()

    def bucket(self, name):
        return self.the_bucket


@pytest.fixture
def fake_client():
    return FakeClient()
