## Overview {#overview}

ResolveDesk can answer questions, read receipts and pay small refunds. All of that was tested with one customer at a time. In this module, sixty customers come in the same second, the Orders API breaks, and Claude says `429`. You give ResolveDesk three limits of its own: how many requests it works on, how long one request may take, and how many calls one request may cause.

| | |
|---|---|
| **You will be able to** | Calculate what retries in several layers do to a system that is down. Give each request one deadline. Say no quickly when you are full. State the largest number of calls one request can cause. Tell the kinds of `429` apart and choose the right answer to each. |
| **Before you start** | Modules F1 to F6, I1 and I2. You need the Orders API and its login (F1, F2), the app (F5) and the tool loop (I1). |
| **Time** | About 6 hours: 2 hours for the lessons, 2 hours for the lab, 1 hour for the challenge, 1 hour for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against mocks. One optional step sends one small request to the real Claude API. |
| **ResolveDesk milestone** | ResolveDesk stays useful under too much load, and no request can run for longer than 90 seconds or cause more than 40 calls. |

Words used throughout:

- **Upstream:** a system that your program calls. For ResolveDesk: the Claude API and the Orders API.
- **Deadline:** the moment at which one whole request must be over. A timeout limits a single attempt.
- **Load shedding:** refusing some requests at once, so that the others get a good answer.
- **p50 and p95:** half of all requests are faster than p50, and 95 percent are not slower than p95.
- **RPM, ITPM, OTPM:** requests, input tokens and output tokens per minute.
- **Token bucket:** a way to limit speed. A bucket fills up at a constant rate, and each request takes something out.

## The problem {#problem}

This is an invented incident. You will reproduce its parts in the lab.

On Monday at 9:00, a delivery company loses a truck, and hundreds of customers ask ResolveDesk where their orders are. The Orders API gets slow and starts to answer `503`. Now all the good intentions work against each other. The Orders client tries four times. The web page of the shop tries three times. Customers press the button again. The Orders API gets twelve requests for each question, and it was already too weak for one.

ResolveDesk accepts everything. Each request waits behind the earlier ones. After a few minutes, each one starts so late that the customer has left before the answer is ready. All places are busy, Claude is paid, and nobody gets an answer.

At 9:40, the truck is found and the Orders API is healthy. ResolveDesk is still down, because it works through a queue of people who have gone home.

| What happened | Missing idea | Lesson |
|---|---|---|
| Twelve requests for one question | Retries in one layer only | 1 |
| Requests ran for minutes | One deadline around everything | 2 |
| The queue grew without end | A gate that says no | 3 |
| Claude's `429` was treated like any other error | Which limit was it? | 4 |
| Nobody could say how many calls a question costs | An allowance for each request | 5 |

## Lesson 1. Retries multiply {#lesson-1}

### The idea

A retry is a bet: "This failure was bad luck, and the next attempt will be better." For rare failures, the bet is good. Assume that 30 percent of all calls fail, and that each layer tries three times:

| Layers that retry | A request works in the end | Calls on average | Calls at most |
|---|---|---|---|
| 1 | 97.3% | 1.39 | 3 |
| 2 | 99.998% | 1.43 | 9 |
| 3 | almost 100% | 1.43 | 27 |

The first line comes from `1 - 0.3 × 0.3 × 0.3`. From this table, more layers look like a gift. They add safety and cost almost nothing.

The table has a hidden condition: the failures are independent of each other, like throws of a die. **In an outage, they are not.** The server is down, so each attempt fails. Now the last column is the only one that counts. Three layers send 27 calls for each question, to a server that is failing because it has too much to do.

Google's book on reliability describes a case with [4 attempts in each of 3 layers, which makes 64](https://sre.google/sre-book/addressing-cascading-failures/). AWS calculates [243 times the load](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) for five layers with three tries. Both give the same advice: retry at one point.

**Think of a crowded shop with one cashier.** If a customer sends three friends to stand in the queue as well, and each friend brings three more, nobody is served faster. The queue is only longer.

### Step by step

1. List all layers between the user and the last system: browser, load balancer, your endpoint, your client, the SDK.
2. For each upstream system, choose the layer that retries. The best one is close to the call. It knows whether a repeat is safe, and what `Retry-After` said.
3. Turn retries off in all other layers, or do not write them.
4. Tell your own caller whether a repeat makes sense. Our `Problem` has the field `retry` for this.

```mermaid
sequenceDiagram
  participant U as Browser
  participant E as Your endpoint
  participant C as Your client
  participant O as Orders API
  U->>E: one request
  E->>C: one call
  C->>O: GET, attempt 1
  O-->>C: 503
  C->>O: GET, attempt 2, after a pause
  O-->>C: 200
  C-->>E: the order
  E-->>U: the answer. Only one layer has repeated
```

### Worked example

This is a measurement from the lab: 100 lookups, 20 at the same time. The client tries up to four times. In the second line, a second layer tries everything three times.

| Orders API | Layers | Worked | p95 of these | Requests sent |
|---|---|---|---|---|
| 60% fail | 1 | 89 | 5.2 s | 231 |
| 60% fail | 2 | 100 | 8.4 s | 263 |
| Down | 1 | 0 | | 400 |
| Down | 2 | 0 | | **1,200** |

The second layer helps in the second line. In the last line, it triples the traffic and helps nobody.

### Where ResolveDesk retries

