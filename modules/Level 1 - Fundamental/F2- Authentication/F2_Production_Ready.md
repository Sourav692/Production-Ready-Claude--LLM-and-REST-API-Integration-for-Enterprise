# F2 — Authentication and Authorization: From Fundamentals to Production

Put a login on the Orders API, then keep 50 requests logged in with a single token.

> Original lessons, code, diagrams and labs retained. Added two production lessons, two lab steps, and additional interview/quiz scenarios. The original lab remains intact; the code archive now includes the production extension. Vendor-specific details retained from the dated original lesson; check its linked docs before live use.

## Contents

- [Part 1 — Understanding the fundamental problem](#part-1)
  - [1. Overview](#overview)
  - [2. The problem](#problem)
- [Part 2 — Secrets, credentials and token contracts](#part-2)
  - [3. Lesson 1. Keys and secrets](#lesson-1)
  - [4. Lesson 2. Trade the secret for a token](#lesson-2)
  - [5. Lesson 3. What is inside a token, and what to check](#lesson-3)
- [Part 3 — Runtime authentication and delegated identity](#part-3)
  - [6. Lesson 4. Fifty requests, one refresh](#lesson-4)
  - [7. Lesson 5. Acting for a person](#lesson-5)
- [Part 4 — Production engineering: beyond the lab](#part-4)
  - [8. Asymmetric JWT verification, JWKS and signing-key rotation](#jwks-rotation)
  - [9. Tenant-scoped token caches and safe refresh during outages](#token-isolation)
- [Part 5 — Implementation: code walkthrough](#part-5)
  - [10. Code walkthrough](#code)
- [Part 6 — Hands-on lab and deliberate failure testing](#part-6)
  - [11. Guided lab](#lab)
  - [12. Break it on purpose](#break)
  - [13. Challenge lab](#challenge)
  - [14. Solutions](#solutions)
- [Part 7 — Common production mistakes](#part-7)
  - [15. Common mistakes](#mistakes)
- [Part 8 — Interview preparation and knowledge checks](#part-8)
  - [16. Interview preparation](#interview)
  - [17. Quiz](#quiz)
- [Part 9 — Revision and ResolveDesk project milestone](#part-9)
  - [18. One-page summary](#summary)
  - [19. Project step](#project)

<a id="part-1"></a>

## Part 1 — Understanding the fundamental problem



<a id="overview"></a>

### 1. Overview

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



<a id="problem"></a>

### 2. The problem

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



<a id="part-2"></a>

## Part 2 — Secrets, credentials and token contracts



<a id="lesson-1"></a>

### 3. Lesson 1. Keys and secrets

#### The idea

A server sees only bytes. It cannot see who typed them. The simplest proof of identity is therefore a value that only the right program knows: an **API key**. Whoever sends it is treated as the owner. The server has no way to tell a thief from you.

**Think of a hotel key card.** The door opens for the card and does not look at the person. That is convenient, and it is the reason you report a lost card at once.

#### Step by step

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

#### Worked example

**python orders_auth.py add resolvedesk orders:read refunds:write**

```text
ORDERS_CLIENT_ID=resolvedesk
ORDERS_CLIENT_SECRET=<43 random characters>
Copy the secret now. Only its hash was saved.
```

Run it a second time and you get a second secret. Both work until you run `python orders_auth.py revoke-old resolvedesk`.

#### In production

| | API key | Short-lived token (lesson 2) |
|---|---|---|
| Setup | One value | A login step and a refresh |
| If it leaks | Works until somebody notices | Works for minutes |
| Limits | Often broad | Per token: scope, audience, time |
| Good for | Simple service-to-service calls | Most other cases |

The Claude API shows where the industry is heading. It accepts a key or an access token in [`Authorization: Bearer`](https://platform.claude.com/docs/en/api/overview#authentication), and calls the older `x-api-key` header a legacy fallback. For servers with an identity provider, its docs recommend [Workload Identity Federation](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation), which replaces stored keys with tokens that expire.

A fast hash such as SHA-256 is fine for our secret, because nobody can guess 32 random bytes. It is not fine for passwords. People choose guessable ones, so passwords need a deliberately slow hash such as Argon2.

#### Check yourself

<details>
<summary>A key was pushed to a public git repository. You delete the file and push again. Are you safe?</summary>

No. The key is still in the git history, and automated scanners may already have copied it. Revoke the key first and create a new one. Cleaning the history comes later and does not replace that.

</details>

<details>
<summary>Why does the server compare hashes with `hmac.compare_digest` and not with `==`?</summary>

`==` can stop at the first different character, so its running time says something about how much matched. `compare_digest` is designed to avoid that. With hashed random secrets the practical risk is small, and the safe version costs nothing.

</details>



<a id="lesson-2"></a>

### 4. Lesson 2. Trade the secret for a token

#### The idea

If you send your secret with every request, it passes through every system on the way, thousands of times a day. Send it rarely instead. Show it once to a **token endpoint**, get a token that works for a short time, and use the token everywhere else.

When both sides are programs and no person is involved, this is the **client credentials** flow of OAuth 2.0.

**Think of a visitor badge.** You show your passport once at reception. The badge opens the doors you need, for today only. If you lose the badge, your passport is still safe.

#### Step by step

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

#### Worked example

The secret is shortened here. Note the form encoding: token endpoints take `application/x-www-form-urlencoded`, not JSON.

**Request**

```text
POST /oauth/token HTTP/1.1
Authorization: Basic cmVzb2x2ZWRlc2s6...
Content-Type: application/x-www-form-urlencoded

grant_type=client_credentials&scope=orders%3Aread
```

**Response (token shortened)**

```json
{"access_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6ImF0K2p3dCJ9.eyJzdWIi...","token_type":"Bearer","expires_in":60,"scope":"orders:read"}
```

| What the client did wrong | Status | Body |
|---|---|---|
| Wrong secret or unknown client | `401` | `{"error":"invalid_client"}` |
| Asked for a scope it does not have | `400` | `{"error":"invalid_scope"}` |
| Used `grant_type=password` | `400` | `{"error":"unsupported_grant_type"}` |
| More than 10 requests in 10 seconds | `429` | `{"error":"too_many_requests"}`, with `Retry-After` |

An unknown client and a wrong secret get the same answer. A stranger learns nothing about which names exist.

#### In production

Token life is a trade-off. Short tokens limit the damage of a leak. They also mean more logins and a stronger dependence on the login server. We use 60 seconds so that you see many refreshes in one lab. Longer lives are usual: Claude's federation rules allow [60 seconds to 24 hours, with one hour as the default](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation#federation-rules).

The token request is a `POST`. Is it safe to retry? Yes. A repeat makes one more token, which changes nothing that matters. This is F1's rule applied with thought: look at the effect, not only at the method.

A stored client secret is still a long-lived secret. RFC 9700 [recommends](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.5) that clients prove themselves with a private key that never leaves them. The flow stays the same and only step 1 changes.

#### Check yourself

<details>
<summary>The reporting job has only `orders:read` and sends a refund. Which status, and should the client get a new token?</summary>

`403`. The server knows who it is, and that identity may not do this. A new token would carry the same scopes, so asking for one is pointless.

</details>

<details>
<summary>Why does the token response carry `Cache-Control: no-store`?</summary>

A proxy or a browser cache might otherwise keep the response, and the token inside it, on disk. The OAuth standard requires this header on responses that contain tokens.

</details>



<a id="lesson-3"></a>

### 5. Lesson 3. What is inside a token, and what to check

#### The idea

The API has to decide quickly whether a token is genuine. It could ask the login server each time, which adds a network call to every request. A **JWT** (JSON Web Token) avoids that. It carries its own facts plus a **signature**, a value that only the holder of the signing key can produce. Change one letter of the facts and the signature no longer matches.

**Think of a cheque.** Anyone can read the name, the amount and the date. The signature is what the bank checks. A good signature is not enough, though. The bank also checks that the cheque is for this bank and is not out of date.

#### Step by step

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

#### Try it: switch a check off

Pick a token, then remove checks one at a time and watch who gets in.

Each row is one token. The last column shows what happens if you leave out the check that catches it.

| Token | Caught by | Without that check |
|---|---|---|
| Good token | Nothing, it passes | It passes |
| Someone edited the scope | Signature | **The attacker chooses their own rights** |
| Header says `alg: none`, no signature | Fixed algorithm | **Anyone can write a token** |
| Expired an hour ago | `exp` | **A leaked token works forever** |
| Signed for the staging login server | `iss` | **Staging users get into production** |
| Issued for the billing API | `aud` | **Billing's tokens open the orders** |

Each check catches one kind of bad token, and the others do not notice it. If the signature is not checked, the fixed algorithm does not help either, because nobody looks at the signature.

#### Worked example

This is the middle part of a real token from the lab, decoded with nothing but Base64:

**Payload**

```json
{"sub": "resolvedesk", "client_id": "resolvedesk", "scope": "orders:read refunds:write",
 "iss": "http://127.0.0.1:9001", "aud": "orders-api",
 "iat": 1798230996, "exp": 1798231056, "jti": "8080ce0f0d014109942463e354a1b3c6"}
```

`exp` minus `iat` (issued at) is 60 seconds. `sub` is the **subject**, whoever the token speaks for. Here it equals `client_id`, because the program acts for itself. In lesson 5 it will be a customer.

#### In production

**One shared key or two keys?** Our lab signs with HS256, where the same key makes and checks signatures. That works because one program does both. If ten services checked tokens this way, each of them could also create tokens. With several services, use an asymmetric algorithm such as RS256 or ES256. The login server keeps the private key, and everyone else gets a public key that can only check.

**A valid JWT cannot easily be taken back.** The API does not ask anyone, so it accepts the token until `exp`. That is the main reason for short lives. If you need to cut somebody off within seconds, you need a lookup on each request or a list of blocked `jti` values.

**Clocks differ.** Two servers can disagree by a few seconds. Libraries offer a **leeway** for this. [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519.html#section-4.1.4) allows a small one, usually no more than a few minutes. For a 60-second token even one minute would double its life. The lab has a single clock and uses none.

#### Check yourself

<details>
<summary>May you put a customer's phone number in a JWT, since it is signed?</summary>

No. The signature stops changes. It does not stop reading. Anyone who gets the token, or a log that contains it, can decode the payload. Put an ID in it and keep personal data in the database.

</details>

<details>
<summary>A token has a perfect signature and is not expired, but `aud` is `billing-api`. Why refuse it?</summary>

It was given to somebody for use with billing. If the orders API accepts it, then the billing system, or anyone who steals a token from it, can act on orders. Refusing it keeps a problem in one system from spreading.

</details>



<a id="part-3"></a>

## Part 3 — Runtime authentication and delegated identity



<a id="lesson-4"></a>

### 6. Lesson 4. Fifty requests, one refresh

#### The idea

A cached token is shared by many requests, and for all of them it expires at the same moment. If each one fixes the problem alone, the login server is hit by a burst exactly when everyone depends on it. This is called a **stampede**. The fix is that one request does the work and the others wait for its result.

**Think of an office where the coffee runs out.** Without a rule, twelve people walk to the shop. With a rule, one goes and the others wait. The rule needs a second half: when you reach the front of the queue, look into the cupboard before you leave. Coffee may already be there.

#### Step by step

Our `TokenCache` does this:

1. **Quick look.** If the token is good, return it. No lock is needed for the normal case.
2. **Take the lock.** An `asyncio.Lock` lets one task through and makes the others wait.
3. **Look again.** While this task waited, another may have brought a token. This second look is what turns 50 logins into one.
4. **Fetch**, with a few retries, because a repeated login does no harm.
5. **If it fails, remember that for 5 seconds.** Otherwise the 49 waiting tasks would each try in turn, against a server that is already in trouble.

Two more habits keep a `401` away from the user:

- **Refresh early.** We replace a 60-second token after 50 seconds. A token that is valid when you send it could otherwise expire on the way.
- **Repeat once after a `401`.** A token can become invalid before its time, for example when the server changes its signing key. Get a new one and send the request again, **once**. This is safe even for a refund, because a `401` is given before any work starts. If the second answer is `401` too, the token was not the problem.

#### Try it: five requests, one expired token

The login server in this picture allows three requests at a time. Choose how the client behaves and step through it.

```mermaid
sequenceDiagram
  participant R1 as Request 1
  participant R2 as Requests 2 to 5
  participant C as Token cache
  participant L as Login server
  R1->>C: token is old, take the lock
  R2->>C: token is old, wait for the lock
  C->>L: one login
  L-->>C: new token
  C-->>R1: new token
  R2->>C: lock is free, look again
  C-->>R2: the token is already there
```

Five requests, one expired token, and a login server that allows three requests at a time:

| Client | Login works: logins sent | Login is down: logins sent |
|---|---|---|
| No lock | 7, two of them refused with `429` | 5 at once |
| Lock only | 5, one after another | 5, one after another |
| Lock and second look | **1** | 5, one after another |
| Lock, second look, remember a failure | **1** | **1**, and all five fail at once |

The third row shows why the last step exists. When the login fails, the second look finds no token, so every waiting request tries again. (The real client also retries a few times inside each login. That is left out here.)

#### Worked example

These are real runs of the lab. Fifty requests start together with no token:

| Client | Token endpoint answers | What the callers saw | Time |
|---|---|---|---|
| No lock | 30 × `200`, 90 × `429` | 29 fine, 20 login errors, 1 × `503` | 28 s |
| Lock and second look | 1 × `200` | 49 fine, 1 × `503` | 8 s |

The one `503` in each row comes from F1's planned failures. `CRMClient` tries four times and then gives up. It has nothing to do with the login. Your numbers will vary a little.

#### In production

- **One lock covers one process.** Ten copies of your service hold ten tokens and make ten refreshes. That is normally fine. A shared cache in Redis would reduce it, and would also put a live token in one more place.
- **The Claude SDK does the same job for you.** With federation, it starts trying to refresh [120 seconds before expiry](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation#token-lifetime-and-refresh) and keeps using the old token if that fails. From 30 seconds before expiry, a failed refresh is an error. Our client has only one limit. If you run it against a login server that is sometimes down, add the second one.
- **Measure time with a clock that cannot jump.** `time.time()` changes when the computer corrects its clock. `time.monotonic()` only moves forward.

#### Check yourself

<details>
<summary>You have a lock but forgot the second look. How many logins do 50 waiting requests cause?</summary>

Fifty. They no longer happen at the same time, which makes it worse in one way: they form a queue, and the last request waits for all the others. The lock gives order. The second look removes the work.

</details>

<details>
<summary>Why must the client count the token's age from before it sent the login request?</summary>

`expires_in` is counted from when the server made the token. The reply then needs time to travel. If you start counting on arrival, you believe the token lives longer than it does.

</details>



<a id="lesson-5"></a>

### 7. Lesson 5. Acting for a person

#### The idea

So far a program spoke for itself. An agent often works **for somebody**. Then two questions matter: which program is calling, and on whose behalf? If the API knows only the program, it can only apply the program's rights, and those are usually far wider than any single customer's.

**Think of a hotel's cleaning staff.** Their card opens every room. When a guest asks "please fetch my bag from room 12", the employee can do it. The card will not stop them if room 12 is somebody else's. Give the helper a copy of the guest's own card, and the wrong door stays shut without anybody having to think.

#### Step by step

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

#### Worked example

The standard gives an example pair, which you can check with four lines of Python:

**PKCE by hand**

```python
import base64, hashlib
verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
digest = hashlib.sha256(verifier.encode()).digest()
print(base64.urlsafe_b64encode(digest).rstrip(b"=").decode())
```

**Output**

```text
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

#### In production

**Whose identity should an agent use?** For a user's data, use the user's token. If a trick in a message makes the model ask for another customer's order, the API refuses, whatever the model believes.

Sometimes only a service account is available, for example for a nightly job or an old system. Then your own code must compare the user with the record **on every call**. The user's identity comes from your verified session. It never comes from the model, the message or a tool argument.

Between the two there is **token exchange** ([RFC 8693](https://www.rfc-editor.org/rfc/rfc8693.html)). A service trades a user's token for a new one that names both the user and the service. Logs then show who asked and who acted. Many identity providers have a version of it, often called "on behalf of".

#### Check yourself

<details>
<summary>The model calls `get_order(order_id="ord_0002", customer_id="cust_002")` during a chat with `cust_001`. Which value do you trust?</summary>

Only the customer from your verified session, `cust_001`. Remove `customer_id` from the tool's inputs, so the model cannot supply it at all. The order ID may come from the model, because the API checks who owns that order.

</details>

<details>
<summary>Someone steals the code from the browser's address bar. Why can they not use it?</summary>

They also need the verifier, which stayed in the app and was never sent through the browser. The server stored the challenge with the code and will refuse a verifier that does not match.

</details>



<a id="part-4"></a>

## Part 4 — Production engineering: beyond the lab



<a id="jwks-rotation"></a>

### 8. Asymmetric JWT verification, JWKS and signing-key rotation

In the lab a shared signing secret is sufficient because one service issues and verifies its own tokens. In an enterprise, the identity provider alone should possess the signing private key. ResolveDesk and the Orders API use public keys published in a trusted JSON Web Key Set (JWKS). A verifier can check the signature but cannot mint tokens.

**Why rotation matters:** A token issued before rotation can remain valid until its expiry. Publishing a new public key before using it to sign lets verifiers accept both keys during the overlap. Retiring the old key too early rejects legitimate sessions. Leaving a compromised key trusted is also dangerous: emergency revocation may intentionally reject still-unexpired tokens.

| JWT input | Verification rule |
|---|---|
| alg | Fixed allowlist from configuration, never chosen by the token |
| kid | An opaque lookup in the trusted issuer's key set, not a URL or file path |
| iss, aud | Match the expected issuer and resource server audience |
| exp, nbf, iat | Validate time claims with narrowly configured skew; require the claims your contract needs |
| sub / scopes | Check actual authorization after signature and claims validation |
| jku, x5u | Never follow an arbitrary URL from an untrusted token |

#### Rotation timeline

1. Publish old and new public keys in the preconfigured identity provider's JWKS endpoint.
2. Wait for normal caches to see the new key, then sign new tokens with the new private key and kid.
3. Accept both until the maximum remaining old-token lifetime plus allowable skew has passed. Remove the old key, refresh caches.
4. For compromised material, revoke immediately per incident policy, invalidate caches, and monitor rejected sessions.

Cache the trusted JWKS for a bounded TTL. An unfamiliar kid may trigger at most a throttled refresh, not one network request per bad token. Single-flight refresh under concurrency, jitter and a bounded negative cache prevent a denial-of-service amplification. If no trusted key is available after refresh, fail closed. Treat identity-provider unavailability as dependency failure; do not silently skip verification or extend stale keys forever. Expired cache retention and emergency revocation are security-policy decisions. Each issuer has a separate key cache.

The demo uses generated ephemeral RSA keys and a simulated trusted key fetch; it never requests a key from a token-provided URL. It demonstrates real signature and claim checks using PyJWT, not a replacement for a hardened OIDC/JWT middleware. In production use provider discovery from configured trusted origins over HTTPS, validate JWK key types and intended usage, restrict algorithms, handle response size/time limits, and monitor refresh behavior. Read [RFC 7517, kid](https://www.rfc-editor.org/rfc/rfc7517.html#section-4.5) and [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725.html).

#### Decision flow

```mermaid
flowchart TD
  A["Configured issuer metadata / trusted JWKS endpoint"] --> B
  B["Fetch public keys (TTL + bounded refresh)"] --> C
  C["Validate allowed alg; select key by kid"] --> D
  D["Verify signature, issuer, audience and time"] --> E
  E["Authorize verified subject and scope; otherwise deny"]
```

#### Working implementation

Run the companion file [`jwks_rotation_demo.py`](F2_Production_Ready_assets/jwks_rotation_demo.py). This is a teaching simulation, not a drop-in production service.

```python
"""Offline JWKS rollover with real RSA JWT signatures (PyJWT + cryptography)."""
import time
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER, AUDIENCE = "https://login.example.invalid", "orders-api"
class KeyCache:
    def __init__(self, fetch, ttl=60, cooldown=5):
        self.fetch, self.ttl, self.cooldown = fetch, ttl, cooldown
        self.keys, self.expires, self.last = {}, 0, float("-inf")

    def refresh(self, now):
        self.keys = dict(self.fetch())  # trusted, configured source only
        self.expires, self.last = now + self.ttl, now

    def key(self, kid, now):
        if now >= self.expires:
            self.refresh(now)  # no use after cache expiry if refresh fails
        elif kid not in self.keys and now - self.last >= self.cooldown:
            self.refresh(now)
        if kid not in self.keys:
            raise jwt.InvalidTokenError("untrusted key")
        return self.keys[kid]

def verify(token, cache, now):
    header = jwt.get_unverified_header(token)
    if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
        raise jwt.InvalidTokenError("invalid key or algorithm")
    key = cache.key(header["kid"], now)
    return jwt.decode(token, key, algorithms=["RS256"], issuer=ISSUER,
                      audience=AUDIENCE, options={"require": ["exp", "iss", "aud", "sub", "iat"]})

def mint(key, kid, aud=AUDIENCE):
    now = int(time.time())
    return jwt.encode({"iss": ISSUER, "aud": aud, "sub": "customer-1",
                       "iat": now, "exp": now + 120},
                      key, algorithm="RS256", headers={"kid": kid})

def denied(f):
    try:
        f()
    except (jwt.InvalidTokenError, OSError):
        return
    raise AssertionError("accepted invalid token")

if __name__ == "__main__":
    old = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    new = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    served = {"old": old.public_key()}
    cache = KeyCache(lambda: served)
    t0, t1 = mint(old, "old"), mint(new, "new")
    assert verify(t0, cache, 0)["sub"] == "customer-1"
    denied(lambda: verify(t1, cache, 1))
    served["new"] = new.public_key()
    assert verify(t1, cache, 6)["sub"] == "customer-1"
    assert verify(t0, cache, 7)["sub"] == "customer-1"
    denied(lambda: verify(mint(new, "new", "wrong"), cache, 8))
    served.pop("old")
    # Simulate cache expiry after issuer removes the retired key.
    denied(lambda: verify(t0, cache, 67))
    assert verify(t1, cache, 68)["sub"] == "customer-1"
    print("JWKS rotation passed: overlap, new key, wrong audience, retired key")
```

Expected output:

```text
JWKS rotation passed: overlap, new key, wrong audience, retired key
```

#### Check yourself

An attacker sends a JWT with an unknown kid on every request. What prevents outbound calls exhausting the identity provider?

<details>
<summary>Show the answer</summary>

Use a trusted issuer-only JWKS cache, single-flight bounded refresh with a cooldown, bounded miss caching and rate limits. Reject any key still unknown. The token's algorithm and header URLs cannot override configuration.

</details>



<a id="token-isolation"></a>

### 9. Tenant-scoped token caches and safe refresh during outages

F2 already stops a refresh stampede in one client. The next step is ensuring that the cached token belongs to the correct identity and remains safe to use while the identity provider is unavailable.

**Failure story:** ResolveDesk handles Bank A and Bank B. The cache is a single variable named token. A logs in first, B's request reuses that token, and the upstream sees A. Even if B's input is perfectly valid, identity has crossed a tenant boundary. The cache key must represent the token's entire authorization context: issuer, tenant, client ID, subject (for user delegation), audience/resource, and canonicalized scopes. Derive the identity from trusted login/session configuration, not the model or request JSON.

#### Soft and hard expiry

With a 60-second token, start refresh at second 45. Stop sending it at second 55 (five-second safety margin). Between 45 and 55, a transient login outage may allow continued use of a still-valid token if it has not been revoked and your policy permits. At or after the hard cutoff, fail closed; never extend expiry. If an upstream explicitly rejects a token, invalidate it rather than falling back to it. On a 401, evict only the exact rejected token generation, so one late failure does not erase a newer token; reacquire once and retry only when the operation's effect is safe. A 403 is authorization failure, not a refresh trigger.

| Situation | Behavior |
|---|---|
| Valid cached token for same identity | Reuse |
| Soft deadline crossed | Single-flight refresh per cache key |
| Refresh temporarily fails, old token before hard cutoff | Limited reuse if allowed; brief retry cooldown |
| Hard cutoff or revoked token | No stale reuse; deny/dependency unavailable |
| Different subject, scope or tenant | Independent entry |
| Credentials rejected | Fail immediately, no transient fallback |

Use a monotonic clock for local lifetime calculation from trusted expiry information; do not mistake it for JWT wall-clock verification. Never put live secrets in logs, spans or model context. Cache entries must be bounded and evicted, locks per key cleaned up, refresh attempts bounded, and distributed coordination used only if needed. Encrypt shared stores and tightly scope access; a per-process cache is often simpler and safer. The example is a single process with a lock and a fake issuer; actual callers need short token endpoint timeouts and generation-aware invalidation across replicas if shared.

#### Decision flow

```mermaid
flowchart TD
  A["Verified caller + issuer + audience + scopes → full cache key"] --> B
  B["Fresh token? reuse; else single-flight refresh"] --> C
  C["Provider unavailable? check cooldown and hard cutoff"] --> D
  D["Before hard cutoff AND still valid → policy-controlled reuse"] --> E
  E["Past hard cutoff / revoked / wrong identity → fail closed"]
```

#### Working implementation

Run the companion file [`token_cache_demo.py`](F2_Production_Ready_assets/token_cache_demo.py). This is a teaching simulation, not a drop-in production service.

```python
"""Synthetic tokens only; no credentials, external requests or token logs."""
from dataclasses import dataclass
from threading import Lock

@dataclass(frozen=True)
class Key:
    issuer: str
    tenant: str
    client: str
    subject: str
    audience: str
    scopes: tuple[str, ...]

@dataclass(frozen=True)
class Token:
    value: str
    soft: int
    hard: int

class Cache:
    def __init__(self, login):
        self.login, self.entries, self.retry_at, self.lock = login, {}, {}, Lock()

    def get(self, key, now):
        # One lock is deliberately simple; production uses a bounded per-key lock map.
        with self.lock:
            old = self.entries.get(key)
            if old and now < old.soft:
                return old
            if now < self.retry_at.get(key, 0):
                if old and now < old.hard:
                    return old
                raise OSError("login unavailable")
            try:
                fresh = self.login(key, now)
            except PermissionError:
                self.entries.pop(key, None)
                raise
            except OSError:  # only transient dependency failure
                self.retry_at[key] = now + 3
                if old and now < old.hard:
                    return old
                raise
            self.entries[key] = fresh
            self.retry_at.pop(key, None)
            return fresh

    def invalidate(self, key, rejected):
        with self.lock:
            if self.entries.get(key) == rejected:
                self.entries.pop(key, None)

if __name__ == "__main__":
    up, attempts = True, []
    def login(k, now):
        attempts.append((k.tenant, now))
        if not up:
            raise OSError("transient outage")
        return Token(f"synthetic-{k.tenant}-{now}", now + 45, now + 55)
    def key(tenant):
        return Key("issuer", tenant, "resolvedesk", "alice", "orders", ("read",))
    cache, a, b = Cache(login), key("A"), key("B")
    a0, b0 = cache.get(a, 0), cache.get(b, 0)
    assert a0 != b0
    assert cache.get(a, 10) == a0
    up = False
    assert cache.get(a, 46) == a0
    assert cache.get(a, 47) == a0
    assert len(attempts) == 3
    try:
        cache.get(a, 55)
    except OSError:
        pass
    else:
        raise AssertionError("unsafe stale token")
    up = True
    a1 = cache.get(a, 58)
    cache.invalidate(a, a0)
    assert cache.get(a, 59) == a1
    cache.invalidate(a, a1)
    assert cache.get(a, 60) != a1
    print("Token cache passed: isolation, cooldown, hard expiry and exact invalidation")
```

Expected output:

```text
Token cache passed: isolation, cooldown, hard expiry and exact invalidation
```

#### Check yourself

If five replicas share a Redis token cache, does one process-local lock stop a global stampede?

<details>
<summary>Show the answer</summary>

No. Either accept bounded per-replica refresh with jitter or coordinate with an appropriate distributed lease and atomic key-scoped update. Secure the shared cache and avoid serving tokens past a hard deadline. Keep per-identity keys and authorization checks even with a distributed lock.

</details>



<a id="part-5"></a>

## Part 5 — Implementation: code walkthrough



<a id="code"></a>

### 10. Code walkthrough

This is the complete lab solution. Read it once for the reasons, then close it before you start the lab. The project has two halves: `orders_auth.py` is the server side and `token_client.py` is the client side. `orders_api.py` from F1 changes in a few places only.

#### Settings

**solution/orders_auth.py**

```python
import hashlib
import hmac
import logging
import os
import secrets
import sqlite3
import sys
import time
from collections import deque
from collections.abc import Callable, Iterable
from contextlib import closing
from dataclasses import dataclass, field
from threading import Lock
from typing import Annotated
from urllib.parse import parse_qsl, unquote_plus
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import (HTTPAuthorizationCredentials, HTTPBasic,
                              HTTPBasicCredentials, HTTPBearer)

log = logging.getLogger("uvicorn.error")
ISSUER = "http://127.0.0.1:9001"
AUDIENCE = "orders-api"
PUBLIC_PATHS = {"/oauth/token"}  # everything else needs a token
WINDOW = 10  # seconds, for the token endpoint's rate limit


@dataclass
class AuthState:
    """Environment variables set it at startup. repr=False keeps the key out of logs."""
    signing_key: bytes = field(repr=False, default_factory=lambda: (
        os.getenv("ORDERS_SIGNING_KEY", "").encode() or secrets.token_bytes(32)))
    token_seconds: int = field(
        default_factory=lambda: int(os.getenv("ORDERS_TOKEN_SECONDS", "60")))
    token_limit: int = field(
        default_factory=lambda: int(os.getenv("ORDERS_TOKEN_LIMIT", "10")))
    calls: dict[str, deque] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)
```

- **`PUBLIC_PATHS`** lists what is open. Everything else is closed. The opposite, a list of what is closed, fails on the day somebody forgets to add a route.
- **`signing_key`** is random at each start unless you set `ORDERS_SIGNING_KEY`. Restarting the server therefore ends every session. That is handy here, because it shows what a key change looks like.
- **`repr=False`** keeps the key out of `print(state)` and out of error reports that show variables this way.

#### Clients and their secrets

**solution/orders_auth.py**

```python
def clients_db(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("CREATE TABLE IF NOT EXISTS clients (client_id TEXT NOT NULL, "
               "secret_hash TEXT NOT NULL, scopes TEXT NOT NULL)")
    return db


def hashed(secret: str) -> str:
    """A fast hash is fine for a long random secret. It is not fine for passwords."""
    return hashlib.sha256(secret.encode()).hexdigest()


def add_client(path: str, client_id: str, scopes: Iterable[str]) -> str:
    """Return a new secret. Older secrets of this client keep working."""
    if client_id.startswith("cust_"):
        raise ValueError("cust_ names belong to customers")  # see read_token
    secret = secrets.token_urlsafe(32)
    with closing(clients_db(path)) as db:
        db.execute("INSERT INTO clients VALUES (?, ?, ?)",
                   (client_id, hashed(secret), " ".join(scopes)))
    return secret


def revoke_old(path: str, client_id: str) -> int:
    """Keep only the newest secret."""
    with closing(clients_db(path)) as db:
        return db.execute(
            "DELETE FROM clients WHERE client_id = ? AND rowid < "
            "(SELECT MAX(rowid) FROM clients WHERE client_id = ?)",
            (client_id, client_id)).rowcount


def find_secrets(path: str, client_id: str) -> list[tuple[str, str]]:
    with closing(clients_db(path)) as db:
        return db.execute("SELECT secret_hash, scopes FROM clients WHERE client_id = ?",
                          (client_id,)).fetchall()
```

- **Several rows per client** are what makes rotation without downtime possible.
- **The name check** looks odd. `read_token` below treats a token as "the program itself" when `sub` equals `client_id`. If a program could register under the name `cust_001`, the two would be mixed up. RFC 9700 [describes this attack](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.15).
- **`?` parameters** keep the client ID, which comes from outside, from being read as SQL.

#### Checking the client

**solution/orders_auth.py**

```python
class OAuthError(Exception):
    def __init__(self, status: int, error: str, headers: dict[str, str] | None = None):
        super().__init__(error)
        self.status, self.error, self.headers = status, error, headers


def check_rate(state: AuthState, client_id: str) -> None:
    now = time.monotonic()
    with state.lock:  # FastAPI runs these functions in several threads
        calls = state.calls.setdefault(client_id, deque())
        while calls and calls[0] <= now - WINDOW:
            calls.popleft()
        if len(calls) >= state.token_limit:
            wait = int(calls[0] + WINDOW - now) + 1
            raise OAuthError(429, "too_many_requests", {"Retry-After": str(wait)})
        calls.append(now)


def client_credentials(request: Request, form: dict[str, str],
                       basic: HTTPBasicCredentials | None) -> dict:
    """A program proves who it is with its own ID and secret."""
    bad_client = OAuthError(401, "invalid_client", {"WWW-Authenticate": "Basic"})
    if basic is None:
        raise bad_client
    client_id, secret = unquote_plus(basic.username), unquote_plus(basic.password)
    known = find_secrets(request.app.state.db_path, client_id)
    if not known:
        raise bad_client
    check_rate(request.app.state.auth, client_id)  # before the check: slows guessing
    for secret_hash, scopes in known:
        if hmac.compare_digest(secret_hash, hashed(secret)):
            allowed = set(scopes.split())
            break
    else:
        raise bad_client
    wanted = set(form.get("scope", "").split()) or allowed
    if not wanted <= allowed:
        raise OAuthError(400, "invalid_scope")
    return {"sub": client_id, "client_id": client_id, "scope": " ".join(sorted(wanted))}


GRANTS: dict[str | None, Callable[..., dict]] = {"client_credentials": client_credentials}
```

- **`check_rate` runs before the comparison.** Wrong guesses count, which slows down anyone trying secrets. The standard [requires protection against guessing](https://www.rfc-editor.org/rfc/rfc6749.html#section-2.3.1). The cost is that somebody who knows your client ID can use up your limit. Real systems also limit by network address.
- **`unquote_plus`** is there because OAuth form-encodes the ID and secret before they go into the Basic header. Ours contain no special characters, but other clients' secrets may.
- **`wanted <= allowed`** is Python's test for "is a subset of". A client may ask for less than it has, never for more.
- **`GRANTS`** maps a grant type to its function. The challenge adds a second one.

#### The token endpoint

**solution/orders_auth.py**

```python
router = APIRouter()


def make_token(state: AuthState, claims: dict) -> str:
    now = int(time.time())
    return jwt.encode(
        {**claims, "iss": ISSUER, "aud": AUDIENCE, "iat": now,
         "exp": now + state.token_seconds, "jti": uuid4().hex},
        state.signing_key, algorithm="HS256", headers={"typ": "at+jwt"})


async def form_pairs(request: Request) -> list[tuple[str, str]]:
    return parse_qsl((await request.body()).decode("utf-8", "replace"))


@router.post("/oauth/token")
def token(request: Request, pairs: Annotated[list, Depends(form_pairs)],
          basic: Annotated[HTTPBasicCredentials | None,
                           Depends(HTTPBasic(auto_error=False))]):
    form, state = dict(pairs), request.app.state.auth
    try:
        if len(form) != len(pairs):  # the same field twice
            raise OAuthError(400, "invalid_request")
        grant = GRANTS.get(form.get("grant_type"))
        if grant is None:
            raise OAuthError(400, "unsupported_grant_type")
        claims = grant(request, form, basic)
    except OAuthError as e:
        log.info("no token given: %s", e.error)
        return JSONResponse({"error": e.error}, e.status, headers=e.headers)
    return JSONResponse(
        {"access_token": make_token(state, claims), "token_type": "Bearer",
         "expires_in": state.token_seconds, "scope": claims["scope"]},
        headers={"Cache-Control": "no-store"})
```

- **`parse_qsl`** reads the form body with the standard library. FastAPI's own `Form` needs one more package.
- **The duplicate check** matters because two programs may pick different values when a field appears twice. The standard forbids repeated fields.
- **Error bodies use `error`**, not FastAPI's `detail`, because OAuth clients look for that name.

#### Checking a token

**solution/orders_auth.py**

```python
@dataclass(frozen=True)
class Caller:
    client_id: str           # the program
    customer_id: str | None  # the person it acts for, or None for the program itself
    scopes: frozenset[str]


def read_token(state: AuthState, text: str) -> Caller:
    """Raise jwt.InvalidTokenError unless every check passes."""
    found = jwt.decode_complete(
        text, state.signing_key,
        algorithms=["HS256"],  # our choice, never the token's
        issuer=ISSUER, audience=AUDIENCE,
        options={"require": ["exp", "iss", "aud", "sub", "client_id", "scope"]})
    if found["header"].get("typ") != "at+jwt":
        raise jwt.InvalidTokenError("not an access token")
    claims = found["payload"]
    is_program = claims["sub"] == claims["client_id"]
    return Caller(client_id=claims["client_id"],
                  customer_id=None if is_program else claims["sub"],
                  scopes=frozenset(claims["scope"].split()))


Bearer = Annotated[HTTPAuthorizationCredentials | None,
                   Depends(HTTPBearer(auto_error=False))]


def current_caller(request: Request, bearer: Bearer) -> Caller | None:
    # scope["path"] is the path the router uses
    if request.scope["path"] in PUBLIC_PATHS:
        return None
    if bearer is None:
        raise HTTPException(401, "Token required", {"WWW-Authenticate": "Bearer"})
    try:
        return read_token(request.app.state.auth, bearer.credentials)
    except jwt.InvalidTokenError as e:
        log.info("token refused: %s", type(e).__name__)  # the reason, never the token
        raise HTTPException(401, "Invalid token", {
            "WWW-Authenticate": 'Bearer error="invalid_token"'}) from e
```

- **`issuer=ISSUER` is easy to lose.** If you leave it out, PyJWT does not complain. It stops comparing the issuer. You will try this in the lab.
- **`require`** makes a missing claim an error.
- **The person is the default.** If `sub` is anything other than the program's own ID, the caller is treated as a person with narrow rights. A strange token gets less access, not more.
- **The log line** contains the kind of error and never the token. The client gets only `invalid_token`, as [RFC 6750](https://www.rfc-editor.org/rfc/rfc6750.html#section-3.1) defines it.

#### Scopes

**solution/orders_auth.py**

```python
def needs(scope: str) -> Callable[..., Caller]:
    def check(caller: Annotated[Caller, Depends(current_caller)]) -> Caller:
        if scope not in caller.scopes:
            raise HTTPException(403, f"This token lacks {scope}", {
                "WWW-Authenticate": f'Bearer error="insufficient_scope", scope="{scope}"'})
        return caller
    return check
```

`needs("orders:read")` builds a check for one scope. A route asks for it and receives the caller in return, which means you cannot use the caller and forget the check.

#### The door in `orders_api.py`

**solution/orders_api.py**

```python
app = FastAPI(title="Mock Orders API", dependencies=[Depends(current_caller)])
app.include_router(router)
app.state.auth = AuthState()
```

`dependencies=[...]` on the app applies to every route, including ones written next year.

**solution/orders_api.py**

```python
Reader = Annotated[Caller, Depends(needs("orders:read"))]
Refunder = Annotated[Caller, Depends(needs("refunds:write"))]


def own_list(q: ListQuery, caller: Caller) -> ListQuery:
    """A person sees only their own orders. A program sees all."""
    if caller.customer_id is not None:
        if q.customer_id not in (None, caller.customer_id):
            raise HTTPException(403, "You can only list your own orders")
        q.customer_id = caller.customer_id
    return q


def own_order(row: sqlite3.Row, caller: Caller) -> sqlite3.Row:
    if caller.customer_id not in (None, row["customer_id"]):
        raise HTTPException(404, "Order not found")  # do not confirm that it exists
    return row
```

- **`own_list` changes the filter before the query runs.** Reading everything and filtering afterwards would break the page size and would need care in every new route.
- **A person who asks for another customer gets `403`.** Silently returning their own orders instead would answer a different question than the one they asked.

The routes then ask for `caller: Reader` or `caller: Refunder` and call these two helpers. Nothing else from F1 changes.

#### The token cache

**solution/token_client.py**

```python
import asyncio
import logging
import os
import random
import time
from collections import Counter
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx

log = logging.getLogger("resolvedesk.auth")
RETRYABLE = {429, 500, 502, 503, 504}


class TokenError(RuntimeError):
    """No usable token. The message never holds a token or a secret."""


class TokenCache:
    """One token for the whole process, fetched by one task at a time."""

    def __init__(self, http: httpx.AsyncClient, client_id: str, client_secret: str,
                 scope: str = "", early: float = 10,
                 clock: Callable[[], float] = time.monotonic):
        self._http = http
        self._login = (client_id, client_secret)
        self._scope = scope
        self._early = early
        self._clock = clock
        self._lock = asyncio.Lock()
        self._token = ""
        self._refresh_at = 0.0
        self._blocked_until = 0.0
        self.calls = Counter()  # answers from the token endpoint, by status code

    def _good(self, rejected: str | None) -> bool:
        return (self._token not in ("", rejected)
                and self._clock() < self._refresh_at)

    async def get(self, rejected: str | None = None) -> str:
        """`rejected` is a token the API has just refused, whatever the clock says."""
        if self._good(rejected):
            return self._token
        async with self._lock:
            if not self._good(rejected):  # another task may have fetched it meanwhile
                await self._fetch()
            return self._token
```

- **`_good` answers one question**: may I use this token now? It is false when there is no token, when the token is old, and when it is the one the API has just refused.
- **`rejected`** prevents a second stampede. Fifty requests get `401` with the same old token. The first one fetches a new token. The other 49 then find a token that differs from the one they complain about, and use it.

**solution/token_client.py**

```python
async def _fetch(self) -> None:
    """Asking twice only makes a second token, so a retry is safe."""
    if self._clock() < self._blocked_until:
        raise TokenError("Login failed a moment ago, not trying again yet")
    problem = ""
    for attempt in range(1, 4):
        asked_at = self._clock()  # before the call: the token ages in transit
        wait = random.uniform(0, 0.5 * 2**attempt)
        try:
            r = await self._http.post("/oauth/token", auth=self._login, data={
                "grant_type": "client_credentials", "scope": self._scope})
        except httpx.TransportError as e:
            problem = type(e).__name__
        else:
            self.calls[r.status_code] += 1
            if r.status_code == 200:
                try:
                    token, seconds = r.json()["access_token"], float(r.json()["expires_in"])
                except (ValueError, KeyError, TypeError):
                    problem = "unreadable answer"
                    break
                # a very short token is used for half its life
                self._refresh_at = asked_at + max(seconds - self._early, seconds / 2)
                self._token = token
                log.info("new token, valid for %.0f s", seconds)
                return
            problem = f"status {r.status_code}"
            if r.status_code not in RETRYABLE:  # a wrong secret stays wrong
                break
            header = r.headers.get("retry-after", "")
            if header.isdigit():
                wait = max(wait, min(int(header), 30))
        if attempt < 3:
            await asyncio.sleep(wait)
    self._blocked_until = self._clock() + 5  # waiting tasks fail now, not in turn
    log.error("could not get a token: %s", problem)
    raise TokenError(f"Could not get a token: {problem}")
```

- **`problem` holds a status or an error name.** The secret is never part of a message.
- **A `401` from the login is not retried.** A wrong secret stays wrong, and repeated attempts can lock an account.
- **`seconds / 2`** protects against very short tokens. With `expires_in: 8` and `early=10`, the token would otherwise count as old on arrival, and every request would log in.

#### Attaching the token

**solution/token_client.py**

```python
class BearerAuth(httpx.Auth):
    """Plug into httpx.AsyncClient(auth=...). The code that sends requests stays the same."""

    def __init__(self, tokens: TokenCache, origin: str):
        self.tokens = tokens
        self.origin = httpx.URL(origin)
        self.refused = 0  # 401 answers from the API

    async def async_auth_flow(
            self, request: httpx.Request) -> AsyncGenerator[httpx.Request, httpx.Response]:
        ours, url = self.origin, request.url
        if (url.scheme, url.host, url.port) != (ours.scheme, ours.host, ours.port):
            raise TokenError(f"Refusing to send the token to {url.host}")
        token = await self.tokens.get()
        request.headers["Authorization"] = f"Bearer {token}"
        response = yield request
        if response.status_code == 401:  # refused before any work, so safe to repeat once
            self.refused += 1
            token = await self.tokens.get(rejected=token)
            request.headers["Authorization"] = f"Bearer {token}"
            yield request


@asynccontextmanager
async def orders_http(base: str = "http://127.0.0.1:9001") -> AsyncIterator[httpx.AsyncClient]:
    """An HTTP client that is already logged in. Pass it to CRMClient."""
    async with httpx.AsyncClient(base_url=base, timeout=5) as login:
        tokens = TokenCache(login, os.environ["ORDERS_CLIENT_ID"],
                            os.environ["ORDERS_CLIENT_SECRET"])
        async with httpx.AsyncClient(base_url=f"{base}/v1", timeout=5,
                                     auth=BearerAuth(tokens, base)) as http:
            yield http
```

- **`httpx.Auth`** is HTTPX's place for login code. `yield request` sends the request and gives back the response. Because the login lives here, the course's `crm_client.py` needs no change at all.
- **The origin check** keeps the token at home. If a list response contains a link to another host and the client follows it, the token would go along. The course's `enterprise.py` has the same rule for pagination links.
- **Two HTTP clients**, one for login and one for the API. The login client has no `auth`, so asking for a token never needs a token.



<a id="part-6"></a>

## Part 6 — Hands-on lab and deliberate failure testing



<a id="lab"></a>

### 11. Guided lab


> The updated F2_code.zip includes both new starters, solutions and tests. During the original lab steps, run python -m pytest -q tests --ignore=tests/test_production_ready.py to reproduce the earlier test counts. After both production steps are complete, run python -m pytest -q tests; the full reference solution has 80 passing tests.
You will fill in the `TODO` lines in three files in `starter/`: `orders_auth.py`, `orders_api.py` and `token_client.py`. The starter already contains the finished API from F1.

#### Step 1. Set up

Unzip `F2_code.zip` and open a terminal in the `F2_code` folder.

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
33 failed, 35 passed, 8 skipped
```

The skipped tests belong to the challenge.

#### Step 2. Register ResolveDesk

macOS or Linux:

```bash
cd starter
python orders_auth.py add resolvedesk orders:read refunds:write
```

Windows PowerShell:

```powershell
cd starter
python orders_auth.py add resolvedesk orders:read refunds:write
```

It prints an ID and a secret. Put both into the environment of this terminal, with your own secret in place of the dots:

macOS or Linux:

```bash
export ORDERS_CLIENT_ID=resolvedesk
export ORDERS_CLIENT_SECRET=...
```

Windows PowerShell:

```powershell
$env:ORDERS_CLIENT_ID="resolvedesk"
$env:ORDERS_CLIENT_SECRET="..."
```

This terminal is now your **client terminal**. Open a second one for the server, activate the environment and go into `starter`:

macOS or Linux:

```bash
python -m uvicorn orders_api:app --port 9001 --reload
```

Windows PowerShell:

```powershell
python -m uvicorn orders_api:app --port 9001 --reload
```

Back in the client terminal, read an order without any proof:

macOS or Linux:

```bash
curl -i http://127.0.0.1:9001/v1/orders/ord_0001
```

Windows PowerShell:

```powershell
curl.exe -i http://127.0.0.1:9001/v1/orders/ord_0001
```

It works, which is the problem. If you see a `503`, that is one of F1's planned failures. Run it again.

The client's hash is stored in `orders.db`. If you delete that file, register again.

#### Step 3. Give out tokens

Complete `client_credentials` in `orders_auth.py`. Then ask for a token:

macOS or Linux:

```bash
curl -i -u "$ORDERS_CLIENT_ID:$ORDERS_CLIENT_SECRET" -d grant_type=client_credentials http://127.0.0.1:9001/oauth/token
```

Windows PowerShell:

```powershell
curl.exe -i -u "${env:ORDERS_CLIENT_ID}:${env:ORDERS_CLIENT_SECRET}" -d grant_type=client_credentials http://127.0.0.1:9001/oauth/token
```

`-u` builds the Basic header. Expect `200`, `cache-control: no-store` and a body with `access_token` and `"expires_in":60`. Change one letter of the secret and expect `401` with `{"error":"invalid_client"}`.

Run the tests from the `F2_code` folder:

macOS or Linux:

```bash
python -m pytest -q tests -k "token_endpoint or two_secrets"
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k "token_endpoint or two_secrets"
```

**Expected last line**

```text
4 passed, 72 deselected
```

#### Step 4. Lock the door

Three changes:

1. `read_token` in `orders_auth.py`: make all the checks and build a `Caller`.
2. `current_caller`: delete the two lines that let everybody in.
3. `orders_api.py`: add `dependencies=[Depends(current_caller)]` to `FastAPI(...)`.

Repeat the `curl` from step 2:

**Expected (some headers left out)**

```text
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer

{"detail":"Token required"}
```

macOS or Linux:

```bash
python -m pytest -q tests -k "good_token or bad_token or every_route"
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k "good_token or bad_token or every_route"
```

**Expected last line**

```text
15 passed, 61 deselected
```

#### Step 5. Limit what a caller may do

Complete `needs` in `orders_auth.py`, then `own_list` and `own_order` in `orders_api.py`. Nobody can log in as a customer yet. The tests make such tokens themselves.

macOS or Linux:

```bash
python -m pytest -q tests -k "scope or ask_for_less"
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k "scope or ask_for_less"
```

**Expected last line**

```text
5 passed, 71 deselected
```

#### Step 6. Cause a stampede, then stop it

First look at the damage. The starter's cache has no lock. In the client terminal, in `starter`:

macOS or Linux:

```bash
python load_test.py burst
```

Windows PowerShell:

```powershell
python load_test.py burst
```

**Typical output without the lock (shortened, takes up to a minute)**

```text
02:07:01 could not get a token: status 429
Finished in 28.3 s
What the caller saw:      {'ok': 29, 'TokenError': 20, '503': 1}
401 hidden by the client: 0
Token endpoint answers:   {200: 30, 429: 90}
```

Now complete `get` in `token_client.py`: take the lock, look again, and only then fetch. Wait 10 seconds for the rate limit to clear and run the same command:

**Expected (the number of 503s varies)**

```text
02:06:27 new token, valid for 60 s
Finished in 8.2 s
What the caller saw:      {'ok': 49, '503': 1}
401 hidden by the client: 0
Token endpoint answers:   {200: 1}
```

One login for 50 requests.

macOS or Linux:

```bash
python -m pytest -q tests -k cache
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k cache
```

**Expected last line**

```text
7 passed, 69 deselected
```

#### Step 7. Survive a refused token

Complete `async_auth_flow`. If the answer is `401`, count it, ask the cache for a token with `rejected=token`, and send the request once more.

macOS or Linux:

```bash
python -m pytest -q tests -k "bearer or whole_path"
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k "bearer or whole_path"
```

**Expected last line**

```text
5 passed, 71 deselected
```

#### Step 8. Run for five minutes

macOS or Linux:

```bash
python load_test.py soak 300
```

Windows PowerShell:

```powershell
python load_test.py soak 300
```

While it runs, stop the server with Ctrl+C and start it again. The new server has a new signing key, so every old token is refused.

**A real run with one restart (the log lines above it are left out)**

```text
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
68 passed, 8 skipped
```

`read_all.py` still works too. It is now asynchronous, so it can share the token cache.

#### Step 9. Asymmetric JWT verification, JWKS and signing-key rotation

From the extracted F2_code folder (also available under labs/), with its virtual environment active. Complete the TODOs in starter/ and run the targeted pytest suite. The corresponding solution/ file is the reference implementation:

```bash
python starter/jwks_rotation_demo.py
python -m pytest -q tests/test_production_ready.py
# Reference: python solution/jwks_rotation_demo.py
```

Run the JWKS demo with PyJWT and cryptography installed in the F2 virtual environment (or install pyjwt[crypto] in a clean venv). Move the key addition before the first refresh to model pre-publishing. Remove the new key and force cache expiry: the token must be rejected. Identify where the F2 HS256 verifier would be replaced by an approved issuer-backed JWT validator. Never put a private signing key into the Orders API.

<details>
<summary>Expected result</summary>

```text
JWKS rotation passed: overlap, new key, wrong audience, retired key
```

</details>

- [ ] I ran the demo and can explain the failure cases.

#### Step 10. Tenant-scoped token caches and safe refresh during outages

From the extracted F2_code folder (also available under labs/), with its virtual environment active. Complete the TODOs in starter/ and run the targeted pytest suite. The corresponding solution/ file is the reference implementation:

```bash
python starter/token_cache_demo.py
python -m pytest -q tests/test_production_ready.py
# Reference: python solution/token_cache_demo.py
```

Run the synthetic cache demo. Change the hard cutoff to 45 seconds and rerun: the test expecting valid fallback at second 46 should fail. Restore it. Try two keys with the same tenant but different scopes and verify separate entries. In token_client.py sketch the full cache key, refresh cooldown, and exact rejected-token invalidation. Explain why an authorization-denied token should not be refreshed blindly.

<details>
<summary>Expected result</summary>

```text
Token cache passed: isolation, cooldown, hard expiry and exact invalidation
```

</details>

- [ ] I ran the demo and can explain the failure cases.



<a id="break"></a>

### 12. Break it on purpose

#### Failure 1. A lock that does not help

In `get`, remove the second look but keep the lock:

**Change these lines**

```python
        async with self._lock:
            await self._fetch()
            return self._token
```

Run `python load_test.py burst`.

**What you see**

```text
Finished in 41.3 s
What the caller saw:      {'ok': 50}
401 hidden by the client: 0
Token endpoint answers:   {200: 50, 429: 4}
```

**Diagnose it:** the lock is there, so a quick code review says all is well. The count of token requests gives it away. It should be 1. Each task waits its turn and then fetches a token although a good one is already there. When a lock protects a cache, always check the cache again inside the lock.

**Fix:** put the `if not self._good(rejected)` line back.

#### Failure 2. A 401 reaches the user

In `async_auth_flow`, delete everything after `response = yield request`. Start `python load_test.py soak 30`, and restart the server after about 10 seconds.

**What you see**

```text
Finished in 35.6 s
What the caller saw:      {'ok': 72, 'ConnectError': 5, '401': 78, '503': 2, 'ReadTimeout': 1}
401 hidden by the client: 0
Token endpoint answers:   {200: 1}
```

**Diagnose it:** the client believes its token is good, because its clock says so. The server log gives the reason: `token refused: InvalidSignatureError`. An expired token would say `ExpiredSignatureError`, which points to the refresh or to a clock. The kind of error tells you where to look, and that is why the server logs it.

**Fix:** put the lines back. Refreshing early handles expiry. Only the repeat handles a key change.

#### Failure 3. Trust the wrong login server

In `read_token`, remove `issuer=ISSUER,`. Start the server and use it. Everything works. Now run:

macOS or Linux:

```bash
python -m pytest -q tests -k bad_token
```

Windows PowerShell:

```powershell
python -m pytest -q tests -k bad_token
```

**What you see (shortened)**

```text
FAILED tests/test_auth.py::test_bad_token_is_401[wrong_issuer] - assert 200 == 401
1 failed, 11 passed, 64 deselected
```

**Diagnose it:** nothing in normal use shows this, because good tokens still pass. PyJWT raises an error if a token has an `aud` and you forget `audience`. For the issuer it stays silent. A missing check is visible only to a test that sends a **bad** token.

**Fix:** put `issuer=ISSUER,` back. Keep one test for each check.



<a id="challenge"></a>

### 13. Challenge lab

Let a customer log in, using the authorization code flow with PKCE.

Create `starter/user_login.py`. It imports the app from `orders_api` and adds the following:

- `GET /oauth/authorize` takes `response_type`, `client_id`, `redirect_uri`, `state`, `code_challenge`, `code_challenge_method` and `login`. The last one stands in for a real login page and holds a customer ID such as `cust_001`.
- One app is registered: `resolvedesk-web`, with the address `http://127.0.0.1:8000/callback`. It has no secret.
- An unknown app or a different address gets `400` and **no redirect**.
- A good request gets a `302` to that address with `code` and `state`. Other mistakes, such as a method other than `S256`, get a `302` with `error=invalid_request` and `state`.
- `POST /oauth/token` accepts `grant_type=authorization_code` with `code`, `client_id`, `redirect_uri` and `code_verifier`. Any mismatch gives `400` with `invalid_grant`.
- A code works once, for 60 seconds. A failed try also uses it up.
- The token belongs to the customer and carries only `orders:read`.

macOS or Linux:

```bash
python -m pytest -q tests/test_challenge.py
```

Windows PowerShell:

```powershell
python -m pytest -q tests/test_challenge.py
```

You are done when it prints `8 passed`.

**Keep this one on your own machine.** The `login` parameter replaces a password, so anybody who can reach the server can become any customer. A real login page belongs to an identity provider.

<details>
<summary>Hint 1: where the new pieces plug in</summary>

`orders_auth.py` has two things you can extend from outside: the `GRANTS` dictionary and the `PUBLIC_PATHS` set. The token endpoint, the signature and all the checks already work. Your grant function only has to return `sub`, `client_id` and `scope`.

</details>

<details>
<summary>Hint 2: what to remember with a code</summary>

Store the client ID, the address, the challenge, the customer and an expiry time under the code. When it comes back, remove it from the store first and compare afterwards. `dict.pop` does both reading and removing in one step.

</details>

<details>
<summary>Hint 3: comparing the verifier</summary>

Hash the verifier with SHA-256, encode the raw digest with URL-safe Base64 and remove the `=` at the end. `hexdigest()` gives a different text and will never match. Lesson 5 has a pair to test with.

</details>



<a id="solutions"></a>

### 14. Solutions

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the new code is shown in the [code walkthrough](#code). Check the supplied version with:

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
76 passed
```

<details>
<summary>Show the full `orders_api.py`</summary>

**solution/orders_api.py**

```python
"""Mock Orders API: the external system every later ResolveDesk lab calls.

Run: uvicorn orders_api:app --port 9001
Every /v1 and /v2 call needs a token: see orders_auth.py."""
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

from orders_auth import AuthState, Caller, current_caller, needs, router

log = logging.getLogger("uvicorn.error")  # uvicorn already prints this logger


def env_float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


@dataclass
class Chaos:
    """How badly the API behaves. Environment variables set it at startup."""
    fail_rate: float = field(default_factory=lambda: env_float("ORDERS_FAIL_RATE", 0.20))
    slow_rate: float = field(default_factory=lambda: env_float("ORDERS_SLOW_RATE", 0.05))
    slow_seconds: float = field(default_factory=lambda: env_float("ORDERS_SLOW_SECONDS", 10))


app = FastAPI(title="Mock Orders API", dependencies=[Depends(current_caller)])
app.include_router(router)
app.state.auth = AuthState()
app.state.chaos = Chaos()
app.state.db_path = os.getenv("ORDERS_DB", "orders.db")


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


Reader = Annotated[Caller, Depends(needs("orders:read"))]
Refunder = Annotated[Caller, Depends(needs("refunds:write"))]


def own_list(q: ListQuery, caller: Caller) -> ListQuery:
    """A person sees only their own orders. A program sees all."""
    if caller.customer_id is not None:
        if q.customer_id not in (None, caller.customer_id):
            raise HTTPException(403, "You can only list your own orders")
        q.customer_id = caller.customer_id
    return q


def own_order(row: sqlite3.Row, caller: Caller) -> sqlite3.Row:
    if caller.customer_id not in (None, row["customer_id"]):
        raise HTTPException(404, "Order not found")  # do not confirm that it exists
    return row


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
def list_orders_v1(q: Annotated[ListQuery, Query()], db: Db, caller: Reader):
    rows, next_cursor = find_orders(db, own_list(q, caller))
    return PageV1(data=[to_v1(r) for r in rows], next_cursor=next_cursor)


@app.get("/v1/orders/{order_id}", response_model=OrderV1,
         dependencies=[Depends(v1_is_ending)])
def get_order_v1(order_id: str, db: Db, caller: Reader):
    return to_v1(own_order(find_order(db, order_id), caller))


class RefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int = Field(gt=0, strict=True)  # strict: "500" and 500.0 are refused


class RefundOut(BaseModel):
    id: str
    order_id: str
    amount: int
    created_at: str


@app.post("/v1/orders/{order_id}/refunds", status_code=201, response_model=RefundOut)
def create_refund(order_id: str, body: RefundIn, db: Db, caller: Refunder):
    """Not idempotent yet: sending it twice makes two refunds. I2 fixes that."""
    refund = RefundOut(id=f"ref_{uuid4().hex[:12]}", order_id=order_id,
                       amount=body.amount, created_at=utc_text(datetime.now(timezone.utc)))
    db.execute("BEGIN IMMEDIATE")  # take the write lock before reading the balance
    try:
        order = own_order(find_order(db, order_id), caller)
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
def list_orders_v2(q: Annotated[ListQuery, Query()], db: Db, caller: Reader):
    rows, next_cursor = find_orders(db, own_list(q, caller))
    return PageV2(data=[to_v2(r) for r in rows], next_cursor=next_cursor)


@app.get("/v2/orders/{order_id}", response_model=OrderV2)
def get_order_v2(order_id: str, db: Db, caller: Reader):
    return to_v2(own_order(find_order(db, order_id), caller))
```

</details>

<details>
<summary>Show `read_all.py` and `load_test.py`</summary>

**solution/read_all.py**

```python
"""Read every order, page by page, from an API that fails and stalls.

Run: python read_all.py            all orders
     python read_all.py open       only one status"""
import asyncio
import random
import sys
from collections.abc import AsyncIterator
from uuid import uuid4

import httpx

from token_client import orders_http

RETRYABLE = {429, 500, 502, 503, 504}


async def get_page(http: httpx.AsyncClient, params: dict, attempts: int = 8) -> dict:
    """GET changes nothing on the server, so repeating it is safe."""
    request_id = uuid4().hex
    for attempt in range(1, attempts + 1):
        wait = random.uniform(0, min(4.0, 0.25 * 2**attempt))
        try:
            r = await http.get("/orders", params=params, headers={"X-Request-ID": request_id})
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
            await asyncio.sleep(wait)
    raise RuntimeError(f"Gave up after {attempts} attempts, request_id={request_id}")


async def read_all(http: httpx.AsyncClient, **filters: str) -> AsyncIterator[dict]:
    params = {**filters, "limit": 50}
    while True:
        page = await get_page(http, params)
        for order in page["data"]:
            yield order
        if page["next_cursor"] is None:
            return
        params["cursor"] = page["next_cursor"]


async def main() -> None:
    chosen = {"status": sys.argv[1]} if len(sys.argv) > 1 else {}
    async with orders_http() as http:
        ids = [order["id"] async for order in read_all(http, **chosen)]
    print(f"Read {len(ids)} orders, {len(set(ids))} unique")


if __name__ == "__main__":
    asyncio.run(main())
```

**solution/load_test.py**

```python
"""Put the login under load.

python load_test.py burst        50 requests at the same moment
python load_test.py soak 300     steady traffic for 300 seconds"""
import asyncio
import logging
import sys
import time
from collections import Counter

import httpx

from crm_client import CRMClient
from token_client import TokenError, orders_http


async def call(crm: CRMClient, results: Counter) -> None:
    try:
        await crm.get_order("ord_0001")
        results["ok"] += 1
    except httpx.HTTPStatusError as e:
        results[str(e.response.status_code)] += 1
    except (httpx.TransportError, TokenError) as e:
        results[type(e).__name__] += 1


async def main(mode: str, seconds: float) -> None:
    results, start = Counter(), time.monotonic()
    async with orders_http() as http:
        crm = CRMClient(http)

        async def worker() -> None:
            while time.monotonic() - start < seconds:
                await call(crm, results)
                await asyncio.sleep(0.2)

        jobs = ([call(crm, results) for _ in range(50)] if mode == "burst"
                else [worker() for _ in range(5)])
        await asyncio.gather(*jobs)
        print(f"Finished in {time.monotonic() - start:.1f} s")
        print(f"What the caller saw:      {dict(results)}")
        print(f"401 hidden by the client: {http.auth.refused}")
        print(f"Token endpoint answers:   {dict(http.auth.tokens.calls)}")


if __name__ == "__main__":
    if sys.argv[1:2] not in (["burst"], ["soak"]):
        sys.exit(__doc__)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 300))
```

</details>

<details>
<summary>Show the challenge solution</summary>

**solution/user_login.py**

```python
"""Challenge solution: log a customer in with authorization code + PKCE.

Run: uvicorn user_login:app --port 9001
LAB ONLY: /oauth/authorize trusts the `login` parameter instead of asking for a
password, so anyone who can reach it can become any customer."""
import base64
import hashlib
import hmac
import re
import secrets
import time
from urllib.parse import urlencode

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse

from orders_api import app
from orders_auth import GRANTS, PUBLIC_PATHS, OAuthError

# A public client has no secret, because its users could read it.
WEB_CLIENTS = {"resolvedesk-web": "http://127.0.0.1:8000/callback"}
CODE_SECONDS = 60
CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
app.state.codes = {}  # ponytail: in memory, one process; use a shared store for more


def s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


@app.get("/oauth/authorize")
def authorize(request: Request, client_id: str, redirect_uri: str, state: str,
              code_challenge: str, login: str, response_type: str = "",
              code_challenge_method: str = "plain"):
    # Until this check passes, never redirect: the address may be an attacker's.
    if WEB_CLIENTS.get(client_id) != redirect_uri:
        raise HTTPException(400, "Unknown client or redirect_uri")
    if (response_type != "code" or code_challenge_method != "S256"
            or not CHALLENGE.fullmatch(code_challenge)):
        answer = {"error": "invalid_request", "state": state}
    elif not re.fullmatch(r"cust_\d{3}", login):
        answer = {"error": "access_denied", "state": state}
    else:
        now, codes = time.monotonic(), request.app.state.codes
        for old in [c for c, saved in list(codes.items()) if saved["until"] < now]:
            codes.pop(old, None)
        code = secrets.token_urlsafe(32)
        codes[code] = {"client_id": client_id, "redirect_uri": redirect_uri,
                       "challenge": code_challenge, "customer_id": login,
                       "until": now + CODE_SECONDS}
        answer = {"code": code, "state": state}
    return RedirectResponse(f"{redirect_uri}?{urlencode(answer)}", 302)


def authorization_code(request: Request, form: dict[str, str], basic) -> dict:
    # pop, not get: a code works once, even if this attempt then fails
    saved = request.app.state.codes.pop(form.get("code", ""), None)
    if (saved is None or saved["until"] < time.monotonic()
            or form.get("client_id") != saved["client_id"]
            or form.get("redirect_uri") != saved["redirect_uri"]
            or not hmac.compare_digest(s256(form.get("code_verifier", "")),
                                       saved["challenge"])):
        raise OAuthError(400, "invalid_grant")
    return {"sub": saved["customer_id"], "client_id": saved["client_id"],
            "scope": "orders:read"}


GRANTS["authorization_code"] = authorization_code
PUBLIC_PATHS.add("/oauth/authorize")
```

- **The address check comes first and never redirects.** If it redirected, an attacker could send a victim a link with the attacker's address and receive the code. RFC 9700 requires an exact match, with an exception only for the port of apps on the same machine.
- **`pop` before the checks** means that a thief gets one guess and then the code is gone. The real user has to log in again, which is a fair price.
- **No refresh token.** After 60 seconds the customer has to log in again. Real systems issue a refresh token that is replaced at each use.

</details>

<details>
<summary>Show the challenge tests</summary>

**tests/test_challenge.py**

```python
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest

BACK = "http://127.0.0.1:8000/callback"
VERIFIER = "a-long-random-text-that-only-the-app-knows-12345"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


@pytest.fixture
def web(app):
    pytest.importorskip("user_login", reason="challenge not started")
    from fastapi.testclient import TestClient
    return TestClient(app, follow_redirects=False)


def authorize(web, **changes):
    return web.get("/oauth/authorize", params={
        "response_type": "code", "client_id": "resolvedesk-web", "redirect_uri": BACK,
        "state": "xyz", "code_challenge": CHALLENGE, "code_challenge_method": "S256",
        "login": "cust_001", **changes})


def answer(r):
    assert r.status_code == 302 and r.headers["location"].startswith(BACK + "?")
    return {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}


def redeem(web, code, **changes):
    return web.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": code, "client_id": "resolvedesk-web",
        "redirect_uri": BACK, "code_verifier": VERIFIER, **changes})


def test_customer_logs_in_and_sees_only_their_orders(web):
    back = answer(authorize(web))
    assert back["state"] == "xyz"
    r = redeem(web, back["code"])
    assert r.status_code == 200 and r.json()["scope"] == "orders:read"
    head = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert web.get("/v1/orders/ord_0001", headers=head).status_code == 200
    assert web.get("/v1/orders/ord_0002", headers=head).status_code == 404
    refund = web.post("/v1/orders/ord_0001/refunds", json={"amount": 5}, headers=head)
    assert refund.status_code == 403


def test_code_works_once(web):
    code = answer(authorize(web))["code"]
    assert redeem(web, code).status_code == 200
    r = redeem(web, code)
    assert (r.status_code, r.json()["error"]) == (400, "invalid_grant")


@pytest.mark.parametrize("change", [
    {"code_verifier": "a-stolen-code-without-the-right-verifier-1234"}, {"code_verifier": ""},
    {"client_id": "other-app"}, {"redirect_uri": "http://127.0.0.1:8000/other"}])
def test_stolen_code_is_useless(web, change):
    code = answer(authorize(web))["code"]
    assert redeem(web, code, **change).json()["error"] == "invalid_grant"
    assert redeem(web, code).status_code == 400  # the failed try used it up


def test_unknown_address_gets_no_redirect(web):
    for change in ({"redirect_uri": "http://evil.example/callback"}, {"client_id": "nobody"},
                   {"redirect_uri": BACK + ".evil.example"}):
        assert authorize(web, **change).status_code == 400


def test_plain_pkce_is_refused(web):
    assert answer(authorize(web, code_challenge_method="plain"))["error"] == "invalid_request"
```

</details>

<details>
<summary>Show the lab tests</summary>

**tests/test_auth.py**

```python
import logging
import time

import pytest
from conftest import KEY, bearer, sign

ORDER = "/v1/orders/ord_0001"  # belongs to cust_001
FORM = {"grant_type": "client_credentials"}


@pytest.fixture
def secret(app):
    from orders_auth import add_client
    return add_client(app.state.db_path, "resolvedesk", ["orders:read", "refunds:write"])


# --- getting a token
def test_token_endpoint_gives_a_working_token(anyone, secret):
    r = anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", secret))
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    assert r.json()["token_type"] == "Bearer" and r.json()["expires_in"] == 60
    head = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert anyone.get(ORDER, headers=head).status_code == 200


def test_token_endpoint_refuses(anyone, secret):
    def ask(auth=("resolvedesk", secret), **form):
        r = anyone.post("/oauth/token", data={**FORM, **form}, auth=auth)
        return r.status_code, r.json()["error"]
    assert ask(auth=("resolvedesk", "wrong")) == (401, "invalid_client")
    assert ask(auth=("nobody", secret)) == (401, "invalid_client")
    assert ask(auth=None) == (401, "invalid_client")
    assert ask(scope="orders:read admin") == (400, "invalid_scope")
    assert ask(grant_type="password") == (400, "unsupported_grant_type")
    twice = anyone.post("/oauth/token", content="grant_type=client_credentials&scope=a&scope=b",
                        auth=("resolvedesk", secret))
    assert (twice.status_code, twice.json()["error"]) == (400, "invalid_request")


def test_token_can_ask_for_less(anyone, secret):
    r = anyone.post("/oauth/token", data={**FORM, "scope": "orders:read"},
                    auth=("resolvedesk", secret))
    assert r.status_code == 200 and r.json()["scope"] == "orders:read"
    head = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert anyone.post(f"{ORDER}/refunds", json={"amount": 5}, headers=head).status_code == 403


def test_token_endpoint_limits_each_client(anyone, secret):
    ask = lambda: anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", secret))
    codes = [ask().status_code for _ in range(10)]
    assert codes == [200] * 10
    r = ask()
    assert r.status_code == 429 and 1 <= int(r.headers["retry-after"]) <= 10


def test_two_secrets_work_during_rotation(app, anyone, secret):
    from orders_auth import add_client, find_secrets, revoke_old
    new = add_client(app.state.db_path, "resolvedesk", ["orders:read"])
    ask = lambda s: anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", s)).status_code
    assert (ask(secret), ask(new)) == (200, 200)
    assert revoke_old(app.state.db_path, "resolvedesk") == 1
    assert (ask(secret), ask(new)) == (401, 200)
    assert new not in str(find_secrets(app.state.db_path, "resolvedesk"))  # only a hash


# --- checking a token
def test_good_token_passes_the_door(anyone):
    r = anyone.get(ORDER)
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert anyone.get(ORDER, headers=bearer()).status_code == 200


def test_every_route_needs_a_token(app, anyone):
    from orders_auth import PUBLIC_PATHS
    checked = 0
    for route in app.routes:
        if getattr(route, "dependant", None) is None or route.path in PUBLIC_PATHS:
            continue  # /docs and /openapi.json hold no customer data
        path = route.path.replace("{order_id}", "ord_0001")
        for method in route.methods:
            assert anyone.request(method, path).status_code == 401, f"{method} {path}"
            checked += 1
    assert checked >= 5


def test_every_route_needs_a_token_even_a_forgotten_one(app, anyone):
    """Someone adds a route next month and does not think about login."""
    before = list(app.router.routes)
    app.add_api_route("/v1/forgotten", lambda: {"data": "private"})
    try:
        assert anyone.get("/v1/forgotten").status_code == 401
        assert anyone.get("/v1/forgotten", headers=bearer()).status_code == 200
    finally:
        app.router.routes[:] = before


BAD_TOKENS = {
    "wrong_signature": {"key": b"another-key-another-key-another-key!"},
    "expired": {"exp": int(time.time()) - 1},
    "wrong_issuer": {"iss": "https://login.example.com"},
    "wrong_audience": {"aud": "billing-api"},
    "no_expiry": {"drop": ["exp"]},
    "no_issuer": {"drop": ["iss"]},
    "no_audience": {"drop": ["aud"]},
    "alg_none": {"key": None, "alg": "none"},
    "other_algorithm": {"alg": "HS512"},
    "not_an_access_token": {"typ": "JWT"},
}


@pytest.mark.parametrize("name", BAD_TOKENS)
def test_bad_token_is_401(anyone, name):
    assert anyone.get(ORDER, headers=bearer()).status_code == 200  # a good one works
    r = anyone.get(ORDER, headers=bearer(**BAD_TOKENS[name]))
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == 'Bearer error="invalid_token"'


def test_bad_token_edited_payload(anyone):
    """Give yourself a new scope and keep the old signature."""
    weak, strong = sign(scope="orders:read"), sign()
    head, _, signature = weak.split(".")
    forged = ".".join([head, strong.split(".")[1], signature])
    assert anyone.get(ORDER, headers=bearer()).status_code == 200
    assert anyone.get(ORDER, headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    assert anyone.get(ORDER, headers={"Authorization": "Bearer junk"}).status_code == 401


def test_bad_token_host_header_cannot_open_the_door(anyone):
    r = anyone.get(ORDER, headers={"Host": "127.0.0.1/oauth/token?"})
    assert r.status_code == 401


# --- what a caller may do
def test_scope_limits_a_program(anyone):
    head = bearer(sub="reporting", client_id="reporting", scope="orders:read")
    assert anyone.get(ORDER, headers=head).status_code == 200
    r = anyone.post(f"{ORDER}/refunds", json={"amount": 5}, headers=head)
    assert r.status_code == 403 and 'scope="refunds:write"' in r.headers["www-authenticate"]
    assert anyone.get(ORDER, headers=bearer(scope="refunds:write")).status_code == 403


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_scope_person_sees_only_their_own_orders(anyone, version):
    head = bearer(sub="cust_001", client_id="resolvedesk-web", scope="orders:read")
    get = lambda path, **params: anyone.get(f"/{version}/orders{path}", headers=head, params=params)
    mine = get("", limit=100).json()["data"]
    assert len(mine) == 13 and {o["customer_id"] for o in mine} == {"cust_001"}
    assert get("", customer_id="cust_002").status_code == 403
    assert get("/ord_0001").status_code == 200
    assert get("/ord_0002").status_code == 404
    assert get("/ord_0002").json() == get("/nope").json()  # the same answer for both


def test_scope_person_cannot_refund_another_order(anyone):
    head = bearer(sub="cust_001", client_id="resolvedesk-web", scope="refunds:write")
    r = anyone.post("/v1/orders/ord_0002/refunds", json={"amount": 5}, headers=head)
    assert r.status_code == 404


# --- logs
def test_logs_hold_no_secret_and_no_token(app, anyone, secret, caplog):
    caplog.set_level(logging.DEBUG)
    good = anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", secret)).json()
    anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", "wrong-secret"))
    old = sign(exp=int(time.time()) - 1)
    for text in (good["access_token"], old):
        anyone.get(ORDER, headers={"Authorization": f"Bearer {text}"})
    logged = caplog.text + repr(app.state.auth)
    assert "ExpiredSignatureError" in logged  # the reason is there
    for hidden in (secret, "wrong-secret", good["access_token"], old, KEY.decode()):
        assert hidden not in logged
```

**tests/test_token_client.py**

```python
import asyncio
import logging

import httpx
import pytest

BASE = "http://t"


class Server:
    """A pretend token endpoint and API. It accepts only its newest token."""

    def __init__(self, *token_answers):
        self.answers = list(token_answers)  # used up first, then normal answers
        self.token_calls, self.api_calls, self.current = 0, 0, None

    async def __call__(self, request):
        await asyncio.sleep(0)  # let other tasks run, as a real network would
        if request.url.path == "/oauth/token":
            self.token_calls += 1
            await asyncio.sleep(0.01)
            if self.answers:
                answer = self.answers.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            self.current = f"token-{self.token_calls}"
            return httpx.Response(200, json={"access_token": self.current, "expires_in": 60})
        self.api_calls += 1
        good = request.headers.get("authorization") == f"Bearer {self.current}"
        return httpx.Response(200 if good else 401, json={})


def run(server, scenario, early=10):
    """Run scenario(http, tokens, clock). Move time forward with clock[0] += seconds."""
    from token_client import BearerAuth, TokenCache

    async def go():
        clock = [1000.0]
        transport = httpx.MockTransport(server)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as login:
            tokens = TokenCache(login, "resolvedesk", "s3cret-value", early=early,
                                clock=lambda: clock[0])
            async with httpx.AsyncClient(transport=transport, base_url=BASE,
                                         auth=BearerAuth(tokens, BASE)) as http:
                return await scenario(http, tokens, clock)
    return asyncio.run(go())


@pytest.fixture
def no_wait(monkeypatch):
    waits, real = [], asyncio.sleep

    async def sleep(seconds):
        waits.append(seconds)
        await real(0)

    monkeypatch.setattr("token_client.asyncio.sleep", sleep)
    return waits


# --- the cache
def test_cache_50_tasks_fetch_one_token():
    server = Server()

    async def scenario(http, tokens, clock):
        first = await asyncio.gather(*(tokens.get() for _ in range(50)))
        clock[0] += 55  # old: all 50 need a new token at the same moment
        second = await asyncio.gather(*(tokens.get() for _ in range(50)))
        return set(first), set(second)

    assert run(server, scenario) == ({"token-1"}, {"token-2"})
    assert server.token_calls == 2


def test_cache_refreshes_before_expiry():
    server = Server()

    async def scenario(http, tokens, clock):
        seen = [await tokens.get()]
        for step in (49, 2):  # age 49 s: keep. Age 51 s: replace, 9 s before the end
            clock[0] += step
            seen.append(await tokens.get())
        return seen

    assert run(server, scenario) == ["token-1", "token-1", "token-2"]


def test_cache_retries_a_busy_login(no_wait):
    server = Server(httpx.Response(429, headers={"Retry-After": "7"}), httpx.ReadTimeout("slow"))

    async def scenario(http, tokens, clock):
        return await tokens.get()

    assert run(server, scenario) == "token-3"
    assert 7 in no_wait


@pytest.mark.parametrize("answer", [
    httpx.Response(401, json={"error": "invalid_client"}), httpx.Response(200, text="<html>"),
    httpx.Response(200, json=[]), httpx.Response(200, json={"access_token": "x"})])
def test_cache_wrong_secret_is_tried_once(answer):
    """50 tasks wait. One login attempt fails, and all 50 fail with it."""
    from token_client import TokenError
    server = Server(answer)

    async def scenario(http, tokens, clock):
        results = await asyncio.gather(*(tokens.get() for _ in range(50)), return_exceptions=True)
        assert all(isinstance(r, TokenError) for r in results)
        assert "s3cret-value" not in str(results)
        clock[0] += 6  # later it tries again
        return await tokens.get()

    assert run(server, scenario) == "token-2"


# --- using the token
def test_bearer_401_gets_one_new_token():
    server = Server()

    async def scenario(http, tokens, clock):
        await http.get("/v1/orders")
        server.current = "server restarted with a new key"
        return [r.status_code for r in await asyncio.gather(
            *(http.post("/v1/x", json={"a": 1}) for _ in range(50)))]

    assert run(server, scenario) == [200] * 50
    assert server.token_calls == 2


def test_bearer_second_401_is_returned():
    server = Server()

    async def scenario(http, tokens, clock):
        async def always_401(request):
            if request.url.path == "/oauth/token":
                return await server(request)
            server.api_calls += 1
            return httpx.Response(401)
        http._transport = httpx.MockTransport(always_401)
        return (await http.get("/v1/orders")).status_code

    assert run(server, scenario) == 401
    assert server.api_calls == 2  # once, then once more


def test_bearer_token_stays_on_its_own_host():
    from token_client import TokenError
    server = Server()

    async def scenario(http, tokens, clock):
        with pytest.raises(TokenError):
            await http.get("http://evil.example/v1/orders?cursor=2")

    run(server, scenario)
    assert server.api_calls == 0


def test_bearer_logs_hold_no_token(caplog):
    caplog.set_level(logging.DEBUG)

    async def scenario(http, tokens, clock):
        await http.get("/v1/orders")

    run(Server(), scenario)
    assert "new token" in caplog.text
    assert "token-1" not in caplog.text and "s3cret-value" not in caplog.text


# --- everything together
def test_whole_path_with_the_course_client(app, monkeypatch):
    from crm_client import CRMClient
    from orders_auth import add_client
    from token_client import BearerAuth, TokenCache
    secret = add_client(app.state.db_path, "resolvedesk", ["orders:read", "refunds:write"])

    async def go():
        transport = httpx.ASGITransport(app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as login:
            tokens = TokenCache(login, "resolvedesk", secret)
            async with httpx.AsyncClient(transport=transport, base_url=f"{BASE}/v1",
                                         auth=BearerAuth(tokens, BASE)) as http:
                crm = CRMClient(http)
                orders = await asyncio.gather(*(crm.get_order("ord_0001") for _ in range(50)))
                refund = await crm.refund("ord_0001", 100, key="k1")
                return orders, refund, tokens.calls

    orders, refund, calls = asyncio.run(go())
    assert len(orders) == 50 and refund["amount"] == 100
    assert calls == {200: 1}
```

</details>



<a id="part-7"></a>

## Part 7 — Common production mistakes



<a id="mistakes"></a>

### 15. Common mistakes

#### Reading a token without checking it

**Wrong**

```python
claims = jwt.decode(token, options={"verify_signature": False})
customer = claims["sub"]
```

Anyone can write a token that says `cust_001`. This line is useful for debugging and dangerous anywhere else.

**Right**

```python
claims = jwt.decode(token, key, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
                    options={"require": ["exp", "iss", "aud", "sub"]})
```

#### Letting the token choose the algorithm

**Wrong**

```python
alg = jwt.get_unverified_header(token)["alg"]
claims = jwt.decode(token, key, algorithms=[alg], audience=AUDIENCE)
```

The sender writes that header. Mixing algorithm families has led to forged tokens in real systems.

**Right**

```python
claims = jwt.decode(token, key, algorithms=["HS256"], audience=AUDIENCE)
```

#### Logging the request

**Wrong**

```python
log.info("calling %s with %s", url, dict(request.headers))
```

`dict(...)` contains the full `Authorization` header. Anyone who can read the logs can now use the API.

**Right**

```python
log.info("calling %s, request_id=%s", url, request_id)
```

HTTPX hides this header when you print `request.headers` itself. That protection is lost once you turn it into a `dict`.

#### Taking the customer from the request

**Wrong**

```python
def get_orders(customer_id: str):  # filled in by the model or the browser
    return http.get("/orders", params={"customer_id": customer_id})
```

A filter is a wish. It proves nothing about the person who sends it.

**Right**

```python
def get_orders(session):  # verified by your own login code
    return http.get("/orders", params={"customer_id": session.customer_id})
```

#### Refreshing on every 401 without a limit

**Wrong**

```python
while response.status_code == 401:
    response = send(new_token())
```

If the account is disabled or the audience is wrong, this never ends, and it floods the login server.

**Right**

```python
if response.status_code == 401:
    response = send(new_token())  # once; a second 401 goes to the caller
```



<a id="part-8"></a>

## Part 8 — Interview preparation and knowledge checks



<a id="interview"></a>

### 16. Interview preparation

Say each answer aloud in about 60 seconds before you open it.

#### 1. What is the difference between authentication and authorization?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** Authentication answers who you are. Authorization answers what you may do. They fail differently. If a token is missing or expired, the API returns 401, and the client may get a new token and try once more. If the token is fine but lacks permission, the API returns 403, and a new token will not help. I keep them apart in code too. One function turns a token into a caller. Another checks that this caller has the scope, and that the record belongs to them.

**Likely follow-up:** Why might an API return 404 when a user asks for someone else's order?

A 403 confirms that the order exists. With 404 the answer is the same for a foreign order and for one that does not exist, so nobody can search for valid IDs.

**A weak answer:** "They are both about logging in. 401 and 403 mean access denied."

It misses that one can be fixed by a new token and the other cannot, which decides what the client should do.

</details>

#### 2. What must an API check in a JWT before it trusts it?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** First the signature, with an algorithm that my code fixes and never takes from the token's header. Then exp, so that it is still valid. Then iss, so that it comes from the login server I trust. Then aud, so that it was meant for my API and not for another one. A missing claim must count as a failure. I also check the type, so that an ID token is not accepted as an access token. Only after that do I read the scopes and the subject.

**Likely follow-up:** Is the content of a JWT secret?

No. It is Base64, which anyone can decode. The signature shows that nobody changed it. Personal data does not belong in it.

**A weak answer:** "I decode it and check that it has not expired."

Decoding proves nothing. Anyone can write a token with any user in it and a date in the future.

</details>

#### 3. When would you use an API key, and when OAuth client credentials?

Level: basic

<details>
<summary>Show the answer</summary>

**60-second answer:** A key is fine for simple service-to-service calls, especially when the provider offers nothing else. I keep it in a secret manager, give it the smallest rights and rotate it. With client credentials, the long-lived secret goes only to the token endpoint, and all other calls carry a token that lives for minutes and has limited scopes. A leaked token is then a small problem. The cost is a login step, a cache and a refresh. If the platform supports workload identity, I prefer that, because there is no stored secret at all.

**Likely follow-up:** How do you rotate a secret without downtime?

Two must work at the same time. I create the new one, roll it out, check in the logs that the old one is unused, and then revoke it.

**A weak answer:** "OAuth is more secure, so I would always use OAuth."

It gives no reason and ignores the cost. A client secret in a public repository is as bad as a leaked key.

</details>

#### 4. Fifty concurrent requests find an expired token. What happens, and how do you prevent it?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** Without care, all fifty ask for a new token. The login server limits them with 429, and requests fail although the credentials are right. I keep one cached token per process. If it is still good, I return it without a lock. If not, I take an asyncio.Lock, look at the cache again, and only then fetch. The second look matters, because the other 49 were waiting while the first one refreshed. I also refresh some seconds early, and I remember a failed login briefly so that the waiting requests do not each try again.

**Likely follow-up:** What changes with ten processes?

Each process has its own lock and token, so there are ten refreshes. That is usually fine. Adding some randomness to the refresh time spreads them. A shared cache is possible, but it puts a live token in one more system.

**A weak answer:** "I add a lock around the refresh."

With a lock alone, the fifty requests refresh one after another. That is still fifty logins, and it is slower.

</details>

#### 5. Your client gets a 401 although its token has not expired. What do you do?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** I get a new token and repeat the request once. The server may have changed its signing key or revoked the token. A repeat is safe even for a POST, because a 401 is given before any work is done. If the second answer is also 401, I stop and return the error, because the cause is something else: a wrong audience, a disabled client or a clock problem. Under load, I tell the cache which token was refused. Then the first request refreshes, and the others use the result.

**Likely follow-up:** How do you find the cause?

From the server's log. It records the kind of failure, such as an expired token or a bad signature, with the request ID and without the token itself.

**A weak answer:** "I retry with exponential backoff until it works."

Waiting does not repair a wrong credential, and repeated failed logins can lock the account.

</details>

#### 6. Explain authorization code with PKCE. What does PKCE protect against?

Level: intermediate

<details>
<summary>Show the answer</summary>

**60-second answer:** The app creates a random verifier and sends only its SHA-256 hash, the challenge, with the browser to the login page. The person logs in there, so the app never sees the password. The browser comes back with a short-lived code. The app then sends the code and the original verifier straight to the token endpoint, which hashes the verifier and compares. PKCE protects against a stolen code. The code travels through the browser and may leak, but without the verifier it is useless. I also check the state value and register the exact redirect address.

**Likely follow-up:** Is PKCE needed when the app has a client secret?

RFC 9700 recommends it there too. The secret proves which app is calling. PKCE proves that it is the same login attempt that started the flow.

**A weak answer:** "PKCE encrypts the code so nobody can read it."

Nothing is encrypted. The code can be read, but it cannot be used without the verifier.

</details>

#### 7. Whose identity should an agent use to call an external API, its own or the user's?

Level: scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** For the user's data, the user's delegated token. Then the API itself enforces what this person may see. If a prompt injection makes the model ask for another customer's order, the API says no. For work that belongs to nobody in particular, such as a nightly sync, a service account with narrow scopes is right. If only a service account exists for user data, my code must check the user's permission on every call, with the identity from the verified session. The model never supplies the user ID or the tenant.

**Likely follow-up:** The user's token expires in the middle of a long agent run. What then?

If I hold a refresh token, stored encrypted on the server, I renew it. If not, I stop at a safe point, save the state and ask the user to log in again. I do not switch to the service account, because that would silently widen the rights.

**A weak answer:** "The agent has a service account, and the system prompt tells it to look only at the user's own data."

A prompt is not a permission check. One successful injection opens every customer's data.

</details>

#### 8. You find an access token and a client secret in the application logs. What do you do?

Level: scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** I treat both as leaked. First I limit the damage: I create a new client secret, roll it out and revoke the old one. The token expires on its own within minutes. If it lives longer, I revoke it or rotate the signing key. Then I check who could read those logs and whether the credentials were used from unusual places. Next I fix the cause, usually a line that logs whole requests or headers, and remove the values from the stored logs. Last, I add a test that runs the login with debug logging and fails if a secret appears.

**Likely follow-up:** Why not only delete the log lines?

Copies exist in backups, exports and other people's searches. Deleting does not take back what somebody has read. Only revoking does.

**A weak answer:** "I delete the logs and tell the team to be careful."

The secret still works, and nothing stops the same line from being written tomorrow.

</details>

#### 9. An attacker sends a JWT with an unknown kid on every request. What prevents outbound calls exhausting the identity provider?

Production scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** Use a trusted issuer-only JWKS cache, single-flight bounded refresh with a cooldown, bounded miss caching and rate limits. Reject any key still unknown. The token's algorithm and header URLs cannot override configuration.

</details>

#### 10. If five replicas share a Redis token cache, does one process-local lock stop a global stampede?

Production scenario

<details>
<summary>Show the answer</summary>

**60-second answer:** No. Either accept bounded per-replica refresh with jitter or coordinate with an appropriate distributed lease and atomic key-scoped update. Secure the shared cache and avoid serving tokens past a hard deadline. Keep per-identity keys and authorization checks even with a distributed lock.

</details>



<a id="quiz"></a>

### 17. Quiz

Twelve questions. Choose an answer to see the explanation.

**1. A valid token lacks the scope `refunds:write`. What should the API answer to a refund?**

- A. `401`
- B. `403`
- C. `404`
- D. `429`

<details>
<summary>Show the answer</summary>

**B.** The caller is known, and may not do this. A `401` would tell the client to get a new token, which would have the same scopes.

</details>

**2. Which statement about a signed JWT is true?**

- A. Only the server can read its content
- B. Its content cannot be changed without breaking the signature
- C. It stays valid until the user logs out
- D. It must be stored in the database

<details>
<summary>Show the answer</summary>

**B.** The signature shows changes. It does not hide anything, and without an extra lookup the token works until `exp`.

</details>

**3. Your API accepts a correctly signed, unexpired token with `aud: billing-api`. What is wrong?**

- A. Nothing, the signature is valid
- B. The token is too old
- C. A token meant for another system works on yours
- D. The scope is missing

<details>
<summary>Show the answer</summary>

**C.** The audience names the API the token is for. Without that check, a leak in the billing system opens yours too.

</details>

**4. Fifty tasks wait for a lock, and each fetches a token once it gets the lock. How many logins?**

- A. 1
- B. 2
- C. 10
- D. 50

<details>
<summary>Show the answer</summary>

**D.** The lock only puts them in a queue. Each one must look at the cache again after it gets the lock.

</details>

**5. Why take the algorithm from your own code and not from the token's header?**

- A. The sender controls the header
- B. The header is encrypted
- C. It is faster
- D. Headers have no algorithm field

<details>
<summary>Show the answer</summary>

**A.** Whoever writes the token also writes its header. A header that says `none` would otherwise switch the check off.

</details>

**6. A refund `POST` gets `401`. The client fetches a new token and sends the refund once more. Is this safe?**

- A. No, a `POST` must never be repeated
- B. Only on weekdays with low traffic
- C. Yes, a `401` is given before any work is done
- D. Only if the refund is small

<details>
<summary>Show the answer</summary>

**C.** The API refused the request at the door, so no refund was made. That differs from a timeout, where the work may be done.

</details>

**7. Where may a client secret appear?**

- A. In the URL of the token request
- B. In the system prompt
- C. In a debug log, if the log is internal
- D. In a secret manager and in the `Authorization` header to the token endpoint

<details>
<summary>Show the answer</summary>

**D.** URLs and logs are read by many systems and people, and a prompt can be repeated by the model.

</details>

**8. What makes a stolen authorization code useless under PKCE?**

- A. It is encrypted
- B. The thief lacks the verifier
- C. The code contains the thief's address
- D. The browser deletes it

<details>
<summary>Show the answer</summary>

**B.** The server hashes the verifier it receives and compares it with the challenge from the start of the login.

</details>

**9. An agent works for customer A. The model calls a tool with `customer_id` set to B. What decides whose data is read?**

- A. The model's argument
- B. The last message in the chat
- C. The identity in the verified session or the user's token
- D. The system prompt

<details>
<summary>Show the answer</summary>

**C.** The model's output is untrusted input. Identity comes from your login code only.

</details>

**10. Why does the client replace a 60-second token after 50 seconds?**

- A. So that it does not expire on the way to the API
- B. Because OAuth requires it
- C. To use up the rate limit evenly
- D. Because clocks run 10 seconds fast

<details>
<summary>Show the answer</summary>

**A.** A token that is valid when you send it can expire before the API checks it. The margin costs a few extra logins.

</details>

**11. During normal signing-key rotation, what must the verifier trust?**

- A. Any key URL in the token
- B. Both configured issuer public keys during the planned overlap
- C. Only the newest key immediately
- D. The public key supplied by the model

<details>
<summary>Show the answer</summary>

**B.** Publish new keys before signing; retire old ones after the overlap, except emergency revocation.

</details>

**12. A token refresh fails at t=48, the hard cutoff is t=55, and the token has not been revoked. What is safe under an explicit fallback policy?**

- A. Extend its expiry to t=90
- B. Reuse a token from another tenant
- C. Temporarily reuse that exact token before t=55, then fail closed
- D. Skip authorization

<details>
<summary>Show the answer</summary>

**C.** Soft expiry is a refresh trigger. Hard expiry is the sending cutoff, not a value to extend.

</details>



<a id="part-9"></a>

## Part 9 — Revision and ResolveDesk project milestone



<a id="summary"></a>

### 18. One-page summary

#### Key rules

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

#### Decision table

| Situation | Use |
|---|---|
| Script or simple service, provider offers only keys | API key from a secret manager |
| Two services, nobody logged in | Client credentials with narrow scopes |
| Your server runs in a cloud or CI with an identity provider | Workload identity, no stored secret |
| An app acts for a person | Authorization code with PKCE |
| Your service calls another service for a logged-in person | Token exchange, if your provider supports it |
| Only a service account exists, but the data belongs to users | Service account, plus an ownership check in your code on every call |
| An app asks for the user's password to log in elsewhere | Do not build it |

#### Commands

| Task | Command |
|---|---|
| Register a client | `python orders_auth.py add NAME SCOPE...` |
| Remove its older secrets | `python orders_auth.py revoke-old NAME` |
| Start the API | `python -m uvicorn orders_api:app --port 9001` |
| Get a token (macOS or Linux) | `curl -u "$ORDERS_CLIENT_ID:$ORDERS_CLIENT_SECRET" -d grant_type=client_credentials http://127.0.0.1:9001/oauth/token` |
| 50 requests at once | `python load_test.py burst` |
| Five minutes of traffic | `python load_test.py soak 300` |
| Run the tests | `python -m pytest -q tests` |



<a id="project"></a>

### 19. Project step

Add the login to ResolveDesk.

1. Copy these files from `starter/` into your `resolvedesk` folder, replacing the F1 versions: `orders_api.py`, `orders_auth.py`, `token_client.py`, `read_all.py` and `load_test.py`. Do not copy `orders.db`.
2. Add `PyJWT==2.15.1` to `resolvedesk/requirements.txt` and run `pip install -r requirements.txt`.
3. Delete `resolvedesk/tests_f1`. Make `resolvedesk/tests_f2` and copy `test_orders_api.py`, `test_auth.py` and `test_token_client.py` into it. The first one contains all the F1 tests. Also add the `conftest.py` below.
4. In the ResolveDesk README, add how to register a client and the names of the two environment variables. Never add a value.
5. In `resolvedesk`, register the client and start the API, as in step 2 of the lab.

**resolvedesk/tests_f2/conftest.py**

```python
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

**Example**

```python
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

#### Done when

- [ ] A request without a token gets 401, and so does one with an expired, foreign or edited token
- [ ] 50 requests at once cause exactly one login
- [ ] A five-minute run with a server restart shows no 401 to the caller
- [ ] Neither the server log nor the client log contains a token or a secret
- [ ] A token for cust_001 cannot read ord_0002
- [ ] I replaced a secret while the client was still working
- [ ] I can explain whose identity an agent should use, and why
- [ ] python -m pytest -q passes inside resolvedesk

**Next:** F3 makes your first call to Claude.

#### Production-ready extension: done when

- [ ] I can explain and demonstrate asymmetric jwt verification, jwks and signing-key rotation with the provided test.
- [ ] I can explain and demonstrate tenant-scoped token caches and safe refresh during outages with the provided test.

