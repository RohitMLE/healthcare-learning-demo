import unittest

import publisher


class SyntheticResponse:
    def __init__(self, body=None, error=None):
        self.body = body
        self.error = error

    def raise_for_status(self):
        if self.error is not None:
            raise self.error

    def json(self):
        return self.body


class DeliverTests(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "tenant": "tenant-a",
            "course": "course-a",
            "revision": 7,
            "digest": "digest-a",
        }

    def test_posts_to_idempotent_endpoint_and_returns_response_json(self):
        body = {"catalog_id": "catalog-a", "replayed": True}
        response = SyntheticResponse(body=body)
        calls = []

        def post(url, **kwargs):
            calls.append((url, kwargs))
            return response

        result = publisher.deliver("http://learning-api:8000", "secret", self.payload, post)

        self.assertEqual(result, body)
        self.assertEqual(len(calls), 1)
        url, kwargs = calls[0]
        self.assertEqual(url, "http://learning-api:8000/internal/catalog/idempotent")
        self.assertEqual(kwargs["json"], self.payload)
        self.assertEqual(kwargs["headers"], {"X-Internal-Token": "secret"})
        self.assertEqual(kwargs["timeout"], 20)

    def test_identical_replay_response_is_returned(self):
        body = {"catalog_id": "catalog-a", "replayed": True}
        response = SyntheticResponse(body=body)

        def post(url, **kwargs):
            return response

        self.assertEqual(
            publisher.deliver("http://learning-api:8000", "secret", self.payload, post),
            body,
        )

    def test_mismatched_digest_conflict_is_propagated(self):
        conflict = RuntimeError("409 Conflict: digest mismatch")
        response = SyntheticResponse(error=conflict)

        def post(url, **kwargs):
            self.assertEqual(url, "http://learning-api:8000/internal/catalog/idempotent")
            return response

        with self.assertRaises(RuntimeError) as raised:
            publisher.deliver("http://learning-api:8000", "secret", self.payload, post)
        self.assertIs(raised.exception, conflict)


if __name__ == "__main__":
    unittest.main()
