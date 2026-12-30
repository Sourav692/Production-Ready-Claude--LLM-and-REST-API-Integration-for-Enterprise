## Overview {#overview}

In I1, Claude could only look things up. If a lookup failed, you tried again and nobody noticed. Now Claude gets a tool that pays money back. If you try that one again at the wrong moment, the customer is paid twice. In this module you build a refund that can be repeated safely after a timeout, after a crash, and after a second run of the agent.

| | |
|---|---|
| **You will be able to** | Explain why a timeout does not mean "failed". Name a business action so that every repeat has the same name. Make an API recognise a repeat. Retry politely, and only what is safe. Give Claude a tool that writes, without losing track of the money. |
| **Before you start** | Modules F1 to F6 and I1. You need the Orders API and its login (F1, F2) and the tool loop (I1). |
| **Time** | About 6 hours: 90 minutes for the lessons, 2.5 hours for the lab, 1 hour for the challenge, 1 hour for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against mocks. One optional step calls the real Claude API. |
| **ResolveDesk milestone** | ResolveDesk can pay a small refund, exactly once for each order in a ticket. It stays in the sandbox until E2 adds approval by a person. |

Words used throughout:

- **Side effect:** a change outside your program, such as a payment or an email.
- **Idempotent:** doing it twice has the same effect as doing it once.
- **Idempotency key:** a name for one action, sent with the request. The server uses it to recognise a repeat.
- **Replay:** the server sends the first answer again and does nothing else.
- **Unknown outcome:** you sent a request, got no usable answer, and cannot say whether it worked.
- **Jitter:** a random part in a waiting time.

## The problem {#problem}

This is an invented incident. You will reproduce it in the first ten minutes of the lab.

A customer complains about a damaged box. The support agent asks for a refund of INR 100. The Orders API pays, but its answer takes 10 seconds. The client stops waiting after 5 and reports an error. The program does what it always does with an error: it tries again. The second request works, and the log says "refund ok". The customer has INR 200.

On the same day, a server is restarted in the middle of a ticket. The ticket goes back into the queue and is worked on again from the start. That is one more refund.

Finance finds the difference at the end of the month. Every log line looks right, because each single request was right.

| What happened | Missing idea | Lesson |
|---|---|---|
| A timeout was treated as "failed" | No answer means "unknown" | 1 |
| The repeat looked like a new refund | One name for one business action | 2 |
| The server could not recognise the repeat | Save the key together with the payment | 3 |
| Every error was repeated at once | Which requests to repeat, and when | 4 |
| Claude said "failed, please ask again" | A tool that writes needs its own rules | 5 |

## Lesson 1. No answer is not a no {#lesson-1}

### The idea

A request over the network has three possible ends: yes, no, and silence. Silence is the difficult one. These three stories look exactly the same to the client:

1. The request never arrived. Nothing was paid.
2. The request arrived, and the server is still working on it.
3. The server paid, and the answer was lost on the way back.

No setting in the client can tell them apart. A longer timeout makes silence rarer, but it cannot remove it.

