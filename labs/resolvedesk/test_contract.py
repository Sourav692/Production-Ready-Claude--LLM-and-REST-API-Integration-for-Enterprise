import asyncio
import os

import httpx
import pytest
from jsonschema import Draft202012Validator

# Only the fields we use. Extra fields from the provider are fine.
SALESFORCE_PAGE = {
    "type": "object",
    "required": ["done", "records"],
    "properties": {
        "done": {"type": "boolean"},
        "nextRecordsUrl": {"type": "string"},
        "records": {"type": "array", "items": {
            "type": "object",
            "required": ["Id", "Subject", "Status"],
            "properties": {"Id": {"type": "string"},
                           "Subject": {"type": ["string", "null"]},
                           "Status": {"type": "string"}}}},
    },
    "if": {"properties": {"done": {"const": False}}},
    "then": {"required": ["nextRecordsUrl"]},
}


async def fetch_page() -> dict:
    url, token = os.getenv("SF_URL"), os.getenv("SF_TOKEN", "")
    if url:  # nightly: a real Developer Edition org
        http = httpx.AsyncClient(base_url=url,
                                 headers={"Authorization": f"Bearer {token}"})
    else:  # every commit: the local mock
        from mock_enterprise import app
        http = httpx.AsyncClient(transport=httpx.ASGITransport(app),
                                 base_url="http://mock")
    async with http:
        r = await http.get("/services/data/v67.0/query", params={
            "q": "SELECT Id, Subject, Status FROM Case LIMIT 5"})
        r.raise_for_status()
        return r.json()


def test_salesforce_contract():
    page = asyncio.run(fetch_page())
    errors = [e.message for e in
              Draft202012Validator(SALESFORCE_PAGE).iter_errors(page)]
    assert errors == []


@pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to spend tokens")
def test_real_claude_triage():
    from anthropic import AsyncAnthropic
    from triage import Category, triage

    async def go():
        async with AsyncAnthropic() as client:
            return await triage(client, "I was charged twice for order 42.")

    assert asyncio.run(go()).category == Category.billing
