"""Demonstration publishing transport, executed only for local defect jobs."""


def deliver(base_url, token, payload, post):
    response = post(
        base_url + "/internal/catalog/idempotent",
        json=payload,
        headers={"X-Internal-Token": token},
        timeout=20,
    )
    response.raise_for_status()
    return response.json()
