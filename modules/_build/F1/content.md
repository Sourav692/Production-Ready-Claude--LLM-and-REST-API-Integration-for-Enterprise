## Overview {#overview}

You will build the **Orders API**, a small web service that plays the part of a company's order system. ResolveDesk, the support assistant you build across this course, will call it in almost every later module. It fails and stalls on purpose, because real systems do.

| | |
|---|---|
| **You will be able to** | Choose the right method and status code. Decide when a failed request may be sent again. Page through changing data without losing rows. Ship a new version without breaking old clients. |
| **Before you start** | Python functions, type hints and classes. Python 3.11 or newer. No earlier module is needed. |
| **Time** | About 6 hours: 2 for the lessons, 2 for the lab, 1 for the challenge, 1 for the interview questions and quiz. |
| **Cost** | Nothing. This module never calls Claude and needs no API key. |
| **ResolveDesk milestone** | Part of Project v1: the mock Orders API, running on your laptop with SQLite. |

Four words used throughout:

- **Client:** the program that asks. **Server:** the program that answers.
- **API** (application programming interface): the set of requests a server agrees to answer.
- **HTTP:** the rules for how the question and the answer are written.
- **REST:** a style of HTTP API where URLs name things (`/orders/ord_0001`) and methods say what to do to them.

The rules here come from [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html), the HTTP standard. Other sources are linked beside the claims they support.

## The problem {#problem}

This is an invented incident, built from failures you will reproduce yourself in the lab.

A support team automates refunds. On a busy Monday the order system slows down. The automation sends a ₹500 refund, waits, gives up after 5 seconds and sends it again. The order system had finished the first refund. It was only slow to say so. The customer gets ₹1,000.

The same week, the finance report is short by a few orders. Its export reads orders page by page, and orders were being deleted while it ran. Nobody sees an error.

Then someone types `staus=open` in a filter. The API ignores the unknown word and returns every order with a `200`. The automation starts closing orders that were never open.

| What happened | Missing idea | Lesson |
|---|---|---|
| Refund paid twice | A timeout does not tell you whether the work was done | 2 and 3 |
| Orders missing from the report | Offset pages move when data changes | 4 |
| Wrong orders processed | Unknown input must fail loudly | 5 |

None of these systems crashed. Each one gave a wrong result while looking healthy.

## Lesson 1. What travels between two programs {#lesson-1}

### The idea

HTTP is an exchange of two text messages. The client sends a **request**. The server sends one **response**. The server does not have to remember the previous exchange, which is why each request carries everything needed to understand it. That property is called being **stateless**, and you will meet it again in F3, because the Claude API works this way too.

**Think of a form handed over a counter.** The form says what you want and who you are. The clerk hands back a stamped reply. If you come back tomorrow, you fill in a new form.

### Step by step

A request has four parts:

1. A **method**, the verb. `GET` reads, `POST` submits something to be processed (often creating a record), `PUT` replaces a whole record, `PATCH` changes part of one, `DELETE` removes one.
2. A **path**, the thing: `/v1/orders/ord_0001`. After a `?` come **query parameters**, such as `?status=open`.
3. **Headers**, labelled facts about the message.
4. Sometimes a **body**, the content itself, usually JSON.

A response has a **status code** (a three-digit result), headers and usually a body.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Orders API
  C->>S: PATCH /v1/orders/ord_0001
  Note over C,S: headers: Content-Type, Authorization. Body: JSON
  S->>S: check the headers and the body, then do the work
  S-->>C: 200, headers and the order as JSON
```

These headers matter most:

| Header | Sent by | Meaning |
|---|---|---|
| `Content-Type` | Both | The format of the body I am sending |
| `Accept` | Client | The format I want back |
| `Authorization` | Client | Proof of who I am (module F2) |
| `Retry-After` | Server | How long to wait before asking again |
| `Idempotency-Key` | Client | A name for this action, so a repeat can be recognised (lesson 2) |
| `ETag`, `If-Match` | Server, client | Which version of the record this is (lesson 6) |
| `X-Request-ID` | Both | A name for this one request, to find it in logs |

`X-Request-ID` is a common convention, and the exact name varies. The Claude API returns its own ID in a header called [`request-id`](https://platform.claude.com/docs/en/api/errors#request-id).

### Worked example

This is a real exchange with the API you are about to build.

```text title="Request"
GET /v1/orders/ord_0001 HTTP/1.1
Host: 127.0.0.1:9001
Accept: application/json
X-Request-ID: ticket-42
```

```text title="Response (date, server and version headers left out)"
HTTP/1.1 200 OK
content-type: application/json
x-request-id: ticket-42