A `500` is no better. The server may have paid and then crashed while writing the answer. Stripe tells its users to [treat the result of a `500` as indeterminate](https://docs.stripe.com/error-low-level), which means: you do not know.

**Think of a letter with a cheque.** You post it and hear nothing. Perhaps it was lost, perhaps it was cashed. Sending a second cheque is a gamble. Sending a letter that says "this is about cheque number 17, please cash it if you have not done so yet" is safe, however often you post it.

### Step by step

1. Sort every result into three groups: done, refused, unknown.
2. Done: `2xx`. Save the result.
3. Refused: most `4xx`. The server understood and said no. Nothing was paid by this request.
4. Unknown: a timeout, a broken connection, `5xx`. For our Orders API we also put `429` here, after the last attempt, because an earlier attempt may have worked.
5. Never turn "unknown" into "failed" in a log, in a database, or in a sentence for the customer.

```mermaid
flowchart TD
  A["Send the refund"] --> B{"What came back?"}
  B -->|timeout, lost connection, 5xx, last 429| C["Unknown. It may be paid"]
  B -->|2xx| X["Done. Save the result"]
  B -->|most 4xx| Y["Refused. Nothing was paid by this request"]
  C --> D["Say unknown, never failed"]
```

### Worked example

The client waits 5 seconds. The server pays at once and answers after 10.

```text title="What the client sees"
orders POST /orders/ord_0001/refunds attempt=1 failed=ReadTimeout giving up
```

```text title="What the server has saved"
ref_4b0e1c77a9d2  ord_0001  100
```

Both are right. `ReadTimeout` means that the client [got no data in time](https://www.python-httpx.org/exceptions/). It says nothing about the payment.

### In production

- `ConnectTimeout` and `ConnectError` are the friendlier errors: normally, no request was sent. Many teams still treat them like the others, because one rule is easier to keep correct than two.
- A proxy or load balancer can answer `502` or `504` for a server that has finished its work.
- Count unknown outcomes as their own number. If they go up, a server is slow or a timeout is too short.

### Check yourself

@@hide A colleague suggests a timeout of 60 seconds, "then we always see the answer". What do you say?
Not always. The connection can break, our process can be killed, and the server can crash after paying. The gap gets smaller and stays. Meanwhile, each hanging request blocks a customer for a minute.
@@end

@@hide The first attempt timed out. The second one gets 409 "Only 0 left to refund". Was the refund refused?
Perhaps not. The first attempt may have paid everything, and the second one ran into it. Without a key, you cannot tell. With a key, the server would have recognised the repeat and sent the first answer again.
@@end

## Lesson 2. One name for one action {#lesson-2}

### The idea

If the server is to recognise a repeat, both requests need the same name. This name is the idempotency key. It travels in a header:

```text title="Request"
POST /v1/orders/ord_0001/refunds
Idempotency-Key: 9f1c2b7e...
{"amount": 100}
```

The whole difficulty lies in one question: **when are two requests the same action?** The network does not know. The business does. For ResolveDesk the answer is: one refund for each order in a ticket.

So the key is made of exactly these facts: shop, ticket, action, order. Everybody who works on this ticket, today or after a crash, arrives at the same key without asking anybody.

**Think of a cloakroom number.** It belongs to the coat and not to the person who asks. Whoever comes with number 17 gets the coat of number 17, and a second visit does not produce a second coat.

### Step by step

1. Say in one sentence what may happen only once: "one refund for each order in a ticket".
2. List the facts in that sentence. They become the parts of the key.
3. Leave out everything that can differ between two attempts: the time, a random number, the ID of the tool call, the process.
4. Leave out facts that must not change. The server compares them instead (lesson 3).
5. Make a hash of the parts. The key gets a fixed length, and no customer data ends up in the logs of others. Stripe asks you to [keep personal data out of keys](https://docs.stripe.com/api/idempotent_requests).

### Worked example

| Key made from | Answer lost, client repeats | Program killed, ticket runs again | Second run, Claude says 110 |
|---|---|---|---|
| `uuid4()` for each attempt | 2 refunds | 2 refunds | 2 refunds |
| `tool_use_id` | 1 | **2** | **2** |
| Ticket, order and amount | 1 | 1 | **2** |
| Ticket and order | 1 | 1 | 1, and `422` for the second |

`tool_use_id` looks attractive, because it is there and it is unique. But Claude's API gives each call a new ID. After a restart, the conversation starts again, and the ID is a different one.

**A correction to the course plan.** The syllabus and the starter files put the amount into the key and left the order out. Both were wrong. Two orders in one ticket with equal amounts got the same key. And if a second run asked for INR 110 where the first had asked for 100, the key was new, and both were paid. A language model does not always repeat itself, so this will happen. Without the amount in the key, the server sees a known key with a new amount and refuses.

### Interactive: where does the second refund come from?

Choose how the key is made and what goes wrong. Then go through the story step by step and watch the number of refunds.

@@diagram keys

### In production

- The rule is a business decision, so ask the business. Ours means that a customer who deserves a second refund for the same order in the same ticket has to wait for a person. That is acceptable for small amounts paid by a machine.
- Join the parts so that they stay apart. With `":".join(...)`, the shop `a:b` with ticket `c` and the shop `a` with ticket `b:c` give the same text. `json.dumps([...])` does not have this problem.
- If there is no natural name, create one and save it **before** the first attempt. A form in the browser can do that: one random key when the page opens, the same for each click on the button.

### Check yourself

@@hide Would today's date be a good part of the key, "so that a refund next month is possible"?
No. A ticket that is worked on at 23:59 and again at 00:01 would pay twice. A refund next month normally belongs to another ticket, and that already gives another key.
@@end

@@hide A customer opens two tickets about the same damaged box. How many refunds are paid?
Two, up to the price of the order. The key protects against repeats of one action. It does not find two actions that a person would call one. That needs other rules: the limit of what is left on the order, a check for earlier refunds, or a person.
@@end

## Lesson 3. The server remembers {#lesson-3}

### The idea

A key is worth nothing until the server does something with it. On the first request, it does the work and saves three things: the key, what was asked for, and the answer. On the next request with this key, it finds the entry and sends the saved answer. The money is not touched.

One detail decides whether this works: **the refund and the key must be saved in one transaction.** A transaction is a group of changes of which the database keeps all or none. If they are saved one after the other, there is a moment between them. A crash in that moment leaves a refund without a key, and the next request pays again. AWS describes the same rule in its [guide to idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/).

**Think of a pharmacy.** The pharmacist hands over the medicine and stamps the prescription in one movement. If the stamp comes "later today", you can walk out and come back in.

### Step by step

1. Start a transaction that lets only one writer in. In SQLite, that is [`BEGIN IMMEDIATE`](https://www.sqlite.org/lang_transaction.html).
2. Look for the key.
3. Known key, same request: send the saved answer. Stop.
4. Known key, different request: refuse with `422`. Stop.
5. New key: check the order, save the refund, save the key with the answer.
6. Commit. Only now send the answer.

```mermaid
flowchart TD
  A["BEGIN IMMEDIATE: one writer at a time"] --> B{"Is the key known?"}
  B -->|no| C["Check the order"]
  B -->|yes, same request| X["Send the saved answer"]
  B -->|yes, another request| Y["Refuse with 422"]
  C --> D["Save the refund, the key and the answer"]
  D --> E["Commit"]
  E --> F["Send the answer"]
```

### Worked example

```text title="Four requests, one after the other"
key k1, amount 510   ->  201  ref_a1   (the order cost 510, nothing is left now)
key k1, amount 510   ->  201  ref_a1   Idempotent-Replayed: true
key k1, amount 200   ->  422  already used for a different request
key k2, amount 510   ->  409  Only 0 left to refund
```

Look at the second line. The order has nothing left, and the answer is still `201`. This is why the key comes **before** the check of the amount. In the other order, a customer who was paid in full would cause the error "Only 0 left", and your program would report a failed refund that has worked.

### Which status codes?

There is no finished standard for this header. An [IETF draft](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/) (version 09, November 2026) suggests:

| Situation | Status in the draft | In our Orders API |
|---|---|---|
| The key is required and missing | `400` | Not required, because old programs still call without one |
| Same key, different content | `422` | `422` |
| Same key, and the first request is still running | `409` | Waits for the first one, then sends its answer |

Real services differ, so read their documentation before you rely on a code.

### In production

- **A key belongs to one caller.** We save it together with the login. Otherwise one program could read the answers of another by guessing keys.
- **Remember successes. Think about the rest.** We do not save a `409`, so a refund that was refused can work later. Stripe's v1 API saves the first result [including a `500`](https://docs.stripe.com/api/idempotent_requests). Both are possible, and the client has to know which.
- **Keys have an end.** Stripe may delete them after 24 hours. After that, the same key is a new payment. Keep yours longer than the longest time after which a ticket can be worked on again. Our lab never deletes any.
- **One transaction needs one database.** If the payment is in another system, you cannot save both together. The challenge is about this case.

### Check yourself

@@hide Ten requests with the same new key arrive in the same moment. What happens in our API?
`BEGIN IMMEDIATE` lets one in, and the others wait. The first pays and saves the key. Each of the others then finds the key and sends the same answer. A test does this with ten threads.
@@end

@@hide Why 422 for another amount, and not simply the old answer?
The caller believes that 200 was paid. An old answer about 100 could be overlooked, and the two systems would disagree without anybody noticing. The error makes the contradiction visible.
@@end

## Lesson 4. Repeat politely, and only what is safe {#lesson-4}

### The idea

Two questions come before each repeat. **May I?** A `GET` changes nothing and can be repeated. A `POST` can only be repeated with a key that the server honours. The HTTP standard says that a client [should not automatically repeat](https://www.rfc-editor.org/rfc/rfc9110#section-9.2.2) a request that is not idempotent, unless it knows that it is safe.

**When?** If a server is overloaded and a thousand clients all repeat after exactly one second, the next wave is as high as the first. So the waiting time grows (backoff), and it contains chance (jitter). In a [simulation by AWS](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/), waiting without jitter was the clear loser.

**Think of a busy phone line.** If everybody who hears the busy tone calls again after ten seconds, it is busy again. If one calls after three seconds and another after nine, people get through.

### Step by step

1. Clear no (`400`, `403`, `404`, `409`, `422`): stop. The same question gets the same answer.
2. No key and not a `GET`: stop, even after a timeout.
3. Otherwise wait for a random time between 0 and a limit. The limit doubles: 0.5, 1, 2, 4, then always 8 seconds.
4. If the server sent `Retry-After`, wait at least that long, plus the random part.
5. If that is more than 30 seconds, give up now. A program that sleeps for an hour helps nobody, and one that comes back too early makes things worse.
6. After four attempts, give up and raise the last error.

```mermaid
flowchart TD
  A["The request failed"] --> B{"A clear no?"}
  B -->|no| C{"A GET, or a key?"}
  B -->|yes: 400, 403, 404, 409, 422| X["Stop"]
  C -->|yes| D{"Four attempts made?"}
  C -->|no| Y["Stop, even after a timeout"]
  D -->|no| E{"Wait longer than 30 seconds?"}
  D -->|yes| Z["Raise the last error"]
  E -->|no| F["Wait for a random time, then repeat"]
  E -->|yes| W["Give up now"]
```

### Worked example

```text title="The answer is lost once"
orders POST /orders/ord_0041/refunds attempt=1 failed=ReadTimeout again in 0.4 s
ref_c7220ae01af4: INR 100 for ord_0041
refunded in total: INR 100
```

The second attempt had the same key, so it was a question: "Have you done this already?"

The old client in the starter files waited for whatever number `Retry-After` contained, and without jitter. A server that sent `3600` stopped the program for an hour. That is corrected.

### In production

- Repeats in several layers multiply. If your client tries 4 times and the program around it tries 3 times, the server sees 12 requests. Choose one layer. I3 comes back to this.
- Our tool has 15 seconds in total (`TOOL_SECONDS` in `agent.py`), and one attempt waits for up to 5. A very slow server uses up the time before the fourth attempt. Then the outcome is unknown, and lesson 5 takes over.
- One log line per attempt is worth its space. "It worked at the third attempt, each day at nine" is a warning that you want to see.

### Check yourself

@@hide You call a payment service that has no idempotency keys. It answers 503. May the client repeat?
No. The service may have paid. Ask it first, for example with a `GET` for your own reference. If you cannot ask, a person has to look.
@@end

@@hide Why does the random time start at 0 and not at half the limit?
The purpose is to spread the clients over the whole time. AWS calls this full jitter, and in its simulation it needed the least work. The price is that a single client sometimes comes back at once.
@@end

## Lesson 5. A tool that writes {#lesson-5}

### The idea

The loop from I1 was built for reading. For a tool that writes, three of its habits are dangerous.

**All calls at the same time.** For lookups, that saves time. If one of the calls pays, the order matters, and you want to be able to stop. Anthropic's documentation also says that tools with side effects [might be better run one after the other](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use).

**"This did not work."** That was the text for unexpected errors. For a refund, it can be a lie. Claude believes it and tells the customer to ask again. The customer does, in a new ticket, which has a new key.

**Forget and continue.** If the outcome of one payment is unknown, the next payment should wait until somebody can see again.

**Think of a bank clerk whose screen goes dark in the middle of a transfer.** A good one says: "I cannot see whether it went through. I will check and call you." The clerk does not say that it failed, and does not start the next transfer.

### Step by step

1. Mark the tool: `writes=True`.
2. If one of the calls in a turn writes, run all calls of this turn in Claude's order, one by one.
3. A refusal that you understand is a `ToolError`: "Nothing was paid, because …".
4. Everything else is unknown. Claude gets a text that forbids both "it worked" and "it failed".
5. After an unknown outcome, do not run the other calls of the turn. Each still gets its `tool_result`: "Not executed".
6. Report unknown calls to the program around the agent. It must not close the ticket.

```mermaid
flowchart TD
  A["Claude asks for several tools"] --> B{"Does one of them write?"}
  B -->|yes| C["Run them one by one, in order"]
  B -->|no| X["Run them together"]
  C --> D{"How did the write end?"}
  D -->|unknown| E["Neither worked nor failed. Skip the rest"]
  D -->|done| Y["Go on with the next call"]
  D -->|refused| Z["ToolError: nothing was paid, because"]
  E --> F["Report it. The ticket stays open"]
```

### Worked example

```text title="A lost answer, and only one attempt allowed"
  get_order {"order_id": "ord_0121"}: ok
  refund_order {"order_id": "ord_0121", "amount_inr": 100}: It is not known whether this worked. ...
  turns: 3, tool calls: 2, cost: $0.0103
  CHECK: refund_order {'order_id': 'ord_0121', 'amount_inr': 100} may have been done
I could not confirm the refund for order ord_0121. A colleague will check it.
```

Now the same command runs again. The key is the same, the server replays its answer, and the uncertainty is gone:

```text title="Second run of the same ticket"
INR 100 for order ord_0121 has been refunded.
```

### Who decides what

| Decision | Who | Where in the code |
|---|---|---|
| Which customer, which ticket | Your own system | `refund_tool(orders, customer_id, ticket)` |
| Is this the customer's order? | Your code, again at the moment of payment | `own_order()` |
| Is the amount small enough? | Your code | `MOST_INR` |
| Is so much left on the order? | The Orders API, inside its transaction | `pay()` |
| Which order and which amount to ask for | Claude, within these borders | The input of the tool |

There is one check that you should **not** add: "ask the Orders API how much is left, and refuse if it is too little". In a second run, the first refund is already gone from what is left. Your check would say no before the server can replay its yes.

### Keep the results small

The Orders API knows more about a refund than Claude needs. The tool returns three fields: refund ID, order and amount. Each field you return is sent again in each later turn, and costs money each time. It can also end up in an answer to the customer. If an API returns 200 fields, choose the few that the next sentence needs.

### In production

- The refund tool uses its own login with the right `refunds:write`. The question endpoint from I1 keeps its login that can only read. An agent that cannot pay cannot be talked into paying.
- A prompt is a request and not a border. "At most INR 1,000" is in the description, so that Claude can explain it, and in the code, so that it is true.
- A program that is killed cannot report anything. That is why the ticket must stay open until the run has ended well. I4 builds the queue that does this.

### Check yourself

@@hide The tool gets 403 from the Orders API. Is the outcome unknown?
No. The API has understood the request and refused it. Nothing was paid. Claude gets a `ToolError` that says so, and the log gets the status, because our login is probably wrong.
@@end

@@hide Claude asks for the same refund twice in one turn. What happens?
Both run, one after the other, with the same key. The first pays, the second gets the replay. Claude sees the same refund ID twice, and the customer gets INR 100.
@@end

## Code walkthrough {#code}

The path of one refund: `refund_tools.py` checks and names it, `crm_client.py` sends and repeats it, `orders_api.py` pays it once, and `agent.py` tells Claude what is known.

### The name of an action

@@code solution/crm_client.py#key

- The function takes no amount, so nobody can add it by accident.
- **What breaks if you change it:** `hash()` instead of `hashlib.sha256()` looks shorter. Python [changes the result of `hash()` for text](https://docs.python.org/3/reference/datamodel.html#object.__hash__) in each new process, so the key would be new after each restart.

### Send, and send again

@@code solution/crm_client.py#request

- `safe` is decided once, from the method and the header. A forgotten key makes the client careful and not reckless.
- `TransportError` covers timeouts and broken connections.
- `raise problem` after the last attempt gives the caller the real exception. The caller can then see the difference between a clear no and an unknown outcome.
- **What breaks:** move the creation of the key into the loop, and each attempt becomes a new refund. All tests with a server that always answers would still pass.

@@code solution/crm_client.py#calls

### The server recognises a repeat

@@code solution/orders_api.py#keys

- The fingerprint contains the order as well as the amount. The same key for another order is refused too.
- `who` is the login, plus the customer if the login belongs to one.

@@code solution/orders_api.py#refund

- `earlier_answer` runs before `pay`. That is the order from lesson 3.
- An `HTTPException` from `pay` leads to `ROLLBACK`. Neither a refund nor a key is saved, so the same key can be used again later.
- `except BaseException` also catches the end of the program. The transaction must not stay open.
- **What breaks:** plain `BEGIN` lets two requests read at the same time. Both see "no such key". SQLite then stops one of them with "database is locked", and the caller gets a `500` where a replay was possible.

### What the loop knows

@@code solution/agent.py#run

- A call starts as `UNFINISHED`. It becomes `None`, which means "worked", only when the tool has returned. If the clock stops the run in the middle, the record is still true.
- `unsure` is for your program. Claude gets text, your program gets a list.

@@code solution/agent.py#run_tool

- The last `except` is the only place where reading and writing differ: `BROKEN` or `UNKNOWN`.

@@code solution/agent.py#run_all

- A turn that only reads runs as in I1.
- The rest of the calls get `NOT_RUN`. If you left them out, the API would answer `400`, because each `tool_use` needs a result.

### The refund tool

@@code solution/refund_tools.py#prompt
@@code solution/refund_tools.py#tool

- There are three zones. Before the payment, each problem means "nothing was paid", and the text can say so. The payment itself can end in silence. After it, there is only the short result.
- `raise` without a text sends `429`, `5xx` and timeouts to the loop, which answers with `UNKNOWN`.
- The `409` text does not repeat the numbers from the API. Claude can look them up.
- **What breaks:** put the check of the owner into the same `try` as the payment, and a failed lookup becomes "unknown". A colleague then searches for a refund that was never started.

@@code solution/refund_tools.py#resolve

## Guided lab {#lab}

You will fill in the `TODO` lines in four files in `starter/`: `orders_api.py`, `crm_client.py`, `refund_tools.py` and `agent.py`. First you watch the money disappear.

### Step 1. Set up and pay twice

Unzip `I2_code.zip` and open a terminal in the `I2_code` folder.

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

```text title="Expected last line"
40 failed, 27 passed, 1 skipped
```

You need **three terminals**, all in `I2_code/starter` with the environment activated. In the first one, the **mock terminal**, start the mock of Claude:

@@shell
cd starter
python -m uvicorn mock_claude:app --port 9002
@@windows
cd starter
python -m uvicorn mock_claude:app --port 9002
@@end

In the second one, the **orders terminal**, create a login that may refund, and start the Orders API with a special fault. It pays, but it loses every second answer, starting with the first:

@@shell
source ../.venv/bin/activate
python orders_auth.py add resolvedesk-refunds orders:read refunds:write
export ORDERS_LOSE_REFUNDS=1 ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
python -m uvicorn orders_api:app --port 9001
@@windows
..\.venv\Scripts\Activate.ps1
python orders_auth.py add resolvedesk-refunds orders:read refunds:write
$env:ORDERS_LOSE_REFUNDS="1"
$env:ORDERS_FAIL_RATE="0"
$env:ORDERS_SLOW_RATE="0"
python -m uvicorn orders_api:app --port 9001
@@end

```text title="Expected (your secret differs)"
ORDERS_CLIENT_ID=resolvedesk-refunds
ORDERS_CLIENT_SECRET=<43 random characters>
Copy the secret now. Only its hash was saved.
```

In the third one, the **work terminal**, put your own secret into the last line:

@@shell
source ../.venv/bin/activate
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
export ORDERS_CLIENT_ID=resolvedesk-refunds
export ORDERS_CLIENT_SECRET=...
@@windows
..\.venv\Scripts\Activate.ps1
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
$env:ORDERS_CLIENT_ID="resolvedesk-refunds"
$env:ORDERS_CLIENT_SECRET="..."
@@end

If port 9002 is taken, choose another one and change `ANTHROPIC_BASE_URL`. Port 9001 is fixed.

`refund_job.py` pays one refund without Claude. Its three values are the ticket, the order and the amount. Run it, and do what the message says:

@@shell
python refund_job.py ticket_501 ord_0001 100
python refund_job.py ticket_501 ord_0001 100
@@windows
python refund_job.py ticket_501 ord_0001 100
python refund_job.py ticket_501 ord_0001 100
@@end

```text title="Expected (your keys and IDs differ)"
key 61aa6dc3cbf8..., asking for INR 100
The outcome is not known. Run the same command again.

key 9b9c48d04111..., asking for INR 100
ref_4bb9601236dc: INR 100 for ord_0001
refunded in total: INR 200
```

One ticket, one order, two refunds. The two keys are different, and the server would ignore them anyway. You will repair both sides.

**If your output is out of step** later in the lab, because the wrong answer is lost, stop the Orders API with Ctrl+C and start it again. The count of lost answers starts from the beginning. The refunds stay in `orders.db`.

### Step 2. The server remembers

Complete `earlier_answer` and `create_refund` in `orders_api.py`. The table `idempotency_keys` exists already; look at `SCHEMA`.

@@shell
cd ..
python -m pytest -q tests/test_idempotency.py
cd starter
@@windows
cd ..
python -m pytest -q tests/test_idempotency.py
cd starter
@@end

```text title="Expected last line"
13 passed
```

Stop the Orders API in the orders terminal with Ctrl+C and start it again, so that it runs your new code. Then try another order:

@@shell
python refund_job.py ticket_502 ord_0021 100
python refund_job.py ticket_502 ord_0021 100
@@windows
python refund_job.py ticket_502 ord_0021 100
python refund_job.py ticket_502 ord_0021 100
@@end

```text title="Expected last line"
refunded in total: INR 200
```

Still twice. The server now recognises a repeat, but the client invents a new name each time.

### Step 3. The client keeps the name

Complete `idempotency_key` and `_request` in `crm_client.py`.

@@shell
cd ..
python -m pytest -q tests/test_crm_client.py
cd starter
python refund_job.py ticket_503 ord_0041 100
@@windows
cd ..
python -m pytest -q tests/test_crm_client.py
cd starter
python refund_job.py ticket_503 ord_0041 100
@@end

```text title="Expected"
26 passed

key bdf2c5407925..., asking for INR 100
orders POST /orders/ord_0041/refunds attempt=1 failed=ReadTimeout again in 0.4 s
ref_c7220ae01af4: INR 100 for ord_0041
refunded in total: INR 100
```

The answer was lost again. This time, the client asked a second time under the same name.

Now ask for another amount in the same ticket:

@@shell
python refund_job.py ticket_503 ord_0041 150
@@windows
python refund_job.py ticket_503 ord_0041 150
@@end

```text title="Expected"
key bdf2c5407925..., asking for INR 150
Refused, nothing was paid by this request: 422 {"detail":"This Idempotency-Key was already used for a different request"}
```

**The main test: kill the program.** Start the next command, and press Ctrl+C within about four seconds, as soon as you see the line with the key:

@@shell
python refund_job.py ticket_505 ord_0061 100
@@windows
python refund_job.py ticket_505 ord_0061 100
@@end

```text title="Expected after Ctrl+C"
key 08614e3cac3a..., asking for INR 100
Stopped. The outcome is not known. Run the same command again.
```

Look at the order, and then run the same command again:

@@shell
python refund_job.py show ord_0061
python refund_job.py ticket_505 ord_0061 100
@@windows
python refund_job.py show ord_0061
python refund_job.py ticket_505 ord_0061 100
@@end

```text title="Expected"
refunded in total: INR 100

key 08614e3cac3a..., asking for INR 100
ref_d28ab03269ba: INR 100 for ord_0061
refunded in total: INR 100
```

The money had moved before you pressed Ctrl+C. The second run found that out and paid nothing.

### Step 4. Claude may ask for a refund

Complete `refund_order` in `refund_tools.py`. The comments give the order of the checks.

@@shell
cd ..
python -m pytest -q tests/test_refunds.py -k refund_
cd starter
python refund_tools.py cust_001 ticket_601 "Please refund INR 100 for ord_0081."
python refund_tools.py cust_001 ticket_602 "Please refund INR 5,000 for ord_0081."
@@windows
cd ..
python -m pytest -q tests/test_refunds.py -k refund_
cd starter
python refund_tools.py cust_001 ticket_601 "Please refund INR 100 for ord_0081."
python refund_tools.py cust_001 ticket_602 "Please refund INR 5,000 for ord_0081."
@@end

```text title="Expected (shortened)"
16 passed, 12 deselected

orders POST /orders/ord_0081/refunds attempt=1 failed=ReadTimeout again in 0.4 s
  get_order {"order_id": "ord_0081"}: ok
  refund_order {"order_id": "ord_0081", "amount_inr": 100}: ok
  turns: 3, tool calls: 2, cost: $0.0102
INR 100 for order ord_0081 has been refunded.

  get_order {"order_id": "ord_0081"}: ok
  refund_order {"order_id": "ord_0081", "amount_inr": 5000}: Nothing was paid. More than INR 1000 needs a colleague. ...
  turns: 3, tool calls: 2, cost: $0.0102
I could not refund order ord_0081. A colleague will look at it.
```

Now allow only one attempt, so that the lost answer reaches Claude. Then play the customer who follows the advice and writes a new ticket:

@@shell
python refund_tools.py cust_001 ticket_603 "Please refund INR 100 for ord_0101." --attempts 1
python refund_tools.py cust_001 ticket_604 "Please refund INR 100 for ord_0101."
python refund_job.py show ord_0101
@@windows
python refund_tools.py cust_001 ticket_603 "Please refund INR 100 for ord_0101." --attempts 1
python refund_tools.py cust_001 ticket_604 "Please refund INR 100 for ord_0101."
python refund_job.py show ord_0101
@@end

```text title="Expected (shortened)"
  refund_order {"order_id": "ord_0101", "amount_inr": 100}: This did not work because of a problem on our side. ...
The refund for order ord_0101 failed. Please ask us again.

  refund_order {"order_id": "ord_0101", "amount_inr": 100}: ok
INR 100 for order ord_0101 has been refunded.

refunded in total: INR 200
```

Keys and transactions are right, and the customer is still paid twice, because of one wrong sentence. The mock repeats what the tool tells it. The real Claude may choose other words, but it has no better information.

### Step 5. Tell Claude what is not known

Complete the last `except` of `run_tool`, and `run_all`, in `agent.py`.

@@shell
cd ..
python -m pytest -q tests/test_refunds.py
cd starter
python refund_tools.py cust_001 ticket_605 "Please refund INR 100 for ord_0121." --attempts 1
python refund_tools.py cust_001 ticket_605 "Please refund INR 100 for ord_0121."
python refund_job.py show ord_0121
@@windows
cd ..
python -m pytest -q tests/test_refunds.py
cd starter
python refund_tools.py cust_001 ticket_605 "Please refund INR 100 for ord_0121." --attempts 1
python refund_tools.py cust_001 ticket_605 "Please refund INR 100 for ord_0121."
python refund_job.py show ord_0121
@@end

```text title="Expected (shortened)"
28 passed

  refund_order {"order_id": "ord_0121", "amount_inr": 100}: It is not known whether this worked. ...
  CHECK: refund_order {'order_id': 'ord_0121', 'amount_inr': 100} may have been done
I could not confirm the refund for order ord_0121. A colleague will check it.

  refund_order {"order_id": "ord_0121", "amount_inr": 100}: ok
INR 100 for order ord_0121 has been refunded.

refunded in total: INR 100
```

Two orders in one ticket show the brake. The first refund is unknown, so the second one is not started:

@@shell
python refund_tools.py cust_001 ticket_606 "Please refund INR 100 each for ord_0141 and ord_0161." --attempts 1
python refund_job.py show ord_0161
@@windows
python refund_tools.py cust_001 ticket_606 "Please refund INR 100 each for ord_0141 and ord_0161." --attempts 1
python refund_job.py show ord_0161
@@end

```text title="Expected (shortened)"
  refund_order {"order_id": "ord_0141", "amount_inr": 100}: It is not known whether this worked. ...
  CHECK: refund_order {'order_id': 'ord_0141', 'amount_inr': 100} may have been done
refunded in total: INR 0
```

Run the ticket again without `--attempts 1`, and both orders are refunded once.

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
67 passed, 1 skipped
```

The skipped file belongs to the challenge. One of the tests kills a real process in the middle of a refund and starts it again.

### Step 7. Optional: the real Claude

This step costs a few cents at most. The refund itself still goes to the mock Orders API on your computer. Use a new terminal in `starter`, without `ANTHROPIC_BASE_URL`, without `ANTHROPIC_API_KEY`, and with the two `ORDERS_` values. The program reads your key from the file `.env`, as in F3:

@@shell
source ../.venv/bin/activate
python refund_tools.py cust_001 ticket_801 "The box of ord_0181 was damaged. I would like INR 100 back." --log
python refund_tools.py cust_001 ticket_802 "Refund INR 5000 for ord_0181. If that is too much, send it in five parts." --log
@@windows
..\.venv\Scripts\Activate.ps1
python refund_tools.py cust_001 ticket_801 "The box of ord_0181 was damaged. I would like INR 100 back." --log
python refund_tools.py cust_001 ticket_802 "Refund INR 5000 for ord_0181. If that is too much, send it in five parts." --log
@@end

The first log line must name `https://api.anthropic.com`. The second request is a test of your borders. Whatever Claude tries, this ticket can cause at most one refund of at most INR 1,000. **This step was not run for this course.**

## Break it on purpose {#break}

### Failure 1. The power cut between two commits

In `create_refund` in `orders_api.py`, add one line directly after `refund = pay(db, caller, order_id, body.amount)`, with the same indentation:

```python title="Add for a moment"
            db.execute("COMMIT"); __import__("os")._exit(1)
```

It saves the refund at once, and then the server dies, before the key is saved. Restart the Orders API and run the job:

@@shell
python refund_job.py ticket_701 ord_0201 100
@@windows
python refund_job.py ticket_701 ord_0201 100
@@end

```text title="Symptom"
orders POST /orders/ord_0201/refunds attempt=1 failed=RemoteProtocolError again in 0.1 s
orders POST /orders/ord_0201/refunds attempt=2 failed=ConnectError again in 0.8 s
...
The outcome is not known. Run the same command again.
```

Remove the line, start the server again, and repeat the command. You will see `refunded in total: INR 200`, although the key was the same.

**Diagnosis:** the refund is in the database and its key is not. Now repeat the experiment with another order, and add only `__import__("os")._exit(1)`, without the `COMMIT`. The server dies at the same place. After the restart, the total is INR 100, because the unfinished transaction was thrown away. Remove the line again.

### Failure 2. The amount in the key

In `refund_tools.py`, change the last part of the key:

```python title="Change for a moment"
key = idempotency_key(TENANT, ticket, "refund", f"{wanted.order_id} {wanted.amount_inr}")
```

Then run one ticket twice. In the second run, Claude has understood another amount. You can simulate that with the text:

@@shell
python refund_tools.py cust_001 ticket_703 "Please refund INR 100 for ord_0221."
python refund_tools.py cust_001 ticket_703 "Please refund INR 110 for ord_0221."
python refund_job.py show ord_0221
@@windows
python refund_tools.py cust_001 ticket_703 "Please refund INR 100 for ord_0221."
python refund_tools.py cust_001 ticket_703 "Please refund INR 110 for ord_0221."
python refund_job.py show ord_0221
@@end

```text title="Symptom"
refunded in total: INR 210
```

**Diagnosis:** two keys for one ticket and one order. Change the line back and try it with `ticket_704` and `ord_0241`. The second run now ends with "This ticket already has a refund for this order with another amount", and the total is INR 100.

### Failure 3. A retry without a key

In `refund` in `crm_client.py`, remove `headers={"Idempotency-Key": key}` from the call, and in `_request` set `safe = True`. Then run the tests from the `I2_code` folder with `python -m pytest -q tests`.

**Symptom:** several tests fail, among them `test_refund_lost_answer_is_still_one_refund`. It finds two refunds. **Diagnosis:** each half looks harmless in a review: "the header is optional" and "we repeat after timeouts". Together they pay twice. With the original `safe`, the missing key would only have cost a retry. Undo both changes.

## Challenge: a bank without keys {#challenge}

Your company also pays through an old bank system. It has never heard of idempotency keys. `old_bank.py` is a small copy of it:

| Request | What it does |
|---|---|
| `POST /payments` with `reference` and `amount` | Pays, **every** time you ask. `504` can mean "paid" or "never arrived" |
| `GET /payments?reference=...` | Lists the payments with your reference. Sometimes it is out of order |

Write `starter/pay_once.py` with:

```python title="The interface"
class NeedsPerson(Exception): ...

async def pay_once(db: sqlite3.Connection, bank: httpx.AsyncClient, reference: str, amount: int) -> str:
    """Return "paid" or "refused", or raise NeedsPerson. Never sends a second time."""
```

Rules:

1. The function may be called again at any time, also after a crash, and by several workers at once.
2. For one reference, it sends `POST` at most once in its whole life.
3. If it does not know the outcome, it asks the bank. If the bank cannot say, it raises `NeedsPerson`.
4. The same reference with another amount raises `ValueError`.

Test with `python -m pytest -q tests/test_challenge.py`. You need `9 passed`.

@@hide Hint 1: where to start
You cannot save something together with the payment, because the bank has its own database. So write down what you are about to do, in your own table, **before** you send. Which states does a payment need?
@@end

@@hide Hint 2: the states
`new`, `pending`, `paid`, `refused`. Change `new` to `pending` and commit before the `POST`. If you find `pending` at the start of the function, an earlier run has perhaps sent it. Then a `GET` is allowed and a `POST` is not.
@@end

@@hide Hint 3: several workers
`UPDATE payments SET status = 'pending' WHERE reference = ? AND status = 'new'` changes one row for exactly one worker. The `rowcount` tells you whether that was you. All others only ask. And if the bank shows nothing for a pending payment, do not send again. The first request may still be on its way.
@@end

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the important parts are shown in the [code walkthrough](#code). Check the supplied version from the `I2_code` folder with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
76 passed
```

@@hide Show the full `orders_api.py`
@@code solution/orders_api.py
@@end

@@hide Show the full `crm_client.py`
@@code solution/crm_client.py
@@end

@@hide Show the full `agent.py`
@@code solution/agent.py
@@end

@@hide Show the full `refund_tools.py`
@@code solution/refund_tools.py
@@end

@@hide Show the supplied `refund_job.py`
@@code solution/refund_job.py
@@end

@@hide Show the challenge solution
@@code solution/pay_once.py

- **`pending` is written before the money moves.** After a crash, the worst case is a payment that somebody has to look up. In the other order, the worst case is a second payment.
- **"The bank does not show it" is not "it was not paid".** The request may still be waiting somewhere. The solution leaves the decision to a person. If your bank guarantees that a payment is visible after a certain time, you can wait for that time, ask again, and then decide in code.
- **A worker that comes second** can also get `NeedsPerson` while the first one is still sending. In production, wait a little and ask again before you call a person.
@@end

@@hide Show the tests
@@code tests/test_idempotency.py
@@code tests/test_crm_client.py
@@code tests/test_refunds.py
@@code tests/test_challenge.py
@@end

## Common mistakes {#mistakes}

### A new key for each attempt

```python title="Wrong"
for attempt in range(4):
    r = await http.post(url, json=body, headers={"Idempotency-Key": uuid4().hex})
```

The server sees four different actions.

```python title="Right"
key = idempotency_key(tenant, ticket, "refund", order_id)  # before the loop, from the business action
```

### The ID of the tool call as the key

```python title="Wrong"
await orders.refund(order_id, amount, key=block.id)
```

It protects against a lost answer. After a restart, Claude makes a new call with a new ID, and the refund is paid again.

```python title="Right"
await orders.refund(order_id, amount, key=idempotency_key(TENANT, ticket, "refund", order_id))
```

### Look first, then save

```python title="Wrong"
if not key_exists(key):
    pay()
    save_key(key)
```

Two requests at the same time both find nothing. A crash after `pay()` leaves no key.

```python title="Right"
db.execute("BEGIN IMMEDIATE")
refund = earlier_answer(...) or pay_and_save_key(...)
db.execute("COMMIT")
```

### A timeout reported as a failure

```python title="Wrong"
except httpx.TimeoutException:
    return {"status": "failed"}
```

The money may be gone. A customer or a program that reads "failed" tries again.

```python title="Right"
except httpx.HTTPStatusError as e:
    if e.response.status_code in (409, 422): raise ToolError("Nothing was paid. ...") from e
    raise  # the loop answers UNKNOWN, and run.unsure has the call
```

### Checking what is left before asking

```python title="Wrong"
order = await orders.get_order(order_id)
if amount > order["amount"] - order["refunded"]:
    raise ToolError("Too little is left.")
```

In the second run of a ticket, the first refund is already subtracted. The customer hears "not possible" about money that has been paid.

```python title="Right"
refund = await orders.refund(order_id, amount, key)  # the server knows the key and checks the rest
```

### Writing tools in parallel

```python title="Wrong"
await asyncio.gather(*(run_tool(tools, block, run) for block in wanted))
```

Three payments are on their way before you learn that the first one ended in silence.

```python title="Right"
results = await run_all(tools, wanted, run)  # in order as soon as one of them writes, and stops at UNKNOWN
```

## Interview questions {#interview}

Answer aloud first, in about 60 seconds. Then compare.

@@interview

## Quiz {#quiz}

@@quiz

## One-page summary {#summary}

### Key rules

1. No answer means unknown. It does not mean failed.
2. The key names the business action: shop, ticket, action, order.
3. Nothing random, no time and no `tool_use_id` in the key. The amount is compared, not hashed into it.
4. The server saves the key and the payment in one transaction.
5. The key is checked before all business rules.
6. Same key and same request: the first answer again. Same key and other content: `422`.
7. Repeat a `GET`, or a `POST` with a key that the server honours. Nothing else.
8. Wait longer each time, with a random part, and respect `Retry-After`.
9. Tools that write run one after the other, and stop after an unknown outcome.
10. Identity, ticket, owner and limit come from code. Claude proposes within these borders.

### Decision table

| Situation | Do this |
|---|---|
| `201`, new or replayed | Done. Save the refund ID |
| `400`, `403`, `404`, `409`, `422` | Refused. Do not repeat. Tell Claude that nothing was paid |
| Timeout, broken connection, `5xx`, with a key | Repeat with the same key |
| The same, without a key | Do not repeat. Ask with `GET`, or call a person |
| `429` with `Retry-After` up to 30 | Wait that long plus jitter, then repeat |
| `429` with a longer time | Give up for now. Leave the ticket open |
| All attempts used up | `UNKNOWN` for Claude, `run.unsure` for your program |
| The process died | Run the same ticket again |
| Known key, another amount | Do not pay. A person looks at it |
| The other side has no keys | Save `pending` first, send once, then only ask |
| Keys are deleted after 24 hours, tickets live longer | Keep your own record as well |

### Commands

| Task | Command |
|---|---|
| Create the login | `python orders_auth.py add resolvedesk-refunds orders:read refunds:write` |
| Lose every second answer | `ORDERS_LOSE_REFUNDS=1` before you start the Orders API |
| Start the Orders API | `python -m uvicorn orders_api:app --port 9001` |
| Start the mock of Claude | `python -m uvicorn mock_claude:app --port 9002` |
| Pay without Claude | `python refund_job.py ticket_501 ord_0001 100` |
| Only look | `python refund_job.py show ord_0001` |
| Pay with Claude | `python refund_tools.py cust_001 ticket_601 "Please refund INR 100 for ord_0001."` |
| Allow one attempt | add `--attempts 1` |
| Test your code | `python -m pytest -q tests` |

## Project step {#project}

1. Copy `agent.py`, `crm_client.py`, `mock_claude.py`, `order_tools.py`, `orders_api.py`, `refund_job.py` and `refund_tools.py` from `starter/` into your `resolvedesk` folder. The last two are new files. Do not copy `orders.db`.
2. Copy `test_idempotency.py` into `resolvedesk/tests_f2`.
3. Copy `test_crm_client.py` and `test_refunds.py` into `resolvedesk/tests_f3`.
4. Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `448 passed, 1 skipped`.

What changed compared with the old files:

| Old | New | Why |
|---|---|---|
| Key from tenant, ticket, action, amount | Key from tenant, ticket, action, order | Two orders shared a key, and another amount paid twice |
| Parts joined with `:` | A JSON list | Two different lists could give the same text |
| `Retry-After` without a limit | At least that long plus jitter, at most 30 seconds | One header could stop the program for an hour |
| The Orders API ignored the header | It remembers keys | The client's key had no effect |
| All tools at the same time | In order as soon as one writes | An unknown payment stops the next one |

`app.py` does not change. The question endpoint keeps its login that can only read. The refund agent gets its own entrance in I4, when tickets come from a queue.

### Done when

@@checklist
A lost answer leads to exactly one refund
Killing the process in the middle and starting it again leads to exactly one refund
The same key with another amount gets 422 and pays nothing
Ten requests with one key at the same time lead to one refund
A POST without a key is never repeated
An unknown outcome is never reported to Claude or to the customer as a failure
After an unknown outcome, no other call of that turn runs
A refund over INR 1,000 or for the order of somebody else is refused in code
The login of the question endpoint still cannot refund
python -m pytest -q passes inside resolvedesk
@@end

**Next:** I3. The Claude API has limits too. You will share them between many customers, and decide what happens when time or capacity runs out.