| Call to | Who retries | Attempts |
|---|---|---|
| Claude | The SDK | 3 ([two retries](https://platform.claude.com/docs/en/api/errors#retries) after connection errors, timeouts, `408`, `409`, `429` and `5xx`) |
| Orders API | `CRMClient` from I2 | 4 |
| Login server | `TokenCache` from F2 | 3, shared by all requests |
| Everything else | Nobody | 1 |

The loop in `agent.py` does not repeat a failed call. But Claude can ask for the same tool again, and that is a kind of retry too. The limit `same_call=2` from I1 stops it. Lesson 5 adds a limit that covers everything.

### Check yourself

@@hide The Orders API is down, and one lookup takes 5 seconds until it gives up. Why not simply retry less?
Fewer attempts also repair less on a normal day. Four attempts turn 30 percent failures into less than 1 percent. The challenge shows a better way: retry as before while failures are rare, and stop when almost everything fails.
@@end

@@hide A colleague puts a retry decorator around `answer_question` in `app.py`. What is the new maximum for one lookup?
With three attempts, it is 3 × 4 = 12 requests to the Orders API and 3 × 3 = 9 for each call to Claude. All tokens are paid again too, because the whole conversation starts from the beginning.
@@end

## Lesson 2. One deadline around everything {#lesson-2}

### The idea

`AsyncAnthropic(timeout=60, max_retries=2)` looks like a promise: "This takes at most 60 seconds." It is not. The timeout applies to **each attempt**. Three attempts of 60 seconds, and the pauses between them, take more than three minutes. The default of the SDK is [10 minutes](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python#timeouts) for one attempt.

`Retry-After` is even more surprising. The SDK [waits as long as the header says](https://platform.claude.com/docs/en/api/errors#retries). If it says 600, your program sleeps for ten minutes, and no timeout is running, because no request is running.

The answer is a deadline: one moment for the whole request, set when it arrives. It includes waiting in the queue, all calls, all pauses and all tools.

**Think of catching a train.** "At most ten minutes for breakfast, at most ten for the shower" does not help if you do each of them twice. "I leave at 8:15" does.

### Step by step

1. Decide how long a caller will wait. Our web page gives up after about 90 seconds, so `REQUEST_SECONDS = 90`.
2. Start the clock before the queue. A customer does not care why it takes so long.
3. Put [`asyncio.timeout()`](https://docs.python.org/3/library/asyncio-task.html#asyncio.timeout) around everything. When the time is up, it cancels the task, and with it the running request or the sleeping SDK.
4. Give inner limits smaller numbers. The tool loop has 60 seconds, one tool has 15, and one request to the Orders API has 5.
5. Catch `TimeoutError` outside the block. Inside, it does not exist yet.

```mermaid
flowchart TD
  A["The request arrives. Start the clock: 90 seconds"] --> B["Wait in the queue"]
  B --> C["Work, with smaller inner limits"]
  C --> D{"Ready in time?"}
  D -->|yes| E["Send the answer"]
  D -->|no| X["Cancel the task and everything it runs"]
  X --> Y["Catch TimeoutError outside the block"]
```

### Worked example

Claude answers `429` three times, each time with `Retry-After: 1`. The deadline is 0.8 seconds for the test:

```text title="What happens"
0.0 s  request 1 to Claude: 429, retry-after 1
0.0 s  the SDK sleeps
0.8 s  the deadline cancels the sleeping SDK
0.8 s  our caller gets 504 {"code": "timeout", "retry": true}
```

Claude saw one request. Without the deadline, it would have been three.

### A stream needs more care

A stream can also run too long, but there is a trap. While the stream is open, our function is stopped at a `yield`, and the web server is at work. A timeout block that is still open at a `yield` would cancel the wrong work: `asyncio.timeout()` cancels the task that **entered** the block. So we never keep the block open over a `yield`. We save the deadline as a moment, and open a short block around each wait:

```python title="The pattern"
while True:
    async with asyncio.timeout_at(deadline):
        piece = await anext(pieces)
    yield piece
```

If the time runs out in the middle of a stream, the `200` is already gone. The caller gets the `error` event from F5, with the code `timeout`.

### In production

- Pass the remaining time on if the next system understands it. Google's book describes this as [deadline propagation](https://sre.google/sre-book/addressing-cascading-failures/). The Claude API has no such field, so we close the connection.
- A cancelled request may still have been worked on, and it may be on the bill. For a request that writes, "cancelled" means "unknown", as in I2.
- Never catch `asyncio.CancelledError` and continue. The timeout asks only once, and your task would run on.

### Check yourself

@@hide The SDK has a timeout of 60 seconds and two retries. The deadline is 90 seconds. Can the third attempt ever run?
Yes, if the first ones fail quickly, for example with `529`. If the first attempt hangs for 60 seconds, the second one gets less than 30, and there is no third. That is what you want.
@@end

@@hide Why is the deadline not simply set in the web page?
The page can stop waiting, but it cannot stop your server. Without its own deadline, ResolveDesk would go on working and paying for somebody who has left.
@@end

## Lesson 3. Say no early {#lesson-3}

### The idea

ResolveDesk can work on some number of requests at the same time. If more arrive, there are only three possibilities: work on all at once, let them wait, or refuse.

**All at once** hits the limits of the systems behind you. In the lab, 60 questions arrive together, and Claude allows 10 requests per second. The old app sends everything, and only 23 customers get an answer.

**Waiting** is good for a short peak. As a permanent answer, it is a trap. If ten requests arrive each second and five can be finished, the queue grows by five per second, forever. After three minutes, the first in the queue has waited for almost 90 seconds.

**Refusing** feels like failure. But a customer who hears "please try again in ten seconds" after 10 milliseconds is better off than one who hears the same after 90 seconds. And the place goes to somebody who can still be helped.

So the gate has two numbers: places at work, and places to wait. Everybody else gets [`503` with `Retry-After`](https://www.rfc-editor.org/rfc/rfc9110#section-15.6.4) at once.

**Think of a restaurant.** There are 20 tables and a bench for 20 people. When the bench is full, the waiter says so at the door. A bad restaurant lets everybody in, and at midnight all of them are still hungry.

### Step by step

1. Find the number of places at work. It follows from the tightest limit behind you (see the example).
2. Choose the bench: how long may somebody wait and still be happy? With 20 places at work and 4 seconds each, 20 waiting people are gone after 4 seconds.
3. Count people at work and people waiting together. If all places are taken, refuse before anything else happens.
4. Take a place with [`asyncio.Semaphore`](https://docs.python.org/3/library/asyncio-sync.html#semaphore). It lets a fixed number in, and the others wait.
5. Give the place back in every case: after an answer, after an error, after a cancelled wait, and when the reader of a stream leaves.

### Worked example: how many places?

Two questions to ask: how many requests are at work, and what do they use?

```text title="From places to tokens"
20 places / 4 seconds per question     = 5 questions per second = 300 per minute
300 questions x 2 calls to Claude      =     600 requests per minute
300 questions x 1,800 input tokens     = 540,000 input tokens per minute
300 questions x 230 output tokens      =  69,000 output tokens per minute
```

The first line is Little's law: places = arrivals per second × seconds per request. Compare the rest with [your limits](https://platform.claude.com/docs/en/api/rate-limits). In December 2026, the Start tier allows 4,000 requests, 2,000,000 input tokens and 400,000 output tokens per minute for Claude Sonnet 5.6. One process with 20 places is far below that. Seven processes would use 3,780,000 input tokens and be over it, although each of them is polite.

### Interactive: the queue that never ends

20 places at work, 4 seconds for each request, a deadline of 90 seconds. Choose how many requests arrive, and press the button until something happens. Start with the queue without a limit.

@@diagram queue

Look at the end of the first story. All 20 places are busy, 600 people per minute get nothing, and 600 calls to Claude are paid for each minute. The queue does not get better by itself, because everybody who starts has already waited too long. With "6, slightly too many", it takes nine minutes to reach the same state. That is why this failure so often appears long after its cause.

### In production

- **The gate counts for one process.** With four workers, you have 80 places. A limit for all processes needs a shared store such as Redis, or a gateway in front.
- **A fair gate needs more.** Ours serves first come, first served. One customer with a script can fill the bench. E3 adds limits for each tenant.
- **Urgent work first.** Give the nightly job its own small gate, so that it can never take the places of people. Move it to the [Message Batches API](https://platform.claude.com/docs/en/build-with-claude/batch-processing) if it can wait for hours. It has its own limits.
- **Watch the 503s.** A few per day are healthy. If they stay, you need more capacity or less work, and no queue length will change that.

### Check yourself

@@hide Why is the place in the queue counted before the semaphore, and not read from the semaphore?
A semaphore knows how many may enter. It does not tell you, through its public methods, how many are waiting. Our counter includes both groups, and it changes without an `await` in between, so two tasks cannot take the last place together.
@@end

@@hide Your manager wants a queue of 10,000 places, "so that we never lose a customer". What do you answer?
We would lose them later and pay for it. With 5 answers per second, number 10,000 waits for more than half an hour, and the deadline is 90 seconds. For work that can wait, such as emails, a stored queue is right. That is I4.
@@end

## Lesson 4. Which limit was it? {#lesson-4}

### The idea

The Claude API limits speed with a [token bucket](https://platform.claude.com/docs/en/api/rate-limits#about-rate-limits). The bucket fills up all the time. It is not reset at the start of a minute. A limit of 60 requests per minute can also be enforced as one request per second, so a short burst can fail although the minute is almost empty.

There are three buckets for each group of models: requests (RPM), input tokens (ITPM) and output tokens (OTPM). One empty bucket is enough for a `429`. But a `429` can also mean other things, and the right answer is different each time:

| What it is | How to recognise it | What helps |
|---|---|---|
| Rate limit | The header `anthropic-ratelimit-...-remaining` of one bucket is `0` | Wait as long as `Retry-After` says |
| [Ramp limit](https://platform.claude.com/docs/en/api/rate-limits#ramp-limits): your use grew too fast | `error_code` is `ramp_limit_exceeded` | Hold the traffic, then raise it step by step |
| Monthly spend cap of your tier | `error_code` is `enforced_spend_limit_reached`, no `Retry-After` | A person: a higher tier, or the next month |
| Too many new JSON schemas | `error_code` is `schema_compilation_rate_limit_exceeded` | Fewer different schemas |

**Two neighbours look similar.** A `529` means that the API is [overloaded by all its users](https://platform.claude.com/docs/en/api/errors). It is not about you, and a higher limit does not help. And a spend limit that you have set yourself, lower than the cap of your tier, comes as a [`400`](https://platform.claude.com/docs/en/api/rate-limits#setting-your-own-spend-limit), not as a `429`.

**Think of a parking garage.** "Full, wait for the next car to leave" is a rate limit. "Not so many through the gate at once" is the ramp limit. "Your parking card is empty" is the spend cap. Waiting in front of the gate cures only the first two.

### Step by step

1. Let the SDK retry a short `429`. It reads `Retry-After` for you.
2. If `Retry-After` is longer than a person can wait, give up at once. Do not hold a place at the gate for it.
3. Write the name of the limit into the log. "429" alone does not tell anybody what to change.
4. For a spend cap, tell the caller `retry: false`, and wake up a person.
5. Change what the name points to:

```mermaid
flowchart TD
  A["429 arrives"] --> B{"The monthly spend cap?"}
  B -->|no| C{"Is Retry-After short?"}
  B -->|yes| X["retry: false, and wake up a person"]
  C -->|yes| D["The SDK waits and repeats"]
  C -->|no| Y["Give up at once"]
  D --> E["Log which limit it was"]
  Y --> E
```

| Empty bucket | First steps |
|---|---|
| RPM | Fewer turns and fewer calls, a lower number of places |
| ITPM | [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), shorter history, smaller tool results |
| OTPM | Shorter answers, lower effort |
| Ramp | Start jobs slowly, spread them evenly |

Caching helps twice. For the default limits, [tokens read from the cache do not count](https://platform.claude.com/docs/en/api/rate-limits#cache-aware-itpm) towards ITPM. Anthropic's example: with a limit of 2,000,000 and 80 percent read from the cache, 10,000,000 tokens per minute can go through. I5 builds this.

### Worked example

Three planned failures in the lab, and what the log says:

```text title="The app terminal"
claude failed error=RampLimitExceededError status=429 limit=ramp request_id=req_mock_0003 seconds=2.0
claude failed error=RateLimitError status=429 limit=input-tokens request_id=req_mock_0006 seconds=2.0
claude failed error=EnforcedSpendLimitReachedError status=429 limit=spend request_id=req_mock_0009 seconds=1.4
```

The third line took 1.4 seconds, because the SDK repeats a spend cap twice. That is useless, but it only costs a second.

### In production

- `max_tokens` does not count towards OTPM. Only [generated tokens](https://platform.claude.com/docs/en/api/rate-limits#rate-limits) do. Keep a generous limit, and make the answers shorter with the prompt.
- Limits belong to the **organization**, and models in the same row of the table share them. A test script of a colleague can use up your limit. You can set [lower limits for a workspace](https://platform.claude.com/docs/en/api/rate-limits#setting-lower-limits-for-workspaces), so that tests cannot starve production.
- Read the headers of successful answers too. If `remaining` is often close to 0, you know it before the first `429`.
- Falling back to another model after a `529` can be right. The other model has its own ramp limit, so do not move all traffic at once. The gateway in a later module does this.

### Check yourself

@@hide You get 429 at 40 percent of your ITPM and RPM. What are two possible reasons?
A burst, because the bucket is refilled continuously and does not wait for the end of the minute. Or the ramp limit, because your use has grown faster than allowed. Or OTPM, which the question did not mention. The error code and the headers decide.
@@end

@@hide Why does our code not match the text of the error message?
Texts are written for people and can change. The documentation gives `error.details.error_code` for this purpose, and the SDK has a class for each code.
@@end

## Lesson 5. An allowance for each request {#lesson-5}

### The idea

Try to answer this question for `/v1/ask`: how many calls to other systems can one question cause, at most?

Claude can take 8 turns, and the SDK tries each one 3 times. That makes 24. Then the tools: each lookup has 4 attempts. How many lookups are there? As many as Claude asks for in one turn. **There is no number.** A customer who lists 12 orders on a bad day causes 48 requests to the Orders API.

You could add a limit in each place and multiply. The result is a large number that nobody understands. It is easier to count at the end of the line, where the calls leave the house. Each request gets an allowance of 40 calls. Each attempt takes one. When it is used up, the next attempt raises an exception, whoever wanted to make it.

**Think of a prepaid phone card.** You do not need rules for how long each call may be. When the card is empty, there are no more calls.

### Step by step

1. Create an `Allowance(40)` when a request arrives.
2. Put it where all code of this request can find it, without a new parameter in each function. Python has [`ContextVar`](https://docs.python.org/3/library/contextvars.html) for this. Tasks that you start, for example with `gather`, get a copy of the context. The copy points to the **same** allowance.
3. Count at the last place before the network. For Claude, that is a [middleware of the SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/middleware), which runs once for each attempt. For `httpx`, it is an event hook.
4. If nothing is left, raise an exception that nobody repeats.
5. Tell the caller that a person has to look: `needs_person`, and not `busy`. The same question would probably end the same way.

```mermaid
flowchart TD
  A["A request arrives. Create an Allowance(40)"] --> B["Code wants to call Claude or an API"]
  B --> C{"Is something left?"}
  C -->|yes| D["Take one, then send"]
  C -->|no| X["Raise an error that nobody repeats"]
  X --> Y["Tell the caller: needs_person"]
  D --> E["The request ends, and so does its allowance"]
```

### Worked example

The question names 12 orders, and the Orders API is down:

```text title="Without a limit"
agent stop=end_turn turns=2 calls=12 failed=12 unsure=0 cost=$0.010422
resolvedesk calls=48
```

```text title="With the allowance"
tool failed name=get_order cause=OverAllowance('40 calls are used up')
agent stop=error turns=1 calls=12 failed=12 unsure=0 cost=$0.003690
resolvedesk calls=40
resolvedesk failed code=needs_person cause=OverAllowance
```

Now you can answer the question from the start with one number, and it is written in one line of code.

### What the number does not include

The login at the Orders API uses its own HTTP client, which has no hook. A login is shared by all requests and happens about once in a few minutes. It has its own limit of three attempts and a pause of 5 seconds after a failure (F2). So the exact sentence is: "One request causes at most 40 calls, plus at most a shared login." An exact sentence with an exception is worth more than a round one that is wrong.

### In production

- Choose the number from real data. A normal question needs 3 calls. Log `calls=` for a week, and take a value well above the highest normal one.
- The money limit from I1 stays. 40 calls can be cheap or expensive.
- An allowance protects others from one strange request. The gate protects you from many normal ones. You need both. At most 40 requests are inside, so at most 40 × 40 = 1,600 calls can follow from them, spread over 90 seconds.

### Check yourself

@@hide Why does the middleware not simply return an error response such as 429?
The SDK would repeat it, or our app would tell the caller "busy, try again". An exception of our own is not repeated, and `classify` can give it the right meaning.
@@end

@@hide Two customers ask at the same time. Can one use up the allowance of the other?
No. The web server handles each request in its own task with its own context. `allowance.set()` in one is invisible in the other. A test starts two at the same time and checks it.
@@end

## Code walkthrough {#code}

The path of one request: `door` in `app.py` starts the clock, asks the gate and gives out the allowance. `reliability.py` holds the three limits. The rest of ResolveDesk does not know about them.

### The gate

@@code solution/reliability.py#gate

- `inside` counts everybody, at work or waiting. The check and the increase have no `await` between them, so no other task can run in the middle.
- `except BaseException` is needed because a cancelled wait raises `CancelledError`, and that is not an `Exception`.
- **What breaks if you change it:** remove that `except` block, and each request that reaches its deadline while waiting leaves a ghost. After 20 ghosts, the bench is gone. After 40, the app refuses everybody, with nobody inside. This is Failure 3 below.

### The allowance

@@code solution/reliability.py#allowance

- `OverAllowance` is not a subclass of an HTTP error. Neither `CRMClient` nor the SDK repeats it.
- Programs that set no allowance, such as `refund_job.py`, are not limited.

### In front of each attempt to Claude

@@code solution/reliability.py#middleware

- `take_one()` stands before `call_next`. An attempt that is not allowed never leaves the house.
- The SDK obeys the header [`x-should-retry`](https://platform.claude.com/docs/en/api/errors#retries). We set it to `false` if the wait would be too long, and the caller gets the normal `RateLimitError` at once.
- `Retry-After` may also be a date. The SDK can read dates and we do not, so a long wait in this form is stopped by the deadline only.
- **What breaks:** without this block, one `retry-after: 60` holds a place at the gate for a minute.

### The name of the limit

@@code solution/reliability.py#which

- The specific classes come first. All of them are subclasses of `RateLimitError`.
- More than one bucket can be empty. Then the log shows both names.

### The door

@@code solution/app.py#numbers
@@code solution/app.py#door

- The order in the `async with` line matters. The clock starts first, and the gate is inside it.
- `finally` writes the number of used calls for successful requests too. This is the data for choosing `MAX_CALLS`.
- **What breaks:** change the order, and the time in the queue is free. In the lab, customers then wait for 20 seconds with a "limit" of 10.

@@code solution/app.py#lifespan

- The middleware and the hook are added in one place. A new endpoint cannot forget to count. It can forget the door, so look for it in each review.

### The stream

@@code solution/app.py#reply

- `claude_stream` runs before the `200`. A full gate or a slow start still gets a real `503` or `504`.
- [`AsyncExitStack`](https://docs.python.org/3/library/contextlib.html#contextlib.AsyncExitStack) keeps the place and the stream open after the timeout block is left. Both are closed when the last word has been sent, or when the reader leaves.
- In `until`, the `yield` is outside the block, as in lesson 2.
- **What breaks:** give the place back as soon as the stream has started, and the gate counts only the first half second of each reply. Hundreds of streams could run at once.

## Guided lab {#lab}

You will fill in the `TODO` lines in two files in `starter/`: `reliability.py` and `app.py`. First you measure how bad things are.

### Step 1. Set up and measure

Unzip `I3_code.zip` and open a terminal in the `I3_code` folder.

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

```text title="Expected last line, after about 45 seconds"
32 failed, 10 passed, 1 skipped
```

You need **four terminals**, all in `I3_code/starter` with the environment activated. Start with the **orders terminal**. Create the login, and let 60 percent of all requests fail:

@@shell
cd starter
python orders_auth.py add resolvedesk orders:read
export ORDERS_FAIL_RATE=0.6 ORDERS_SLOW_RATE=0
python -m uvicorn orders_api:app --port 9001
@@windows
cd starter
python orders_auth.py add resolvedesk orders:read
$env:ORDERS_FAIL_RATE="0.6"
$env:ORDERS_SLOW_RATE="0"
python -m uvicorn orders_api:app --port 9001
@@end

```text title="Expected (your secret differs)"
ORDERS_CLIENT_ID=resolvedesk
ORDERS_CLIENT_SECRET=<43 random characters>
Copy the secret now. Only its hash was saved.
```

Prepare two more, the **app terminal** and the **client terminal**. Go to `I3_code/starter` in both, and put your own secret into the last line:

@@shell
source ../.venv/bin/activate
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
export RESOLVEDESK_KEY=dev-key
export ORDERS_CLIENT_ID=resolvedesk
export ORDERS_CLIENT_SECRET=...
@@windows
..\.venv\Scripts\Activate.ps1
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
$env:RESOLVEDESK_KEY="dev-key"
$env:ORDERS_CLIENT_ID="resolvedesk"
$env:ORDERS_CLIENT_SECRET="..."
@@end

If port 9002 or 9003 is taken, choose another one. Change `ANTHROPIC_BASE_URL` for the first, and set `RESOLVEDESK_URL` in the client terminal for the second. Port 9001 is fixed.

**Measure the retries.** In the client terminal, look an order up 100 times. Then do the same with a second layer of retries around the first:

@@shell
python pressure.py orders 100
python pressure.py orders 100 --layers 2
@@windows
python pressure.py orders 100
python pressure.py orders 100 --layers 2
@@end

```text title="Expected (chance plays a part, your numbers differ)"
  failed:   11   p50   4.7 s   p95   5.8 s
      ok:   89   p50   1.2 s   p95   5.2 s
requests sent: 231, per lookup: 2.31

      ok:  100   p50   1.3 s   p95   8.4 s
requests sent: 263, per lookup: 2.63
```

The second layer looks useful. Now stop the Orders API with Ctrl+C and start it again as a server that is down:

@@shell
export ORDERS_FAIL_RATE=1
python -m uvicorn orders_api:app --port 9001
@@windows
$env:ORDERS_FAIL_RATE="1"
python -m uvicorn orders_api:app --port 9001
@@end

Repeat the two commands. The second one takes more than a minute:

```text title="Expected"
  failed:  100   p50   4.8 s   p95   5.8 s
requests sent: 400, per lookup: 4.00

  failed:  100   p50  14.1 s   p95  16.3 s
requests sent: 1200, per lookup: 12.00
```

**Measure the app.** Stop the Orders API again and start it healthy, with `ORDERS_FAIL_RATE` set to `0`. In the fourth terminal, the **mock terminal**, start the mock of Claude. Each answer takes 2 seconds, and more than 10 requests per second get a `429`:

@@shell
source ../.venv/bin/activate
export MOCK_DELAY=2 MOCK_PER_SECOND=10
python -m uvicorn mock_claude:app --port 9002
@@windows
..\.venv\Scripts\Activate.ps1
$env:MOCK_DELAY="2"
$env:MOCK_PER_SECOND="10"
python -m uvicorn mock_claude:app --port 9002
@@end

Start ResolveDesk in the app terminal:

@@shell
python -m uvicorn app:app --port 9003
@@windows
python -m uvicorn app:app --port 9003
@@end

Now 60 customers ask in the same moment. In the client terminal:

@@shell
python pressure.py app 60
@@windows
python pressure.py app 60
@@end

```text title="Expected (your numbers differ a little)"
     200:   23   p50   6.1 s   p95   7.1 s
     503:   37   p50   2.1 s   p95   4.2 s
```

Look at the mock terminal: it has seen about 200 requests, and about 150 of them got a `429`. ResolveDesk has fought against itself.

### Step 2. The gate

Complete `Gate` in `reliability.py`.

@@shell
cd ..
python -m pytest -q tests/test_gate.py
cd starter
@@windows
cd ..
python -m pytest -q tests/test_gate.py
cd starter
@@end

```text title="Expected last line"
6 passed
```

If `test_gate_who_gives_up_waiting_leaves_the_queue` fails, look at what happens to `inside` when `acquire()` is cancelled.

### Step 3. The door

Complete `door`, `claude_stream` and `until` in `app.py`. The endpoints for triage, questions and receipts use `door` already.

@@shell
cd ..
python -m pytest -q tests/test_door.py
cd starter
@@windows
cd ..
python -m pytest -q tests/test_door.py
cd starter
@@end

```text title="Expected last line"
14 passed
```

Restart the app in the app terminal with Ctrl+C and the same command. Then send the 60 customers again:

@@shell
python pressure.py app 60
@@windows
python pressure.py app 60
@@end

```text title="Expected (your numbers differ a little)"
     200:   40   p50   6.1 s   p95   9.2 s
     503:   20   p50   0.0 s   p95   0.0 s
```

You refuse 20 customers, and 40 get an answer, where it was 23 before. Claude has seen about 90 requests, where it was 200. The refused ones know it at once and can come back in ten seconds.

### Step 4. The allowance

First look at the problem. Stop the mock of Claude and start it without the two settings:

@@shell
unset MOCK_DELAY MOCK_PER_SECOND
python -m uvicorn mock_claude:app --port 9002
@@windows
Remove-Item Env:MOCK_DELAY, Env:MOCK_PER_SECOND
python -m uvicorn mock_claude:app --port 9002
@@end

Restart the Orders API with `ORDERS_FAIL_RATE` set to `1`. Then ask about twelve orders in one question:

@@shell
python pressure.py app 1 --question "Where are ord_0001, ord_0021, ord_0041, ord_0061, ord_0081, ord_0101, ord_0121, ord_0141, ord_0161, ord_0181, ord_0201 and ord_0221?"
@@windows
python pressure.py app 1 --question "Where are ord_0001, ord_0021, ord_0041, ord_0061, ord_0081, ord_0101, ord_0121, ord_0141, ord_0161, ord_0181, ord_0201 and ord_0221?"
@@end

```text title="Expected in the app terminal, near the end"
resolvedesk calls=48
```

The two calls to Claude are not in this number yet, because `guard_claude` does not count. Complete `Allowance.take` and `guard_claude` in `reliability.py`.

@@shell
cd ..
python -m pytest -q tests/test_allowance.py -k "not limit"
cd starter
@@windows
cd ..
python -m pytest -q tests/test_allowance.py -k "not limit"
cd starter
@@end

```text title="Expected last line"
13 passed, 9 deselected
```

Restart the app and ask the same question again:

```text title="Expected in the client terminal"
     502:    1   p50   6.1 s   p95   6.1 s
{"type":"error","code":"needs_person","retry":false}
```

```text title="Expected in the app terminal, near the end"
resolvedesk calls=40
resolvedesk failed code=needs_person cause=OverAllowance
```

Now let Claude ask for a pause of 60 seconds:

@@shell
python mock_claude.py next long_wait
python pressure.py app 1
@@windows
python mock_claude.py next long_wait
python pressure.py app 1
@@end

```text title="Expected"
{"planned":["long_wait"]}
     503:    1   p50   0.0 s   p95   0.0 s
{"type":"error","code":"busy","retry":true}
```

### Step 5. The name of the limit

Complete `which_limit` in `reliability.py`, and restart the app. Then plan three kinds of `429`. Each one is planned three times, because the SDK tries three times:

@@shell
python mock_claude.py next ramp_limit ramp_limit ramp_limit
python pressure.py app 1
python mock_claude.py next input_limit input_limit input_limit
python pressure.py app 1
python mock_claude.py next spend_limit spend_limit spend_limit
python pressure.py app 1
@@windows
python mock_claude.py next ramp_limit ramp_limit ramp_limit
python pressure.py app 1
python mock_claude.py next input_limit input_limit input_limit
python pressure.py app 1
python mock_claude.py next spend_limit spend_limit spend_limit
python pressure.py app 1
@@end

```text title="Expected in the app terminal (shortened)"
claude failed error=RampLimitExceededError status=429 limit=ramp ...
claude failed error=RateLimitError status=429 limit=input-tokens ...
claude failed error=EnforcedSpendLimitReachedError status=429 limit=spend ...
```

The client gets `503` with `"retry":true` for the first two, and `500` with `"retry":false` for the third.

### Step 6. Everything together

@@shell
cd ..
python -m pytest -q tests
cd starter
@@windows
cd ..
python -m pytest -q tests
cd starter
@@end

```text title="Expected last line"
42 passed, 1 skipped
```

The skipped file belongs to the challenge.

### Step 7. Optional: your real limits

This step sends one short request to the real Claude API and costs a small fraction of a cent. Use a new terminal in `starter`, without `ANTHROPIC_BASE_URL` and `ANTHROPIC_API_KEY`. The program reads your key from the file `.env`, as in F3:

@@shell
source ../.venv/bin/activate
python limits_now.py
@@windows
..\.venv\Scripts\Activate.ps1
python limits_now.py
@@end

The first line must name `https://api.anthropic.com`. Then you should see the [headers](https://platform.claude.com/docs/en/api/rate-limits#response-headers) with your limits and what is left. Put them into the calculation of lesson 3. The mock does not send these headers with a good answer. **This step was not run for this course.**

## Break it on purpose {#break}

For the first two failures, start the mock of Claude with `MOCK_DELAY` set to `2` and without `MOCK_PER_SECOND`. The Orders API must be healthy (`ORDERS_FAIL_RATE` set to `0`).

### Failure 1. The endless bench

In `app.py`, change two numbers:

```python title="Change for a moment"
REQUEST_SECONDS = 10
RUNNING, WAITING = 20, 10_000
```

Restart the app and run `python pressure.py app 100`.

```text title="Symptom"
     200:   40   p50   4.2 s   p95   8.2 s
     504:   60   p50  10.1 s   p95  10.1 s
```

**Diagnosis:** nobody was refused, and 60 people waited for ten seconds to get nothing. 20 of them had started when the time ran out. Look at the mock terminal: their calls were made for nobody. With `WAITING = 20`, the same 60 people would have known after a few milliseconds.

### Failure 2. The clock behind the gate

Keep the two numbers, and change the order in `door`:

```python title="Change for a moment"
        async with app.state.gate, asyncio.timeout(REQUEST_SECONDS):
```

Restart the app and run `python pressure.py app 100` again.

```text title="Symptom"
     200:  100   p50  12.2 s   p95  20.2 s
```

**Diagnosis:** all requests worked, and that makes this mistake hard to find. But the limit says 10 seconds, and the last ones took 20. The clock started only after the wait. With 1,000 customers, the last one would wait for more than three minutes, and no timeout would ever be reported. Undo all three changes.

### Failure 3. Ghosts on the bench

In `Gate.__aenter__` in `reliability.py`, remove the `try` and the `except` block, and leave only `await self.slots.acquire()`. Then run the tests from the `I3_code` folder with `python -m pytest -q tests`.

**Symptom:** `test_gate_who_gives_up_waiting_leaves_the_queue` fails with `Full`, and so do three tests of the door. **Diagnosis:** a request that is cancelled while it waits never reaches `__aexit__`, because it never got in. Its place stays taken until the next restart. In production, the app would refuse a few more people each day, and a restart would "repair" it. Undo the change.

## Challenge: a budget for retries {#challenge}

Four attempts are right when one request in ten fails. When all fail, they send four times the traffic. Google's services use [a second limit](https://sre.google/sre-book/handling-overload/): each client retries only as long as retries are below 10 percent of its requests. AWS builds the same idea with a [token bucket](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/).

Write `starter/retry_budget.py` with:

```python title="The interface"
class RetryBudget:
    def __init__(self, share: float = 0.1, most: float = 10): ...
    def earn(self) -> None: ...   # CRMClient calls this once for each new request
    def spend(self) -> bool: ...  # CRMClient asks before each retry. False: give up now
```

Rules:

1. In a long outage, retries add about a tenth to the traffic, and not three times as much.
2. A short problem is repaired exactly as before.
3. After an outage, the budget comes back while requests arrive.
4. The budget never grows above `most`, however many good days there were.

`CRMClient(http, retries=RetryBudget())` uses it already. Test with `python -m pytest -q tests/test_challenge.py`. You need `7 passed`. Then measure it with the Orders API down: `python pressure.py orders 100 --budget`.

@@hide Hint 1: where to start
One number is enough: how many retries are allowed right now. Which value should it have when the program starts? Think of rule 2.
@@end

@@hide Hint 2: the two movements
`earn` adds `share`, and `spend` takes away 1. With a share of 0.1, ten new requests pay for one retry.
@@end

@@hide Hint 3: the borders
At the top, `min(most, left + share)`. At the bottom, `spend` returns `False` if less than 1 is left, and then it takes nothing away.
@@end

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the important parts are shown in the [code walkthrough](#code). Check the supplied version from the `I3_code` folder with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
49 passed
```

@@hide Show the full `reliability.py`
@@code solution/reliability.py
@@end

@@hide Show the full `app.py`
@@code solution/app.py
@@end

@@hide Show the supplied `pressure.py`
@@code solution/pressure.py
@@end

@@hide Show the challenge solution
@@code solution/retry_budget.py

```text title="100 lookups while the Orders API is down"
  failed:  100   p50   0.0 s   p95   1.3 s
requests sent: 117, per lookup: 1.17
```

- **It started full**, with 10 retries. That repairs a short problem, and it explains why 117 is a little more than 110.
- **Most lookups fail at once.** With an empty budget, waiting has no purpose. The customer hears "I could not check" after milliseconds and not after five seconds.
- **There is a price.** If 20 percent of all requests fail every day, 10 percent is too little, and customers see failures that a retry would have repaired. The mock Orders API with its default settings is such a case. Measure your normal failure rate before you choose `share`. This is why ResolveDesk does not switch the budget on by default.
- **It is not a circuit breaker.** A breaker stops all requests for some time. The budget only stops repeats, so the first good answer is noticed immediately.
@@end

@@hide Show the tests
@@code tests/test_gate.py
@@code tests/test_door.py
@@code tests/test_allowance.py
@@code tests/test_challenge.py
@@end

## Common mistakes {#mistakes}

### Repeating every exception

```python title="Wrong"
for attempt in range(3):
    try:
        return await call_claude_async(client, messages)
    except Exception:
        await asyncio.sleep(1)
```

A `400` stays a `400`, and a bug in your own code stays a bug. For a `529`, the SDK has already tried three times, so this makes nine attempts. After the third failure, the function returns `None`, and nobody sees the error.

```python title="Right"
return await call_claude_async(client, messages)  # the SDK repeats what can be repeated
```

### A timeout taken for a deadline

```python title="Wrong"
client = AsyncAnthropic(timeout=30)  # "never longer than 30 seconds"
```

Three attempts can take 90 seconds, and the pauses come on top.

```python title="Right"
async with asyncio.timeout(REQUEST_SECONDS):
    ...  # the queue, all attempts and all pauses
```

### A semaphore without a limit for the queue

```python title="Wrong"
async with semaphore:  # "now we are protected"
    ...
```

Claude is protected. Your customers wait in an invisible queue without an end.

```python title="Right"
async with asyncio.timeout(REQUEST_SECONDS), gate:  # Full after 20 + 20 requests
    ...
```

### A new limit in each function

```python title="Wrong"
async def answer(question):
    async with asyncio.Semaphore(20):  # a new one for each call
        ...
```

Each request brings its own semaphore with 20 free places. Nothing is ever limited.

```python title="Right"
app.state.gate = Gate(RUNNING, WAITING)  # one for the process, made at the start
```

### Every 429 is "please wait"

```python title="Wrong"
except anthropic.RateLimitError:
    await asyncio.sleep(60)
```

A spend cap ends next month, or when somebody raises it. This program sleeps until then, and nobody is told.

```python title="Right"
except anthropic.EnforcedSpendLimitReachedError:  # the narrower class first
    ...  # retry: false, and wake somebody up
except anthropic.RateLimitError as e:
    log.error("limit=%s", which_limit(e))
```

### Only the average is measured

```python title="Wrong"
print(sum(seconds) / len(seconds))
```

With 60 percent failures, half of our lookups needed 1.2 seconds, and one in twenty more than 5. The average hides these customers.

```python title="Right"
print(percentile(seconds, 0.5), percentile(seconds, 0.95))  # and failures counted separately
```

## Interview questions {#interview}

Answer aloud first, in about 60 seconds. Then compare.

@@interview

## Quiz {#quiz}

@@quiz

## One-page summary {#summary}

### Key rules

1. Retry in one layer, close to the call. Attempts in several layers multiply.
2. Failures in an outage are not independent. Look at the maximum, and not at the average.
3. A timeout limits one attempt. A deadline limits the request.
4. The deadline starts before the queue.
5. Every queue has a limit. Full means `503` with `Retry-After`, at once.
6. A place is given back in every case, also after a cancelled wait.
7. A stream keeps its place until the last word.
8. Count calls where they leave the program, and stop at a number that you can name.
9. Find out which limit a `429` is about before you change anything.
10. Waiting does not cure a spend cap.

### Decision table

| Situation | Do this |
|---|---|
| `429` with a short `Retry-After` | The SDK waits and tries again |
| `429` with a long `Retry-After` | Give up now, tell the caller `busy` |
| `429`, `ramp_limit_exceeded` | Hold the traffic, then raise it slowly |
| `429`, `enforced_spend_limit_reached` | Do not retry. Wake up a person |
| `400`, your own spend limit | The same: a person raises the limit |
| `529` | The API is busy with everybody. Two more attempts, then later or another model |
| `400`, `401`, `404` | Never repeat. Repair the request or the settings |
| All places taken | `503` and `Retry-After: 10`, in milliseconds |
| Deadline reached | `504`, or an `error` event if the stream has started |
| 40 calls used | `502 needs_person`. Look at the log |
| ITPM is empty | Cache the stable part, send less history |
| OTPM is empty | Shorter answers, lower effort |
| Work that can wait for hours | Message Batches |

### Commands

| Task | Command |
|---|---|
| Orders API with failures | `ORDERS_FAIL_RATE=0.6` before you start it |
| Slow Claude with a limit | `MOCK_DELAY=2 MOCK_PER_SECOND=10` before you start the mock |
| Start the app | `python -m uvicorn app:app --port 9003` |
| Measure retries | `python pressure.py orders 100` |
| Two layers of retries | add `--layers 2` |
| Many customers at once | `python pressure.py app 60` |
| Plan a failure | `python mock_claude.py next long_wait` |
| Your real limits | `python limits_now.py` |
| Test your code | `python -m pytest -q tests` |

## Project step {#project}

1. Copy `app.py`, `crm_client.py`, `first_call.py`, `limits_now.py`, `mock_claude.py`, `pressure.py` and `reliability.py` from `starter/` into your `resolvedesk` folder. Three of them are new files: `limits_now.py`, `pressure.py` and `reliability.py`. Do not copy `orders.db`.
2. Copy `test_gate.py`, `test_door.py` and `test_allowance.py` into `resolvedesk/tests_f3`.
3. In `resolvedesk/tests_f3/test_app.py`, change two lines, because `app.py` has new names. In `test_contract_has_a_total_deadline`, replace `TRIAGE_SECONDS` with `REQUEST_SECONDS`. In `test_stream_reports_an_error_of_the_http_library`, replace the last line of `go()` with the following two:

```python title="tests_f3/test_app.py"
        reply = SimpleNamespace(stream=SimpleNamespace(text_stream=broken()), deadline=None)
        return [event async for event in module.stream_reply(reply)]
```

4. Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `490 passed, 1 skipped`.

What changed compared with the old files:

| Old | New | Why |
|---|---|---|
| `TRIAGE_SECONDS` for triage and receipts | `REQUEST_SECONDS` for all endpoints | The stream had no deadline at all |
| Everybody was let in | 20 at work, 20 waiting | 60 customers at once: 40 answers, where it was 23 |
| No limit for calls | 40 for each request | One question could cause 48 |
| The SDK waited for any `Retry-After` | At most 10 seconds | A long pause blocks a place |
| The log said `status=429` | `status=429 limit=input-tokens` | Each limit needs another answer |

`agent.py` does not change. `refund_tools.py` and `refund_job.py` have no door yet, because no endpoint uses them. They get one in I4.

### Done when

@@checklist
Every endpoint that calls Claude passes the door
You can say how long one request can take, including the queue
You can say how many calls one request can cause, and what the number leaves out
Request number 41 gets 503 with Retry-After in milliseconds
A cancelled wait, an error and a reader who leaves all give the place back
A stream ends with a timeout event at the deadline
A 429 in the log has the name of its limit
A spend cap is reported with retry false
You have your own numbers for p95 with 60 percent failures, with one and two layers
python -m pytest -q passes inside resolvedesk
@@end

**Next:** I4. Some work should not be refused when you are full, because nobody is waiting in front of a screen. A ticket that arrives by webhook must be stored, worked on later, and never lost.
