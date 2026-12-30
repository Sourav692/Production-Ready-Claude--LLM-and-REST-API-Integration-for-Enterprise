## Overview {#overview}

Until now, every program of ResolveDesk calls Claude directly, with one fixed model. If that model is overloaded, ResolveDesk stands still. In this module, all calls go through one door, the gateway. It decides which model answers, stops asking a sick model, checks the budget before each call, and knows which company may see the data of which customer.

| | |
|---|---|
| **You will be able to** | Say which failures another model can solve. Build a circuit breaker with a single test request. Fall back to a second model without hiding it. Reserve money before a call. Add a second provider with a different API, but only for customers who have agreed. Explain in an interview whether to build or buy a gateway. |
| **Before you start** | Modules F1 to F6 and I1 to I8. You need structured output (F4), the agent loop (I1), errors and retries (I2), the queue and the worker (I4) and traces (I6). |
| **Time** | About 5.5 hours: 1.5 hours for the lessons, 2 hours for the lab, 30 minutes for the challenge, 45 minutes for the project, 45 minutes for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against mocks. One optional step calls the real API. You need no GPU and no real Ollama. |
| **ResolveDesk milestone** | The app and the worker keep answering while a model is down. The trace shows which model has answered. Each tenant has a daily limit. |

Words used throughout:

- **Gateway:** one piece of code, or one service, that all calls to a model pass through.
- **Fallback:** a second choice that answers when the first one cannot.
- **Provider:** the company or machine that runs a model. For us: Claude, and Ollama on our own machine.
- **Tenant:** one customer company of ours, here a shop. Its data must stay separate from that of others.
- **Circuit breaker:** a switch that stops requests to a service that keeps failing.
- **Cooldown:** the pause before we test a broken service again.
- **Route:** the list of models, in the order in which we ask them.
- **Ledger:** the table of what was spent.
- **Drill:** a planned exercise, like a fire drill.

## The problem {#problem}

This is an invented incident. You will reproduce its parts in the lab.

On the Friday before a big sale, the model of a support system becomes overloaded. The API answers with status `529`. The team has a fallback, written in spring. It catches every exception and asks a larger model.

The fallback works. Nobody notices it, because it writes nothing to the log. Each request still tries the first model, waits, tries again, and then moves on. Tickets become slow. On Monday, the first model is well again, but a changed setting now makes it refuse every request with `400`. The fallback hides that as well. Two weeks later, the bill is twice as high as planned.

During the same weekend, the larger model was overloaded for an hour too. The last entry in the list was a provider that someone had tried in a test. Tickets of a hospital went there. The contract with the hospital names one provider, and it is not this one.

| What happened | Missing idea | Lesson |
|---|---|---|
| A wrong request was sent to a second model | Only some failures are worth a second model | 1 |
| Each ticket waited for a sick model | A circuit breaker | 2 |
| Nobody knew that the larger model was answering | A fallback has to be visible | 3 |
| The bill was the first alarm | Check the money before the call | 4 |
| Data went to an unapproved company | The contract decides about the route | 5 |

## Lesson 1. Which failures can another model solve? {#lesson-1}

### The idea

A fallback asks somebody else the same question. This helps only if the first one was unable to answer. If the question itself is wrong, the second one says the same, and you have paid with time.

**Think of a doctor's practice.** If the doctor is ill, you go to the one next door. If you have forgotten your insurance card, the doctor next door will send you home as well.

### Step by step

Ask three questions about each failure:

1. **Would the same request to another model probably work?** If yes, the failure is temporary for us, and we fall back.
2. **Does it say that the model is sick?** This decides about the breaker in lesson 2.
3. **Did it cost money?** This decides about the ledger in lesson 4.

```mermaid
flowchart TD
  A["A call has failed"] --> B{"Would another model probably work?"}
  B -->|yes| C{"Is this model sick?"}
  B -->|no: 400, 401, 403, spend cap| X["Stop. A fallback cannot help"]
  C -->|yes: 5xx, no answer| D["Tell the breaker"]
  C -->|no: 429, rate limit| E
  D --> E["Ask the next model"]
```

| Failure | Another model? | Is the model sick? | Why |
|---|---|---|---|
| `529`, overloaded | yes | yes | Too many requests from all customers |
| `500`, `504` | yes | yes | A problem on the other side |
| No connection, no answer in time | yes | yes | We cannot know more |
| `429`, rate limit | yes | no | We were too fast. The model is fine |
| `429`, spend cap | **no** | no | True for every Claude model until next month |
| `400`, wrong request | no | no | Our mistake |
| `401`, `403` | no | no | Our key |
| `stop_reason: "refusal"` | no | no | This is an answer, with status `200` |

