# F1 — HTTP and REST Foundations: From Fundamentals to Production

Build the mock Orders API, then learn to call it without paying a refund twice.

> Original lessons, code, diagrams and labs retained. Added two production lessons, two lab steps, and additional interview/quiz scenarios. The original lab remains intact; the code archive now includes the production extension. Vendor-specific details retained from the dated original lesson; check its linked docs before live use.

## Contents

- [Part 1 — Understanding the fundamental problem](#part-1)
  - [1. Overview](#overview)
  - [2. The problem](#problem)
- [Part 2 — HTTP semantics and safe requests](#part-2)
  - [3. Lesson 1. What travels between two programs](#lesson-1)
  - [4. Lesson 2. Sending the same request twice](#lesson-2)
  - [5. Lesson 3. Status codes are instructions](#lesson-3)
- [Part 3 — API contracts, pagination and concurrent changes](#part-3)
  - [6. Lesson 4. Reading a list that keeps changing](#lesson-4)
  - [7. Lesson 5. A contract that can grow](#lesson-5)
  - [8. Lesson 6. Two writers, one record](#lesson-6)
- [Part 4 — Production engineering: beyond the lab](#part-4)
  - [9. End-to-end deadlines and bounded retries](#deadline-budget)
  - [10. Resumable pagination and atomic checkpoints](#durable-sync)
- [Part 5 — Implementation: code walkthrough](#part-5)
  - [11. Code walkthrough](#code)
- [Part 6 — Hands-on lab and deliberate failure testing](#part-6)
  - [12. Guided lab](#lab)
  - [13. Break it on purpose](#break)
  - [14. Challenge lab](#challenge)
  - [15. Solutions](#solutions)
- [Part 7 — Common production mistakes](#part-7)
  - [16. Common mistakes](#mistakes)
- [Part 8 — Interview preparation and knowledge checks](#part-8)
  - [17. Interview preparation](#interview)
  - [18. Quiz](#quiz)
- [Part 9 — Revision and ResolveDesk project milestone](#part-9)
  - [19. One-page summary](#summary)
  - [20. Project step](#project)

<a id="part-1"></a>

## Part 1 — Understanding the fundamental problem



<a id="overview"></a>

### 1. Overview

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



<a id="problem"></a>

### 2. The problem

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



<a id="part-2"></a>

## Part 2 — HTTP semantics and safe requests



<a id="lesson-1"></a>

### 3. Lesson 1. What travels between two programs

#### The idea

HTTP is an exchange of two text messages. The client sends a **request**. The server sends one **response**. The server does not have to remember the previous exchange, which is why each request carries everything needed to understand it. That property is called being **stateless**, and you will meet it again in F3, because the Claude API works this way too.

**Think of a form handed over a counter.** The form says what you want and who you are. The clerk hands back a stamped reply. If you come back tomorrow, you fill in a new form.

#### Step by step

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

#### Worked example

This is a real exchange with the API you are about to build.

**Request**

```text
GET /v1/orders/ord_0001 HTTP/1.1
Host: 127.0.0.1:9001
Accept: application/json
X-Request-ID: ticket-42
```

**Response (date, server and version headers left out)**

```text
HTTP/1.1 200 OK
content-type: application/json
x-request-id: ticket-42

{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":510,"refunded":0,"created_at":"2026-11-20T00:00:00Z"}
```

The server repeats `ticket-42` in its answer and writes it to its log. One search for that text now finds the same request on both sides.

#### In production

An agent that handles one ticket may call four systems. Without a shared request ID, matching their logs means guessing from timestamps. The cost is small: one header and one field per log line.

There is a trap. The ID comes from outside, so it is untrusted. If you log whatever arrives, someone can send fake text or a huge value into your logs. Our API accepts only letters, digits, `_` and `-`, up to 64 characters, and makes its own ID otherwise.

#### Check yourself

<details>
<summary>A client sends JSON but forgets `Content-Type`. Why might the server refuse a perfectly good body?</summary>

The body is only bytes. `Content-Type` tells the server how to read them. Without it, the server has to guess or refuse. FastAPI, by default, does not treat such a body as JSON and answers `422`.

</details>

<details>
<summary>What is the difference between `Content-Type` and `Accept`?</summary>

`Content-Type` describes the body you are sending now. `Accept` describes the format you would like in the reply. A `GET` usually has `Accept` and no `Content-Type`, because it has no body.

</details>



<a id="lesson-2"></a>

### 4. Lesson 2. Sending the same request twice

#### The idea

Networks lose messages. When no answer arrives, the client knows one thing: no answer arrived. It cannot tell whether the request was lost on the way there or the reply was lost on the way back.

The useful question becomes: **if I send it again, can it do harm?** A request is **idempotent** when sending it several times has the same intended effect on the server as sending it once.

**Think of a lift button.** Pressing "3" five times still takes you to floor 3 once. A vending machine button is different: every press drops another can.

#### Step by step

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

#### Try it: where did the message get lost?

Choose an action, a failure and a client rule. Then step through it. Compare what the client believes with what the server did.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Orders API
  participant D as Database
  C->>S: POST refund 500
  S->>D: save refund 1
  S--xC: 201 is lost, client times out
  Note over C: Believes: unknown
  C->>S: POST refund 500 again
  alt no idempotency key
    S->>D: save refund 2
    S-->>C: 201, total refunded is 1000
  else same key as before
    S->>D: find the saved result
    S-->>C: 201, total refunded is still 500
  end
```

Total refunded for every combination (the second attempt always gets through):

| Action | What fails | Give up | Always retry | Retry only if safe |
|---|---|---|---|---|
| `POST`, no key | Request lost | ₹0, client unsure | ₹500 | ₹0, client unsure |
| `POST`, no key | `503` before the work | ₹0, client sees `503` | ₹500 | ₹0, client sees `503` |
| `POST`, no key | Reply lost after the work | ₹500, client unsure | **₹1,000, paid twice** | ₹500, client unsure |
| `POST` with a key | Request lost | ₹0, client unsure | ₹500 | ₹500 |
| `POST` with a key | `503` before the work | ₹0, client sees `503` | ₹500 | ₹500 |
| `POST` with a key | Reply lost after the work | ₹500, client unsure | ₹500 | ₹500 |
| `GET` | Any of the three | No data | Order read | Order read |

"Request lost" and "reply lost" look identical to the client. Always retrying is right in one and pays twice in the other.

#### Worked example

The server saves a refund, then stalls for 3 seconds. The client waits only 1 second. It runs the same command twice:

macOS or Linux:

```bash
curl -sS --max-time 1 -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0101/refunds
```

Windows PowerShell:

```powershell
curl.exe -sS --max-time 1 -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0101/refunds
```

**Output, both times**

```text
curl: (28) Operation timed out after 1002 milliseconds with 0 bytes received
```

Two failures, as far as the client can tell. Now ask the server:

**GET /v1/orders/ord_0101**

```json
{"id":"ord_0101","customer_id":"cust_001","status":"shipped","amount":1510,"refunded":1000,"created_at":"2026-11-30T00:00:00Z"}
```

`refunded` is 1000. Both refunds went through.

#### In production

For money, messages and anything a person will notice, decide how a repeat is recognised **before** you write the retry. Keys have a cost: the server must store them, and it must save the key and the work in one database transaction, or a crash between the two brings the bug back.

The lab API does **not** support keys yet. It ignores the header, exactly like many real systems. You will add support in I2.

#### Check yourself

<details>
<summary>A `DELETE` returns `204`. You repeat it and get `404`. Is `DELETE` still idempotent?</summary>

Yes. After one call or two, the record is gone. Idempotency is about the state of the server, and the reply is allowed to differ.

</details>

<details>
<summary>A teammate creates a new random idempotency key inside the retry loop. What goes wrong?</summary>

Each attempt has a new name, so the server sees each one as a new action and does the work again. The key must be created once per business action, outside the loop, and reused by every attempt.

</details>



<a id="lesson-3"></a>

### 5. Lesson 3. Status codes are instructions

#### The idea

A status code tells a **program** what to do next, before it reads the body. The first digit gives the family. `2xx` means it worked. `4xx` means something about the request must change. `5xx` means the server or the path to it had a problem.

**Think of a delivery that comes back to you.** "Address does not exist" means fix the label. "Depot closed today" means send the same parcel tomorrow. Posting the wrong address again changes nothing.

#### Step by step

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

#### Worked example

Order `ord_0001` is worth ₹510. Send a ₹500 refund twice, then a refund of ₹-5:

| Request | Status | Body |
|---|---|---|
| First ₹500 | `201 Created` | `{"id":"ref_e25abc2e6ed9","order_id":"ord_0001","amount":500, ...}` |
| Second ₹500 | `409 Conflict` | `{"detail":"Only 10 left to refund"}` |
| ₹-5 | `422 Unprocessable Content` | `... "msg":"Input should be greater than 0","input":-5 ...` |

`-5` can never be right, whatever the order looks like, which makes it `422`. The second `500` is a valid amount that clashes with what has already been refunded. That is `409`.

The balance check stopped a double refund here only because the order was small. In lesson 2 the order was worth ₹1,510, and both refunds passed. A business rule can hide a retry bug until a larger order arrives.

#### In production

Status codes drive dashboards, load balancers, alerts and client libraries. Return `200` with `"error": true` and all four report that things are fine.

Keep internal details out of error bodies. A stack trace helps an attacker more than a client. Our API returns `Internal error` with a request ID, and the full trace goes to the log under the same ID. If you need a standard shape for error bodies, [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html) defines one. The lab keeps FastAPI's own `detail` field.

#### Check yourself

<details>
<summary>An API answers `401`. Your code gets a fresh token, tries again and receives `401` again. What next?</summary>

Stop and report it. The new token was refused too, which points to a wrong credential, audience or clock. Looping on it can lock the account or overload the login server.

</details>

<details>
<summary>Why does `503` on a `GET` get a retry when `503` on a refund `POST` does not?</summary>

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

</details>



<a id="part-3"></a>

## Part 3 — API contracts, pagination and concurrent changes



<a id="lesson-4"></a>

### 6. Lesson 4. Reading a list that keeps changing

#### The idea

A list of 2 million orders cannot travel in one response, so APIs send **pages**. The hard part is remembering your place while other people add and remove rows.

There are two ways to remember it:

- **Offset:** "skip the first 50, give me the next 50." Your place is a **count**.
- **Cursor:** "give me the 50 that come after order X." Your place is a **row**.

**Think of reading a queue of people.** "Start from the 51st person" goes wrong when someone at the front leaves. "Start after Meera" still works.

#### Try it: change the list between two pages

Both readers start with the same ten orders, newest first, three per page. Read a page, change the data, then keep reading.

Ten orders, numbered 10 (newest) to 1. Both readers have already read page 1: orders 10, 9 and 8.

| Between the pages | Offset reads next | Cursor reads next | Result with offset |
|---|---|---|---|
| Nothing changes | 7, 6, 5 | 7, 6, 5 | Correct |
| Order 11 arrives | **8**, 7, 6 | 7, 6, 5 | Order 8 is read twice |
| Order 9 is deleted | 6, 5, 4 | 7, 6, 5 | **Order 7 is never read** |

Offset asks for "rows 4 to 6 of whatever the list is now". The cursor asks for "the three after order 8". The cursor does not see order 11 either, because 11 sorts above the place it has already passed.

#### Step by step

Our cursor works like this:

1. Sort by `created_at`, newest first, then by `id`. Several orders can share one `created_at`. The unique `id` breaks the tie, which gives every row one fixed position.
2. Fetch `limit + 1` rows. If the extra row exists, there is another page.
3. Take the last row you are returning. Pack its `created_at` and `id` into the cursor.
4. For the next page, ask the database for rows that sort after that position: `WHERE (created_at, id) < (?, ?)`.

The cursor is encoded as Base64 and the client is told to treat it as opaque, meaning "send it back, do not look inside". You can then change what is in it later. Base64 is only an encoding and **hides nothing**. Never put a secret in a cursor, and check everything in it when it comes back.

#### Worked example

**GET /v1/orders?limit=2 (each order shortened)**

```json
{"data":[{"id":"ord_0250","created_at":"2026-12-14T12:00:00Z"},
         {"id":"ord_0249","created_at":"2026-12-14T12:00:00Z"}],
 "next_cursor":"eyJhZnRlciI6IFsiMjAyNi0xMi0xNFQxMjowMDowMFoiLCAib3JkXzAyNDkiXSwgImZpbHRlcnMiOiB7fX0="}
```

Decoded, that cursor says:

**Inside the cursor**

```json
{"after": ["2026-12-14T12:00:00Z", "ord_0249"], "filters": {}}
```

Both orders have the same time. With `created_at` alone as the position, "older than 12:00" would skip the other three orders from that moment. You will trigger this bug in the lab.

On the last page `next_cursor` is `null`. That is the only signal to stop. A short page is not one.

#### In production

| | Offset | Cursor |
|---|---|---|
| Jump to page 37 | Easy | Not possible |
| Rows added or removed midway | Repeats or skips | Keeps its place |
| Deep pages | The database still walks past the skipped rows | An index goes straight to the position |
| Good for | Small admin tables | Exports, sync jobs, agents |

A cursor is not a frozen copy of the data. Orders created after you started sort above your position, and this walk will not see them. If a row's sort value changes midway, it can move past you. Sort by something that never changes, such as `created_at`. Avoid `updated_at` unless you have planned for repeats.

#### Check yourself

<details>
<summary>A client stops when a page has fewer rows than `limit`. Why is that risky?</summary>

Some APIs return short pages in the middle, for example when they remove rows you may not see after fetching them. The client would stop early and lose data without an error. Follow `next_cursor` until it is `null`.

</details>

<details>
<summary>Why does our API refuse a cursor that was made with a different filter?</summary>

The position was calculated inside one filtered list. Used with another filter, it would start at a point that means nothing there and silently leave out rows. A `422` makes the client's bug visible.

</details>



<a id="lesson-5"></a>

### 7. Lesson 5. A contract that can grow

#### The idea

An API is a promise to programs you cannot see. Two habits keep that promise useful. **Refuse input you do not understand**, and **never change the meaning of output that people already use**.

**Think of a wall socket.** You may add a second socket beside it. If you change the shape of the holes, every appliance in the building stops working.

#### Step by step: filters

1. List the filters you support. Ours are `status`, `created_after`, `customer_id`, `limit` and `cursor`.
2. Give each one a type and a range.
3. Answer `422` for any other name and any bad value.

FastAPI ignores unknown query parameters by default. Declaring them as one Pydantic model with [`extra="forbid"`](https://fastapi.tiangolo.com/tutorial/query-param-models/#forbid-extra-query-parameters) (FastAPI 0.115 or newer) turns them into errors.

A filter is also **not a permission**. `?customer_id=cust_001` narrows a search. It does not prove that the caller may see that customer. That check must come from the caller's verified identity, which you add in F2 and E3.

#### Step by step: versions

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

#### Worked example

One row in the database, two shapes outside:

**GET /v1/orders/ord_0001**

```json
{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":510,"refunded":0,"created_at":"2026-11-20T00:00:00Z"}
```

**GET /v2/orders/ord_0001**

```json
{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":{"value":510,"currency":"INR"},"refunded":{"value":0,"currency":"INR"},"created_at":"2026-11-20T00:00:00Z"}
```

And a misspelt filter:

**GET /v1/orders?staus=open gives 422**

```json
{"detail":[{"type":"extra_forbidden","loc":["query","staus"],"msg":"Extra inputs are not permitted","input":"open"}]}
```

#### In production

Agents make loud failure more valuable. A person who sees 250 orders where 62 were expected may stop and think. A model reads what it is given and carries on.

Two versions cost real work: tests, docs and support for both. Prefer adding an optional field over making a new version. In our mock, amounts are whole rupees. Many payment APIs use the smallest unit, such as paise. Check that before your first live call, because a mistake is wrong by a factor of 100.

#### Check yourself

<details>
<summary>You add an optional `gift_message` field to the response. Is that a breaking change?</summary>

Normally no. A client that reads only the fields it knows will not notice. It can still break a client that rejects unknown fields, which is why the rule for clients is to ignore them.

</details>

<details>
<summary>Why keep one database query for both versions?</summary>

Two queries drift apart. A fix lands in one and is forgotten in the other. With shared reading code, the versions can differ only in how the result is presented.

</details>



<a id="lesson-6"></a>

### 8. Lesson 6. Two writers, one record

#### The idea

Two agents read the same order. Both see `open`. One sets it to `shipped`. A second later the other sets it to `cancelled`, based on what it read earlier. The first change is gone and nobody was told. This is a **lost update**.

The cure is for each writer to say **which version** it is changing. If the record has moved on, the server refuses.

**Think of editing a shared printed draft.** You hand in your edits marked "based on draft 4". If the editor already has draft 5, you get your page back and must read the new one first.

#### Step by step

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

#### Worked example

These are the real answers from the challenge solution. Both agents hold the tag `"d2ae6c67b1ee20f6"`.

| Agent | Sends | Gets |
|---|---|---|
| A | `{"status":"shipped"}` with the tag | `200`, `etag: "78f4b1c58673331b"` |
| B | `{"status":"cancelled"}` with the same tag | `412`, `{"detail":"Order changed since you read it"}` |

B now reads the order again, sees `shipped`, and can decide whether cancelling still makes sense.

#### In production

This approach is called **optimistic concurrency**: assume clashes are rare and detect them when they happen. The alternative is a lock, where the first reader blocks everyone else. Locks suit very short work. An agent may think for 30 seconds, or wait an hour for a human to approve. A lock held that long stops the business.

When you get a `412`, do not fetch the new tag and resend the same change automatically. That overwrites the other person's work, which is the bug you were preventing. Read, decide again, then write.

#### Check yourself

<details>
<summary>Is a `PATCH` with `If-Match` safe to repeat after a timeout?</summary>

It is safe in the sense that it cannot be applied twice. If the first attempt worked, the tag has changed and the repeat gets `412`. Then you must read the record to learn whether the change you see is your own.

</details>

<details>
<summary>Why must the comparison happen inside the write transaction?</summary>

If the server checks first and writes later, another write can slip in between. Both requests would pass the check. Taking the write lock before the check closes that gap.

</details>



<a id="part-4"></a>

## Part 4 — Production engineering: beyond the lab



<a id="deadline-budget"></a>

### 9. End-to-end deadlines and bounded retries

A timeout is not a deadline. A timeout constrains one operation or phase of an HTTP call; a deadline constrains the entire user-visible operation, including waiting for a connection, attempts and backoff. A ResolveDesk ticket may require three downstream APIs. If each retries independently for 30 seconds, a 10-second service-level objective is already impossible.

**Example:** A support request arrives with 8 seconds left. The Orders API returns 503 after 2 seconds, with Retry-After of 3 seconds. You have 6 seconds left. Wait 3 seconds only if at least one useful attempt fits in the remaining 3 seconds. A Retry-After of 10 seconds means return a controlled unavailable outcome now, not sleep past the request's deadline.

#### The decision pipeline

1. Start with a monotonic deadline at entry; pass remaining time to downstream operations.
2. Classify the failure. A transient failure is not sufficient: the operation must also be safe to repeat. An unkeyed refund with a lost reply is an unknown outcome, not a retry candidate. Reconcile first.
3. Bound both attempts and total elapsed time. Count the initial attempt as attempt 1. Choose one retry owner per call chain; disable or account for other automatic retries.
4. Use capped exponential backoff with random jitter when there is no server instruction. If Retry-After is supplied and trusted, do not retry before it; if it cannot fit, defer/fail. Parse both delay-seconds and HTTP-date in the adapter.
5. Stop if the next attempt cannot fit its minimum execution window. A timeout on the client does not imply that work on the server stopped.

| Failure | Decision |
|---|---|
| GET times out | Retry only within the deadline and attempt budget |
| 429 with Retry-After longer than remaining time | Defer or return a retryable failure without another call |
| 503 before a confirmed safe read | Retry with jitter if budget allows |
| Refund POST times out with no deduplication guarantee | Mark outcome unknown and reconcile |
| 400 / 403 | Fix input or permissions; do not retry unchanged |

**Production details:** Record logical operation ID, attempt number, remaining budget, normalized failure and final disposition; preserve individual request IDs. A deadline is not a license to retry every transient failure. Add dependency-level retry budgets/circuit breakers when load spikes, and use bulkheads so an unhealthy Orders API does not starve the CRM client. Distinguish local timeout, remote rejection and unknown write outcome in the result contract. See [RFC 9110: idempotent methods](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2) and [Retry-After](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3).

#### Decision flow

```mermaid
flowchart TD
  A["Receive request: compute absolute deadline"] --> B
  B["Attempt with remaining time"] --> C
  C["Transient AND safe to repeat? If no → stop or reconcile"] --> D
  D["Retry-After / jitter fits deadline? If no → defer"] --> E
  E["Schedule next bounded attempt"]
```

#### Working implementation

Run the companion file [`deadline_retry_demo.py`](F1_Production_Ready_assets/deadline_retry_demo.py). This is a teaching simulation, not a drop-in production service.

```python
"""Offline policy simulation. Adapter must enforce an actual I/O deadline."""
from dataclasses import dataclass
from random import Random

@dataclass(frozen=True)
class Reply:
    status: int
    elapsed: float
    retry_after: float | None = None

def call_with_budget(replies, *, safe, budget=8.0, max_attempts=3):
    now, rng = 0.0, Random(42)
    for attempt, reply in enumerate(replies, 1):
        assert now < budget
        if reply.elapsed >= budget - now:
            return ("deadline", attempt, budget)
        now += reply.elapsed
        if 200 <= reply.status < 300:
            return ("ok", attempt, now)
        if not safe:
            return ("reconcile" if reply.status in {408, 500, 502, 503, 504}
                    else "stop", attempt, now)
        if reply.status not in {408, 429, 500, 502, 503, 504}:
            return ("stop", attempt, now)
        if attempt >= max_attempts:
            return ("attempt_budget", attempt, now)
        delay = (max(0.0, reply.retry_after)
                 if reply.retry_after is not None
                 else rng.uniform(0, min(2.0, 0.25 * 2 ** (attempt - 1))))
        if delay + 0.5 >= budget - now:
            return ("deadline", attempt, now)
        now += delay
    raise AssertionError("supply a reply for every scheduled attempt")

if __name__ == "__main__":
    assert call_with_budget([Reply(503, 2, 3), Reply(200, 1)], safe=True) == ("ok", 2, 6)
    assert call_with_budget([Reply(429, 2, 10)], safe=True) == ("deadline", 1, 2)
    assert call_with_budget([Reply(504, 2)], safe=False) == ("reconcile", 1, 2)
    assert call_with_budget([Reply(403, 1)], safe=True) == ("stop", 1, 1)
    assert call_with_budget([Reply(200, 9)], safe=True) == ("deadline", 1, 8)
    assert call_with_budget([Reply(503, 1, 0)] * 3, safe=True) == ("attempt_budget", 3, 3)
    print("6 scenarios passed: deadline, retry safety and attempt cap")
```

Expected output:

```text
6 scenarios passed: deadline, retry safety and attempt cap
```

#### Check yourself

What if the server finishes the refund after our deadline?

<details>
<summary>Show the answer</summary>

The caller no longer knows the result. A client timeout cannot undo the remote write; reconcile using an operation ID or the partner's idempotency/status interface, then decide under the current state.

</details>



<a id="durable-sync"></a>

### 10. Resumable pagination and atomic checkpoints

Cursor pagination prevents many offset problems, but it does not by itself make an export reliable. A laptop can crash after the client reads page 12 and before it saves the cursor. If the cursor is advanced separately from applying the data, either records are lost or work repeats. ResolveDesk must be able to resume after process restarts without silently missing orders.

**Worked example:** The upstream gives three pages with ID ranges 1–2, 3–4, 5–6 from a fixed snapshot. After writing page 2, the process crashes before committing its checkpoint. Both changes roll back. The next process reads page 2 again. Upsert by stable order ID and save the cursor in the same transaction. A crash after commit instead resumes from the following page.

| Strategy | Crash between write and checkpoint |
|---|---|
| Save cursor first | Missing rows |
| Write rows, then checkpoint separately | Duplicate work on replay |
| Upsert + checkpoint in one transaction | Either both committed, or neither |
| External side effects | Use a transactional outbox and idempotent consumers; database rollback cannot undo a remote payment |

#### Snapshot and reconciliation

At start, persist the export boundary (snapshot ID if supported, or agreed high-water mark with a stable tie-breaker). A plain high-water mark on creation time only bounds new inserts; it does not freeze edits or deletes. For updates, use the upstream's change feed, versioned records plus tombstones, or overlapping windows and periodic reconciliation. Reject a looped/expired cursor rather than treating it as completion. Use the explicit end marker, not a short page.

A checkpoint should be scoped to source, tenant, query/filter version and snapshot; never reuse a cursor for a changed query. Keep checkpoint age, source lag, unique record count, duplicates, page errors and reconciliation mismatch metrics. Compare expected IDs/counts where the source offers them, under the same snapshot. A successful 200 for every page is not proof of completeness.

The demo assumes immutable mock IDs, a stable snapshot, and one worker. In a multi-worker service coordinate ownership or use versioned checkpoint writes. For massive exports persist the state in the same durable database as the sink, or use a proven delivery protocol; across arbitrary systems exact-once transport is not guaranteed.

#### Decision flow

```mermaid
flowchart TD
  A["Capture source snapshot and read checkpoint"] --> B
  B["Fetch page using stored cursor"] --> C
  C["BEGIN transaction → idempotent upsert each row"] --> D
  D["Write next cursor in that same transaction"] --> E
  E["Commit → continue; crash → replay previous page"]
```

#### Working implementation

Run the companion file [`durable_sync_demo.py`](F1_Production_Ready_assets/durable_sync_demo.py). This is a teaching simulation, not a drop-in production service.

```python
"""Local SQLite demo. No network and no payment side effects."""
import sqlite3
import tempfile
from pathlib import Path

def init(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, amount INTEGER);
        CREATE TABLE IF NOT EXISTS checkpoint(id INTEGER PRIMARY KEY, cursor INTEGER);
        INSERT OR IGNORE INTO checkpoint VALUES(1, 0);
    """)

def sync_page(db, snapshot, *, crash=False):
    cursor = db.execute("SELECT cursor FROM checkpoint WHERE id=1").fetchone()[0]
    page = [row for row in snapshot if row[0] > cursor][:2]
    if not page:
        return False
    with db:
        db.executemany(
            "INSERT INTO orders VALUES(?,?) ON CONFLICT(id) DO UPDATE SET amount=excluded.amount", page)
        if crash:
            raise RuntimeError("simulated crash before checkpoint")
        db.execute("UPDATE checkpoint SET cursor=? WHERE id=1", (page[-1][0],))
    return True

if __name__ == "__main__":
    snapshot = [(i, i * 100) for i in range(1, 7)]
    with tempfile.TemporaryDirectory() as path:
        location = Path(path) / "sync.sqlite"
        db = sqlite3.connect(location)
        init(db)
        assert sync_page(db, snapshot)
        try:
            sync_page(db, snapshot, crash=True)
        except RuntimeError:
            pass
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 2
        assert db.execute("SELECT cursor FROM checkpoint").fetchone()[0] == 2
        db.close()
        db = sqlite3.connect(location)
        while sync_page(db, snapshot):
            pass
        assert db.execute("SELECT id,amount FROM orders ORDER BY id").fetchall() == snapshot
        assert db.execute("SELECT cursor FROM checkpoint").fetchone()[0] == 6
        db.close()
        print("Crash recovery passed: 6 orders, 6 unique, no missing rows")
```

Expected output:

```text
Crash recovery passed: 6 orders, 6 unique, no missing rows
```

#### Check yourself

Does a cursor guarantee that a nightly export represents a single consistent instant?

<details>
<summary>Show the answer</summary>

No. A cursor describes a traversal position, not a snapshot. Use a snapshot or change-feed contract, stable tie-breakers, atomic checkpointing and reconciliation. A creation-time boundary alone does not freeze updates/deletes.

</details>



<a id="part-5"></a>

## Part 5 — Implementation: code walkthrough



<a id="code"></a>

### 11. Code walkthrough

This is the complete lab solution in the order it appears in `orders_api.py`. Read it once for the reasons, then close it before you start the lab.

#### Setup and chaos settings

**solution/orders_api.py**

```python
import asyncio
import base64
import binascii
import json
import logging
import os
import random
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

log = logging.getLogger("uvicorn.error")  # uvicorn already prints this logger


def env_float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


@dataclass
class Chaos:
    """How badly the API behaves. Environment variables set it at startup."""
    fail_rate: float = field(default_factory=lambda: env_float("ORDERS_FAIL_RATE", 0.20))
    slow_rate: float = field(default_factory=lambda: env_float("ORDERS_SLOW_RATE", 0.05))
    slow_seconds: float = field(default_factory=lambda: env_float("ORDERS_SLOW_SECONDS", 10))


app = FastAPI(title="Mock Orders API")
app.state.chaos = Chaos()
app.state.db_path = os.getenv("ORDERS_DB", "orders.db")
```

- **`Chaos`** holds the three failure settings. They come from environment variables, which lets I3 raise the failure rate to 60% without a code change. Tests set them to zero. Random failures inside unit tests would make them pass one day and fail the next.
- **`log`** uses uvicorn's logger because it already prints to your terminal.

#### The database

**solution/orders_api.py**

```python
SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, status TEXT NOT NULL,
    amount INTEGER NOT NULL, currency TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS orders_newest ON orders (created_at, id);
CREATE TABLE IF NOT EXISTS refunds (
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders (id),
    amount INTEGER NOT NULL, created_at TEXT NOT NULL);
"""
STATUSES = ("open", "shipped", "delivered", "cancelled")


def utc_text(t: datetime) -> str:
    """Fixed-width UTC text, so sorting the text sorts the time."""
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ").zfill(20)


def seed(db: sqlite3.Connection) -> None:
    """250 synthetic orders. Every group of 5 shares one created_at."""
    start = datetime(2026, 11, 20, tzinfo=timezone.utc)
    rows = [(f"ord_{n:04d}", f"cust_{n % 20:03d}", STATUSES[n % 4], 500 + n * 10,
             "INR", utc_text(start + timedelta(hours=12 * ((n - 1) // 5))))
            for n in range(1, 251)]
    db.executemany("INSERT OR IGNORE INTO orders VALUES (?, ?, ?, ?, ?, ?)", rows)


def connect(path: str) -> sqlite3.Connection:
    # isolation_level=None: we open and close transactions ourselves
    db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def init_db(path: str) -> None:
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        if db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            seed(db)


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """One connection per request."""
    path = request.app.state.db_path
    init_db(path)  # ponytail: cheap check per request; use migrations for a real service
    with closing(connect(path)) as db:
        yield db


Db = Annotated[sqlite3.Connection, Depends(get_db)]
```

- **SQLite, one file.** In I2 you will kill the server during a refund and restart it. Data held in memory would vanish and the test would prove nothing.
- **`utc_text`** gives every time the same width and time zone. SQLite sorts these as text, and with a fixed format text order equals time order. Mix `+05:30` and `Z` in that column and the sorting breaks without an error.
- **`seed`** gives each group of five orders one shared `created_at`. That is deliberate, because real bulk imports do this and it exposes the tie bug from lesson 4.
- **`isolation_level=None`** stops Python from opening transactions for us. The refund code needs to choose when the lock is taken.
- **`get_db`** opens one connection per request and always closes it. FastAPI runs plain `def` routes in several threads. Sharing one connection would mix their transactions.

#### Request IDs and failures

**solution/orders_api.py**

```python
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


@app.middleware("http")
async def trace_and_misbehave(request: Request, call_next):
    sent = request.headers.get("x-request-id", "")
    request_id = sent if REQUEST_ID.fullmatch(sent) else uuid4().hex
    chaos: Chaos = request.app.state.chaos
    is_api = request.url.path.startswith(("/v1/", "/v2/"))

    if is_api and random.random() < chaos.fail_rate:
        # fails BEFORE the work: nothing was read or written
        response = JSONResponse({"detail": "Temporarily unavailable"}, 503,
                                headers={"Retry-After": "1"})
    else:
        try:
            response = await call_next(request)
        except Exception:
            log.exception("request_id=%s crashed", request_id)
            response = JSONResponse({"detail": "Internal error"}, 500)
        if is_api and random.random() < chaos.slow_rate:
            # slow AFTER the work: a refund is already saved when the client gives up
            await asyncio.sleep(chaos.slow_seconds)

    response.headers["X-Request-ID"] = request_id
    log.info("request_id=%s %s %s -> %s", request_id, request.method,
             request.url.path, response.status_code)
    return response
```

**Middleware** is code that runs around every request.

- **Where each failure happens matters.** The `503` comes before the work, and nothing is saved. The delay comes after the work, and the refund is already saved while the client waits. Put the delay first and you could never reproduce the double refund.
- **`fullmatch`** checks the whole ID. With `match`, only the start is checked: `ok user=admin refund=approved` would pass and put invented facts in your log.
- **The `except`** keeps the stack trace in the log and gives the client a short `500` with a request ID.
- **`asyncio.sleep`**, never `time.sleep`. This function shares one thread with every other request, and `time.sleep` would freeze them all.

#### Filters and cursor

**solution/orders_api.py**

```python
class ListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt filter gives 422

    status: Literal["open", "shipped", "delivered", "cancelled"] | None = None
    created_after: datetime | None = None
    customer_id: str | None = None
    limit: int = Field(50, ge=1, le=100)
    cursor: str | None = None

    def filters(self) -> dict[str, str]:
        """Only the filters in use, in the form they are stored."""
        try:
            after = utc_text(self.created_after) if self.created_after else None
        except OverflowError:  # year 1 or 9999, pushed out of range by its offset
            raise HTTPException(422, "created_after is out of range")
        found = {"status": self.status, "created_after": after,
                 "customer_id": self.customer_id}
        return {k: v for k, v in found.items() if v is not None}


def encode_cursor(row: sqlite3.Row, filters: dict[str, str]) -> str:
    raw = json.dumps({"after": [row["created_at"], row["id"]], "filters": filters})
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str, filters: dict[str, str]) -> tuple[str, str]:
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        created_at, order_id = data["after"]
        if not (isinstance(created_at, str) and isinstance(order_id, str)):
            raise TypeError("cursor values must be text")
        same = data["filters"] == filters
    except (binascii.Error, ValueError, KeyError, TypeError) as e:
        raise HTTPException(422, "Invalid cursor") from e
    if not same:
        raise HTTPException(422, "Cursor belongs to a different filter")
    return created_at, order_id


def find_orders(db: sqlite3.Connection, q: ListQuery) -> tuple[list[sqlite3.Row], str | None]:
    """One page, newest first, plus the cursor for the next page."""
    filters = q.filters()
    where, args = ["1 = 1"], []
    for name, value in filters.items():
        # names come from our own fixed list, values always go in as parameters
        where.append("created_at > ?" if name == "created_after" else f"{name} = ?")
        args.append(value)
    if q.cursor:
        where.append("(created_at, id) < (?, ?)")
        args += decode_cursor(q.cursor, filters)
    rows = db.execute(
        f"SELECT *, {REFUNDED} FROM orders WHERE {' AND '.join(where)} "
        "ORDER BY created_at DESC, id DESC LIMIT ?", [*args, q.limit + 1]).fetchall()
    page = rows[:q.limit]  # the extra row only tells us whether more exist
    more = len(rows) > q.limit
    return page, encode_cursor(page[-1], filters) if more else None


REFUNDED = ("(SELECT COALESCE(SUM(amount), 0) FROM refunds "
            "WHERE order_id = orders.id) AS refunded")


def find_order(db: sqlite3.Connection, order_id: str) -> sqlite3.Row:
    row = db.execute(f"SELECT *, {REFUNDED} FROM orders WHERE id = ?",
                     (order_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Order not found")
    return row
```

- **`extra="forbid"`** is one line and it prevents the third failure in the opening story.
- **`filters()`** converts values to their stored form first. `2026-12-01T05:30+05:30` and `2026-12-01T00:00Z` are the same moment and therefore produce the same cursor.
- **The SQL** contains only names from our own fixed list. Values travel separately as `?` parameters. Pasting a value into the string would allow SQL injection, where input is run as a command.
- **`decode_cursor`** treats the cursor as hostile input. Bad Base64, bad JSON and wrong types all become `422`. Without this they would be a `500`, which tells clients to retry a request that can never work.

#### Version 1

Version 1 and version 2 are two contracts of the same API, `/v1` and `/v2`. One server runs both at the same time. They differ in how they show money:

| | Version 1 | Version 2 |
|---|---|---|
| Read one order | `GET /v1/orders/ord_0001` | `GET /v2/orders/ord_0001` |
| `amount` | `510` | `{"value":510,"currency":"INR"}` |
| Refund route | Yes | Not yet |
| Planned end | 31 December 2027 | None |

Version 1 still works, but the server announces that it will be switched off. New clients should start on version 2, and existing clients should move to it.

**solution/orders_api.py**

```python
class OrderV1(BaseModel):
    id: str
    customer_id: str
    status: str
    amount: int  # whole rupees
    refunded: int
    created_at: str


class PageV1(BaseModel):
    data: list[OrderV1]
    next_cursor: str | None


def to_v1(row: sqlite3.Row) -> OrderV1:
    return OrderV1(**{name: row[name] for name in OrderV1.model_fields})


def v1_is_ending(response: Response) -> None:
    """Tell v1 readers that v2 exists and when v1 is due to stop."""
    response.headers["Deprecation"] = "@1798761600"  # 2027-01-01 00:00 UTC
    response.headers["Sunset"] = "Fri, 31 Dec 2027 23:59:59 GMT"


@app.get("/v1/orders", response_model=PageV1, dependencies=[Depends(v1_is_ending)])
def list_orders_v1(q: Annotated[ListQuery, Query()], db: Db):
    rows, next_cursor = find_orders(db, q)
    return PageV1(data=[to_v1(r) for r in rows], next_cursor=next_cursor)


@app.get("/v1/orders/{order_id}", response_model=OrderV1,
         dependencies=[Depends(v1_is_ending)])
def get_order_v1(order_id: str, db: Db):
    return to_v1(find_order(db, order_id))
```

- **`response_model`** is an allow-list for output. If someone adds an `internal_notes` column later, it will not leak into the response.
- **`v1_is_ending`** adds the announcement to every successful v1 read, as two headers. `Deprecation` holds a Unix timestamp, here 1 January 2027: from then on, v1 is discouraged. `Sunset` says when v1 is expected to stop.
- **The headers are only a notice.** No code switches v1 off on that date. Someone has to remove the routes. The mock keeps v1 running for the whole course.
- **The refund route does not get the headers.** It has no v2 replacement yet, and telling clients to leave with nowhere to go would be wrong. Clients of v2 still send refunds to `/v1/orders/{order_id}/refunds`.

#### Refunds

**solution/orders_api.py**

```python
class RefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int = Field(gt=0, strict=True)  # strict: "500" and 500.0 are refused


class RefundOut(BaseModel):
    id: str
    order_id: str
    amount: int
    created_at: str


@app.post("/v1/orders/{order_id}/refunds", status_code=201, response_model=RefundOut)
def create_refund(order_id: str, body: RefundIn, db: Db):
    """Not idempotent yet: sending it twice makes two refunds. I2 fixes that."""
    refund = RefundOut(id=f"ref_{uuid4().hex[:12]}", order_id=order_id,
                       amount=body.amount, created_at=utc_text(datetime.now(timezone.utc)))
    db.execute("BEGIN IMMEDIATE")  # take the write lock before reading the balance
    try:
        order = find_order(db, order_id)
        left = order["amount"] - order["refunded"]
        if order["status"] == "cancelled":
            raise HTTPException(409, "Order is cancelled")
        if body.amount > left:
            raise HTTPException(409, f"Only {left} left to refund")
        db.execute("INSERT INTO refunds VALUES (?, ?, ?, ?)",
                   (refund.id, order_id, refund.amount, refund.created_at))
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    return refund
```

- **`BEGIN IMMEDIATE`** takes the write lock before the balance is read. Without it, two requests could both read "510 left" and both pay ₹300. One of the tests sends eight at once and expects exactly one to win.
- **`strict=True`** refuses `"500"` and `500.0`. By default Pydantic would convert them. For money, a client sending text has a bug you want to hear about.
- **`except BaseException`** also covers cancellation. The lock must always be released.
- **It is not idempotent.** The docstring says so, because the next developer will otherwise assume it is.

#### Version 2

This is the version to use now, and it has no planned end. It exists because `"amount": 510` does not say which currency it means. Turning the number into an object would break every client that calculates with `amount`, so the new shape gets its own address and old clients keep working on `/v1`.

**solution/orders_api.py**

```python
class Money(BaseModel):
    value: int
    currency: str


class OrderV2(BaseModel):
    id: str
    customer_id: str
    status: str
    amount: Money
    refunded: Money
    created_at: str


class PageV2(BaseModel):
    data: list[OrderV2]
    next_cursor: str | None


def to_v2(row: sqlite3.Row) -> OrderV2:
    money = {name: Money(value=row[name], currency=row["currency"])
             for name in ("amount", "refunded")}
    return OrderV2(id=row["id"], customer_id=row["customer_id"], status=row["status"],
                   created_at=row["created_at"], **money)


@app.get("/v2/orders", response_model=PageV2)
def list_orders_v2(q: Annotated[ListQuery, Query()], db: Db):
    rows, next_cursor = find_orders(db, q)
    return PageV2(data=[to_v2(r) for r in rows], next_cursor=next_cursor)


@app.get("/v2/orders/{order_id}", response_model=OrderV2)
def get_order_v2(order_id: str, db: Db):
    return to_v2(find_order(db, order_id))
```

`to_v2` is the only new logic. It wraps each amount in `Money`. Reading, filtering and paging are shared with v1.

#### A client that survives

**solution/read_all.py**

```python
"""Read every order, page by page, from an API that fails and stalls.

Run: python read_all.py            all orders
     python read_all.py open       only one status"""
import random
import sys
import time
from collections.abc import Iterator
from uuid import uuid4

import httpx

BASE_URL = "http://127.0.0.1:9001/v1"
RETRYABLE = {429, 500, 502, 503, 504}


def get_page(http: httpx.Client, params: dict, attempts: int = 8) -> dict:
    """GET changes nothing on the server, so repeating it is safe."""
    request_id = uuid4().hex
    for attempt in range(1, attempts + 1):
        wait = random.uniform(0, min(4.0, 0.25 * 2**attempt))
        try:
            r = http.get("/orders", params=params, headers={"X-Request-ID": request_id})
        except httpx.TransportError as e:  # includes timeouts
            problem = type(e).__name__
        else:
            if r.status_code not in RETRYABLE:
                r.raise_for_status()  # a 422 stops here: repeating it cannot help
                return r.json()
            problem = str(r.status_code)
            header = r.headers.get("retry-after", "")
            if header.isdigit():
                wait = max(wait, int(header))
        print(f"  {problem} on attempt {attempt}, request_id={request_id}", file=sys.stderr)
        if attempt < attempts:
            time.sleep(wait)
    raise RuntimeError(f"Gave up after {attempts} attempts, request_id={request_id}")


def read_all(http: httpx.Client, **filters: str) -> Iterator[dict]:
    params = {**filters, "limit": 50}
    while True:
        page = get_page(http, params)
        yield from page["data"]
        if page["next_cursor"] is None:
            return
        params["cursor"] = page["next_cursor"]


if __name__ == "__main__":
    chosen = {"status": sys.argv[1]} if len(sys.argv) > 1 else {}
    with httpx.Client(base_url=BASE_URL, timeout=2.0) as client:
        ids = [order["id"] for order in read_all(client, **chosen)]
    print(f"Read {len(ids)} orders, {len(set(ids))} unique")
```

- **`timeout=2.0`** applies to each attempt. The [HTTPX default](https://www.python-httpx.org/advanced/timeouts/) is 5 seconds. Some libraries have no default at all, and one stuck server can then hold your worker forever.
- **The same request ID on every attempt** groups the attempts of one page in the server log.
- **Random waiting**, called **jitter**, spreads clients out. If a thousand clients fail together and all wait exactly 1 second, they return together.
- **`attempts`** is a hard limit. Eight attempts fit a mock that fails one time in five. I3 replaces this with an overall deadline.
- **Only `GET` lives here.** Do not reuse this loop for refunds.



<a id="part-6"></a>

## Part 6 — Hands-on lab and deliberate failure testing



<a id="lab"></a>

### 12. Guided lab


> The updated F1_code.zip includes both new starters, solutions and tests. During the original lab steps, run python -m pytest -q tests --ignore=tests/test_production_ready.py to reproduce the earlier test counts. After both production steps are complete, run python -m pytest -q tests; the full reference solution has 42 passing tests.
You will fill in the `TODO` lines in `starter/orders_api.py` and `starter/read_all.py`. Everything you need is in this module.

#### Step 1. Set up

Unzip `F1_code.zip` and open a terminal in the `F1_code` folder.

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q tests
```

If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope Process RemoteSigned` in the same window and try again.

**Expected last line**

```text
24 failed, 7 passed, 3 skipped
```

The failures are your work list. The three skipped tests belong to the challenge.

#### Step 2. Start the server and read one order

macOS or Linux:

```bash
cd starter
python -m uvicorn orders_api:app --port 9001 --reload
```

Windows PowerShell:

```powershell
cd starter
python -m uvicorn orders_api:app --port 9001 --reload
```

Leave it running. `--reload` restarts the server whenever you save a Python file. Open a **second** terminal in `F1_code`, activate the environment again, and go into `starter`:

macOS or Linux:

```bash
curl -i http://127.0.0.1:9001/v1/orders/ord_0001
```

Windows PowerShell:

```powershell
curl.exe -i http://127.0.0.1:9001/v1/orders/ord_0001
```

On Windows type `curl.exe`. In Windows PowerShell plain `curl` is a different command.

**Expected (some headers left out)**

```text
HTTP/1.1 200 OK
content-type: application/json
x-request-id: f095a7a33fbe4a1688dae01f94ae4eaf

{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":510,"refunded":0,"created_at":"2026-11-20T00:00:00Z"}
```

Your request ID will be different. The server terminal shows the same ID.

#### Step 3. Add the cursor

First ask for a list. It fails with `501`, because the cursor is missing:

macOS or Linux:

```bash
curl "http://127.0.0.1:9001/v1/orders?limit=2"
```

Windows PowerShell:

```powershell
curl.exe "http://127.0.0.1:9001/v1/orders?limit=2"
```

Now do the three `step 3` TODOs:

1. `encode_cursor`: make a dictionary with `after` (the row's `created_at` and `id`) and `filters`. Turn it into JSON, then into URL-safe Base64 text.
2. `decode_cursor`: reverse it. Any failure becomes `HTTPException(422, ...)`. So does a cursor whose filters differ.
3. `find_orders`: use the position in the `WHERE` part, and add `id` to the sort.

Run these from the `F1_code` folder:

macOS or Linux:

```bash
python -m pytest -q tests -k "cursor or midway"
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k "cursor or midway"
```

**Expected last line**

```text
11 passed, 23 deselected
```

Run the `curl` again. The newest orders are `ord_0250` and `ord_0249`, followed by a long `next_cursor`.

#### Step 4. Make filters fail loudly

Try the misspelt filter before you change anything:

macOS or Linux:

```bash
curl "http://127.0.0.1:9001/v1/orders?staus=open&limit=1"
```

Windows PowerShell:

```powershell
curl.exe "http://127.0.0.1:9001/v1/orders?staus=open&limit=1"
```

It returns `ord_0250`, which is `delivered`. Add the missing line to `ListQuery` and run the same command again:

**Expected after the change**

```json
{"detail":[{"type":"extra_forbidden","loc":["query","staus"],"msg":"Extra inputs are not permitted","input":"open"}]}
```

macOS or Linux:

```bash
python -m pytest -q tests -k "filters or bad_query"
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k "filters or bad_query"
```

**Expected last line**

```text
6 passed, 28 deselected
```

#### Step 5. Add refunds

Complete `RefundIn`, then `create_refund`. The order of work is: take the write lock, read the order, refuse a cancelled order, refuse more than what is left, insert, commit. Roll back on any error.

macOS or Linux:

```bash
curl -i -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0001/refunds
```

Windows PowerShell:

```powershell
curl.exe -i -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0001/refunds
```

`-d` sends a body and makes `curl` use `POST`. The `@` reads it from a file, which avoids quoting problems on Windows. Run it twice, then send the bad file:

macOS or Linux:

```bash
curl -i -H "Content-Type: application/json" -d "@refund_bad.json" http://127.0.0.1:9001/v1/orders/ord_0001/refunds
```

Windows PowerShell:

```powershell
curl.exe -i -H "Content-Type: application/json" -d "@refund_bad.json" http://127.0.0.1:9001/v1/orders/ord_0001/refunds
```

| Call | Expected |
|---|---|
| First `refund.json` | `201`, a refund with an ID starting `ref_` |
| Second `refund.json` | `409`, `Only 10 left to refund` |
| `refund_bad.json` | `422`, `Input should be greater than 0` |

macOS or Linux:

```bash
python -m pytest -q tests -k refund
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k refund
```

**Expected last line**

```text
7 passed, 27 deselected
```

To start again with fresh data, stop the server, delete `orders.db` and start it again.

#### Step 6. Make it misbehave

Complete the middleware. Think about where each failure goes. The `503` happens before the work. The delay happens after it.

macOS or Linux:

```bash
python -m pytest -q tests -k "503 or delay"
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k "503 or delay"
```

**Expected last line**

```text
2 passed, 32 deselected
```

Now run step 2's `curl` ten times. You should see about two `503` answers. It is random, so none or four is also normal. A call that hangs for 10 seconds is the slow case.

#### Step 7. Release version 2

Add the v2 models and the two v2 routes, reusing `find_orders` and `find_order`. Then set the two headers in `v1_is_ending`:

- `Deprecation: @1798761600`, which is 1 January 2027 in Unix seconds
- `Sunset: Fri, 31 Dec 2027 23:59:59 GMT`

The two headers really do use [different date formats](https://www.rfc-editor.org/rfc/rfc9745.html).

macOS or Linux:

```bash
curl http://127.0.0.1:9001/v2/orders/ord_0001
```

Windows PowerShell:

```powershell
curl.exe http://127.0.0.1:9001/v2/orders/ord_0001
```

**Expected**

```json
{"id":"ord_0001","customer_id":"cust_001","status":"shipped","amount":{"value":510,"currency":"INR"},"refunded":{"value":500,"currency":"INR"},"created_at":"2026-11-20T00:00:00Z"}
```

`refunded` is 500 if you kept the refund from step 5.

macOS or Linux:

```bash
python -m pytest -q tests -k v1_shape
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k v1_shape
```

**Expected last line**

```text
1 passed, 33 deselected
```

#### Step 8. Read all 250 through the failures

Run the starter client a few times from the `starter` folder:

macOS or Linux:

```bash
python read_all.py
```

Windows PowerShell:

```powershell
python read_all.py
```

It needs five pages, and each one has a 1 in 5 chance of a `503`. Some requests also stall for longer than the 2-second timeout. About three runs in four will crash with `HTTPStatusError` or `ReadTimeout`. Complete `get_page`, then run it again:

**Expected (the number of failures varies)**

```text
  503 on attempt 1, request_id=5a4480700a4c46e9936851390ae7f0b1
  503 on attempt 1, request_id=6f396f8ed6a741f4858ba0056386dd02
Read 250 orders, 250 unique
```

Search the server log for one of those IDs. You will see the `503` and the later `200` together.

Finish with the full suite:

macOS or Linux:

```bash
python -m pytest -q tests
```

Windows PowerShell:

```powershell
python -m pytest -q tests
```

**Expected last line**

```text
31 passed, 3 skipped
```

The last of those tests runs the course's own `crm_client.py` against your API. Module I2 depends on it.

#### Step 9. End-to-end deadlines and bounded retries

From the extracted F1_code folder (also available under labs/), with its virtual environment active. Complete the TODOs in starter/ and run the targeted pytest suite. The corresponding solution/ file is the reference implementation:

```bash
python starter/deadline_retry_demo.py
python -m pytest -q tests/test_production_ready.py
# Reference: python solution/deadline_retry_demo.py
```

Run the deadline simulation; change the 429 retry hint from 10 to 2 seconds and add a successful reply. Explain why the second attempt now fits. Set max_attempts to 1 and confirm there is no retry. In your F1 client, locate the single retry owner and outline where to pass the remaining timeout. Do not allow retries on an unkeyed refund.

<details>
<summary>Expected result</summary>

```text
6 scenarios passed: deadline, retry safety and attempt cap
```

</details>

- [ ] I ran the demo and can explain the failure cases.

#### Step 10. Resumable pagination and atomic checkpoints

From the extracted F1_code folder (also available under labs/), with its virtual environment active. Complete the TODOs in starter/ and run the targeted pytest suite. The corresponding solution/ file is the reference implementation:

```bash
python starter/durable_sync_demo.py
python -m pytest -q tests/test_production_ready.py
# Reference: python solution/durable_sync_demo.py
```

Run the SQLite demo. Move the simulated exception to after the cursor update but before the transaction exits; the checkpoint and rows must still roll back. In read_all.py, identify the cursor used to resume an export, the stable key, and the signal that actually ends pagination. Explain how you would persist a tenant-specific snapshot ID and checkpoint when writing to SQLite.

<details>
<summary>Expected result</summary>

```text
Crash recovery passed: 6 orders, 6 unique, no missing rows
```

</details>

- [ ] I ran the demo and can explain the failure cases.



<a id="break"></a>

### 13. Break it on purpose

#### Failure 1. Pay a refund twice

Stop the server. Start it again with every request slow:

macOS or Linux:

```bash
ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=1 ORDERS_SLOW_SECONDS=3 python -m uvicorn orders_api:app --port 9001
```

Windows PowerShell:

```powershell
$env:ORDERS_FAIL_RATE="0"; $env:ORDERS_SLOW_RATE="1"; $env:ORDERS_SLOW_SECONDS="3"
python -m uvicorn orders_api:app --port 9001
```

Send the same refund twice, giving up after 1 second each time:

macOS or Linux:

```bash
curl -sS --max-time 1 -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0101/refunds
```

Windows PowerShell:

```powershell
curl.exe -sS --max-time 1 -H "Content-Type: application/json" -d "@refund.json" http://127.0.0.1:9001/v1/orders/ord_0101/refunds
```

**What you see:** `curl: (28) Operation timed out` both times.

**Diagnose it:** read the order (this takes 3 seconds) and look at `refunded`.

macOS or Linux:

```bash
curl http://127.0.0.1:9001/v1/orders/ord_0101
```

Windows PowerShell:

```powershell
curl.exe http://127.0.0.1:9001/v1/orders/ord_0101
```

It says `1000`. The server log has two lines ending in `/refunds -> 201`. That is the signature of this bug: the client logged failures and the server logged successes. A client log alone would never show it.

**Fix:** none yet. Do not retry this `POST`. Module I2 adds the key.

On Windows, clear the settings afterwards with `Remove-Item Env:ORDERS_*`.

#### Failure 2. Lose ten orders without an error

In `find_orders`, remove the tie-break in two places:

**Change these lines**

```python
        where.append("created_at < ?")
        args.append(decode_cursor(q.cursor, filters)[0])
```

**And the sort**

```python
        "ORDER BY created_at DESC LIMIT ?", [*args, q.limit + 1]).fetchall()
```

Restart the server with `ORDERS_FAIL_RATE=0` and `ORDERS_SLOW_RATE=0`, then run `read_all.py`:

**What you see first**

```text
Read 250 orders, 250 unique
```

It looks correct. Now change `"limit": 50` to `"limit": 48` in `read_all.py` and run it again:

**What you see next**

```text
Read 240 orders, 240 unique
```

**Diagnose it:** the seed data has five orders per timestamp. Pages of 50 always end exactly between two groups, which hides the bug. Pages of 48 end inside a group, and "older than this time" drops the rest of that group. When a count is wrong, compare the last row of one page with the first row of the next and look for equal sort values.

**Fix:** put both lines back. The tests use page sizes 1, 7, 50 and 100 for this reason.

#### Failure 3. Ask for open orders, get everything

Change `extra="forbid"` to `extra="ignore"` and request `?staus=open&limit=3`.

**What you see:** `200`, with orders whose statuses are `delivered`, `shipped` and `open`.

**Diagnose it:** nothing in the status code or log helps. The clue is in the data, where a filtered list contains rows that break the filter. Clients of systems you do not control should check this themselves. The course's ServiceNow adapter in I7 does.

**Fix:** put `forbid` back.



<a id="challenge"></a>

### 14. Challenge lab

Two support agents work on order `ord_0004` at the same time. Stop them from overwriting each other.

Create `starter/orders_api_challenge.py`. It should import the app from `orders_api` and add the following:

- `GET /v2/orders/{order_id}` returns an `ETag` header.
- `PATCH /v2/orders/{order_id}` accepts `{"status": "shipped"}` and changes only the status.
- A missing `If-Match` gives `428`. An old one gives `412`. A bad status gives `422`. An unknown order gives `404`.
- A successful change returns `200`, the new order and its new `ETag`.
- Two requests with the same tag, arriving at the same moment, must not both succeed.

macOS or Linux:

```bash
python -m pytest -q tests/test_challenge.py
```

Windows PowerShell:

```powershell
python -m pytest -q tests/test_challenge.py
```

You are done when it prints `3 passed`.

<details>
<summary>Hint 1: what to use as the tag</summary>

Hash the JSON the client would see, and wrap the result in double quotes. The quotes are part of the ETag format. Do not use Python's `hash()`, because it gives different text values each time the server restarts.

</details>

<details>
<summary>Hint 2: the race</summary>

Look at how `create_refund` avoids two winners. Your check and your `UPDATE` need the same protection.

</details>

<details>
<summary>Hint 3: two routes with the same path</summary>

FastAPI uses the first route that matches, and `orders_api` already has a `GET` for this path. Either add the header in the original function, or remove the old route from `app.router.routes` before you add yours.

</details>



<a id="solutions"></a>

### 15. Solutions

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the complete files are shown in the [code walkthrough](#code). Check the supplied version with:

macOS or Linux:

```bash
python -m pytest -q tests --target solution
```

Windows PowerShell:

```powershell
python -m pytest -q tests --target solution
```

**Expected last line**

```text
34 passed
```

<details>
<summary>Show the challenge solution</summary>

**solution/orders_api_challenge.py**

```python
"""Challenge solution: change an order's status without a lost update.

Run: uvicorn orders_api_challenge:app --port 9001
It adds two routes to the lab's app instead of copying the file."""
import hashlib
from typing import Annotated, Literal

from fastapi import Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from orders_api import Db, OrderV2, app, find_order, to_v2


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "shipped", "delivered", "cancelled"]


def etag(order: OrderV2) -> str:
    """A fingerprint of exactly what the client sees. The quotes are required."""
    return f'"{hashlib.sha256(order.model_dump_json().encode()).hexdigest()[:16]}"'


# The lab's GET has no ETag, so replace that one route with a version that does.
app.router.routes[:] = [r for r in app.router.routes
                        if getattr(r, "path", "") != "/v2/orders/{order_id}"]


@app.get("/v2/orders/{order_id}", response_model=OrderV2)
def get_order_v2(order_id: str, db: Db, response: Response):
    order = to_v2(find_order(db, order_id))
    response.headers["ETag"] = etag(order)
    return order


@app.patch("/v2/orders/{order_id}", response_model=OrderV2)
def change_status(order_id: str, body: StatusIn, db: Db, response: Response,
                  if_match: Annotated[str | None, Header()] = None):
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the ETag you last read")
    db.execute("BEGIN IMMEDIATE")  # nobody can write between the check and the update
    try:
        current = etag(to_v2(find_order(db, order_id)))
        if if_match != current:
            raise HTTPException(412, "Order changed since you read it",
                                headers={"ETag": current})
        db.execute("UPDATE orders SET status = ? WHERE id = ?", (body.status, order_id))
        order = to_v2(find_order(db, order_id))
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    response.headers["ETag"] = etag(order)
    return order
```

- **The tag is a hash of `OrderV2`**, the exact thing the client saw. A refund changes `refunded` and therefore the tag. An agent that decided before the refund must look again.
- **`412` includes the current ETag**, which helps with debugging. The client should still read the order before it decides.
- **The file extends the lab's app**, which keeps your lab code untouched.

</details>

<details>
<summary>Show the challenge tests</summary>

**tests/test_challenge.py**

```python
import pytest

URL = "/v2/orders/ord_0004"


@pytest.fixture
def api2(app):
    pytest.importorskip("orders_api_challenge", reason="challenge not started")
    from fastapi.testclient import TestClient
    return TestClient(app)


def test_two_agents_cannot_overwrite_each_other(api2):
    tag = api2.get(URL).headers["etag"]  # both agents read the same version
    first = api2.patch(URL, json={"status": "shipped"}, headers={"If-Match": tag})
    second = api2.patch(URL, json={"status": "cancelled"}, headers={"If-Match": tag})
    assert first.status_code == 200 and first.headers["etag"] != tag
    assert second.status_code == 412
    assert api2.get(URL).json()["status"] == "shipped"
    again = api2.patch(URL, json={"status": "delivered"},
                       headers={"If-Match": first.headers["etag"]})
    assert again.status_code == 200


def test_if_match_is_required(api2):
    assert api2.patch(URL, json={"status": "shipped"}).status_code == 428


def test_bad_status_and_missing_order(api2):
    head = {"If-Match": '"x"'}
    assert api2.patch(URL, json={"status": "lost"}, headers=head).status_code == 422
    assert api2.patch("/v2/orders/nope", json={"status": "open"}, headers=head).status_code == 404
```

</details>

<details>
<summary>Show the lab tests</summary>

**tests/test_orders_api.py**

```python
import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest


def walk(api, path="/v1/orders", between=None, **params):
    """Follow cursors to the end. `between` runs after the first page."""
    ids, cursor = [], None
    while True:
        r = api.get(path, params={**params, **({"cursor": cursor} if cursor else {})})
        assert r.status_code == 200, r.text
        ids += [o["id"] for o in r.json()["data"]]
        cursor = r.json()["next_cursor"]
        if cursor is None:
            return ids
        if between:
            between()
            between = None


# --- reading one order
def test_get_order(api):
    r = api.get("/v1/orders/ord_0001")
    assert r.status_code == 200
    assert r.json() == {"id": "ord_0001", "customer_id": "cust_001", "status": "shipped",
                        "amount": 510, "refunded": 0, "created_at": "2026-11-20T00:00:00Z"}
    assert api.get("/v1/orders/nope").status_code == 404


# --- cursor pagination
@pytest.mark.parametrize("limit", [1, 7, 50, 100])
def test_cursor_reads_all_250_once(api, limit):
    ids = walk(api, limit=limit)
    assert len(ids) == 250 and len(set(ids)) == 250
    assert ids == sorted(ids, reverse=True)


def test_insert_and_delete_midway_do_not_disturb_the_walk(api, app):
    def change():
        with sqlite3.connect(app.state.db_path) as db:
            db.execute("INSERT INTO orders VALUES "
                       "('ord_9999','cust_001','open',100,'INR','2026-12-25T00:00:00Z')")
            db.execute("DELETE FROM orders WHERE id = 'ord_0250'")  # already read
    ids = walk(api, limit=50, between=change)
    assert len(ids) == 250 and len(set(ids)) == 250


@pytest.mark.parametrize("cursor", ["garbage", "%%%", "e30=", "WzFd", "é"])
def test_bad_cursor_is_422(api, cursor):
    assert api.get("/v1/orders", params={"cursor": cursor}).status_code == 422


def test_cursor_cannot_move_to_another_filter(api):
    cursor = api.get("/v1/orders", params={"status": "open", "limit": 5}).json()["next_cursor"]
    r = api.get("/v1/orders", params={"status": "shipped", "cursor": cursor})
    assert r.status_code == 422


# --- filters
def test_filters(api):
    assert len(walk(api, status="open")) == 62
    recent = api.get("/v1/orders", params={"created_after": "2026-12-01", "limit": 100}).json()
    assert recent["data"] and all(o["created_at"] > "2026-12-01T00:00:00Z" for o in recent["data"])
    offset = walk(api, created_after="2026-12-01T05:30:00+05:30")
    assert offset == walk(api, created_after="2026-12-01T00:00:00Z")
    assert len(walk(api, created_after="0500-01-01T00:00:00Z")) == 250
    edge = {"created_after": "0001-01-01T00:00:00+05:00"}  # before year 1 in UTC
    assert api.get("/v1/orders", params=edge).status_code == 422


@pytest.mark.parametrize("params", [
    {"staus": "open"}, {"status": "opened"}, {"created_after": "yesterday"},
    {"limit": 0}, {"limit": 101}])
def test_bad_query_is_422(api, params):
    assert api.get("/v1/orders", params=params).status_code == 422


# --- refunds
def test_refund_and_limits(api):
    url = "/v1/orders/ord_0001/refunds"  # order amount is 510
    assert api.post(url, json={"amount": 500}).status_code == 201
    assert api.get("/v1/orders/ord_0001").json()["refunded"] == 500
    assert api.post(url, json={"amount": 11}).status_code == 409
    assert api.post("/v1/orders/nope/refunds", json={"amount": 1}).status_code == 404
    assert api.post("/v1/orders/ord_0003/refunds", json={"amount": 1}).status_code == 409


@pytest.mark.parametrize("body", [{"amount": -5}, {"amount": 0}, {"amount": "500"},
                                  {"amount": 5, "note": "x"}, {}])
def test_bad_refund_is_422(api, body):
    assert api.post("/v1/orders/ord_0001/refunds", json=body).status_code == 422


def test_parallel_refunds_never_pass_the_order_amount(api):
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: api.post(
            "/v1/orders/ord_0001/refunds", json={"amount": 300}).status_code, range(8)))
    assert sorted(codes) == [201] + [409] * 7


# --- versions
def test_v1_shape_survives_v2(api):
    old = api.get("/v1/orders/ord_0070")
    new = api.get("/v2/orders/ord_0070")
    assert old.json()["amount"] == 1200
    assert new.json()["amount"] == {"value": 1200, "currency": "INR"}
    assert "deprecation" in old.headers and "sunset" in old.headers
    assert "deprecation" not in new.headers
    assert walk(api, "/v1/orders") == walk(api, "/v2/orders")


# --- failures and request IDs
def test_503_happens_before_the_work(api, app):
    app.state.chaos.fail_rate = 1
    r = api.post("/v1/orders/ord_0001/refunds", json={"amount": 100})
    assert r.status_code == 503 and r.headers["retry-after"] == "1"
    app.state.chaos.fail_rate = 0
    assert api.get("/v1/orders/ord_0001").json()["refunded"] == 0


def test_delay_happens_after_the_work(api, app, monkeypatch):
    """When the client is still waiting, the refund is already saved."""
    seen = []

    async def look_during_delay(_seconds):
        with sqlite3.connect(app.state.db_path) as db:
            seen.append(db.execute("SELECT COUNT(*) FROM refunds").fetchone()[0])

    monkeypatch.setattr("orders_api.asyncio.sleep", look_during_delay)
    app.state.chaos.slow_rate = 1
    api.post("/v1/orders/ord_0001/refunds", json={"amount": 100})
    assert seen == [1]


def test_request_id(api):
    r = api.get("/v1/orders/ord_0001", headers={"X-Request-ID": "ticket-42"})
    assert r.headers["x-request-id"] == "ticket-42"
    r = api.get("/v1/orders/ord_0001", headers={"X-Request-ID": "bad id with spaces"})
    assert len(r.headers["x-request-id"]) == 32


# --- the clients
def test_read_all_retries_get_but_not_422(monkeypatch):
    import read_all
    monkeypatch.setattr(read_all.time, "sleep", lambda s: None)
    replies = [httpx.Response(503, headers={"Retry-After": "1"}),
               httpx.ReadTimeout("slow"),
               httpx.Response(200, json={"data": [{"id": "a"}], "next_cursor": "c"}),
               httpx.Response(200, json={"data": [{"id": "b"}], "next_cursor": None}),
               httpx.Response(422, json={"detail": "bad"})]
    calls = []

    def handler(request):
        calls.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://t") as http:
        assert [o["id"] for o in read_all.read_all(http)] == ["a", "b"]
        with pytest.raises(httpx.HTTPStatusError):
            list(read_all.read_all(http, staus="open"))
    assert len(calls) == 5  # the 422 was sent once


def test_course_crm_client_works_unchanged(app):
    """Module I2 uses this client, so the API must accept what it sends."""
    from crm_client import CRMClient

    async def go():
        transport = httpx.ASGITransport(app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t/v1") as http:
            crm = CRMClient(http)
            orders = [o async for o in crm.list_orders("cust_001")]
            refund = await crm.refund("ord_0001", 100, key="k1")
            return orders, refund, await crm.get_order("ord_0001")

    orders, refund, order = asyncio.run(go())
    assert len(orders) == 13
    assert refund["amount"] == 100 and order["refunded"] == 100
```

</details>



<a id="part-7"></a>

## Part 7 — Common production mistakes



<a id="mistakes"></a>

### 16. Common mistakes

#### Hiding errors inside a 200

**Wrong**

```python
return {"error": True, "message": "Order not found"}
```

Monitoring counts this as a success, and `raise_for_status()` does nothing.

**Right**

```python
raise HTTPException(404, "Order not found")
```

#### Retrying everything

**Wrong**

```python
for _ in range(5):
    try:
        return http.post(url, json={"amount": 500}).raise_for_status()
    except Exception:
        pass
```

It repeats a `422` that can never work, repeats a refund that may have worked, does not wait, and returns `None` in the end as if nothing happened.

**Right, until the API supports idempotency keys**

```python
r = http.post(url, json={"amount": 500})
r.raise_for_status()
# On a timeout: do not resend. Read the order, compare `refunded`, or ask a person.
```

#### Checking before the lock

**Wrong**

```python
order = find_order(db, order_id)
if body.amount <= order["amount"] - order["refunded"]:
    db.execute("INSERT INTO refunds ...")
```

Two requests can both read the old balance.

**Right**

```python
db.execute("BEGIN IMMEDIATE")
order = find_order(db, order_id)  # nobody else can write now
```

#### Sending a `+` in a URL

**Wrong**

```text
/v1/orders?created_after=2026-12-01T00:00:00+05:30
```

In a query string `+` means a space. The server receives a broken date and answers `422`.

**Right: let the library encode it**

```python
http.get("/orders", params={"created_after": "2026-12-01T00:00:00+05:30"})
```

#### Editing v1 because "nobody uses it"

Changing `amount` from a number to an object in `/v1` makes old clients fail when they do arithmetic, possibly hours later and far from the cause. Add `/v2`, then use your logs to find out who still calls `/v1`.



<a id="part-8"></a>

## Part 8 — Interview preparation and knowledge checks



<a id="interview"></a>

### 17. Interview preparation

Say each answer aloud in about 60 seconds before you open it.

#### 1. What does idempotent mean, and which HTTP methods are idempotent?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** A request is idempotent when sending it several times has the same intended effect on the server as sending it once. GET, PUT and DELETE are. POST is not. PATCH is not guaranteed: setting a status repeats safely, adding 10 to a balance does not. It matters because networks lose replies. After a timeout, the client can repeat an idempotent request without knowing whether the first one worked. The replies can differ. A second DELETE may return 404, and it is still idempotent, because the record is gone either way.

**Likely follow-up:** Can a POST be made safe to repeat?

Yes, with an idempotency key. The client names the business action, and the server stores the result under that name in the same transaction as the work. A repeat returns the stored result.

**A weak answer:** "Idempotent means you get the same response every time."

It confuses the reply with the effect on the server, and the DELETE example disproves it.

</details>

#### 2. Explain 401, 403, 429 and 503. Which would you retry?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** 401 means the server does not know who I am. I would get a new token and try once more. 403 means it knows me and refuses, so repeating is pointless. 429 means too many requests. I would wait for Retry-After and then try again, with a limit on attempts. 503 means the server cannot handle it right now. I would retry that with a growing, randomised wait, but only if the action is safe to repeat. For a refund POST without an idempotency key, I would check the state first.

**Likely follow-up:** Is every 429 worth retrying?

No. If it comes from a spending cap, it keeps failing until access resumes. The Claude API documents such a case, and it arrives without a retry-after header.

**A weak answer:** "4xx is the client's fault and 5xx is the server's, so I retry all 5xx."

It ignores 429 and ignores whether the action is safe to repeat.

</details>

#### 3. What is the difference between PUT and PATCH?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** PUT replaces the whole record with what I send. PATCH changes only part of it. With PUT, a field I leave out may be cleared, so I need the full current record first. PUT is idempotent, because the final state is the same however often I send it. PATCH depends on the change. If two clients may write at the same time, both need protection against lost updates. I would use an ETag with If-Match, so an outdated write gets 412.

**Likely follow-up:** A client sends PUT with one field missing. What should the server do?

Follow the documented contract. For a required field I would answer 422, because silently clearing data is the worse outcome.

**A weak answer:** "PUT is for update and PATCH is also for update. They are the same."

It misses replacement against partial change, which is where data gets erased.

</details>

#### 4. Can you retry a POST that timed out?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** Not directly. A timeout tells me that no answer arrived. The server may have finished the work. For a refund, a blind retry can pay twice. If the API supports idempotency keys, I create one key per business action, store it before the first attempt, and reuse it on each attempt. If it does not, I check the state with a GET, ideally looking for my own reference ID, and retry only when I can show that nothing happened. If I cannot tell, a person decides.

**Likely follow-up:** Where does the key come from?

From the business action: tenant, ticket, order, action and amount, or an ID saved with the job. A random value created inside the retry loop defeats the purpose.

**A weak answer:** "Yes, I would retry three times with exponential backoff."

Backoff decides when to retry. It says nothing about whether repeating is safe.

</details>

#### 5. Compare offset and cursor pagination.

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** Offset remembers a count, a cursor remembers a row. If a row before my position is deleted while I read, offset skips one. If a row is inserted, offset repeats one. A cursor continues after a specific row, so neither happens. It is also faster on deep pages, because an index can seek to the position. The price is that you cannot jump to page 37. The sort needs a unique tie-break, such as created_at plus id, and the sort value should never change. For exports and agents I choose a cursor.

**Likely follow-up:** Does a cursor give you a consistent snapshot?

No. Rows that arrive or change during the walk may or may not appear. If I need a snapshot, I ask for an export job or a fixed upper time limit.

**A weak answer:** "Cursor pagination is better because it is more modern."

It names no failure and no cost, so it does not show understanding.

</details>

#### 6. How would you change `amount` from a number to an object without breaking clients?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** That is a type change, so it breaks existing clients and needs a new version. I would add /v2 with the object and keep /v1 as it is, both reading the same rows and converting only at the edge. I would test that both return the same orders. Then I would announce the end of v1 with documentation and the Deprecation and Sunset headers, use request logs to find who still calls it, and contact them. I would switch it off when traffic has stopped or the agreed date has passed.

**Likely follow-up:** Could you avoid a new version?

Yes. Add an optional amount_details field beside amount. That is compatible, and the cost is two fields that must always agree.

**A weak answer:** "I would update the API and tell the clients to upgrade."

Clients deploy on their own schedule, and some have no active owner.

</details>

#### 7. Your agent sent a refund and the payment API returned 504. The customer is waiting. What do you do?

Level: scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** I treat the result as unknown. A 504 comes from a gateway that got no timely answer, and the service behind it may have finished. I do not resend blindly. If I sent an idempotency key, I repeat with the same key. Without one, I look up refunds for that order and match my reference. If it is there, I record success. If I can show it is not, I send it again. If I cannot tell, I send it to a person and tell the customer that the refund is being confirmed. Afterwards I would add a key and an alert for unknown outcomes.

**Likely follow-up:** The lookup shows no refund. Is it safe to send it again?

Not always. The first request may still be running, or the lookup may read delayed data. I would wait, check again, and prefer an API that accepts a key.

**A weak answer:** "504 is a server error, so it failed. I would retry."

It treats an unknown result as a failure. That is how the customer gets paid twice.

</details>

#### 8. A nightly export from a partner's API is missing a few orders, but every request returned 200. How do you investigate?

Level: scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** I first measure the gap: compare IDs with a trusted source and see what the missing orders share. Then I look at pagination. With offset, deletions during the run cause skips. With a cursor, I check for ties in the sort key: do the missing rows share a timestamp with the last row of a page? I also check whether our client stops on a short page and whether a filter name is being ignored. I would reproduce it with a small page size, fix the cause, and add a check that compares the count or IDs after each run.

**Likely follow-up:** The partner cannot change their API. What now?

Read overlapping windows, for example re-read the last hour each time, and remove duplicates by ID. Then compare totals regularly.

**A weak answer:** "I would add retries, because some requests probably failed."

Every request succeeded. Retries fix failures you can see, and this one is silent.

</details>

#### 9. What if the server finishes the refund after our deadline?

Production scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** The caller no longer knows the result. A client timeout cannot undo the remote write; reconcile using an operation ID or the partner's idempotency/status interface, then decide under the current state.

</details>

#### 10. Does a cursor guarantee that a nightly export represents a single consistent instant?

Production scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** No. A cursor describes a traversal position, not a snapshot. Use a snapshot or change-feed contract, stable tie-breakers, atomic checkpointing and reconciliation. A creation-time boundary alone does not freeze updates/deletes.

</details>



<a id="quiz"></a>

### 18. Quiz

Twelve questions. Choose an answer to see the explanation.

**1. A client sends a refund POST and the connection times out. What does the client know?**

- A. The refund failed
- B. The refund succeeded
- C. Only that no answer arrived
- D. The server is down

<details>
<summary>Show the answer</summary>

**C.** The request or the reply may have been lost, or the server may be slow. All three look the same to the client.

</details>

**2. Which method is not guaranteed to be idempotent?**

- A. GET
- B. PUT
- C. DELETE
- D. PATCH

<details>
<summary>Show the answer</summary>

**D.** It depends on the change. "Set to 5" repeats safely, "add 5" does not.

</details>

**3. An API returns 422. What should an automatic client do?**

- A. Retry after one second
- B. Retry with a longer timeout
- C. Stop and report the problem
- D. Get a new token

<details>
<summary>Show the answer</summary>

**C.** The content breaks a rule, and the same content will break it again.

</details>

**4. Why does the lab API add its delay after the work?**

- A. It is easier to write
- B. A client that gives up then leaves a finished refund behind
- C. To make the tests faster
- D. Because HTTP requires it

<details>
<summary>Show the answer</summary>

**B.** This reproduces the dangerous case: the work is done and the client believes it failed.

</details>

**5. Three rows are deleted near the top of a list while you read page 1 by offset. What happens on page 2?**

- A. Three rows are read twice
- B. Three rows are skipped
- C. The server returns 409
- D. Nothing changes

<details>
<summary>Show the answer</summary>

**B.** Everything moves up by three. The same offset now starts three rows too late.

</details>

**6. Why does the cursor hold `id` as well as `created_at`?**

- A. To hide the date
- B. To make it harder to guess
- C. Several orders can share one created_at
- D. SQLite needs a number

<details>
<summary>Show the answer</summary>

**C.** Without a unique tie-break, a page that ends inside a group of equal times loses the rest of that group.

</details>

**7. When should a client stop following pages?**

- A. When a page is shorter than limit
- B. When next_cursor is null
- C. After 10 pages
- D. When a page is empty

<details>
<summary>Show the answer</summary>

**B.** Some APIs send short or even empty pages in the middle. Only the cursor tells you that nothing is left.

</details>

**8. Which change is safe inside /v1?**

- A. Rename amount to total
- B. Return amount in paise
- C. Add an optional field
- D. Return amount as text

<details>
<summary>Show the answer</summary>

**C.** Existing clients ignore a field they do not know. The other three break them, and the change to paise does it without any error.

</details>

**9. Two agents read the same order. Both send PATCH with the same If-Match tag. What is the correct result?**

- A. Both succeed and the last one wins
- B. The first succeeds, the second gets 412
- C. Both get 409
- D. The first is rolled back

<details>
<summary>Show the answer</summary>

**B.** The first write changes the tag. The second is based on an old version and must read again.

</details>

**10. A caller sends ?customer_id=cust_001. What has the caller proved?**

- A. That they are cust_001
- B. That they may see cust_001
- C. Nothing. It is only a filter
- D. That cust_001 exists

<details>
<summary>Show the answer</summary>

**C.** Anyone can type a parameter. Permission has to come from a verified identity, checked by your code.

</details>

**11. A 429 asks you to wait 20 seconds but the request has 4 seconds left. What is the correct behavior?**

- A. Retry immediately
- B. Sleep 20 seconds in the request
- C. Defer/return a bounded failure
- D. Increase the deadline without limit

<details>
<summary>Show the answer</summary>

**C.** The server's wait must be respected, and the caller's total budget must not be exceeded.

</details>

**12. When should you persist the next pagination cursor?**

- A. Before writing the page
- B. In the same transaction as an idempotent page upsert
- C. Only when the process starts
- D. After every HTTP 200, independently

<details>
<summary>Show the answer</summary>

**B.** Atomic data + checkpoint commit ensures replay after crashes rather than missing rows.

</details>



<a id="part-9"></a>

## Part 9 — Revision and ResolveDesk project milestone



<a id="summary"></a>

### 19. One-page summary

#### Key rules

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

#### Decision table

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

#### Commands

| Task | Command |
|---|---|
| Start the API | `python -m uvicorn orders_api:app --port 9001` |
| Turn failures off | Set `ORDERS_FAIL_RATE=0` and `ORDERS_SLOW_RATE=0` before starting |
| See status and headers | `curl -i URL` |
| Send JSON | `curl -i -H "Content-Type: application/json" -d "@refund.json" URL` |
| Limit the wait | `curl --max-time 1 URL` |
| Run the tests | `python -m pytest -q tests` |
| Reset the data | Stop the server and delete `orders.db` |



<a id="project"></a>

### 20. Project step

Add the Orders API to ResolveDesk.

1. If you have not done so, unzip `Claude_API_Course_Code.zip`. You get a `resolvedesk` folder.
2. Copy your finished `orders_api.py`, `read_all.py`, `refund.json` and `refund_bad.json` from `starter/` into it. Do not copy `orders.db`. The existing `.gitignore` already excludes it.
3. Make a folder `resolvedesk/tests_f1` and copy `test_orders_api.py` into it. Also copy the version of `conftest.py` below.
4. In the ResolveDesk README, add the start command, port 9001 and the three `ORDERS_` settings.

**resolvedesk/tests_f1/conftest.py**

```python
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

#### Done when

- [ ] Every endpoint answers through curl, and bad input gives 422
- [ ] read_all.py prints "Read 250 orders, 250 unique" with failures switched on
- [ ] A misspelt filter gives 422
- [ ] /v1 still returns amount as a number after /v2 ships
- [ ] I paid a refund twice on purpose and found the proof in the server log
- [ ] I can explain why the 503 comes before the work and the delay comes after it
- [ ] python -m pytest -q passes inside resolvedesk

**Next:** F2 adds a login to this API, with tokens that expire after 60 seconds.

#### Production-ready extension: done when

- [ ] I can explain and demonstrate end-to-end deadlines and bounded retries with the provided test.
- [ ] I can explain and demonstrate resumable pagination and atomic checkpoints with the provided test.

