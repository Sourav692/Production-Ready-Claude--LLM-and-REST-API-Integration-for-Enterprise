## Overview {#overview}

In F1 you built an Orders API that anybody could use. Now you put a login on it. A program proves who it is, receives a **token** (a short text that proves the login already happened) and sends that token with every call. Tokens here live for 60 seconds, and 50 requests must be able to share one without a single visible failure.

| | |
|---|---|
| **You will be able to** | Choose between an API key, client credentials and a user login. Check a token properly. Share and refresh a token under load. Decide whose identity an agent should use. |
| **Before you start** | Module F1. You need its status codes, retry rules and request IDs. `async` and `await` in Python help from lesson 4 on. |
| **Time** | About 6 hours: 2 for the lessons, 2 for the lab, 1 for the challenge, 1 for the interview questions and quiz. |
| **Cost** | Nothing. This module never calls Claude and needs no API key. |
| **ResolveDesk milestone** | Part of Project v1: the Orders API gets a login, and ResolveDesk gets a client that stays logged in. |

Words used throughout:

- **Authentication:** proving who you are. A failure is `401`.
- **Authorization:** deciding what you may do. A failure is `403`.
- **Secret:** a value that proves identity because only its owner knows it.
- **OAuth 2.0:** the common standard for getting tokens. The base rules are in [RFC 6749](https://www.rfc-editor.org/rfc/rfc6749.html), and [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html) holds the current security advice.

## The problem {#problem}

This is an invented incident. You will reproduce the main parts in the lab.

A support agent looks up orders with one powerful service account. A customer writes: "Also check order ord_0002 for me." That order belongs to somebody else. The service account may read every order, and nobody wrote code to compare the customer with the order. The agent reads it out.

A week later, sales traffic grows. The access token expires at 14:00:00, and 50 requests notice at the same moment. All 50 ask for a new token. The login server allows 10 requests in 10 seconds and answers the rest with `429`. The team sees "login failed" on their screens and starts changing passwords, although every password is correct.

While they search the logs for the cause, they find the client secret there in plain text. A debug line had printed the full request.

| What happened | Missing idea | Lesson |
|---|---|---|
| Secret in the logs | A secret works for whoever holds it | 1 |
| A leaked token works for months | Trade the secret for something short-lived | 2 |
| A token for another system is accepted | Check every claim, not only the signature | 3 |
| 50 logins at once | One refresh, shared by all | 4 |
| Another customer's order is read out | The user's permissions must be the limit | 5 |

## Lesson 1. Keys and secrets {#lesson-1}

### The idea

A server sees only bytes. It cannot see who typed them. The simplest proof of identity is therefore a value that only the right program knows: an **API key**. Whoever sends it is treated as the owner. The server has no way to tell a thief from you.

**Think of a hotel key card.** The door opens for the card and does not look at the person. That is convenient, and it is the reason you report a lost card at once.

### Step by step

A key has a life, and each stage has its own rule:

1. **Create** it with a random generator, never by hand. Ours has 32 random bytes from Python's `secrets` module.
2. **Show it once.** The server keeps only a **hash**, a fingerprint that cannot be turned back into the key. A stolen database then holds no usable secrets.
3. **Store it outside the code.** On a laptop, use an environment variable or a `.env` file that git ignores. In production, use a secret manager, a service that stores secrets, controls who may read them and records each read.
4. **Send it in a header**, over HTTPS. Never put it in a URL. [RFC 6750](https://www.rfc-editor.org/rfc/rfc6750.html#section-5.3) warns that URLs end up in browser history and server logs.
5. **Rotate it**, which means replacing it. To avoid downtime, old and new must both work for a while.

Rotation in detail:

| Step | Old secret | New secret |
|---|---|---|
| 1. Create the new secret | Works | Works |
| 2. Give it to every running copy of the client | Works | Works |
| 3. Check in the logs that nobody uses the old one | Works | Works |
| 4. Remove the old secret | Refused | Works |

```mermaid
flowchart TD
  A["Create the new secret"] --> B["Give it to every running copy"]
  B --> C{"Does a log still show the old one?"}
  C -->|no| D["Remove the old secret"]
  C -->|yes| X["Find that client"]
  X --> B
```

If the server allows only one secret, step 1 breaks every client that has not been updated yet.

### Worked example

```text title="python orders_auth.py add resolvedesk orders:read refunds:write"
ORDERS_CLIENT_ID=resolvedesk
ORDERS_CLIENT_SECRET=<43 random characters>
Copy the secret now. Only its hash was saved.
```

Run it a second time and you get a second secret. Both work until you run `python orders_auth.py revoke-old resolvedesk`.

### In production

| | API key | Short-lived token (lesson 2) |
|---|---|---|
| Setup | One value | A login step and a refresh |
| If it leaks | Works until somebody notices | Works for minutes |
| Limits | Often broad | Per token: scope, audience, time |
| Good for | Simple service-to-service calls | Most other cases |

The Claude API shows where the industry is heading. It accepts a key or an access token in [`Authorization: Bearer`](https://platform.claude.com/docs/en/api/overview#authentication), and calls the older `x-api-key` header a legacy fallback. For servers with an identity provider, its docs recommend [Workload Identity Federation](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation), which replaces stored keys with tokens that expire.

A fast hash such as SHA-256 is fine for our secret, because nobody can guess 32 random bytes. It is not fine for passwords. People choose guessable ones, so passwords need a deliberately slow hash such as Argon2.

### Check yourself

@@hide A key was pushed to a public git repository. You delete the file and push again. Are you safe?
No. The key is still in the git history, and automated scanners may already have copied it. Revoke the key first and create a new one. Cleaning the history comes later and does not replace that.
@@end

@@hide Why does the server compare hashes with `hmac.compare_digest` and not with `==`?
`==` can stop at the first different character, so its running time says something about how much matched. `compare_digest` is designed to avoid that. With hashed random secrets the practical risk is small, and the safe version costs nothing.
@@end

## Lesson 2. Trade the secret for a token {#lesson-2}

### The idea

If you send your secret with every request, it passes through every system on the way, thousands of times a day. Send it rarely instead. Show it once to a **token endpoint**, get a token that works for a short time, and use the token everywhere else.

When both sides are programs and no person is involved, this is the **client credentials** flow of OAuth 2.0.

**Think of a visitor badge.** You show your passport once at reception. The badge opens the doors you need, for today only. If you lose the badge, your passport is still safe.

### Step by step

1. The client sends `POST /oauth/token` with `grant_type=client_credentials`. Its ID and secret travel in an HTTP **Basic** header, which is the two values joined with `:` and encoded as Base64. [RFC 6749](https://www.rfc-editor.org/rfc/rfc6749.html#section-2.3.1) requires servers to support this form and advises against putting the secret in the body.
2. The server checks the secret, the **grant type** (which kind of login this is) and the requested **scopes**.
3. The server returns an access token, its type `Bearer`, and `expires_in` in seconds.
4. The client sends `Authorization: Bearer <token>` with each API call.
5. Before the token expires, the client repeats step 1. This flow normally has [no refresh token](https://www.rfc-editor.org/rfc/rfc6749.html#section-4.4.3), because the client can always log in again.

```mermaid
sequenceDiagram
  participant C as Client
  participant L as Login server
  participant A as Orders API
  C->>L: POST /oauth/token with ID, secret and scopes
  L->>L: check secret, grant type and scopes
  L-->>C: access token, Bearer, expires_in
  C->>A: GET /v1/orders with the token
  A-->>C: 200, the orders
  Note over C,L: before the token expires, the client asks for a new one
```

A **scope** names one kind of permission. Ours are `orders:read` and `refunds:write`. A nightly report needs only the first. Then a bug in the report cannot refund anyone.

### Worked example

The secret is shortened here. Note the form encoding: token endpoints take `application/x-www-form-urlencoded`, not JSON.

```text title="Request"
POST /oauth/token HTTP/1.1
Authorization: Basic cmVzb2x2ZWRlc2s6...
Content-Type: application/x-www-form-urlencoded

grant_type=client_credentials&scope=orders%3Aread
```

```json title="Response (token shortened)"
{"access_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6ImF0K2p3dCJ9.eyJzdWIi...","token_type":"Bearer","expires_in":60,"scope":"orders:read"}
```

| What the client did wrong | Status | Body |
|---|---|---|
| Wrong secret or unknown client | `401` | `{"error":"invalid_client"}` |
| Asked for a scope it does not have | `400` | `{"error":"invalid_scope"}` |
| Used `grant_type=password` | `400` | `{"error":"unsupported_grant_type"}` |
| More than 10 requests in 10 seconds | `429` | `{"error":"too_many_requests"}`, with `Retry-After` |

An unknown client and a wrong secret get the same answer. A stranger learns nothing about which names exist.

### In production

Token life is a trade-off. Short tokens limit the damage of a leak. They also mean more logins and a stronger dependence on the login server. We use 60 seconds so that you see many refreshes in one lab. Longer lives are usual: Claude's federation rules allow [60 seconds to 24 hours, with one hour as the default](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation#federation-rules).

The token request is a `POST`. Is it safe to retry? Yes. A repeat makes one more token, which changes nothing that matters. This is F1's rule applied with thought: look at the effect, not only at the method.

A stored client secret is still a long-lived secret. RFC 9700 [recommends](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.5) that clients prove themselves with a private key that never leaves them. The flow stays the same and only step 1 changes.

### Check yourself

@@hide The reporting job has only `orders:read` and sends a refund. Which status, and should the client get a new token?
`403`. The server knows who it is, and that identity may not do this. A new token would carry the same scopes, so asking for one is pointless.
@@end

@@hide Why does the token response carry `Cache-Control: no-store`?
A proxy or a browser cache might otherwise keep the response, and the token inside it, on disk. The OAuth standard requires this header on responses that contain tokens.
@@end

## Lesson 3. What is inside a token, and what to check {#lesson-3}

### The idea

The API has to decide quickly whether a token is genuine. It could ask the login server each time, which adds a network call to every request. A **JWT** (JSON Web Token) avoids that. It carries its own facts plus a **signature**, a value that only the holder of the signing key can produce. Change one letter of the facts and the signature no longer matches.

**Think of a cheque.** Anyone can read the name, the amount and the date. The signature is what the bank checks. A good signature is not enough, though. The bank also checks that the cheque is for this bank and is not out of date.

### Step by step

A JWT has three parts with dots between them: `header.payload.signature`. The first two are JSON in Base64. That is an **encoding, not encryption**, so anyone who holds the token can read them.

The facts are called **claims**. An API must check these four things:

| Check | Question | Without it |
|---|---|---|
| Signature | Did our login server make this, unchanged? | Anyone writes their own token |
| `exp` | Is it still valid? | A leaked token works forever |
| `iss` (issuer) | Which login server made it? | A token from a system you do not trust may pass |
| `aud` (audience) | Which API is it for? | A token given to the billing system opens the order system |

Three more rules are easy to miss:

- **You choose the algorithm.** The token's header names one, but the header comes from the sender. Pass a fixed list, `algorithms=["HS256"]`. [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725.html#section-3.1) requires libraries to offer this. It also defeats the classic attack where the header says `none`.
- **A missing claim must fail.** "If `exp` is there, check it" lets a token without `exp` live forever. List the claims you require.
- **Check the kind of token.** Login systems also issue ID tokens, which describe a user to an app. Our tokens carry `typ: at+jwt`, and [RFC 9068](https://www.rfc-editor.org/rfc/rfc9068.html#section-4) tells APIs to refuse any other type.

### Try it: switch a check off

Pick a token, then remove checks one at a time and watch who gets in.

@@diagram jwt

### Worked example

This is the middle part of a real token from the lab, decoded with nothing but Base64:

```json title="Payload"
{"sub": "resolvedesk", "client_id": "resolvedesk", "scope": "orders:read refunds:write",
 "iss": "http://127.0.0.1:9001", "aud": "orders-api",
 "iat": 1798230996, "exp": 1798231056, "jti": "8080ce0f0d014109942463e354a1b3c6"}
```

`exp` minus `iat` (issued at) is 60 seconds. `sub` is the **subject**, whoever the token speaks for. Here it equals `client_id`, because the program acts for itself. In lesson 5 it will be a customer.

### In production

**One shared key or two keys?** Our lab signs with HS256, where the same key makes and checks signatures. That works because one program does both. If ten services checked tokens this way, each of them could also create tokens. With several services, use an asymmetric algorithm such as RS256 or ES256. The login server keeps the private key, and everyone else gets a public key that can only check.

**A valid JWT cannot easily be taken back.** The API does not ask anyone, so it accepts the token until `exp`. That is the main reason for short lives. If you need to cut somebody off within seconds, you need a lookup on each request or a list of blocked `jti` values.

**Clocks differ.** Two servers can disagree by a few seconds. Libraries offer a **leeway** for this. [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519.html#section-4.1.4) allows a small one, usually no more than a few minutes. For a 60-second token even one minute would double its life. The lab has a single clock and uses none.

### Check yourself

@@hide May you put a customer's phone number in a JWT, since it is signed?
No. The signature stops changes. It does not stop reading. Anyone who gets the token, or a log that contains it, can decode the payload. Put an ID in it and keep personal data in the database.
@@end

@@hide A token has a perfect signature and is not expired, but `aud` is `billing-api`. Why refuse it?
It was given to somebody for use with billing. If the orders API accepts it, then the billing system, or anyone who steals a token from it, can act on orders. Refusing it keeps a problem in one system from spreading.
@@end

## Lesson 4. Fifty requests, one refresh {#lesson-4}

### The idea

A cached token is shared by many requests, and for all of them it expires at the same moment. If each one fixes the problem alone, the login server is hit by a burst exactly when everyone depends on it. This is called a **stampede**. The fix is that one request does the work and the others wait for its result.

**Think of an office where the coffee runs out.** Without a rule, twelve people walk to the shop. With a rule, one goes and the others wait. The rule needs a second half: when you reach the front of the queue, look into the cupboard before you leave. Coffee may already be there.

### Step by step

Our `TokenCache` does this:

1. **Quick look.** If the token is good, return it. No lock is needed for the normal case.
2. **Take the lock.** An `asyncio.Lock` lets one task through and makes the others wait.
3. **Look again.** While this task waited, another may have brought a token. This second look is what turns 50 logins into one.
4. **Fetch**, with a few retries, because a repeated login does no harm.
5. **If it fails, remember that for 5 seconds.** Otherwise the 49 waiting tasks would each try in turn, against a server that is already in trouble.

Two more habits keep a `401` away from the user:

- **Refresh early.** We replace a 60-second token after 50 seconds. A token that is valid when you send it could otherwise expire on the way.
- **Repeat once after a `401`.** A token can become invalid before its time, for example when the server changes its signing key. Get a new one and send the request again, **once**. This is safe even for a refund, because a `401` is given before any work starts. If the second answer is `401` too, the token was not the problem.

### Try it: five requests, one expired token

The login server in this picture allows three requests at a time. Choose how the client behaves and step through it.

@@diagram refresh

### Worked example

These are real runs of the lab. Fifty requests start together with no token:

| Client | Token endpoint answers | What the callers saw | Time |
|---|---|---|---|
| No lock | 30 × `200`, 90 × `429` | 29 fine, 20 login errors, 1 × `503` | 28 s |
| Lock and second look | 1 × `200` | 49 fine, 1 × `503` | 8 s |

The one `503` in each row comes from F1's planned failures. `CRMClient` tries four times and then gives up. It has nothing to do with the login. Your numbers will vary a little.

### In production

- **One lock covers one process.** Ten copies of your service hold ten tokens and make ten refreshes. That is normally fine. A shared cache in Redis would reduce it, and would also put a live token in one more place.
- **The Claude SDK does the same job for you.** With federation, it starts trying to refresh [120 seconds before expiry](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation#token-lifetime-and-refresh) and keeps using the old token if that fails. From 30 seconds before expiry, a failed refresh is an error. Our client has only one limit. If you run it against a login server that is sometimes down, add the second one.
- **Measure time with a clock that cannot jump.** `time.time()` changes when the computer corrects its clock. `time.monotonic()` only moves forward.

### Check yourself

@@hide You have a lock but forgot the second look. How many logins do 50 waiting requests cause?
Fifty. They no longer happen at the same time, which makes it worse in one way: they form a queue, and the last request waits for all the others. The lock gives order. The second look removes the work.
@@end

@@hide Why must the client count the token's age from before it sent the login request?
`expires_in` is counted from when the server made the token. The reply then needs time to travel. If you start counting on arrival, you believe the token lives longer than it does.
@@end

## Lesson 5. Acting for a person {#lesson-5}

### The idea

So far a program spoke for itself. An agent often works **for somebody**. Then two questions matter: which program is calling, and on whose behalf? If the API knows only the program, it can only apply the program's rights, and those are usually far wider than any single customer's.

**Think of a hotel's cleaning staff.** Their card opens every room. When a guest asks "please fetch my bag from room 12", the employee can do it. The card will not stop them if room 12 is somebody else's. Give the helper a copy of the guest's own card, and the wrong door stays shut without anybody having to think.

### Step by step

A person must log in without giving their password to your app. The standard way is the **authorization code** flow with **PKCE** (say "pixy", Proof Key for Code Exchange, [RFC 7636](https://www.rfc-editor.org/rfc/rfc7636.html)):

1. The app invents a long random text, the **verifier**, and keeps it. It computes the **challenge**, a SHA-256 hash of it.
2. The app sends the person's browser to the login server with the challenge.
3. The person logs in **there** and agrees. The app never sees the password.
4. The login server sends the browser back to the app with a **code**, which works once and only for a short time.
5. The app sends the code and the verifier to the token endpoint. The server hashes the verifier and compares.

```mermaid
sequenceDiagram
  participant P as Person's browser
  participant A as App
  participant L as Login server
  A->>P: go to the login page, with challenge and state
  P->>L: log in and agree
  L-->>P: go back to the app, with code and state
  P->>A: code and state
  A->>L: code and verifier
  L-->>A: access token for this person
```

The code travels through the browser, where other software may see it. Without the verifier, which never went through the browser, a stolen code is useless. The random **state** value lets the app check that the answer belongs to a login it started.

PKCE began as protection for apps that cannot keep a secret, such as phone apps. RFC 9700 now [requires it for those and recommends it for the rest](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.1.1). The same document says that the older password grant [must not be used](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.4).

### Worked example

The standard gives an example pair, which you can check with four lines of Python:

```python title="PKCE by hand"
import base64, hashlib
verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
digest = hashlib.sha256(verifier.encode()).digest()
print(base64.urlsafe_b64encode(digest).rstrip(b"=").decode())
```

```text title="Output"
E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM
```

With a customer's token, the same API gives different answers:

| Request | Token of the ResolveDesk service | Token of `cust_001` |
|---|---|---|
| `GET /v1/orders/ord_0001` (theirs) | `200` | `200` |
| `GET /v1/orders/ord_0002` (not theirs) | `200` | `404` |
| `GET /v1/orders` | All 250 orders | Their 13 orders |
| `GET /v1/orders?customer_id=cust_002` | That customer's orders | `403` |

`ord_0002` gives `404` and not `403`. A `403` would confirm that the order exists.

### In production

**Whose identity should an agent use?** For a user's data, use the user's token. If a trick in a message makes the model ask for another customer's order, the API refuses, whatever the model believes.

Sometimes only a service account is available, for example for a nightly job or an old system. Then your own code must compare the user with the record **on every call**. The user's identity comes from your verified session. It never comes from the model, the message or a tool argument.

Between the two there is **token exchange** ([RFC 8693](https://www.rfc-editor.org/rfc/rfc8693.html)). A service trades a user's token for a new one that names both the user and the service. Logs then show who asked and who acted. Many identity providers have a version of it, often called "on behalf of".

### Check yourself

@@hide The model calls `get_order(order_id="ord_0002", customer_id="cust_002")` during a chat with `cust_001`. Which value do you trust?
Only the customer from your verified session, `cust_001`. Remove `customer_id` from the tool's inputs, so the model cannot supply it at all. The order ID may come from the model, because the API checks who owns that order.
@@end

@@hide Someone steals the code from the browser's address bar. Why can they not use it?
They also need the verifier, which stayed in the app and was never sent through the browser. The server stored the challenge with the code and will refuse a verifier that does not match.
@@end

## Code walkthrough {#code}

This is the complete lab solution. Read it once for the reasons, then close it before you start the lab. The project has two halves: `orders_auth.py` is the server side and `token_client.py` is the client side. `orders_api.py` from F1 changes in a few places only.

### Settings

@@code solution/orders_auth.py#setup

- **`PUBLIC_PATHS`** lists what is open. Everything else is closed. The opposite, a list of what is closed, fails on the day somebody forgets to add a route.
- **`signing_key`** is random at each start unless you set `ORDERS_SIGNING_KEY`. Restarting the server therefore ends every session. That is handy here, because it shows what a key change looks like.
- **`repr=False`** keeps the key out of `print(state)` and out of error reports that show variables this way.

### Clients and their secrets

@@code solution/orders_auth.py#clients

- **Several rows per client** are what makes rotation without downtime possible.
- **The name check** looks odd. `read_token` below treats a token as "the program itself" when `sub` equals `client_id`. If a program could register under the name `cust_001`, the two would be mixed up. RFC 9700 [describes this attack](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.15).
- **`?` parameters** keep the client ID, which comes from outside, from being read as SQL.

### Checking the client

@@code solution/orders_auth.py#grant

- **`check_rate` runs before the comparison.** Wrong guesses count, which slows down anyone trying secrets. The standard [requires protection against guessing](https://www.rfc-editor.org/rfc/rfc6749.html#section-2.3.1). The cost is that somebody who knows your client ID can use up your limit. Real systems also limit by network address.
- **`unquote_plus`** is there because OAuth form-encodes the ID and secret before they go into the Basic header. Ours contain no special characters, but other clients' secrets may.
- **`wanted <= allowed`** is Python's test for "is a subset of". A client may ask for less than it has, never for more.
- **`GRANTS`** maps a grant type to its function. The challenge adds a second one.

### The token endpoint

@@code solution/orders_auth.py#endpoint

- **`parse_qsl`** reads the form body with the standard library. FastAPI's own `Form` needs one more package.
- **The duplicate check** matters because two programs may pick different values when a field appears twice. The standard forbids repeated fields.
- **Error bodies use `error`**, not FastAPI's `detail`, because OAuth clients look for that name.

### Checking a token

@@code solution/orders_auth.py#verify

- **`issuer=ISSUER` is easy to lose.** If you leave it out, PyJWT does not complain. It stops comparing the issuer. You will try this in the lab.
- **`require`** makes a missing claim an error.
- **The person is the default.** If `sub` is anything other than the program's own ID, the caller is treated as a person with narrow rights. A strange token gets less access, not more.
- **The log line** contains the kind of error and never the token. The client gets only `invalid_token`, as [RFC 6750](https://www.rfc-editor.org/rfc/rfc6750.html#section-3.1) defines it.

### Scopes

@@code solution/orders_auth.py#scope

`needs("orders:read")` builds a check for one scope. A route asks for it and receives the caller in return, which means you cannot use the caller and forget the check.

### The door in `orders_api.py`

@@code solution/orders_api.py#door

`dependencies=[...]` on the app applies to every route, including ones written next year.

@@code solution/orders_api.py#who

- **`own_list` changes the filter before the query runs.** Reading everything and filtering afterwards would break the page size and would need care in every new route.
- **A person who asks for another customer gets `403`.** Silently returning their own orders instead would answer a different question than the one they asked.

The routes then ask for `caller: Reader` or `caller: Refunder` and call these two helpers. Nothing else from F1 changes.

### The token cache

@@code solution/token_client.py#cache

- **`_good` answers one question**: may I use this token now? It is false when there is no token, when the token is old, and when it is the one the API has just refused.
- **`rejected`** prevents a second stampede. Fifty requests get `401` with the same old token. The first one fetches a new token. The other 49 then find a token that differs from the one they complain about, and use it.

@@code solution/token_client.py#fetch

- **`problem` holds a status or an error name.** The secret is never part of a message.
- **A `401` from the login is not retried.** A wrong secret stays wrong, and repeated attempts can lock an account.
- **`seconds / 2`** protects against very short tokens. With `expires_in: 8` and `early=10`, the token would otherwise count as old on arrival, and every request would log in.

### Attaching the token

@@code solution/token_client.py#bearer

- **`httpx.Auth`** is HTTPX's place for login code. `yield request` sends the request and gives back the response. Because the login lives here, the course's `crm_client.py` needs no change at all.
- **The origin check** keeps the token at home. If a list response contains a link to another host and the client follows it, the token would go along. The course's `enterprise.py` has the same rule for pagination links.
- **Two HTTP clients**, one for login and one for the API. The login client has no `auth`, so asking for a token never needs a token.

## Guided lab {#lab}

You will fill in the `TODO` lines in three files in `starter/`: `orders_auth.py`, `orders_api.py` and `token_client.py`. The starter already contains the finished API from F1.

### Step 1. Set up

Unzip `F2_code.zip` and open a terminal in the `F2_code` folder.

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
33 failed, 35 passed, 8 skipped
```

The skipped tests belong to the challenge.

### Step 2. Register ResolveDesk

@@shell
cd starter
python orders_auth.py add resolvedesk orders:read refunds:write
@@windows
cd starter
python orders_auth.py add resolvedesk orders:read refunds:write
@@end

It prints an ID and a secret. Put both into the environment of this terminal, with your own secret in place of the dots:

@@shell
export ORDERS_CLIENT_ID=resolvedesk
export ORDERS_CLIENT_SECRET=...
@@windows
$env:ORDERS_CLIENT_ID="resolvedesk"
$env:ORDERS_CLIENT_SECRET="..."
@@end

This terminal is now your **client terminal**. Open a second one for the server, activate the environment and go into `starter`:

@@shell
python -m uvicorn orders_api:app --port 9001 --reload
@@windows
python -m uvicorn orders_api:app --port 9001 --reload
@@end

Back in the client terminal, read an order without any proof:

@@curl
curl -i http://127.0.0.1:9001/v1/orders/ord_0001
@@end

It works, which is the problem. If you see a `503`, that is one of F1's planned failures. Run it again.

The client's hash is stored in `orders.db`. If you delete that file, register again.

### Step 3. Give out tokens

Complete `client_credentials` in `orders_auth.py`. Then ask for a token:

@@shell
curl -i -u "$ORDERS_CLIENT_ID:$ORDERS_CLIENT_SECRET" -d grant_type=client_credentials http://127.0.0.1:9001/oauth/token
@@windows
curl.exe -i -u "${env:ORDERS_CLIENT_ID}:${env:ORDERS_CLIENT_SECRET}" -d grant_type=client_credentials http://127.0.0.1:9001/oauth/token
@@end

`-u` builds the Basic header. Expect `200`, `cache-control: no-store` and a body with `access_token` and `"expires_in":60`. Change one letter of the secret and expect `401` with `{"error":"invalid_client"}`.

Run the tests from the `F2_code` folder:

@@shell
python -m pytest -q tests -k "token_endpoint or two_secrets"
@@windows
python -m pytest -q tests -k "token_endpoint or two_secrets"
@@end

```text title="Expected last line"
4 passed, 72 deselected
```

### Step 4. Lock the door

Three changes:

1. `read_token` in `orders_auth.py`: make all the checks and build a `Caller`.
2. `current_caller`: delete the two lines that let everybody in.
3. `orders_api.py`: add `dependencies=[Depends(current_caller)]` to `FastAPI(...)`.

Repeat the `curl` from step 2:

```text title="Expected (some headers left out)"
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer

{"detail":"Token required"}
```

@@shell
python -m pytest -q tests -k "good_token or bad_token or every_route"
@@windows
python -m pytest -q tests -k "good_token or bad_token or every_route"
@@end

```text title="Expected last line"
15 passed, 61 deselected
```

### Step 5. Limit what a caller may do

Complete `needs` in `orders_auth.py`, then `own_list` and `own_order` in `orders_api.py`. Nobody can log in as a customer yet. The tests make such tokens themselves.

@@shell
python -m pytest -q tests -k "scope or ask_for_less"
@@windows
python -m pytest -q tests -k "scope or ask_for_less"
@@end

```text title="Expected last line"
5 passed, 71 deselected
```

### Step 6. Cause a stampede, then stop it

First look at the damage. The starter's cache has no lock. In the client terminal, in `starter`:

@@shell
python load_test.py burst
@@windows
python load_test.py burst
@@end

```text title="Typical output without the lock (shortened, takes up to a minute)"
02:07:01 could not get a token: status 429
Finished in 28.3 s
What the caller saw:      {'ok': 29, 'TokenError': 20, '503': 1}
401 hidden by the client: 0
Token endpoint answers:   {200: 30, 429: 90}
```

Now complete `get` in `token_client.py`: take the lock, look again, and only then fetch. Wait 10 seconds for the rate limit to clear and run the same command:

```text title="Expected (the number of 503s varies)"
02:06:27 new token, valid for 60 s
Finished in 8.2 s
What the caller saw:      {'ok': 49, '503': 1}
401 hidden by the client: 0
Token endpoint answers:   {200: 1}
```

One login for 50 requests.

@@shell
python -m pytest -q tests -k cache
@@windows
python -m pytest -q tests -k cache
@@end

```text title="Expected last line"
7 passed, 69 deselected
```

### Step 7. Survive a refused token

Complete `async_auth_flow`. If the answer is `401`, count it, ask the cache for a token with `rejected=token`, and send the request once more.

@@shell
python -m pytest -q tests -k "bearer or whole_path"
@@windows
python -m pytest -q tests -k "bearer or whole_path"
@@end

```text title="Expected last line"
5 passed, 71 deselected
```

### Step 8. Run for five minutes

@@shell
python load_test.py soak 300
@@windows
python load_test.py soak 300
@@end

While it runs, stop the server with Ctrl+C and start it again. The new server has a new signing key, so every old token is refused.

```text title="A real run with one restart (the log lines above it are left out)"
Finished in 303.6 s
What the caller saw:      {'ok': 1936, '503': 6, 'ConnectError': 11}
401 hidden by the client: 2
Token endpoint answers:   {200: 7}
```

Read it line by line:

- **What the caller saw** has no `401`. That is the goal. `503` and timeouts are planned failures that outlasted the four attempts of `CRMClient`. `ConnectError` can appear if your restart takes longer than those attempts.
- **401 hidden by the client** counts requests that were refused after the restart and then repeated with a new token.
- **Token endpoint answers** shows about one login every 50 seconds, plus one for the restart. If your restart happens to fall on a planned refresh, both numbers stay as they are without a restart. Restart once more.

Check the server log. It contains `token refused: InvalidSignatureError`. It contains no token and no secret.

Finish with the full suite:

@@shell
python -m pytest -q tests
@@windows
python -m pytest -q tests
@@end

```text title="Expected last line"
68 passed, 8 skipped
```

`read_all.py` still works too. It is now asynchronous, so it can share the token cache.

## Break it on purpose {#break}

### Failure 1. A lock that does not help

In `get`, remove the second look but keep the lock:

```python title="Change these lines"
        async with self._lock:
            await self._fetch()
            return self._token
```

Run `python load_test.py burst`.

```text title="What you see"
Finished in 41.3 s
What the caller saw:      {'ok': 50}
401 hidden by the client: 0
Token endpoint answers:   {200: 50, 429: 4}
```

**Diagnose it:** the lock is there, so a quick code review says all is well. The count of token requests gives it away. It should be 1. Each task waits its turn and then fetches a token although a good one is already there. When a lock protects a cache, always check the cache again inside the lock.

**Fix:** put the `if not self._good(rejected)` line back.

### Failure 2. A 401 reaches the user

In `async_auth_flow`, delete everything after `response = yield request`. Start `python load_test.py soak 30`, and restart the server after about 10 seconds.

```text title="What you see"
Finished in 35.6 s
What the caller saw:      {'ok': 72, 'ConnectError': 5, '401': 78, '503': 2, 'ReadTimeout': 1}
401 hidden by the client: 0
Token endpoint answers:   {200: 1}
```

**Diagnose it:** the client believes its token is good, because its clock says so. The server log gives the reason: `token refused: InvalidSignatureError`. An expired token would say `ExpiredSignatureError`, which points to the refresh or to a clock. The kind of error tells you where to look, and that is why the server logs it.

**Fix:** put the lines back. Refreshing early handles expiry. Only the repeat handles a key change.

### Failure 3. Trust the wrong login server

In `read_token`, remove `issuer=ISSUER,`. Start the server and use it. Everything works. Now run:

@@shell
python -m pytest -q tests -k bad_token
@@windows
python -m pytest -q tests -k bad_token
@@end

```text title="What you see (shortened)"
FAILED tests/test_auth.py::test_bad_token_is_401[wrong_issuer] - assert 200 == 401
1 failed, 11 passed, 64 deselected
```

**Diagnose it:** nothing in normal use shows this, because good tokens still pass. PyJWT raises an error if a token has an `aud` and you forget `audience`. For the issuer it stays silent. A missing check is visible only to a test that sends a **bad** token.

**Fix:** put `issuer=ISSUER,` back. Keep one test for each check.

## Challenge lab {#challenge}

Let a customer log in, using the authorization code flow with PKCE.

Create `starter/user_login.py`. It imports the app from `orders_api` and adds the following:

- `GET /oauth/authorize` takes `response_type`, `client_id`, `redirect_uri`, `state`, `code_challenge`, `code_challenge_method` and `login`. The last one stands in for a real login page and holds a customer ID such as `cust_001`.
- One app is registered: `resolvedesk-web`, with the address `http://127.0.0.1:8000/callback`. It has no secret.
- An unknown app or a different address gets `400` and **no redirect**.
- A good request gets a `302` to that address with `code` and `state`. Other mistakes, such as a method other than `S256`, get a `302` with `error=invalid_request` and `state`.
- `POST /oauth/token` accepts `grant_type=authorization_code` with `code`, `client_id`, `redirect_uri` and `code_verifier`. Any mismatch gives `400` with `invalid_grant`.
- A code works once, for 60 seconds. A failed try also uses it up.
- The token belongs to the customer and carries only `orders:read`.

@@shell
python -m pytest -q tests/test_challenge.py
@@windows
python -m pytest -q tests/test_challenge.py
@@end

You are done when it prints `8 passed`.

**Keep this one on your own machine.** The `login` parameter replaces a password, so anybody who can reach the server can become any customer. A real login page belongs to an identity provider.

@@hide Hint 1: where the new pieces plug in
`orders_auth.py` has two things you can extend from outside: the `GRANTS` dictionary and the `PUBLIC_PATHS` set. The token endpoint, the signature and all the checks already work. Your grant function only has to return `sub`, `client_id` and `scope`.
@@end

@@hide Hint 2: what to remember with a code
Store the client ID, the address, the challenge, the customer and an expiry time under the code. When it comes back, remove it from the store first and compare afterwards. `dict.pop` does both reading and removing in one step.
@@end

@@hide Hint 3: comparing the verifier
Hash the verifier with SHA-256, encode the raw digest with URL-safe Base64 and remove the `=` at the end. `hexdigest()` gives a different text and will never match. Lesson 5 has a pair to test with.
@@end

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the new code is shown in the [code walkthrough](#code). Check the supplied version with:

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

@@hide Show `read_all.py` and `load_test.py`
@@code solution/read_all.py
@@code solution/load_test.py
@@end

@@hide Show the challenge solution
@@code solution/user_login.py

- **The address check comes first and never redirects.** If it redirected, an attacker could send a victim a link with the attacker's address and receive the code. RFC 9700 requires an exact match, with an exception only for the port of apps on the same machine.
- **`pop` before the checks** means that a thief gets one guess and then the code is gone. The real user has to log in again, which is a fair price.
- **No refresh token.** After 60 seconds the customer has to log in again. Real systems issue a refresh token that is replaced at each use.
@@end

@@hide Show the challenge tests
@@code tests/test_challenge.py
@@end

@@hide Show the lab tests
@@code tests/test_auth.py
@@code tests/test_token_client.py
@@end

## Common mistakes {#mistakes}

### Reading a token without checking it

```python title="Wrong"
claims = jwt.decode(token, options={"verify_signature": False})
customer = claims["sub"]
```

Anyone can write a token that says `cust_001`. This line is useful for debugging and dangerous anywhere else.

```python title="Right"
claims = jwt.decode(token, key, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
                    options={"require": ["exp", "iss", "aud", "sub"]})
```

### Letting the token choose the algorithm

```python title="Wrong"
alg = jwt.get_unverified_header(token)["alg"]
claims = jwt.decode(token, key, algorithms=[alg], audience=AUDIENCE)
```

The sender writes that header. Mixing algorithm families has led to forged tokens in real systems.

```python title="Right"
claims = jwt.decode(token, key, algorithms=["HS256"], audience=AUDIENCE)
```

### Logging the request

```python title="Wrong"
log.info("calling %s with %s", url, dict(request.headers))
```

`dict(...)` contains the full `Authorization` header. Anyone who can read the logs can now use the API.

```python title="Right"
log.info("calling %s, request_id=%s", url, request_id)
```

HTTPX hides this header when you print `request.headers` itself. That protection is lost once you turn it into a `dict`.

### Taking the customer from the request

```python title="Wrong"
def get_orders(customer_id: str):  # filled in by the model or the browser
    return http.get("/orders", params={"customer_id": customer_id})
```

A filter is a wish. It proves nothing about the person who sends it.

```python title="Right"
def get_orders(session):  # verified by your own login code
    return http.get("/orders", params={"customer_id": session.customer_id})
```

### Refreshing on every 401 without a limit

```python title="Wrong"
while response.status_code == 401:
    response = send(new_token())
```

If the account is disabled or the audience is wrong, this never ends, and it floods the login server.

```python title="Right"
if response.status_code == 401:
    response = send(new_token())  # once; a second 401 goes to the caller
```

## Interview preparation {#interview}

Say each answer aloud in about 60 seconds before you open it.

@@interview

## Quiz {#quiz}

Ten questions. Choose an answer to see the explanation.

@@quiz

## One-page summary {#summary}

### Key rules

1. `401` means "prove who you are". `403` means "I know you, and no".
2. A secret or token works for whoever holds it. Keep both out of code, URLs, logs and prompts.
3. Store only hashes of secrets. Allow two at once, so that you can rotate without downtime.
4. Send the secret rarely and short-lived tokens often.
5. Check the signature, `exp`, `iss` and `aud`. Fix the algorithm and require the claims.
6. A JWT is readable by anyone. Signed does not mean secret.
7. One refresh for all: quick look, lock, second look, fetch.
8. Refresh early, and repeat once after a `401`.
9. Close everything by default and list what is open.
10. For a user's data, use the user's token. Identity never comes from the model.

### Decision table

| Situation | Use |
|---|---|
| Script or simple service, provider offers only keys | API key from a secret manager |
| Two services, nobody logged in | Client credentials with narrow scopes |
| Your server runs in a cloud or CI with an identity provider | Workload identity, no stored secret |
| An app acts for a person | Authorization code with PKCE |
| Your service calls another service for a logged-in person | Token exchange, if your provider supports it |
| Only a service account exists, but the data belongs to users | Service account, plus an ownership check in your code on every call |
| An app asks for the user's password to log in elsewhere | Do not build it |

### Commands

| Task | Command |
|---|---|
| Register a client | `python orders_auth.py add NAME SCOPE...` |
| Remove its older secrets | `python orders_auth.py revoke-old NAME` |
| Start the API | `python -m uvicorn orders_api:app --port 9001` |
| Get a token (macOS or Linux) | `curl -u "$ORDERS_CLIENT_ID:$ORDERS_CLIENT_SECRET" -d grant_type=client_credentials http://127.0.0.1:9001/oauth/token` |
| 50 requests at once | `python load_test.py burst` |
| Five minutes of traffic | `python load_test.py soak 300` |
| Run the tests | `python -m pytest -q tests` |

## Project step {#project}

Add the login to ResolveDesk.

1. Copy these files from `starter/` into your `resolvedesk` folder, replacing the F1 versions: `orders_api.py`, `orders_auth.py`, `token_client.py`, `read_all.py` and `load_test.py`. Do not copy `orders.db`.
2. Add `PyJWT==2.15.1` to `resolvedesk/requirements.txt` and run `pip install -r requirements.txt`.
3. Delete `resolvedesk/tests_f1`. Make `resolvedesk/tests_f2` and copy `test_orders_api.py`, `test_auth.py` and `test_token_client.py` into it. The first one contains all the F1 tests. Also add the `conftest.py` below.
4. In the ResolveDesk README, add how to register a client and the names of the two environment variables. Never add a value.
5. In `resolvedesk`, register the client and start the API, as in step 2 of the lab.

```python title="resolvedesk/tests_f2/conftest.py"
import sys
import time
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
KEY = b"test-only-signing-key-" * 4


def sign(key=KEY, alg="HS256", typ="at+jwt", drop=(), **changes):
    """Make a token without using the code under test."""
    claims = {"iss": "http://127.0.0.1:9001", "aud": "orders-api", "sub": "resolvedesk",
              "client_id": "resolvedesk", "scope": "orders:read refunds:write",
              "exp": int(time.time()) + 60, **changes}
    for name in drop:
        del claims[name]
    return jwt.encode(claims, key, algorithm=alg, headers={"typ": typ})


def bearer(**changes):
    return {"Authorization": f"Bearer {sign(**changes)}"}


@pytest.fixture
def app(tmp_path):
    """The API with a fresh database, a known signing key and all chaos off."""
    from orders_api import Chaos, app
    from orders_auth import AuthState
    app.state.db_path = str(tmp_path / "orders.db")
    app.state.chaos = Chaos(fail_rate=0, slow_rate=0, slow_seconds=0)
    app.state.auth = AuthState(signing_key=KEY, token_seconds=60, token_limit=10)
    return app


@pytest.fixture
def anyone(app):
    """A client without a token."""
    return TestClient(app)


@pytest.fixture
def api(app):
    """A client logged in as the ResolveDesk service."""
    return TestClient(app, headers=bearer())
```

Run `python -m pytest -q` inside `resolvedesk`. The expected last line is `70 passed, 1 skipped`.

From now on, ResolveDesk reaches the Orders API like this. `crm_client.py` stays as it is:

```python title="Example"
import asyncio

from crm_client import CRMClient
from token_client import orders_http


async def main():
    async with orders_http() as http:
        print(await CRMClient(http).get_order("ord_0001"))

asyncio.run(main())
```

**If you added the F1 challenge:** its routes need a token now, because the whole app does. They do not check a scope or an owner yet. Add `caller: Reader` to the `GET`, and `dependencies=[Depends(needs("orders:write"))]` to the `PATCH`. Then register a client with that scope.

**Still a lab:** the traffic is plain HTTP. That is acceptable only on `127.0.0.1`. Anywhere else, tokens and secrets need HTTPS.

### Done when

@@checklist
A request without a token gets 401, and so does one with an expired, foreign or edited token
50 requests at once cause exactly one login
A five-minute run with a server restart shows no 401 to the caller
Neither the server log nor the client log contains a token or a secret
A token for cust_001 cannot read ord_0002
I replaced a secret while the client was still working
I can explain whose identity an agent should use, and why
python -m pytest -q passes inside resolvedesk
@@end

**Next:** F3 makes your first call to Claude.