The codes are described in the [error documentation](https://platform.claude.com/docs/en/api/errors). [Rate limits](https://platform.claude.com/docs/en/api/rate-limits) are counted per model, or per group of models. That is why another model can help after a `429`. The same page describes the monthly spend cap. When your organization reaches it, each request gets a `429` until the first day of the next month, 00:00 UTC. A limit that you have set yourself gives a `400`.

For refusals, the API has [its own fallback on the server](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback). It is meant for refusals and does not help in an outage. We leave refusals to F3: a person looks.

### Worked example

The first model is asked, and its answer decides:

```text title="Three failures, three results"
529, 529        claude-opus-5-6 answers
400             stop. "Something is wrong on our side."
429 spend cap   stop. "Something is wrong on our side."
```

The two `529` in the first line are one call. The SDK repeats once by itself before the gateway hears of a failure.

### In production

**Repeats multiply.** The SDK repeats [twice by default](https://platform.claude.com/docs/en/api/errors), so one call is up to three attempts. With three models, that makes nine. We set `max_retries=1`: one repeat catches a short hiccup, and after that the next model is quicker than more waiting. With `max_retries=0`, each hiccup would move a ticket to a model that costs twice as much.

**Time adds up as well.** The app stops each request after 90 seconds. With 60 seconds for each attempt, the time would be over before the second model has a chance. Our gateway gives each model 40 seconds, including its repeat. Two silent models leave 10 seconds for the third, and that is often too short for a small machine.

**A sudden move can fail too.** The documentation on rate limits also asks you to [move heavy traffic between models gradually](https://platform.claude.com/docs/en/api/rate-limits), because a steep increase can cause a `429`. In an outage, you cannot choose. Find out before how much the second model allows you.

### Check yourself

@@hide A request is too long for the model and gets a 400. Should the gateway try a model with a larger window?
Not on its own. The gateway cannot tell from the status whether the length or something else is wrong. If you know that long requests occur, choose the model before the call, by the length. That is a rule for the route and no fallback.
@@end

@@hide Why does a 429 for the rate limit lead to another model, but not count as a failure of the first?
The model works. It has answered other requests in the same minute, and only our quota is used up for the moment. If it counted, a short peak would close the way to a healthy model for 30 seconds, and all traffic would move to the dearer one.
@@end

## Lesson 2. The circuit breaker {#lesson-2}

### The idea

During an outage, asking the sick model has two costs. Each ticket waits for the failure, and the model gets even more requests while it tries to recover. A circuit breaker remembers the last results. After several failures in a row, it stops asking for a while.

**Think of the fuse in your home.** When something is wrong, it cuts the power. You do not try the kettle every second to find out if it works again.

It has [three states](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker):

- **Closed:** requests pass. This is the normal state, like a closed electric circuit.
- **Open:** requests do not pass, and nobody waits.
- **Half-open:** the pause is over, and a few requests may test the service. We allow one.

### Step by step

1. Count failures that come one after another. A success sets the count to zero.
2. At five failures, open the breaker for 30 seconds.
3. After 30 seconds, let **one** request through. The others still go to the second model.
4. If it succeeds, close the breaker. If it fails, wait another 30 seconds.

Step 3 is often forgotten. If all requests may pass after 30 seconds, a hundred waiting tickets hit a model that has just recovered.

### Worked example

Try it. Start with the first setting and read the rows for tickets 7 to 16. Then switch the breaker off. Then let Sonnet not answer at all.

@@diagram gateway

Three things to find in it:

- With a `529`, the breaker saves half of the failed requests, but little time. If the model does not answer at all, it saves 40 seconds for each ticket.
- For a rate limit, the breaker changes nothing. That is intended.
- With both models down and no approval for Ollama, more tickets wait **with** the breaker than without. The models are back at ticket 15, and the breaker finds out only after its pause. This is the price. The tickets are in the queue and not lost.

### In production

- **Five and 30 seconds are a start.** Little traffic needs a lower number. If a service usually needs minutes to recover, take a longer pause.
- **Each process has its own breaker.** With ten workers, there are ten counts and ten tests. For most systems that is good enough. A shared breaker needs a shared store, and this store can fail too.
- **An opened breaker is news.** Log each change of the state, and set an alarm on it.
- **Counting in a row misses something.** If every second request fails, the count never reaches five. You solve this in the [challenge](#challenge).

### Check yourself

@@hide The test request never reports a result, because its customer closes the browser. What happens?
Our breaker moves the time for the next test forward when it lets the test through. If no result comes, another request may test 30 seconds later. An implementation with a flag "test is running" would need extra care. If nobody clears the flag, the model stays locked out for ever.
@@end

@@hide Why is one breaker for all Claude models a bad idea?
An overload often concerns one model. With a common breaker, failures of Sonnet would also close the way to Opus, which is healthy. The fallback would then have nobody to ask. One breaker for each model is the simplest rule that works.
@@end

## Lesson 3. A fallback that everybody can see {#lesson-3}

### The idea

A different model means a different price, different speed and different answers. If this happens in silence, you find out from the bill or from complaints. So each answer needs three facts: which model gave it, instead of which one, and why.

**Think of a substitute teacher.** The lesson takes place, and that is good. But the school writes it down, and the parents learn who was there.

### Step by step

1. **Log** each fallback with the reasons for all models that were skipped.
2. **Write** the model and the reason into the span of the trace.
3. **Calculate the cost** with the model in the answer, `msg.model`, and not with the constant in your code.
4. **Stay with one model inside a tool loop.** Fall back at the beginning of a loop, and not between a tool call and its result.
5. **Never start a stream again** after its first word. Somebody has already read it.

```mermaid
flowchart TD
  A["A model fails"] --> B{"Where are we?"}
  B -->|at the beginning of a loop| C["Fall back to the next model"]
  B -->|between a tool call and its result| X["Stay with this model"]
  B -->|the stream has shown a word| Y["Never start it again"]
  C --> D["Log all skipped models and the reasons"]
  D --> E["Calculate the cost with msg.model"]
```

### Worked example

```text title="One ticket while Sonnet is down"
gateway fallback to=claude-opus-5-6 because=['claude-sonnet-5-6: 529']
claude request_id=req_mock_0033 model=claude-opus-5-6 ... cost=$0.004084 seconds=0.5
```

The same ticket costs `$0.002042` with Sonnet. [Opus 5.6 costs](https://platform.claude.com/docs/en/about-claude/pricing) 4 dollars for a million input tokens and 20 for output, and Sonnet 5.6 costs 2 and 10. So this fallback doubles the price. A program that calculates with a fixed model would have reported `$0.002042`.

### In production

**Why the loop stays on its model.** The API accepts a change. But [thinking blocks belong to a model](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking). If the new model cannot read them, the API leaves them out without an error. Opus 5.6 can read those of Sonnet 5.6, and Sonnet 5.6 cannot read those of Opus 5.6. For the documentation, a [tool loop is one turn](https://platform.claude.com/docs/en/build-with-claude/thinking/reference/tool-use), and changing in the middle loses its plan. The [prompt cache](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) belongs to one model too, so the whole prompt is paid for again. If the model fails in the middle of a loop, our loop ends and the job is tried again later. The idempotency key of I2 makes sure that a refund is not paid twice.

**The second model needs its own check.** Prompts are tuned for one model. Step 7 of the lab has a small drill for it, and module E4 brings a real evaluation.

**Data rules differ between models as well.** [Opus 5.6 requires that Anthropic may keep the data for 30 days](https://platform.claude.com/docs/en/models/opus-5-6/overview). An organization with zero data retention gets a `400` unless Anthropic has allowed it. Then this fallback fails exactly on the day you need it.

### Check yourself

@@hide Your fallback model answers with 400, while the first one was overloaded. Which error should the caller see?
The first one, `529`. It is temporary, and the queue will try again later. If the caller sees the `400`, the job counts as "our mistake" and is given up, although it would work in ten minutes. The log needs both reasons, since the `400` shows that the fallback itself is broken.
@@end

@@hide Why does the cost belong to msg.model and not to the model in the request?
The gateway changes the model after the request was built. The answer names the one that did the work. It also protects you from another trap: a price table that lacks the second model fails in the middle of an outage. Our gateway checks all prices when it starts.
@@end

## Lesson 4. Check the money before the call {#lesson-4}

### The idea

After a call, you know its exact cost. But then the money is gone. If you check only "how much have we spent so far?", 50 calls at the same time all see the same small number, and all of them pass.

The solution is a reservation. Before the call, we write down the most that it can cost. After it, we replace this with the real cost.

**Think of a hotel.** It blocks an amount on your card when you arrive. When you leave, you pay the real bill, and the rest is released.

### Step by step

1. **Estimate the most.** The answer has an exact upper limit, `max_tokens`. For the prompt, we take one token for three bytes of text, which is usually too high, and the price for writing it to the cache.
2. **Check and reserve in one step.** One SQL statement adds the row only if the sum stays within the limit.
3. **Call.**
4. **Settle** the row with the real cost. A clear refusal such as `529` is settled with 0.
5. **After a timeout, leave the reservation.** The model may have worked, and we may be paying for an answer that we never saw.

```mermaid
flowchart TD
  A["Estimate the most that it can cost"] --> B{"Does it fit into the limit?"}
  B -->|yes, reserved in the same step| C["Call Claude"]
  B -->|no| X["Do not call"]
  C --> D{"How did it end?"}
  D -->|an answer| E["Settle with the real cost"]
  D -->|a clear refusal: 529| Y["Settle with 0"]
  D -->|timeout| Z["Leave the reservation"]
```

### Worked example

A ticket for triage has about 390 input tokens and may have 4,096 output tokens.

| | Sonnet 5.6 | Opus 5.6 |
|---|---|---|
| Reserved before the call | about $0.042 | about $0.083 |
| Settled after it | $0.002042 | $0.004084 |

The reservation is 20 times the real cost. With a limit of 5 cents for a day, five tickets pass. For the sixth, $0.0102 are spent and $0.0417 would be needed, and that is over the limit. With 5 dollars, you do not notice the difference, unless a hundred calls run at once.

### In production

- **A smaller `max_tokens` makes the reservation smaller.** Do not set it too low, because an answer that is cut off is paid for and useless.
- **This is a guess for the prompt.** The [token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting) endpoint gives a better number and needs one more request.
- **We found no sentence in the documentation about whether failed requests are billed.** Our ledger assumes that a request with an error status costs nothing. Compare the ledger with the cost report in the Console once a month.
- **Keep the limit in the Console too.** It protects you from mistakes in your own gateway, and from programs that go around it.
- **Decide what happens at the limit.** For us, it stops the ticket, and a person looks. Warn at 80 percent, so that somebody can act before it stops.

### Check yourself

@@hide The app and the worker are two processes. Why is a sum in a Python variable not enough?
Each process would have its own sum, and each could spend the whole limit. After a restart, the sum would be 0. The table in SQLite is shared by both, as long as they run on the same machine. With several machines, you need a database on a server.
@@end

@@hide A provider hangs for an hour, and every call ends with a timeout. What happens to the limit?
Each timeout leaves its reservation, about 4 cents for Sonnet and 8 for Opus. The breaker helps here: after five failures, only one request in 30 seconds gets through. Otherwise the reservations would use up the limit although no answer came. You will see this in [Break it on purpose](#break).
@@end

## Lesson 5. Another provider, if the contract allows it {#lesson-5}

### The idea

A second Claude model does not help if the whole API cannot be reached. For that, you need another provider. The technical part is an adapter, as in I7: another request, another answer, other errors. The harder part is permission. A ticket contains personal data, and the contract with the customer says who may process it.

**Think of a house key.** Your neighbour is nearby and helpful. A tradesman to whom you gave your key still may not hand it to the neighbour without asking you.

### Step by step

1. **Write down for each tenant which providers are approved.** This list is in code or configuration that people review.
2. **Take the tenant from your own trusted setting,** and never from the ticket, the request or the model.
3. **Check before each request.** If a provider is missing from the list, skip it, even if nobody else is left.
4. **If nobody is left, let the work wait.** The queue from I4 does that already.
5. **Translate** the request, the answer and the errors. Say no to what the second provider cannot do.

```mermaid
flowchart TD
  A["A job of a tenant"] --> B["Read its list of approved providers"]
  B --> C{"Is the next provider on the list?"}
  C -->|yes| D["Translate the request and send it"]
  C -->|no| X["Skip it"]
  X --> C
  C -->|nobody is left| Y["The job waits in the queue"]
  D --> E["Translate the answer and the errors"]
```

### Worked example

The same ticket, the same outage of both Claude models, two tenants:

```text title="demo_shop has approved only Claude"
gateway found no model tenant=demo_shop because=['claude-sonnet-5-6: 529', 'claude-opus-5-6: 529', 'ollama/gemma4:e2b: not approved']
The assistant is busy. Please try again in a minute.
```

```text title="second_shop has approved our own machine too"
gateway fallback to=ollama/gemma4:e2b because=['claude-sonnet-5-6: 529', 'claude-opus-5-6: 529']
{"category": "billing", "priority": 3, "order_id": "ord_0001", ...}
```

The second answer has priority 3, and Claude says 2. In our mock, we built this in on purpose. A small model is often weaker, and the drill has to show you by how much.

[Ollama](https://docs.ollama.com/api/chat) runs open models on your own computer. Four details would break a simple adapter:

| Detail | What happens otherwise |
|---|---|
| `stream` is `true` by default | You get many JSON lines instead of one object |
| The context is [4,096 tokens by default](https://docs.ollama.com/faq) | A long prompt is cut without an error |
| The schema goes into `format`, and [the documentation advises](https://docs.ollama.com/capabilities/structured-outputs) to show it in the prompt too | You get prose instead of JSON |
| Names that end in `cloud` [run on the servers of Ollama](https://docs.ollama.com/cloud) | The data leaves your machine although the provider is still called "ollama" |

### In production

- **Our own machine is a provider like any other.** It needs approval too, because the answers have another quality.
- **Not everything can move.** Our adapter handles text and JSON. It refuses tools, files and streams. The refund agent waits for Claude, since a weak model should not move money.
- **Claude on a cloud platform** such as Amazon Bedrock or Google Cloud is another option for the second provider. The models are the same, and you need a separate contract, login and test.
- **Build or buy?** Products such as [LiteLLM](https://docs.litellm.ai/) offer routing, keys and budgets for many providers. They save work if many teams and providers are involved. They also become a new part that can fail and that sees all your data. For one app and two providers, a few hundred lines of your own are enough. In both cases, the contract list and the choice of the model stay yours.

### Check yourself

@@hide A manager says: "It is an emergency, send the tickets to the other provider for one hour." What do you answer?
That only the customer can approve this. An hour is enough to break the contract, and data that was sent cannot be called back. The tickets are in the queue, and the customers can be told that answers take longer. After the incident, ask the customer for approval of a second provider in advance.
@@end

@@hide Why does the tenant not come from the request, for example from a header?
Whoever sends the request could choose the rules. A header `X-Tenant: second_shop` would open the way to another provider. The tenant must follow from something that we have checked ourselves. Until E3, this is a setting of the program. In E3, it comes from the verified login.
@@end

## Code walkthrough {#code}

`gateway.py` is the door. `spend.py` keeps the ledger, `tenants.py` holds the contracts, and `local_model.py` translates for Ollama. Three programs help you to test: `mock_ollama.py`, `outage.py` and `drill.py`.

The gateway has `messages.create()` and `messages.stream()` like the client of the SDK. Almost all existing code therefore stays as it is. It gets a gateway where it had a client before.

### Temporary or not

@@code solution/gateway.py#temporary

`SPENT` comes first, because these errors are also `APIStatusError` with the status `429`. `why` never writes the text of a foreign exception into the log, since it could quote the customer.

**What breaks if you change it:** with `except Exception`, a programming error in your own code would look like an outage and be sent to three models.

### The breaker

@@code solution/gateway.py#breaker

There is no variable for "half-open". `allow` moves `open_until` forward when it lets the test through, and that alone keeps the others waiting. The clock is a parameter, which lets the tests jump 30 seconds ahead.

**What breaks if you change it:** if `allow` returns `True` without moving the time, all requests pass after the pause.

### One model after the other

@@code solution/gateway.py#first

`trouble` collects one reason for each model that was skipped. `error` keeps the first temporary failure. An error that is not temporary stops everything only if it comes from the first model that was asked. If it comes later, the fallback is broken, and the first failure is still the important one.

**What breaks if you change it:** if you raise `e` in the last line and not `error`, an overload becomes "our mistake", and the queue gives up jobs. You will try this in the lab.

### Reserve, ask, report

@@code solution/gateway.py#one

The order matters. First the money, then the request, then the breaker, then the ledger. `asyncio.timeout` limits the time for one model together with its repeat.

### The most that a call can cost

@@code solution/gateway.py#guess

The regular expression removes the long text of pictures and PDFs. A picture with 6 MB has 8 million letters in base64, and it does not cost 8 million tokens. We count 15,000 for each file. For a long PDF this is too low, and `settle` corrects it afterwards.

### The public side

@@code solution/gateway.py#public

A stream can move to another model only until it begins. After that, a failure reaches the reader as in F5. If the reader leaves early, no final usage arrives, and the reservation stays.

@@code solution/gateway.py#connect

All programs use `connect()`. It is the only place that builds a client and sets its time and repeats.

### The ledger

@@code solution/spend.py#reserve

`INSERT ... SELECT ... WHERE` checks and writes in one statement. SQLite allows one writer at a time, so two programs cannot both take the last dollar.

**What breaks if you change it:** with a `SELECT` and an `INSERT` afterwards, another program can write between the two.

### The contracts

@@code solution/tenants.py

`frozenset` and `frozen=True` prevent that a request changes the policy by accident. An unknown name stops the program when it starts.

### The adapter for Ollama

@@code solution/local_model.py#translate

`to_message` builds a real `Message` of the SDK. The rest of ResolveDesk checks `stop_reason`, reads the text and counts tokens as always. An unknown `done_reason` is a failure and not "probably fine".

@@code solution/local_model.py#ask

`404` means that nobody has pulled this model. This is our own mistake. Another attempt would not help, so it does not count for the breaker.

### Small changes in the old files

| File | Change |
|---|---|
| `first_call.py` | `request(..., model=MODEL)`. Cost and span use `msg.model` |
| `agent.py` | After each answer: `options["model"] = msg.model`. The loop stays on its model |
| `repair.py` | The statistics use the price of `msg.model` |
| `app.py`, `worker.py` | `gateway.connect()` in place of `AsyncAnthropic(...)`. `OverBudget` needs a person |
| `refund_job.py` | The tenant in the idempotency key comes from `tenants.py` |
| `show_trace.py` | Shows `model=` and `instead_of=` |
| `mock_claude.py` | A model can be down: `python mock_claude.py down claude-sonnet-5-6` |

## Guided lab {#lab}

All places are marked with `TODO` and the number of the step.

### Step 1. Set up and see the outage

Unzip `E1_code.zip` and open a terminal in the `E1_code` folder.

@@shell
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests
@@windows
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q tests
@@end

If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope Process RemoteSigned` in the same window and try again.

```text title="Expected last line, after about 10 seconds"
65 failed, 36 passed, 1 skipped
```

Keep this **test terminal** in `E1_code`. Open a second one, the **server terminal**, in `E1_code`, and start the mock of Claude:

@@shell
cd starter
source ../.venv/bin/activate
python -m uvicorn mock_claude:app --port 9002
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
python -m uvicorn mock_claude:app --port 9002
@@end

If port 9002 is taken, use another one here and in the next command. Open a third one, the **lab terminal**, also in `E1_code`:

@@shell
cd starter
source ../.venv/bin/activate
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
python triage.py "Order ord_0001 was charged twice."
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
python triage.py "Order ord_0001 was charged twice."
@@end

```text title="Expected, without the lines about the key and the address"
claude request_id=req_mock_0001 model=claude-sonnet-5-6 stop=end_turn in=386 cached=0 written=0 out=127 thinking=90 cost=$0.002042 seconds=0.0
{
  "category": "billing",
  "priority": 2,
  "order_id": "ord_0001",
  "summary": "The customer reports a problem about: billing.",
  "needs_human": false
}
```

Now take Sonnet down and ask again:

@@shell
python mock_claude.py down claude-sonnet-5-6
python triage.py "Order ord_0001 was charged twice."
@@windows
python mock_claude.py down claude-sonnet-5-6
python triage.py "Order ord_0001 was charged twice."
@@end

```text title="Expected"
{"down":["claude-sonnet-5-6"]}
claude failed error=OverloadedError status=529 request_id=req_mock_0003 seconds=0.5
The assistant is busy. Please try again in a minute.
```

One model is down, and ResolveDesk stands still. Leave it down for now.

### Step 2. Judge a failure, and build the breaker

Write the places for step 2 in `gateway.py`: `temporary`, `healthy`, and `allow` and `record` in `Breaker`. In the test terminal:

@@shell
python -m pytest -q tests/test_breaker.py
@@windows
python -m pytest -q tests/test_breaker.py
@@end

```text title="Expected last line"
30 passed
```

### Step 3. Ask one model after the other

Write `first` in `gateway.py`.

@@shell
python -m pytest -q tests/test_route.py
@@windows
python -m pytest -q tests/test_route.py
@@end

```text title="Expected last line"
19 passed
```

Sonnet is still down. In the lab terminal:

@@shell
python triage.py "Order ord_0001 was charged twice."
@@windows
python triage.py "Order ord_0001 was charged twice."
@@end

```text title="Expected, the first two lines"
gateway fallback to=claude-opus-5-6 because=['claude-sonnet-5-6: 529']
claude request_id=req_mock_0006 model=claude-opus-5-6 stop=end_turn in=386 cached=0 written=0 out=127 thinking=90 cost=$0.002042 seconds=0.5
```

The ticket has an answer. Look at the cost: it is the same as with Sonnet, and that is wrong. You correct it in step 6.

Now bring Sonnet back and produce a failure that no other model can solve. The mock plans two of them, because the SDK repeats once:

@@shell
python mock_claude.py down
python mock_claude.py next spend_limit spend_limit
python triage.py
@@windows
python mock_claude.py down
python mock_claude.py next spend_limit spend_limit
python triage.py
@@end

```text title="Expected"
{"down":[]}
{"planned":["spend_limit","spend_limit"]}
claude failed error=EnforcedSpendLimitReachedError status=429 limit=spend request_id=req_mock_0002 seconds=0.5
Something is wrong on our side. A person will look at it.
```

There is no line `gateway fallback`. Nobody asked Opus.

Then watch a whole outage. `outage.py` sends one ticket after the other. While it runs, open a **fourth terminal** in `starter` with the environment and the two settings. Take Sonnet down there after about three tickets, and bring it back after about ten seconds:

@@shell
python outage.py 24 --cooldown 3
@@windows
python outage.py 24 --cooldown 3
@@end

@@shell
python mock_claude.py down claude-sonnet-5-6
sleep 9
python mock_claude.py down
@@windows
python mock_claude.py down claude-sonnet-5-6
Start-Sleep 9
python mock_claude.py down
@@end

```text title="Expected, shortened. The numbers of the tickets can differ"
  gateway breaker model=claude-sonnet-5-6 open
  gateway fallback to=claude-opus-5-6 because=['claude-sonnet-5-6: 529']
ticket 11   0.5 s  claude-opus-5-6
  gateway fallback to=claude-opus-5-6 because=['claude-sonnet-5-6: breaker open']
ticket 12   0.0 s  claude-opus-5-6
...
  gateway fallback to=claude-opus-5-6 because=['claude-sonnet-5-6: 529']
ticket 17   0.4 s  claude-opus-5-6
  gateway fallback to=claude-opus-5-6 because=['claude-sonnet-5-6: breaker open']
ticket 18   0.0 s  claude-opus-5-6
...
  gateway breaker model=claude-sonnet-5-6 closed, requests pass again
ticket 23   0.0 s  claude-sonnet-5-6
```

Ticket 17 was the test request. It failed, and the breaker waited for another three seconds. Ticket 23 was the next test.

### Step 4. Reserve the money

Write the places for step 4: three in `spend.py`, and four in `gateway.py` (`most`, two in `one`, and `settle`).

@@shell
python -m pytest -q tests/test_spend.py
@@windows
python -m pytest -q tests/test_spend.py
@@end

```text title="Expected last line"
14 passed
```

Set a tiny limit. In `tenants.py`, change `5.00` to `0.05` for `demo_shop`. Then run this command six times:

@@shell
python triage.py "Order ord_0001 was charged twice."
@@windows
python triage.py "Order ord_0001 was charged twice."
@@end

```text title="Expected, the sixth time"
gateway limit demo_shop: $0.0417 more would go over $0.05 for today
Something is wrong on our side. A person will look at it.
```

If you have already spent something today with this ledger, the limit comes earlier. Look at the server terminal: for the last ticket, no request has arrived. Now the ledger:

@@shell
python spend.py
@@windows
python spend.py
@@end

```text title="Expected, with today's date"
2026-12-29 (UTC)
demo_shop    claude-sonnet-5-6       5 calls  $0.010210
```

Change the limit back to `5.00`. Take Sonnet down again and send one more ticket:

@@shell
python mock_claude.py down claude-sonnet-5-6
python triage.py "Order ord_0001 was charged twice."
python spend.py
@@windows
python mock_claude.py down claude-sonnet-5-6
python triage.py "Order ord_0001 was charged twice."
python spend.py
@@end

```text title="Expected, the last lines"
demo_shop    claude-opus-5-6         1 calls  $0.004084
demo_shop    claude-sonnet-5-6       6 calls  $0.010210
```

This is the cost difference: `$0.004084` with Opus and `$0.002042` with Sonnet. The sixth call to Sonnet was refused and cost nothing.

### Step 5. A second provider

Write the places for step 5 in `local_model.py`.

@@shell
python -m pytest -q tests/test_local_model.py
@@windows
python -m pytest -q tests/test_local_model.py
@@end

```text title="Expected last line"
18 passed
```

Open a **fifth terminal** in `starter` with the environment, for the mock of Ollama:

@@shell
python -m uvicorn mock_ollama:app --port 9005
@@windows
python -m uvicorn mock_ollama:app --port 9005
@@end

In the lab terminal, take both Claude models down. Then triage the ticket for each of the two shops:

@@shell
export OLLAMA_URL=http://127.0.0.1:9005
python mock_claude.py down claude-sonnet-5-6 claude-opus-5-6
python triage.py "Order ord_0001 was charged twice."
export TENANT=second_shop
python triage.py "Order ord_0001 was charged twice."
unset TENANT
@@windows
$env:OLLAMA_URL="http://127.0.0.1:9005"
python mock_claude.py down claude-sonnet-5-6 claude-opus-5-6
python triage.py "Order ord_0001 was charged twice."
$env:TENANT="second_shop"
python triage.py "Order ord_0001 was charged twice."
Remove-Item Env:TENANT
@@end

```text title="Expected, shortened"
gateway found no model tenant=demo_shop because=['claude-sonnet-5-6: 529', 'claude-opus-5-6: 529', 'ollama/gemma4:e2b: not approved']
claude failed error=OverloadedError status=529 request_id=req_mock_0021 seconds=0.9
The assistant is busy. Please try again in a minute.

gateway fallback to=ollama/gemma4:e2b because=['claude-sonnet-5-6: 529', 'claude-opus-5-6: 529']
claude request_id=None model=ollama/gemma4:e2b stop=end_turn in=397 cached=0 written=0 out=37 thinking=0 cost=$0.001164 seconds=0.9
  "priority": 3,
```

The cost for our own machine is wrong here too. Step 6 corrects it. Now the harder case: Claude cannot be reached at all. A wrong address does the same:

@@shell
python mock_claude.py down
export ANTHROPIC_BASE_URL=http://127.0.0.1:9
python triage.py "Order ord_0001 was charged twice."
export TENANT=second_shop
python triage.py "Order ord_0001 was charged twice."
unset TENANT
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
@@windows
python mock_claude.py down
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9"
python triage.py "Order ord_0001 was charged twice."
$env:TENANT="second_shop"
python triage.py "Order ord_0001 was charged twice."
Remove-Item Env:TENANT
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
@@end

```text title="Expected, only the lines of the gateway"
gateway found no model tenant=demo_shop because=['claude-sonnet-5-6: APIConnectionError', 'claude-opus-5-6: APIConnectionError', 'ollama/gemma4:e2b: not approved']
gateway fallback to=ollama/gemma4:e2b because=['claude-sonnet-5-6: APIConnectionError', 'claude-opus-5-6: APIConnectionError']
```

### Step 6. Show the model and its price

Write the places for step 6 in `first_call.py`, `repair.py` and `agent.py`.

@@shell
python -m pytest -q tests/test_visible.py
@@windows
python -m pytest -q tests/test_visible.py
@@end

```text title="Expected last line"
7 passed
```

@@shell
python mock_claude.py down claude-sonnet-5-6
python triage.py "Order ord_0001 was charged twice."
python mock_claude.py down
@@windows
python mock_claude.py down claude-sonnet-5-6
python triage.py "Order ord_0001 was charged twice."
python mock_claude.py down
@@end

```text title="Expected, the second line of the ticket"
claude request_id=req_mock_0030 model=claude-opus-5-6 stop=end_turn in=386 cached=0 written=0 out=127 thinking=90 cost=$0.004084 seconds=0.5
```

Now the log and the ledger agree.

### Step 7. The app, the worker and the drill

Write the places for step 7 in `app.py` and `worker.py`.

@@shell
python -m pytest -q tests/test_wired.py
python -m pytest -q tests
@@windows
python -m pytest -q tests/test_wired.py
python -m pytest -q tests
@@end

```text title="Expected last lines"
13 passed
101 passed, 1 skipped
```

The skipped file belongs to the challenge. Read two tests in `test_wired.py`: `test_worker_one_shop_is_served_and_the_other_one_waits` and `test_worker_an_approved_shop_does_not_wait`. They show the queue during the outage. You will see it with all programs in the [project step](#project).

At last, the drill. It asks each model of the route the same four tickets and compares the labels with those of a person:

@@shell
python drill.py
@@windows
python drill.py
@@end

```text title="Expected"
claude-sonnet-5-6    right 4 of 4  $0.002028 and 0.0 s for each ticket
claude-opus-5-6      right 4 of 4  $0.004057 and 0.0 s for each ticket
ollama/gemma4:e2b    right 1 of 4  $0.000000 and 0.0 s for each ticket
```

These numbers come from mocks with fixed rules. They say nothing about the real models. What you learn here is the method: with this table, you know before the outage what your fallback is worth. Run it every week, for example as a scheduled job. It ends with exit code 1 if a model fails.

### Optional: a real local model

If you have a computer with enough memory, install [Ollama](https://ollama.com/download) and load a [small model](https://ollama.com/library/gemma4). Then set `OLLAMA_URL` to its usual address and run the drill again. We have not tested this step.

@@shell
ollama pull gemma4:e2b
export OLLAMA_URL=http://127.0.0.1:11434
python drill.py
@@windows
ollama pull gemma4:e2b
$env:OLLAMA_URL="http://127.0.0.1:11434"
python drill.py
@@end

### Step 8. Optional: the real API

This step costs money. One ticket cost $0.0022 in our run. Set a spend limit in the [Claude Console](https://platform.claude.com) first. The program reads your key from the file `.env`, as in F3. If Sonnet fails, the gateway asks Opus, which costs twice as much.

@@shell
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
python triage.py "Order ord_0001 was charged twice."
python spend.py
@@windows
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
python triage.py "Order ord_0001 was charged twice."
python spend.py
@@end

```text title="From our run on 30 December 2026. Your answer will differ"
sending to https://api.anthropic.com
{
  "category": "billing",
  "priority": 2,
  "order_id": "ord_0001",
  "summary": "The customer reports being charged twice for an order.",
  "needs_human": false
}
demo_shop    claude-sonnet-5-6       1 calls  $0.002230
```

We left out the line of the log. If you did the lab with the same `spend.db`, your ledger also contains the calls to the mock. You cannot order an outage from the real API, so `drill.py` belongs to the mock. Afterwards, set the two lab variables again.

## Break it on purpose {#break}

Undo each change afterwards. All commands run in the lab terminal.

### Failure 1. Let the fallback hide the outage

In `first` in `starter/gateway.py`, find the place where you remember the first temporary failure. Remember every failure instead, and always the last one:

```python title="The changed lines"
                if True:
                    error = e
```

The mock now plans an overloaded Sonnet, and a `400` from Opus:

@@shell
python mock_claude.py next 529 529 400
python triage.py
@@windows
python mock_claude.py next 529 529 400
python triage.py
@@end

```text title="Expected"
gateway found no model tenant=demo_shop because=['claude-sonnet-5-6: 529', 'claude-opus-5-6: 400', 'ollama/gemma4:e2b: not approved']
claude failed error=BadRequestError status=400 request_id=req_mock_0077 seconds=0.5
Something is wrong on our side. A person will look at it.
```

**Symptom:** during a short overload, jobs in the queue end as `dead` and need a person. **Diagnosis:** the line `gateway found no model` shows both reasons. The first one, `529`, is temporary, but the caller has received the `400`. **Correction:** keep the first temporary failure. Then the message is "The assistant is busy", and the queue tries again.

### Failure 2. Fall back in silence

In `first`, change `if trouble:` to `if False:`, so that neither the log nor the trace gets a note. Then take Sonnet down and send some tickets:

@@shell
python mock_claude.py down claude-sonnet-5-6
python outage.py 3
python spend.py
python mock_claude.py down
@@windows
python mock_claude.py down claude-sonnet-5-6
python outage.py 3
python spend.py
python mock_claude.py down
@@end

```text title="Expected from outage.py"
ticket  1   0.5 s  claude-opus-5-6
ticket  2   0.5 s  claude-opus-5-6
ticket  3   0.5 s  claude-opus-5-6
```

**Symptom:** no warning at all. The answers are right. Each ticket is slower and costs twice as much. **Diagnosis:** `python spend.py` lists Opus, and many calls to Sonnet that cost nothing. That is an odd pair. **Correction:** undo the change, and set an alarm on the number of fallbacks.

### Failure 3. A silent model uses up the budget

In `starter/gateway.py`, set `MODEL_SECONDS = 1`. In `starter/tenants.py`, set the limit of `demo_shop` to `0.15`. Use an empty ledger. `slow` lets the mock wait longer than we do:

@@shell
export SPEND_DB=broken.db
python mock_claude.py next slow slow slow slow
python triage.py
python triage.py
python spend.py
unset SPEND_DB
python mock_claude.py next
@@windows
$env:SPEND_DB="broken.db"
python mock_claude.py next slow slow slow slow
python triage.py
python triage.py
python spend.py
Remove-Item Env:SPEND_DB
python mock_claude.py next
@@end

```text title="Expected, shortened"
gateway found no model tenant=demo_shop because=['claude-sonnet-5-6: TimeoutError', 'claude-opus-5-6: TimeoutError', 'ollama/gemma4:e2b: not approved']
The assistant is busy. Please try again in a minute.
gateway limit demo_shop: $0.0417 more would go over $0.15 for today
Something is wrong on our side. A person will look at it.
demo_shop    claude-opus-5-6         1 calls  $0.083370  1 not settled
demo_shop    claude-sonnet-5-6       1 calls  $0.041685  1 not settled
```

**Symptom:** the limit is reached although no customer got an answer. **Diagnosis:** `not settled` in the ledger. We gave up waiting and do not know if the work was billed. **Correction:** there is no perfect one. Compare the open rows with the cost report in the Console, and settle them by hand or with a nightly job. If you count timeouts as 0, an outage can cost more than the limit without anyone seeing it.

## Challenge: a model that fails every second time {#challenge}

Our breaker counts failures that come one after another. A model with a failure rate of 50 percent answers in between, and the count starts again. The breaker never opens.

Write a class `RateBreaker` in `gateway.py`:

```python title="The frame"
class RateBreaker(Breaker):
    """Also opens for a model that fails often, but never many times one after another."""

    def __init__(self, window: int = 20, share: float = 0.5, **options): ...
```

Rules:

1. It opens if at least half of the last 20 results were failures.
2. With fewer than 20 results, it does not judge the share.
3. Five failures in a row still open it at once.
4. After a pause, one test request decides alone. If it succeeds, the old results are forgotten.
5. The gateway can use it: `Gateway(..., breaker=RateBreaker)`.

For rule 5, `Gateway.__init__` already has the parameter `breaker`. Test with `python -m pytest -q tests/test_rate_breaker.py`. You need `7 passed`.

@@hide Hint 1: where do the last 20 results go?
`collections.deque(maxlen=20)` keeps the last 20 entries and drops the oldest one by itself. `results.count(False)` counts the failures.
@@end

@@hide Hint 2: what can you inherit?
You need only `__init__` and `record`. `allow` stays the same, and `super().record(ok)` does the counting in a row. Pass `threshold`, `cooldown` and `clock` on with `super().__init__(**options)`.
@@end

@@hide Hint 3: how do you see that a result comes from a test?
If `self.open_until` is not `None` when `record` is called, the breaker was open, and this result belongs to a test. Clear the deque **before** you add the new result.
@@end

Is a share of 50 percent right? It depends on the price of a failure. If each one costs 40 seconds, take 20 percent.

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the important parts are shown in the [code walkthrough](#code). Check the supplied version from the `E1_code` folder with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
108 passed
```

@@hide Show the challenge solution
@@code solution/gateway.py#rate

- **The window counts requests and not time.** With little traffic, 20 results can be hours old. A service with few calls needs a window in minutes.
- **A late result can also come from a request that began before the breaker opened.** It is treated like a test. For our numbers this is harmless. With hundreds of requests at once, give each request a number and ignore old ones.
@@end

@@hide Show the full `gateway.py`
@@code solution/gateway.py
@@end

@@hide Show the full `spend.py`
@@code solution/spend.py
@@end

@@hide Show the full `local_model.py`
@@code solution/local_model.py
@@end

@@hide Show the full `first_call.py`
@@code solution/first_call.py
@@end

@@hide Show the full `agent.py`
@@code solution/agent.py
@@end

@@hide Show the full `app.py`
@@code solution/app.py
@@end

@@hide Show the full `worker.py`
@@code solution/worker.py
@@end

@@hide Show `drill.py`, `outage.py` and `mock_ollama.py`
@@code solution/drill.py
@@code solution/outage.py
@@code solution/mock_ollama.py
@@end

@@hide Show the new tests
@@code tests/test_breaker.py
@@code tests/test_route.py
@@code tests/test_spend.py
@@code tests/test_local_model.py
@@code tests/test_visible.py
@@code tests/test_wired.py
@@code tests/test_rate_breaker.py
@@end

## Common mistakes {#mistakes}

### Fall back for every exception

```python title="Wrong"
try:
    return await ask(SONNET, body)
except Exception:
    return await ask(OPUS, body)
```

A `400` gets a second `400`, or worse: the dearer model accepts it, and nobody repairs the request. A typing error in your own code is hidden as well.

```python title="Right"
except EXPECTED as e:
    if not trouble and not temporary(e):
        raise
```

### Treat every 429 the same

```python title="Wrong"
return e.status_code == 429 or e.status_code >= 500
```

A spend cap also has the status `429`. It holds for all models until the next month.

```python title="Right"
if isinstance(e, SPENT):
    return False
```

### Fall back without a trace

```python title="Wrong"
answer = await ask(OPUS, body)
return answer
```

```python title="Right"
log.warning("gateway fallback to=%s because=%s", model, trouble)
note({"resolvedesk.fallback": "; ".join(trouble)})
return answer, row
```

Without the note, cost and quality change, and nobody knows since when.

### Let everybody test after the pause

```python title="Wrong"
return clock() >= self.open_until
```

After the pause, this is true for all waiting requests at the same moment.

```python title="Right"
self.open_until = self.clock() + self.cooldown  # this request is the test
return True
```

### Check the budget and write it down later

```python title="Wrong"
if spent_today(tenant) < limit:
    msg = await call()
    add(tenant, cost(msg))
```

While the first call is running, 49 others see the old sum.

```python title="Right"
row = spend.reserve(db, tenant, model, most(model, body), limit)
msg = await call()
spend.settle(db, row, cost(msg.model, msg.usage))
```

### Decide about data during the outage

```python title="Wrong"
providers = ["claude", "ollama", "whoever-answers"]
```

```python title="Right"
if provider_of(model) not in tenant.approved:
    trouble.append(f"{model}: not approved")
    continue
```

The list of approved providers comes from the contract. It is the same on a good day and on a bad one.

## Interview questions {#interview}

Answer aloud first, in about 60 seconds. Then compare.

@@interview

## Quiz {#quiz}

@@quiz

## One-page summary {#summary}

### Key rules

1. Fall back only if another model could do better: `429` for the rate, `5xx`, no connection, no answer.
2. A spend cap has the status `429` too. Another Claude model does not help.
3. A `429` says nothing bad about the model. It does not count for the breaker.
4. After the pause, one request tests the model. The others keep waiting.
5. One breaker for each model.
6. Each fallback goes into the log and the trace, with the reason.
7. The cost belongs to the model in the answer.
8. A tool loop stays with its model. A stream is never started again after its first word.
9. A broken fallback must not hide that the first failure is temporary.
10. Reserve the most that a call can cost, in one statement. Settle it afterwards.
11. After a timeout, the reservation stays.
12. The contract decides which provider may see the data. If nobody is left, the work waits.
13. Test the fallback every week, before you need it.

### Decision table

| Situation | Do this |
|---|---|
| `529`, `500`, `504`, no connection | Next model, and count it for the breaker |
| `429`, rate limit | Next model, and do not count it |
| `429`, spend cap. Or `400`, `401`, `403` | Stop. A person looks |
| Refusal with status `200` | Not an outage. A person looks |
| Failure in the middle of a tool loop | End the loop, try the job again later |
| Stream breaks after the first word | Tell the reader. Do not start again |
| All approved models are down | Leave the job in the queue. For a waiting person: "busy" |
| Second provider lacks a feature | Refuse before you send, and go on |
| Limit for today is reached | Send nothing, tell a person |
| One app, one or two providers | Your own small gateway |
| Many teams, many providers, own keys for each team | A product or a central service |

### Commands

| Task | Command |
|---|---|
| Take a model down in the mock | `python mock_claude.py down claude-sonnet-5-6` |
| Bring all models back | `python mock_claude.py down` |
| Plan single failures | `python mock_claude.py next 529 529 400` |
| Start the mock of Ollama | `python -m uvicorn mock_ollama:app --port 9005` |
| Watch an outage | `python outage.py 24 --cooldown 3` |
| What was spent today? | `python spend.py` |
| Test every model of the route | `python drill.py` |
| Work for another shop | `TENANT=second_shop` as a setting |
| See the model in a trace | `python show_trace.py evt_ticket_901` |

## Project step: ResolveDesk behind the gateway {#project}

### Put the files together

1. Copy these files from `starter/` into your `resolvedesk` folder. They replace existing ones: `agent.py`, `app.py`, `case_tools.py`, `first_call.py`, `legacy_tools.py`, `mock_claude.py`, `order_tools.py`, `receipt.py`, `refund_job.py`, `refund_tools.py`, `repair.py`, `show_trace.py`, `triage.py`, `warehouse.py` and `worker.py`. The new `worker.py` uses `gentle` from the challenge of I8. That is why `warehouse.py` is in the list, with this function inside.
2. Copy the new files: `gateway.py`, `spend.py`, `tenants.py`, `local_model.py`, `mock_ollama.py`, `outage.py` and `drill.py`. If you have a `gateway.py` from the course starter, the new one replaces it. The old `providers.py` is no longer needed. `local_model.py` does its work.
3. Copy all files from `tests/` into `resolvedesk/tests_f3`.
4. Some expectations in older tests no longer hold. For example, one test expected that the app gives up after three `529`, and now Opus answers. Run the small program that updates them. It changes six files and tells you which:

@@shell
python tests_f3/update_old_tests.py tests_f3
python -m pytest -q
@@windows
python tests_f3/update_old_tests.py tests_f3
python -m pytest -q
@@end

The expected last line is `981 passed, 9 skipped`. With the challenge of this module, it is `988 passed, 8 skipped`. The challenges of I4, I5, I6 and I7 add 9, 16, 6 and 9 more.

What changed compared with the course starter:

| Old | New | Why |
|---|---|---|
| Every `429` was temporary | A spend cap stops at once | It is true for all models until next month |
| After the pause, all requests passed | One test request | A model that recovers should not be flooded |
| A rate limit counted as a failure | It does not | The model is healthy |
| The last error was raised | The first temporary one | An outage stays an outage for the queue |
| Three attempts of the SDK for each model | Two, and 40 seconds | Two models fit into the 90 seconds of the app |
| `complete_with_fallback` returned text only | A `Message` with `stop_reason`, usage and model | Callers can see a cut-off answer |
| Two prices, for the two models | All prices checked at the start | No `KeyError` in the middle of an outage |
| No limit for spending | Reservation for each tenant and day | The bill is not the first alarm |
| Ollama without `format`, context size and `done_reason` | All three, and no cloud models | Cut prompts and prose looked like answers |

### Run it with all parts

You need the terminals from the project step of I8, and one more for the mock of Ollama on port 9005. Add `OLLAMA_URL=http://127.0.0.1:9005` to the settings of the app and the worker. Start both in the same folder, so that they share `spend.db`. All commands below run in the terminal of the shop, which also needs `ANTHROPIC_BASE_URL`, `TRACE_DIR=traces` and, for the last command, the login `resolvedesk-refunds`.

First, Sonnet is down:

@@shell
python mock_claude.py down claude-sonnet-5-6
python shop.py send ticket_901 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
python shop.py poll evt_ticket_901
python show_trace.py evt_ticket_901
@@windows
python mock_claude.py down claude-sonnet-5-6
python shop.py send ticket_901 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"
python shop.py poll evt_ticket_901
python show_trace.py evt_ticket_901
@@end

```text title="Expected in the trace, shortened"
process ticket  [worker] attempt=1 job=done
  ask triage  [worker] model=claude-opus-5-6 instead_of=claude-sonnet-5-6: 529 cost=$0.004088
  invoke_agent support  [worker] stop=end_turn
    ask support  [worker] model=claude-opus-5-6 instead_of=claude-sonnet-5-6: 529 cost=$0.009080
    execute_tool get_stock  [worker]
    execute_tool get_payment  [worker] order=ord_0001
    ask support  [worker] model=claude-opus-5-6 cost=$0.003861
```

The last call has no `instead_of`. The loop began with Opus and asked for it directly.

Now both models are down, and a customer wants a refund. `demo_shop` has approved only Claude:

@@shell
python mock_claude.py down claude-sonnet-5-6 claude-opus-5-6
python shop.py send ticket_902 "Please refund INR 100 for ord_0021."
python jobs.py
@@windows
python mock_claude.py down claude-sonnet-5-6 claude-opus-5-6
python shop.py send ticket_902 "Please refund INR 100 for ord_0021."
python jobs.py
@@end

```text title="Expected, a few seconds later"
ticket    done        1
ticket    queued      1   oldest 4 s
callback  done        1
```

The ticket waits, and nothing is lost. Bring the models back:

@@shell
python mock_claude.py down
python shop.py poll evt_ticket_902
python refund_job.py show ord_0021
@@windows
python mock_claude.py down
python shop.py poll evt_ticket_902
python refund_job.py show ord_0021
@@end

```text title="Expected, the important parts"
"answer": "INR 100 for order ord_0021 has been refunded."
refunded in total: INR 100
```

If you already refunded this order in I8, take another order or a new database. The worker tries a job five times with growing pauses, about 15 minutes in total. After a longer outage, the jobs are `dead`, and `python jobs.py retry all` brings them back.

### Done when

@@checklist
Triage works while Sonnet is down, and the log and the trace name Opus and the reason
A 400 and a spend cap are never sent to a second model
After five failures, tickets no longer wait for the sick model, and one test request finds out when it is well
The cost in the log, the trace and the ledger is the one of the model that answered
The limit for the day is checked before the call, and at the limit no request leaves the program
With Claude unreachable, second_shop gets an answer from Ollama, and a job of demo_shop waits in the queue
No request of demo_shop ever reaches the mock of Ollama
You can explain why max_retries is 1 and not 0 or 2
python drill.py runs without FAILED
python -m pytest -q passes inside resolvedesk
@@end

**Next:** E2 is about security. A ticket can contain orders for the model, and a tool result can too. You will attack ResolveDesk yourself and then close the gaps.
