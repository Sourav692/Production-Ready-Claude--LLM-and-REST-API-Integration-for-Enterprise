# ResolveDesk v3: design

This is a production-style project. There was no real customer. All numbers under "Failures" come from tests against mocks.

## Problem

Online shops get support tickets by webhook. Many of them ask for a fact that is in another system, and some ask for money. ResolveDesk labels each ticket, looks up the facts, writes an answer and pays small refunds. A wrong answer costs trust. A double refund costs money.

## Constraints

- A shop sends a webhook again if it gets no `2xx` within seconds. An agent needs much longer.
- The Claude API can be down or full. We promise to survive 10 minutes without losing a ticket.
- The Orders API was built for a website. It cannot stand many parallel calls.
- One shop has a contract without data retention. Its data must never reach another shop.
- The text of a ticket comes from a stranger and may contain instructions for the model.

## Architecture

```mermaid
flowchart LR
    Shop -- signed webhook --> App
    App -- 202 after saving --> Jobs[(jobs.db)]
    Jobs -- lease --> Worker
    Worker --> Gateway --> Claude
    Worker --> Orders[Orders API]
    Worker --> Others[Salesforce, ServiceNow, Jira, SAP, SOAP warehouse, bank file]
    Worker -- signed callback --> Shop
    App & Worker -.-> Traces[(traces)]
    Guard -- every 2 minutes --> Release[release.json]
    Release --> Worker
```

The app only checks the signature and saves the job. The worker does everything that is slow. The gateway chooses the model, counts the money and stops calls to a model that is down.

## Decisions

**A queue between webhook and agent.** The shop gets its answer in milliseconds, and a crash loses nothing. The price is one more program, and the shop has to wait for a callback. Not chosen: an answer in the webhook itself, because the shop would give up and send the ticket again while the agent still works.

**SQLite as the queue.** Job, refund and audit line change in one transaction, and there is no server to run. It carries one machine. Not chosen: Kafka or RabbitMQ, because the refund and the message would then be in two systems that can disagree. The next step is Postgres with the same tables.

**The refund has a key, and the Orders API remembers it.** The key contains shop, ticket, action and order. Not chosen: "exactly once" by locks in our worker, because a worker can die between the payment and its own note. The `crash` drill does exactly this.

**One agent with few tools.** One agent can write refunds, a second one can only read. Not chosen: many agents that talk to each other. They need more calls for each ticket, and an error is harder to find.

**Limits are in the code, not in the prompt.** Customer, amount and tenant come from the webhook and the database. Large refunds wait for a person. Not chosen: a stronger system prompt as the only protection, because the model reads the instructions of an attacker in the same way as ours.

**The same rules for a new prompt as for new code.** An eval, 10% of the tickets, a guard that goes back on its own. Not chosen: a change for everybody after a look at ten answers.

## Numbers

| What | Value | Where from |
|---|---|---|
| Calls for each ticket | 3.0 | `measure.py`, 4 kinds of tickets, mock |
| Cost for each solved ticket | $0.0086 | The same, tokens estimated by the mock |
| Assumed load | 5 calls each second, 12 s each | Assumption |
| Calls in flight | 60 | Little's law |
| Uncached input for each minute | 1.2 million tokens, 60% of tier Start | `capacity.py`, 4,000 tokens for each call |
| What one worker carries | 4 slots / 12 s = 20 calls a minute | Little's law |

The first limit is our own: 60 calls in flight need 15 workers with 4 slots. SQLite does not carry them on several machines. After that, the input tokens run out.

## Failures

| Drill | Promise | Result | Proof |
|---|---|---|---|
| Claude is down for 10 minutes | No ticket is lost | 20 of 20 done, the last one 6 minutes after the end | `evidence/outage.txt` |
| Orders API hangs | Others wait at most 20 s | 11 s | `evidence/slow.txt` |
| The same webhook 100 times | One job | 1 job, 1 refund | `evidence/webhook.txt` |
| Worker dies after the payment | One refund | 1 refund, second attempt | `evidence/crash.txt` |
| Bad prompt version | Back within 5 minutes | 2 minutes for the timer, and 1 second | `evidence/rollback.txt` |

In the first drill, time ran 30 times as fast.

## Not tested

- No request went to the real Claude API. Quality, latency, token counts and rate limits are unknown.
- Salesforce, ServiceNow, Jira, SAP and the warehouse are mocks that we wrote from the documentation. None of them was a real sandbox.
- One machine, one worker. Nothing ran for longer than a few minutes.

## Ten times the load

50 calls each second mean 600 in flight, 12 million input tokens and 1.5 million output tokens for each minute. This is more input than tier Scale allows. We would do this, in this order:

1. Cache the system prompt and the tools. With 80% of the input from the cache, 2.4 million tokens count.
2. Limit the parallel calls to the Orders API, and cache orders for some seconds. Ask its team before we grow.
3. Move the queue to Postgres, and run more workers.
4. Send labels for old tickets as a batch at night. Use Haiku for the labels if the eval agrees.
5. Ask for a higher rate limit, with these numbers.

More machines alone would only bring us to the limit faster.