{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":510,"refunded":0,"created_at":"2026-11-20T00:00:00Z"}
```

The server repeats `ticket-42` in its answer and writes it to its log. One search for that text now finds the same request on both sides.

### In production

An agent that handles one ticket may call four systems. Without a shared request ID, matching their logs means guessing from timestamps. The cost is small: one header and one field per log line.

There is a trap. The ID comes from outside, so it is untrusted. If you log whatever arrives, someone can send fake text or a huge value into your logs. Our API accepts only letters, digits, `_` and `-`, up to 64 characters, and makes its own ID otherwise.

### Check yourself

@@hide A client sends JSON but forgets `Content-Type`. Why might the server refuse a perfectly good body?
The body is only bytes. `Content-Type` tells the server how to read them. Without it, the server has to guess or refuse. FastAPI, by default, does not treat such a body as JSON and answers `422`.
@@end

@@hide What is the difference between `Content-Type` and `Accept`?
`Content-Type` describes the body you are sending now. `Accept` describes the format you would like in the reply. A `GET` usually has `Accept` and no `Content-Type`, because it has no body.
@@end

## Lesson 2. Sending the same request twice {#lesson-2}

### The idea

Networks lose messages. When no answer arrives, the client knows one thing: no answer arrived. It cannot tell whether the request was lost on the way there or the reply was lost on the way back.

The useful question becomes: **if I send it again, can it do harm?** A request is **idempotent** when sending it several times has the same intended effect on the server as sending it once.

**Think of a lift button.** Pressing "3" five times still takes you to floor 3 once. A vending machine button is different: every press drops another can.

### Step by step

The [HTTP standard](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2) sorts the methods like this:

| Method | Idempotent? | Why |
|---|---|---|
| `GET` | Yes | It only reads |
| `PUT` | Yes | "Make the record equal to this" ends in the same state each time |
| `DELETE` | Yes | Gone is gone, even if the second reply is `404` |
| `POST` | No | "Add a refund" twice adds two |
| `PATCH` | Not guaranteed | "Set status to shipped" repeats safely, "add 10 to the balance" does not ([RFC 5789](https://www.rfc-editor.org/rfc/rfc5789#section-2)) |

Two details people miss:

- Idempotent describes the **effect on the server**. The replies may differ, as `DELETE` shows.
- The method is a promise. A badly written `GET` that sends an email breaks it, and every retrying client will then send extra emails.

The standard says a client should not automatically retry a non-idempotent request unless it has a way to know that repeating is safe. An **idempotency key** gives it that way. The client invents one name for the business action and sends it as a header on every attempt. The server stores the result under that name. A repeat returns the stored result and does no new work.

`Idempotency-Key` is widely used, but it is still an [Internet-Draft](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/), so details differ between providers. [Stripe](https://docs.stripe.com/api/idempotent_requests), for example, may remove v1 keys once they are at least 24 hours old, after which the same key counts as new work.

### Try it: where did the message get lost?

Choose an action, a failure and a client rule. Then step through it. Compare what the client believes with what the server did.

@@diagram retry

### Worked example

The server saves a refund, then stalls for 3 seconds. The client waits only 1 second. It runs the same command twice:

@@curl
curl -sS --max-time 1 -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0101/refunds
@@end

```text title="Output, both times"
curl: (28) Operation timed out after 1002 milliseconds with 0 bytes received
```

Two failures, as far as the client can tell. Now ask the server:

```json title="GET /v1/orders/ord_0101"
{"id":"ord_0101","customer_id":"cust_001","status":"shipped","amount":1510,"refunded":1000,"created_at":"2026-11-30T00:00:00Z"}
```

`refunded` is 1000. Both refunds went through.

### In production

For money, messages and anything a person will notice, decide how a repeat is recognised **before** you write the retry. Keys have a cost: the server must store them, and it must save the key and the work in one database transaction, or a crash between the two brings the bug back.

The lab API does **not** support keys yet. It ignores the header, exactly like many real systems. You will add support in I2.

### Check yourself

@@hide A `DELETE` returns `204`. You repeat it and get `404`. Is `DELETE` still idempotent?
Yes. After one call or two, the record is gone. Idempotency is about the state of the server, and the reply is allowed to differ.
@@end

@@hide A teammate creates a new random idempotency key inside the retry loop. What goes wrong?
Each attempt has a new name, so the server sees each one as a new action and does the work again. The key must be created once per business action, outside the loop, and reused by every attempt.
@@end

## Lesson 3. Status codes are instructions {#lesson-3}

### The idea

A status code tells a **program** what to do next, before it reads the body. The first digit gives the family. `2xx` means it worked. `4xx` means something about the request must change. `5xx` means the server or the path to it had a problem.

**Think of a delivery that comes back to you.** "Address does not exist" means fix the label. "Depot closed today" means send the same parcel tomorrow. Posting the wrong address again changes nothing.

### Step by step

To decide on a retry, ask three questions in this order:

1. **Can the same request succeed later?** For `400`, `401`, `403`, `404` and `422`, no. Something has to change first.
2. **Is it safe to repeat?** Use lesson 2. A `503` on a plain `POST` is not safe: some servers fail after doing the work.
3. **When?** Use `Retry-After` if it is there. Otherwise wait a little longer after each failure, with some randomness, and stop after a fixed number of attempts.

```mermaid
flowchart TD
  A["The request failed"] --> B{"Can the same request succeed later?"}
  B -->|yes: 429, 5xx| C{"Is it safe to repeat?"}
  B -->|no: 400, 401, 403, 404, 422| X["Change something first"]
  C -->|yes| D{"Attempts left?"}
  C -->|no, a plain POST| Y["Check the state first"]
  D -->|yes| E["Wait: Retry-After, or longer each time"]
  D -->|no| Z["Give up with an error"]
  E --> F["Send it again"]
```

| Code | Meaning | Send the same request again? |
|---|---|---|
| `400` | The server could not make sense of the request | No, fix it |
| `401` | You have not proved who you are | No, except once after getting a new token |
| `403` | You are known, but not allowed | No |
| `404` | Not found, or the server will not say it exists | No |
| `409` | Conflicts with the current state | Only after checking the state |
| `412` | The record changed since you read it | No, read it again first |
| `422` | Well formed, but the content breaks a rule | No, fix it |
| `429` | Too many requests | Usually, after `Retry-After` |
| `500`, `502`, `503`, `504` | Server or network path problem | Yes, if the action is idempotent |

`Retry-After` can hold [seconds or a date](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3). Our client reads only the seconds form and falls back to its own wait for anything else.

The Claude API follows the same families and adds `529`, meaning [overloaded](https://platform.claude.com/docs/en/api/errors). It also shows why "retry every `429`" is too simple. A `429` caused by reaching your tier's monthly spend cap has no `retry-after` header and [keeps failing until access resumes](https://platform.claude.com/docs/en/api/errors#http-errors).

### Worked example

Order `ord_0001` is worth ₹510. Send a ₹500 refund twice, then a refund of ₹-5:

| Request | Status | Body |
|---|---|---|
| First ₹500 | `201 Created` | `{"id":"ref_e25abc2e6ed9","order_id":"ord_0001","amount":500, ...}` |
| Second ₹500 | `409 Conflict` | `{"detail":"Only 10 left to refund"}` |
| ₹-5 | `422 Unprocessable Content` | `... "msg":"Input should be greater than 0","input":-5 ...` |

`-5` can never be right, whatever the order looks like, which makes it `422`. The second `500` is a valid amount that clashes with what has already been refunded. That is `409`.

The balance check stopped a double refund here only because the order was small. In lesson 2 the order was worth ₹1,510, and both refunds passed. A business rule can hide a retry bug until a larger order arrives.

### In production

Status codes drive dashboards, load balancers, alerts and client libraries. Return `200` with `"error": true` and all four report that things are fine.

Keep internal details out of error bodies. A stack trace helps an attacker more than a client. Our API returns `Internal error` with a request ID, and the full trace goes to the log under the same ID. If you need a standard shape for error bodies, [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html) defines one. The lab keeps FastAPI's own `detail` field.

### Check yourself

@@hide An API answers `401`. Your code gets a fresh token, tries again and receives `401` again. What next?
Stop and report it. The new token was refused too, which points to a wrong credential, audience or clock. Looping on it can lock the account or overload the login server.
@@end

@@hide Why does `503` on a `GET` get a retry when `503` on a refund `POST` does not?
Go through the first two questions from this lesson.

**Can the same request succeed later?** Yes, for both. `503` means the server is unavailable right now, and it may recover.

**Is it safe to repeat?** Here the two differ:

| | `GET /v1/orders/ord_0101` | `POST` a ₹500 refund |
|---|---|---|
| What it does | Reads the order | Moves money |
| Sent twice | The same order is read twice, and nothing changes | Possibly two refunds, ₹1,000 in total |
| Retry after `503`? | Yes | Not without a check or a key |

The risk with the `POST` is that a `503` does not prove that no work was done. This can happen:

1. Your client sends the ₹500 refund.
2. The server saves the refund.
3. Something breaks before the success reply gets out.
4. Your client receives `503`.

If the server had failed before step 2, your client would receive the same `503`. It cannot tell the two cases apart, and a blind retry might pay the customer again.

There are two safe ways to continue:

- **Check first.** `GET` the order and look at `refunded`. Send the refund again only if the first one did not go through.
- **Use an idempotency key.** Send the same key with every attempt, and the server can recognise the repeat. This needs a server that supports keys. The lab API ignores them until you add support in I2.
@@end

## Lesson 4. Reading a list that keeps changing {#lesson-4}

### The idea

A list of 2 million orders cannot travel in one response, so APIs send **pages**. The hard part is remembering your place while other people add and remove rows.

There are two ways to remember it:

- **Offset:** "skip the first 50, give me the next 50." Your place is a **count**.
- **Cursor:** "give me the 50 that come after order X." Your place is a **row**.

**Think of reading a queue of people.** "Start from the 51st person" goes wrong when someone at the front leaves. "Start after Meera" still works.

### Try it: change the list between two pages

Both readers start with the same ten orders, newest first, three per page. Read a page, change the data, then keep reading.

@@diagram pages

### Step by step

Our cursor works like this:

1. Sort by `created_at`, newest first, then by `id`. Several orders can share one `created_at`. The unique `id` breaks the tie, which gives every row one fixed position.
2. Fetch `limit + 1` rows. If the extra row exists, there is another page.
3. Take the last row you are returning. Pack its `created_at` and `id` into the cursor.
4. For the next page, ask the database for rows that sort after that position: `WHERE (created_at, id) < (?, ?)`.

The cursor is encoded as Base64 and the client is told to treat it as opaque, meaning "send it back, do not look inside". You can then change what is in it later. Base64 is only an encoding and **hides nothing**. Never put a secret in a cursor, and check everything in it when it comes back.

### Worked example

```json title="GET /v1/orders?limit=2 (each order shortened)"
{"data":[{"id":"ord_0250","created_at":"2026-12-14T12:00:00Z"},
         {"id":"ord_0249","created_at":"2026-12-14T12:00:00Z"}],
 "next_cursor":"eyJhZnRlciI6IFsiMjAyNi0xMi0xNFQxMjowMDowMFoiLCAib3JkXzAyNDkiXSwgImZpbHRlcnMiOiB7fX0="}
```

Decoded, that cursor says:

```json title="Inside the cursor"
{"after": ["2026-12-14T12:00:00Z", "ord_0249"], "filters": {}}
```

Both orders have the same time. With `created_at` alone as the position, "older than 12:00" would skip the other three orders from that moment. You will trigger this bug in the lab.

On the last page `next_cursor` is `null`. That is the only signal to stop. A short page is not one.

### In production

| | Offset | Cursor |
|---|---|---|
| Jump to page 37 | Easy | Not possible |
| Rows added or removed midway | Repeats or skips | Keeps its place |
| Deep pages | The database still walks past the skipped rows | An index goes straight to the position |
| Good for | Small admin tables | Exports, sync jobs, agents |

A cursor is not a frozen copy of the data. Orders created after you started sort above your position, and this walk will not see them. If a row's sort value changes midway, it can move past you. Sort by something that never changes, such as `created_at`. Avoid `updated_at` unless you have planned for repeats.

### Check yourself

@@hide A client stops when a page has fewer rows than `limit`. Why is that risky?
Some APIs return short pages in the middle, for example when they remove rows you may not see after fetching them. The client would stop early and lose data without an error. Follow `next_cursor` until it is `null`.
@@end

@@hide Why does our API refuse a cursor that was made with a different filter?
The position was calculated inside one filtered list. Used with another filter, it would start at a point that means nothing there and silently leave out rows. A `422` makes the client's bug visible.
@@end

## Lesson 5. A contract that can grow {#lesson-5}

### The idea

An API is a promise to programs you cannot see. Two habits keep that promise useful. **Refuse input you do not understand**, and **never change the meaning of output that people already use**.

**Think of a wall socket.** You may add a second socket beside it. If you change the shape of the holes, every appliance in the building stops working.

### Step by step: filters

1. List the filters you support. Ours are `status`, `created_after`, `customer_id`, `limit` and `cursor`.
2. Give each one a type and a range.
3. Answer `422` for any other name and any bad value.

FastAPI ignores unknown query parameters by default. Declaring them as one Pydantic model with [`extra="forbid"`](https://fastapi.tiangolo.com/tutorial/query-param-models/#forbid-extra-query-parameters) (FastAPI 0.115 or newer) turns them into errors.

A filter is also **not a permission**. `?customer_id=cust_001` narrows a search. It does not prove that the caller may see that customer. That check must come from the caller's verified identity, which you add in F2 and E3.

### Step by step: versions

| Change | Safe for existing clients? |
|---|---|
| Add an optional request field | Yes |
| Add a field to a response | Yes, if clients ignore fields they do not know |
| Rename or remove a field | No |
| Change a type (`1200` to an object) | No |
| Change a meaning (rupees to paise) | No, and nothing will raise an error |

Strict and relaxed belong on different sides. A **server** refuses unknown request fields. A **client** ignores unknown response fields.

For a breaking change:

1. Release `/v2` beside `/v1`. Read the same data for both and convert only at the edge.
2. Announce the end of `/v1`. The [`Deprecation`](https://www.rfc-editor.org/rfc/rfc9745.html) header says from when it is discouraged. The [`Sunset`](https://www.rfc-editor.org/rfc/rfc8594.html) header says when it is expected to stop.
3. Watch your logs for clients still calling `/v1`, and contact them.
4. Switch it off.

```mermaid
flowchart TD
  A["You want to change the API"] --> B{"Does it break a client?"}
  B -->|yes| C["Release /v2 beside /v1"]
  B -->|no, an optional field| X["Release it in /v1"]
  C --> D["Announce the end of /v1"]
  D --> E{"Does anybody still call /v1?"}
  E -->|no| F["Switch /v1 off"]
  E -->|yes| Y["Contact them"]
  Y --> E
```

### Worked example

One row in the database, two shapes outside:

```json title="GET /v1/orders/ord_0001"
{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":510,"refunded":0,"created_at":"2026-11-20T00:00:00Z"}
```

```json title="GET /v2/orders/ord_0001"
{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":{"value":510,"currency":"INR"},"refunded":{"value":0,"currency":"INR"},"created_at":"2026-11-20T00:00:00Z"}
```

And a misspelt filter:

```json title="GET /v1/orders?staus=open gives 422"
{"detail":[{"type":"extra_forbidden","loc":["query","staus"],"msg":"Extra inputs are not permitted","input":"open"}]}
```

### In production

Agents make loud failure more valuable. A person who sees 250 orders where 62 were expected may stop and think. A model reads what it is given and carries on.

Two versions cost real work: tests, docs and support for both. Prefer adding an optional field over making a new version. In our mock, amounts are whole rupees. Many payment APIs use the smallest unit, such as paise. Check that before your first live call, because a mistake is wrong by a factor of 100.

### Check yourself

@@hide You add an optional `gift_message` field to the response. Is that a breaking change?
Normally no. A client that reads only the fields it knows will not notice. It can still break a client that rejects unknown fields, which is why the rule for clients is to ignore them.
@@end

@@hide Why keep one database query for both versions?
Two queries drift apart. A fix lands in one and is forgotten in the other. With shared reading code, the versions can differ only in how the result is presented.
@@end

## Lesson 6. Two writers, one record {#lesson-6}

### The idea

Two agents read the same order. Both see `open`. One sets it to `shipped`. A second later the other sets it to `cancelled`, based on what it read earlier. The first change is gone and nobody was told. This is a **lost update**.

The cure is for each writer to say **which version** it is changing. If the record has moved on, the server refuses.

**Think of editing a shared printed draft.** You hand in your edits marked "based on draft 4". If the editor already has draft 5, you get your page back and must read the new one first.

### Step by step

1. `GET` returns the record and an **ETag** header, a short fingerprint of that version.
2. The client changes something and sends the tag back in [`If-Match`](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.1).
3. The server compares it with the current tag, inside the same transaction as the write.
4. Same tag: apply the change and return a new tag. Different tag: `412 Precondition Failed`.
5. No `If-Match` at all: the server may insist on one with [`428 Precondition Required`](https://www.rfc-editor.org/rfc/rfc6585#section-3).

```mermaid
sequenceDiagram
  participant A as Agent A
  participant S as Orders API
  participant B as Agent B
  A->>S: GET ord_0004
  S-->>A: open, ETag "d2ae"
  B->>S: GET ord_0004
  S-->>B: open, ETag "d2ae"
  A->>S: PATCH shipped, If-Match "d2ae"
  S-->>A: 200, new ETag "78f4"
  B->>S: PATCH cancelled, If-Match "d2ae"
  S-->>B: 412, read it again
```

### Worked example

These are the real answers from the challenge solution. Both agents hold the tag `"d2ae6c67b1ee20f6"`.

| Agent | Sends | Gets |
|---|---|---|
| A | `{"status":"shipped"}` with the tag | `200`, `etag: "78f4b1c58673331b"` |
| B | `{"status":"cancelled"}` with the same tag | `412`, `{"detail":"Order changed since you read it"}` |

B now reads the order again, sees `shipped`, and can decide whether cancelling still makes sense.

### In production

This approach is called **optimistic concurrency**: assume clashes are rare and detect them when they happen. The alternative is a lock, where the first reader blocks everyone else. Locks suit very short work. An agent may think for 30 seconds, or wait an hour for a human to approve. A lock held that long stops the business.

When you get a `412`, do not fetch the new tag and resend the same change automatically. That overwrites the other person's work, which is the bug you were preventing. Read, decide again, then write.

### Check yourself

@@hide Is a `PATCH` with `If-Match` safe to repeat after a timeout?
It is safe in the sense that it cannot be applied twice. If the first attempt worked, the tag has changed and the repeat gets `412`. Then you must read the record to learn whether the change you see is your own.
@@end

@@hide Why must the comparison happen inside the write transaction?
If the server checks first and writes later, another write can slip in between. Both requests would pass the check. Taking the write lock before the check closes that gap.
@@end

## Code walkthrough {#code}

This is the complete lab solution in the order it appears in `orders_api.py`. Read it once for the reasons, then close it before you start the lab.

### Setup and chaos settings

@@code solution/orders_api.py#setup

- **`Chaos`** holds the three failure settings. They come from environment variables, which lets I3 raise the failure rate to 60% without a code change. Tests set them to zero. Random failures inside unit tests would make them pass one day and fail the next.
- **`log`** uses uvicorn's logger because it already prints to your terminal.

### The database

@@code solution/orders_api.py#database

- **SQLite, one file.** In I2 you will kill the server during a refund and restart it. Data held in memory would vanish and the test would prove nothing.
- **`utc_text`** gives every time the same width and time zone. SQLite sorts these as text, and with a fixed format text order equals time order. Mix `+05:30` and `Z` in that column and the sorting breaks without an error.
- **`seed`** gives each group of five orders one shared `created_at`. That is deliberate, because real bulk imports do this and it exposes the tie bug from lesson 4.
- **`isolation_level=None`** stops Python from opening transactions for us. The refund code needs to choose when the lock is taken.
- **`get_db`** opens one connection per request and always closes it. FastAPI runs plain `def` routes in several threads. Sharing one connection would mix their transactions.

### Request IDs and failures

@@code solution/orders_api.py#middleware

**Middleware** is code that runs around every request.

- **Where each failure happens matters.** The `503` comes before the work, and nothing is saved. The delay comes after the work, and the refund is already saved while the client waits. Put the delay first and you could never reproduce the double refund.
- **`fullmatch`** checks the whole ID. With `match`, only the start is checked: `ok user=admin refund=approved` would pass and put invented facts in your log.
- **The `except`** keeps the stack trace in the log and gives the client a short `500` with a request ID.
- **`asyncio.sleep`**, never `time.sleep`. This function shares one thread with every other request, and `time.sleep` would freeze them all.

### Filters and cursor

@@code solution/orders_api.py#cursor

- **`extra="forbid"`** is one line and it prevents the third failure in the opening story.
- **`filters()`** converts values to their stored form first. `2026-12-01T05:30+05:30` and `2026-12-01T00:00Z` are the same moment and therefore produce the same cursor.
- **The SQL** contains only names from our own fixed list. Values travel separately as `?` parameters. Pasting a value into the string would allow SQL injection, where input is run as a command.
- **`decode_cursor`** treats the cursor as hostile input. Bad Base64, bad JSON and wrong types all become `422`. Without this they would be a `500`, which tells clients to retry a request that can never work.

### Version 1

Version 1 and version 2 are two contracts of the same API, `/v1` and `/v2`. One server runs both at the same time. They differ in how they show money:

| | Version 1 | Version 2 |
|---|---|---|
| Read one order | `GET /v1/orders/ord_0001` | `GET /v2/orders/ord_0001` |
| `amount` | `510` | `{"value":510,"currency":"INR"}` |
| Refund route | Yes | Not yet |
| Planned end | 31 December 2027 | None |

Version 1 still works, but the server announces that it will be switched off. New clients should start on version 2, and existing clients should move to it.

@@code solution/orders_api.py#v1

- **`response_model`** is an allow-list for output. If someone adds an `internal_notes` column later, it will not leak into the response.
- **`v1_is_ending`** adds the announcement to every successful v1 read, as two headers. `Deprecation` holds a Unix timestamp, here 1 January 2027: from then on, v1 is discouraged. `Sunset` says when v1 is expected to stop.
- **The headers are only a notice.** No code switches v1 off on that date. Someone has to remove the routes. The mock keeps v1 running for the whole course.
- **The refund route does not get the headers.** It has no v2 replacement yet, and telling clients to leave with nowhere to go would be wrong. Clients of v2 still send refunds to `/v1/orders/{order_id}/refunds`.

### Refunds

@@code solution/orders_api.py#refund

- **`BEGIN IMMEDIATE`** takes the write lock before the balance is read. Without it, two requests could both read "510 left" and both pay ₹300. One of the tests sends eight at once and expects exactly one to win.
- **`strict=True`** refuses `"500"` and `500.0`. By default Pydantic would convert them. For money, a client sending text has a bug you want to hear about.
- **`except BaseException`** also covers cancellation. The lock must always be released.
- **It is not idempotent.** The docstring says so, because the next developer will otherwise assume it is.

### Version 2

This is the version to use now, and it has no planned end. It exists because `"amount": 510` does not say which currency it means. Turning the number into an object would break every client that calculates with `amount`, so the new shape gets its own address and old clients keep working on `/v1`.

@@code solution/orders_api.py#v2

`to_v2` is the only new logic. It wraps each amount in `Money`. Reading, filtering and paging are shared with v1.

### A client that survives

@@code solution/read_all.py

- **`timeout=2.0`** applies to each attempt. The [HTTPX default](https://www.python-httpx.org/advanced/timeouts/) is 5 seconds. Some libraries have no default at all, and one stuck server can then hold your worker forever.
- **The same request ID on every attempt** groups the attempts of one page in the server log.
- **Random waiting**, called **jitter**, spreads clients out. If a thousand clients fail together and all wait exactly 1 second, they return together.
- **`attempts`** is a hard limit. Eight attempts fit a mock that fails one time in five. I3 replaces this with an overall deadline.
- **Only `GET` lives here.** Do not reuse this loop for refunds.

## Guided lab {#lab}

You will fill in the `TODO` lines in `starter/orders_api.py` and `starter/read_all.py`. Everything you need is in this module.

### Step 1. Set up

Unzip `F1_code.zip` and open a terminal in the `F1_code` folder.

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
24 failed, 7 passed, 3 skipped
```

The failures are your work list. The three skipped tests belong to the challenge.

### Step 2. Start the server and read one order

@@shell
cd starter
python -m uvicorn orders_api:app --port 9001 --reload
@@windows
cd starter
python -m uvicorn orders_api:app --port 9001 --reload
@@end

Leave it running. `--reload` restarts the server whenever you save a Python file. Open a **second** terminal in `F1_code`, activate the environment again, and go into `starter`:

@@curl
curl -i http://127.0.0.1:9001/v1/orders/ord_0001
@@end

On Windows type `curl.exe`. In Windows PowerShell plain `curl` is a different command.

```text title="Expected (some headers left out)"
HTTP/1.1 200 OK
content-type: application/json
x-request-id: f095a7a33fbe4a1688dae01f94ae4eaf

{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":510,"refunded":0,"created_at":"2026-11-20T00:00:00Z"}
```

Your request ID will be different. The server terminal shows the same ID.

### Step 3. Add the cursor

First ask for a list. It fails with `501`, because the cursor is missing:

@@curl
curl "http://127.0.0.1:9001/v1/orders?limit=2"
@@end

Now do the three `step 3` TODOs:

1. `encode_cursor`: make a dictionary with `after` (the row's `created_at` and `id`) and `filters`. Turn it into JSON, then into URL-safe Base64 text.
2. `decode_cursor`: reverse it. Any failure becomes `HTTPException(422, ...)`. So does a cursor whose filters differ.
3. `find_orders`: use the position in the `WHERE` part, and add `id` to the sort.

Run these from the `F1_code` folder:

@@shell
python -m pytest -q tests -k "cursor or midway"
@@windows
python -m pytest -q tests -k "cursor or midway"
@@end

```text title="Expected last line"
11 passed, 23 deselected
```

Run the `curl` again. The newest orders are `ord_0250` and `ord_0249`, followed by a long `next_cursor`.

### Step 4. Make filters fail loudly

Try the misspelt filter before you change anything:

@@curl
curl "http://127.0.0.1:9001/v1/orders?staus=open&limit=1"
@@end

It returns `ord_0250`, which is `delivered`. Add the missing line to `ListQuery` and run the same command again:

```json title="Expected after the change"
{"detail":[{"type":"extra_forbidden","loc":["query","staus"],"msg":"Extra inputs are not permitted","input":"open"}]}
```

@@shell
python -m pytest -q tests -k "filters or bad_query"
@@windows
python -m pytest -q tests -k "filters or bad_query"
@@end

```text title="Expected last line"
6 passed, 28 deselected
```

### Step 5. Add refunds

Complete `RefundIn`, then `create_refund`. The order of work is: take the write lock, read the order, refuse a cancelled order, refuse more than what is left, insert, commit. Roll back on any error.

@@curl
curl -i -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0001/refunds
@@end

`-d` sends a body and makes `curl` use `POST`. The `@` reads it from a file, which avoids quoting problems on Windows. Run it twice, then send the bad file:

@@curl
curl -i -H "Content-Type: application/json" -d "@refund_bad.json" http://127.0.0.1:9001/v1/orders/ord_0001/refunds
@@end

| Call | Expected |
|---|---|
| First `refund.json` | `201`, a refund with an ID starting `ref_` |
| Second `refund.json` | `409`, `Only 10 left to refund` |
| `refund_bad.json` | `422`, `Input should be greater than 0` |

@@shell
python -m pytest -q tests -k refund
@@windows
python -m pytest -q tests -k refund
@@end

```text title="Expected last line"
7 passed, 27 deselected
```

To start again with fresh data, stop the server, delete `orders.db` and start it again.

### Step 6. Make it misbehave

Complete the middleware. Think about where each failure goes. The `503` happens before the work. The delay happens after it.

@@shell
python -m pytest -q tests -k "503 or delay"
@@windows
python -m pytest -q tests -k "503 or delay"
@@end

```text title="Expected last line"
2 passed, 32 deselected
```

Now run step 2's `curl` ten times. You should see about two `503` answers. It is random, so none or four is also normal. A call that hangs for 10 seconds is the slow case.

### Step 7. Release version 2

Add the v2 models and the two v2 routes, reusing `find_orders` and `find_order`. Then set the two headers in `v1_is_ending`:

- `Deprecation: @1798761600`, which is 1 January 2027 in Unix seconds
- `Sunset: Fri, 31 Dec 2027 23:59:59 GMT`

The two headers really do use [different date formats](https://www.rfc-editor.org/rfc/rfc9745.html).

@@curl
curl http://127.0.0.1:9001/v2/orders/ord_0001
@@end

```json title="Expected"
{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":{"value":510,"currency":"INR"},"refunded":{"value":500,"currency":"INR"},"created_at":"2026-11-20T00:00:00Z"}
```

`refunded` is 500 if you kept the refund from step 5.

@@shell
python -m pytest -q tests -k v1_shape
@@windows
python -m pytest -q tests -k v1_shape
@@end

```text title="Expected last line"
1 passed, 33 deselected
```

### Step 8. Read all 250 through the failures

Run the starter client a few times from the `starter` folder:

@@shell
python read_all.py
@@windows
python read_all.py
@@end

It needs five pages, and each one has a 1 in 5 chance of a `503`. Some requests also stall for longer than the 2-second timeout. About three runs in four will crash with `HTTPStatusError` or `ReadTimeout`. Complete `get_page`, then run it again:

```text title="Expected (the number of failures varies)"
  503 on attempt 1, request_id=5a4480700a4c46e9936851390ae7f0b1
  503 on attempt 1, request_id=6f396f8ed6a741f4858ba0056386dd02
Read 250 orders, 250 unique
```

Search the server log for one of those IDs. You will see the `503` and the later `200` together.

Finish with the full suite:

@@shell
python -m pytest -q tests
@@windows
python -m pytest -q tests
@@end

```text title="Expected last line"
31 passed, 3 skipped
```

The last of those tests runs the course's own `crm_client.py` against your API. Module I2 depends on it.

## Break it on purpose {#break}

### Failure 1. Pay a refund twice

Stop the server. Start it again with every request slow:

@@shell
ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=1 ORDERS_SLOW_SECONDS=3 python -m uvicorn orders_api:app --port 9001
@@windows
$env:ORDERS_FAIL_RATE="0"; $env:ORDERS_SLOW_RATE="1"; $env:ORDERS_SLOW_SECONDS="3"
python -m uvicorn orders_api:app --port 9001
@@end

Send the same refund twice, giving up after 1 second each time:

@@curl
curl -sS --max-time 1 -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0101/refunds
@@end

**What you see:** `curl: (28) Operation timed out` both times.

**Diagnose it:** read the order (this takes 3 seconds) and look at `refunded`.

@@curl
curl http://127.0.0.1:9001/v1/orders/ord_0101
@@end

It says `1000`. The server log has two lines ending in `/refunds -> 201`. That is the signature of this bug: the client logged failures and the server logged successes. A client log alone would never show it.

**Fix:** none yet. Do not retry this `POST`. Module I2 adds the key.

On Windows, clear the settings afterwards with `Remove-Item Env:ORDERS_*`.

### Failure 2. Lose ten orders without an error

In `find_orders`, remove the tie-break in two places:

```python title="Change these lines"
        where.append("created_at < ?")
        args.append(decode_cursor(q.cursor, filters)[0])
```

```python title="And the sort"
        "ORDER BY created_at DESC LIMIT ?", [*args, q.limit + 1]).fetchall()
```

Restart the server with `ORDERS_FAIL_RATE=0` and `ORDERS_SLOW_RATE=0`, then run `read_all.py`:

```text title="What you see first"
Read 250 orders, 250 unique
```

It looks correct. Now change `"limit": 50` to `"limit": 48` in `read_all.py` and run it again:

```text title="What you see next"
Read 240 orders, 240 unique
```

**Diagnose it:** the seed data has five orders per timestamp. Pages of 50 always end exactly between two groups, which hides the bug. Pages of 48 end inside a group, and "older than this time" drops the rest of that group. When a count is wrong, compare the last row of one page with the first row of the next and look for equal sort values.

**Fix:** put both lines back. The tests use page sizes 1, 7, 50 and 100 for this reason.

### Failure 3. Ask for open orders, get everything

Change `extra="forbid"` to `extra="ignore"` and request `?staus=open&limit=3`.

**What you see:** `200`, with orders whose statuses are `delivered`, `shipped` and `open`.

**Diagnose it:** nothing in the status code or log helps. The clue is in the data, where a filtered list contains rows that break the filter. Clients of systems you do not control should check this themselves. The course's ServiceNow adapter in I7 does.

**Fix:** put `forbid` back.

## Challenge lab {#challenge}

Two support agents work on order `ord_0004` at the same time. Stop them from overwriting each other.

Create `starter/orders_api_challenge.py`. It should import the app from `orders_api` and add the following:

- `GET /v2/orders/{order_id}` returns an `ETag` header.
- `PATCH /v2/orders/{order_id}` accepts `{"status": "shipped"}` and changes only the status.
- A missing `If-Match` gives `428`. An old one gives `412`. A bad status gives `422`. An unknown order gives `404`.
- A successful change returns `200`, the new order and its new `ETag`.
- Two requests with the same tag, arriving at the same moment, must not both succeed.

@@shell
python -m pytest -q tests/test_challenge.py
@@windows
python -m pytest -q tests/test_challenge.py
@@end

You are done when it prints `3 passed`.

@@hide Hint 1: what to use as the tag
Hash the JSON the client would see, and wrap the result in double quotes. The quotes are part of the ETag format. Do not use Python's `hash()`, because it gives different text values each time the server restarts.
@@end

@@hide Hint 2: the race
Look at how `create_refund` avoids two winners. Your check and your `UPDATE` need the same protection.
@@end

@@hide Hint 3: two routes with the same path
FastAPI uses the first route that matches, and `orders_api` already has a `GET` for this path. Either add the header in the original function, or remove the old route from `app.router.routes` before you add yours.
@@end

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the complete files are shown in the [code walkthrough](#code). Check the supplied version with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
34 passed
```

@@hide Show the challenge solution
@@code solution/orders_api_challenge.py

- **The tag is a hash of `OrderV2`**, the exact thing the client saw. A refund changes `refunded` and therefore the tag. An agent that decided before the refund must look again.
- **`412` includes the current ETag**, which helps with debugging. The client should still read the order before it decides.
- **The file extends the lab's app**, which keeps your lab code untouched.
@@end

@@hide Show the challenge tests
@@code tests/test_challenge.py
@@end

@@hide Show the lab tests
@@code tests/test_orders_api.py
@@end

## Common mistakes {#mistakes}

### Hiding errors inside a 200

```python title="Wrong"
return {"error": True, "message": "Order not found"}
```

Monitoring counts this as a success, and `raise_for_status()` does nothing.

```python title="Right"
raise HTTPException(404, "Order not found")
```

### Retrying everything

```python title="Wrong"
for _ in range(5):
    try:
        return http.post(url, json={"amount": 500}).raise_for_status()
    except Exception:
        pass
```

It repeats a `422` that can never work, repeats a refund that may have worked, does not wait, and returns `None` in the end as if nothing happened.

```python title="Right, until the API supports idempotency keys"
r = http.post(url, json={"amount": 500})
r.raise_for_status()
# On a timeout: do not resend. Read the order, compare `refunded`, or ask a person.
```

### Checking before the lock

```python title="Wrong"
order = find_order(db, order_id)
if body.amount <= order["amount"] - order["refunded"]:
    db.execute("INSERT INTO refunds ...")
```

Two requests can both read the old balance.

```python title="Right"
db.execute("BEGIN IMMEDIATE")
order = find_order(db, order_id)  # nobody else can write now
```

### Sending a `+` in a URL

```text title="Wrong"
/v1/orders?created_after=2026-12-01T00:00:00+05:30
```

In a query string `+` means a space. The server receives a broken date and answers `422`.

```python title="Right: let the library encode it"
http.get("/orders", params={"created_after": "2026-12-01T00:00:00+05:30"})
```

### Editing v1 because "nobody uses it"

Changing `amount` from a number to an object in `/v1` makes old clients fail when they do arithmetic, possibly hours later and far from the cause. Add `/v2`, then use your logs to find out who still calls `/v1`.

## Interview preparation {#interview}

Say each answer aloud in about 60 seconds before you open it.

@@interview

## Quiz {#quiz}

Ten questions. Choose an answer to see the explanation.

@@quiz

## One-page summary {#summary}

### Key rules

1. A timeout means "no answer arrived". It says nothing about the work.
2. Retry only when the same request can succeed later **and** repeating it is safe.
3. `GET`, `PUT` and `DELETE` are idempotent. `POST` is not. `PATCH` is not guaranteed.
4. One idempotency key per business action, reused on every attempt.
5. Page with a cursor over a sort order that has no ties and does not change.
6. Stop when `next_cursor` is `null`, never on a short page.
7. Servers refuse unknown input. Clients ignore unknown output.
8. A breaking change needs a new version. Read the same data for both.
9. Send `If-Match` when two writers can touch one record. After a `412`, read and decide again.
10. Put a request ID on every call and in every log line.

### Decision table

| You got | `GET` | `POST` without a key |
|---|---|---|
| Timeout or lost connection | Retry with a wait and a limit | Do not resend. Check the state first |
| `400`, `404`, `422` | Fix the request | Fix the request |
| `401` | New token, then once more | New token, then once more |
| `403` | Stop | Stop |
| `409` | Read the state | Read the state |
| `412` | Not usual on a plain `GET` | Read again, decide again |
| `429` | Wait for `Retry-After` | Resend only if the provider says rejected calls do no work |
| `500`, `502`, `503`, `504` | Retry with a wait and a limit | Do not resend. Check the state first |

A `401` is refused before the work, which is why one more try after a new token is reasonable even for a `POST`.

### Commands

| Task | Command |
|---|---|
| Start the API | `python -m uvicorn orders_api:app --port 9001` |
| Turn failures off | Set `ORDERS_FAIL_RATE=0` and `ORDERS_SLOW_RATE=0` before starting |
| See status and headers | `curl -i URL` |
| Send JSON | `curl -i -H "Content-Type: application/json" -d "@refund.json" URL` |
| Limit the wait | `curl --max-time 1 URL` |
| Run the tests | `python -m pytest -q tests` |
| Reset the data | Stop the server and delete `orders.db` |

## Project step {#project}

Add the Orders API to ResolveDesk.

1. If you have not done so, unzip `Claude_API_Course_Code.zip`. You get a `resolvedesk` folder.
2. Copy your finished `orders_api.py`, `read_all.py`, `refund.json` and `refund_bad.json` from `starter/` into it. Do not copy `orders.db`. The existing `.gitignore` already excludes it.
3. Make a folder `resolvedesk/tests_f1` and copy `test_orders_api.py` into it. Also copy the version of `conftest.py` below.
4. In the ResolveDesk README, add the start command, port 9001 and the three `ORDERS_` settings.

```python title="resolvedesk/tests_f1/conftest.py"
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def app(tmp_path):
    from orders_api import Chaos, app
    app.state.db_path = str(tmp_path / "orders.db")
    app.state.chaos = Chaos(fail_rate=0, slow_rate=0, slow_seconds=0)
    return app


@pytest.fixture
def api(app):
    return TestClient(app)
```

Install the starter's `requirements.txt` and run `python -m pytest -q` inside `resolvedesk`. The expected last line is `33 passed, 1 skipped`: the starter's 2 tests, your 31, and one skipped test that would call the real Claude API.

The existing `crm_client.py` needs no change. It asks for `/orders/...`, so give its HTTP client `base_url="http://127.0.0.1:9001/v1"`.

**The API has no login yet.** Anyone who can reach it can read every order and create refunds. Keep uvicorn's default address, `127.0.0.1`, which only your own machine can reach. Do not start it with `--host 0.0.0.0`.

### Done when

@@checklist
Every endpoint answers through curl, and bad input gives 422
read_all.py prints "Read 250 orders, 250 unique" with failures switched on
A misspelt filter gives 422
/v1 still returns amount as a number after /v2 ships
I paid a refund twice on purpose and found the proof in the server log
I can explain why the 503 comes before the work and the delay comes after it
python -m pytest -q passes inside resolvedesk
@@end

**Next:** F2 adds a login to this API, with tokens that expire after 60 seconds.
