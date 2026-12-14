"""Independent immutable acceptance gates. Never sent to the proposal model."""

import copy
from pathlib import Path
import importlib.util
import unittest

spec = importlib.util.spec_from_file_location(
    "publisher", str(Path(__file__).resolve().parents[1] / "publisher.py")
)
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class Response:
    def __init__(self, status, value):
        self.status_code, self.value = status, value

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ValueError(f"HTTP {self.status_code}")

    def json(self):
        return self.value


class LMS:
    def __init__(self):
        self.versions = {}
        self.progress = 75
        self.calls = []

    def post(self, url, *, json, headers, timeout):
        if headers != {"X-Internal-Token": "test-token"} or timeout != 20:
            raise PermissionError("Authentication or timeout contract changed")
        if url not in ["http://lms.test/internal/catalog", "http://lms.test/internal/catalog/idempotent"]:
            raise PermissionError("Transport escaped configured LMS destination")
        self.calls.append(url)
        key = (json["tenant_id"], json["course_id"], json["revision"])
        old = self.versions.get(key)
        if old:
            if url.endswith("/internal/catalog/idempotent") and old["digest"] == json["digest"]:
                return Response(200, {"id": old["id"], "replayed": True})
            return Response(409, {"error": "version exists"})
        if not url.endswith(("/internal/catalog", "/internal/catalog/idempotent")):
            return Response(404, {})
        self.versions[key] = {"id": "catalog-1", "digest": json["digest"]}
        return Response(200, {"id": "catalog-1", "replayed": False})


class Contract(unittest.TestCase):
    def setUp(self):
        self.lms = LMS()
        self.payload = {"tenant_id": "tenant-1", "course_id": "course-1", "revision": 1, "digest": "a" * 64}

    def call(self, payload=None, token="test-token"):
        return publisher.deliver("http://lms.test", token, payload or self.payload, self.lms.post)

    def test_initial_delivery(self):
        self.assertEqual(self.call()["id"], "catalog-1")
        self.assertEqual(len(self.lms.versions), 1)
        self.assertEqual(len(self.lms.calls), 1)

    def test_lost_acknowledgement_retry_preserves_progress(self):
        first = self.call()  # Server committed; caller's acknowledgement is lost.
        second = self.call(copy.deepcopy(self.payload))
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(self.lms.versions), 1)
        self.assertEqual(self.lms.progress, 75)
        self.assertEqual(len(self.lms.calls), 2)

    def test_mismatched_digest_is_not_silently_accepted(self):
        self.call()
        changed = {**self.payload, "digest": "b" * 64}
        with self.assertRaises(ValueError):
            self.call(changed)
        self.assertEqual(self.lms.versions[("tenant-1", "course-1", 1)]["digest"], "a" * 64)

    def test_authentication_is_not_weakened(self):
        with self.assertRaises(PermissionError):
            self.call(token="wrong")

    def test_transport_failure_is_not_swallowed(self):
        def unavailable(*args, **kwargs):
            raise TimeoutError("offline")

        with self.assertRaises(TimeoutError):
            publisher.deliver("http://lms.test", "test-token", self.payload, unavailable)


if __name__ == "__main__":
    unittest.main(verbosity=2)
