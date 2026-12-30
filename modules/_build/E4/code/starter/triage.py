"""Turn a ticket into labels that code can use, or into a clear TriageError.

New in E4: the prompt is an argument, with its version, its model and its effort."""
import argparse
import asyncio
import json
import logging
import re
import sys

from anthropic import AsyncAnthropic, transform_schema

import gateway
import release
import tenants
from first_call import MODEL, ClaudeStopped, explain, log  # app.py takes MODEL from here
from prompts import PROMPTS, Category, Prompt, Triage
from redact import Redactor
from repair import RepairFailed, structured

V1 = PROMPTS[("triage", "v1")]
SYSTEM = V1.text  # the text and the labels live in prompts.py now. Other files still take them from here


def rules(result: Triage, text: str) -> list[str]:
    """What a schema cannot express. Never put the customer's words into an error."""
    problems = []
    if result.needs_human and result.priority == 4:
        problems.append("priority: needs_human is true, so priority must be 1, 2 or 3. Keep needs_human true.")
    if result.order_id is not None and result.order_id not in re.findall(r"\w+", text):
        problems.append("order_id: this ID is not in the ticket. Copy it exactly or use null.")
    return problems


class TriageError(Exception):
    """No usable labels. A person has to look at this ticket."""


# [triage]
async def triage(client: AsyncAnthropic, text: str, prompt: Prompt = V1, **options) -> Triage:
    """The caller chooses the prompt, because only the caller knows the shop. See release.choose()."""
    if not text.strip():
        raise TriageError("empty ticket")  # nothing to ask, so nothing to pay
    text = Redactor().redact(text)
    # TODO step 2: use the prompt: its text, its output and its name. Put its model, its effort and
    # release=f"{prompt.label} {prompt.fingerprint}" into the options. What the caller gives in options wins.
    try:
        return await structured(client, SYSTEM, f"<ticket>\n{text}\n</ticket>", Triage,
                                lambda result: rules(result, text), prompt="triage", **options)
    except (ClaudeStopped, RepairFailed) as e:
        raise TriageError(str(e)) from e
# [/triage]


async def main(text: str) -> None:
    async with gateway.connect() as client:
        log.info("sending to %s", client.base_url)
        print((await triage(client, text, release.choose(tenants.current().name, text))).model_dump_json(indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ticket", nargs="?", default="Order ord_0001 was charged twice. Please refund one payment.")
    parser.add_argument("--schema", action="store_true", help="print the schema that is sent, and stop")
    args = parser.parse_args()
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.INFO)
    if args.schema:
        sys.exit(print(json.dumps(transform_schema(Triage), indent=2)))
    try:
        asyncio.run(main(args.ticket))
    except TriageError as e:
        sys.exit(f"A person has to look at this ticket: {e}")
    except gateway.FAILURES as e:
        sys.exit(explain(e))
