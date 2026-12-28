"""Submit one public synthetic fixture, verify independently, print protected ID."""

import os
from uuid import uuid4

import httpx

from tensorshift.evaluation import verify


def main():
    key = str(uuid4())
    endpoint = f"http://127.0.0.1:{int(os.getenv('TS_PORT', '8787'))}"
    with httpx.Client(
        base_url=endpoint, trust_env=False, follow_redirects=False, timeout=12
    ) as client:
        auth = {"Authorization": "Bearer " + os.environ["TS_CLIENT_TOKEN"]}
        body = {
            "model": "tensorshift/auto",
            "messages": [
                {
                    "role": "user",
                    "content": "Order TS-101 contains one notebook. Total USD 12.50.",
                }
            ],
        }
        sent = client.post(
            "/v1/chat/completions",
            headers={**auth, "Idempotency-Key": key, "X-TS-Task": "extract_order"},
            json=body,
        )
        sent.raise_for_status()
        data = sent.json()
        rid = data["id"]
        lookup = client.get("/v1/requests/" + rid, headers=auth)
        lookup.raise_for_status()
        record = lookup.json()
        result = verify(
            data["choices"][0]["message"]["content"],
            {"order_id": "TS-101", "total_cents": 1250, "currency": "USD"},
        )
        label = {
            "request_id": rid,
            "attempt_id": record["attempts"][-1]["attempt_id"],
            "dataset_version": record["dataset_version"],
            "validator_version": record["validator_version"],
            "verdict": "pass" if result else "fail",
        }
        verdict = client.post(
            "/v1/outcomes",
            headers={"Authorization": "Bearer " + os.environ["TS_VERIFIER_TOKEN"]},
            json=label,
        )
        verdict.raise_for_status()
        print(rid)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(
            "Synthetic submission failed. Inspect the protected journal before resubmitting."
        ) from None
