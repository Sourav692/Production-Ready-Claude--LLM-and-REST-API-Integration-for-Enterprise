## Overview {#overview}

Until now, ResolveDesk has worked for one shop. A second one existed only as a setting. In this module, both shops use the same running app at the same time. They have customers, orders and tickets with the same IDs, and neither may ever see the data of the other. You also build a log that proves later what happened to a refund, and you find out where the data of a shop may go.

| | |
|---|---|
| **You will be able to** | Take the tenant from the login and from nothing else. Keep caches, files, queues and costs apart. Explain row-level security and its traps. Rebuild the history of one refund from an audit log, and notice changes in it. Choose models by the rules for residency and retention. Answer "The data must stay in the country" without promising too much. |
| **Before you start** | Modules F1 to F6, I1 to I8, E1 and E2. You need the webhook and the queue (I4), logins with scopes (F2), the gateway with its ledger (E1) and the approvals (E2). |
| **Time** | About 5.5 hours: 1.5 hours for the lessons, 2.5 hours for the lab and the challenge, 45 minutes for the project, 45 minutes for the interview questions and quiz. |
| **Cost** | Nothing. The lab runs against mocks. One optional step calls the real API. All shops, people and orders are invented. |
| **ResolveDesk milestone** | Two shops use one app and one worker. A test tries ten doors between them on every push. One command shows the full history of a refund, and one query the cost of each shop for a month. |

Words used throughout:

- **Tenant:** one customer of our system, with their own data. Here, each tenant is a shop.
- **Multi-tenancy:** several tenants use the same running system.
- **Row-level security (RLS):** a rule in the database that decides for every query which rows are visible.
- **Audit log:** a list of what happened, made as evidence. Entries are only added.
- **Append-only:** nothing can be changed or deleted, only added at the end.
- **Data residency:** the rule in which country or region data is stored or processed.
- **Retention:** how long somebody keeps the data.
- **Zero data retention (ZDR):** the provider does not store prompts and answers after the response.

## The problem {#problem}

This is an invented incident. You will reproduce its parts in the lab.

A company runs one support system for 40 shops. To save money, it keeps answers for some minutes. The key of a saved answer is the question.

On Monday, a customer of a toy shop asks: "How much was ord_0001?" They get the amount and the status of an order from a pharmacy. The two shops number their orders in the same way. The team clears the cache and closes the case.

A week later, the pharmacy asks for a list of everybody who has seen its data. The log lines contain no shop. Nobody can answer.

The same pharmacy disputes a refund of INR 2,500. The team finds the payment, but not who approved it. The status in the database says `paid`, and it has overwritten what was there before.

Then the lawyer of the pharmacy asks where the prompts are stored and for how long. It turns out that during an outage, the system switched to a model whose provider keeps prompts for 30 days. The contract says zero.

| What happened | Missing idea | Lesson |
|---|---|---|
| Nobody checked which shop was asking | The tenant comes from the login | 1 |
| The second shop got a saved answer of the first | Every store has the tenant in its key | 2 |
| One forgotten condition would have been enough, too | A second wall in the database | 3 |
| Nobody knows who approved the refund | An audit log | 4 |
| The fallback model broke the contract | Residency and retention belong to the tenant | 5 |

## Lesson 1. The login says who is asking {#lesson-1}

### The idea

Every piece of data belongs to one tenant. For each request, there is one question to answer first: for whom are we working now? The answer must come from something that the caller cannot invent.

**Think of the luggage desk of a hotel.** You show your numbered ticket and get the suitcase with that number. If you only say "I am from room 12", you get nothing, even if you say it politely.

### Step by step

ResolveDesk has two entrances, and each has its own proof:

| Entrance | Proof | How we find the shop |
|---|---|---|
| The API, for example `/v1/ask` | A key in the header `Authorization` | Each shop has its own key. We look up whose it is |
| The webhook for tickets | A signature | Each shop has its own secret. The shop is the one whose secret fits |

1. Find the shop before you do anything else.
2. Write it down once, in an object that the rest of the code receives.
3. Ignore every other place that names a shop: the body, headers, the ticket, the answer of the model.
4. If the proof fits nobody, answer `401`. Do not fall back to a "standard shop".
5. If a shop asks for something that belongs to another one, answer `404`, exactly as if it had never existed.

```mermaid
flowchart TD
  A["A request arrives"] --> B{"Does the key or signature fit a shop?"}
  B -->|yes| C["Write the shop down once, in an object"]
  B -->|no| X["401. There is no standard shop"]
  C --> D{"Does the thing belong to this shop?"}
  D -->|yes| E["Answer"]
  D -->|no| Y["404, as if it had never existed"]
```

Point 5 deserves a reason. The answer `403 Forbidden` would say: "This job exists, but it is not yours." The caller has then learned something about another shop.

### Worked example

second_shop sends a request with its own key and claims to be demo_shop in three places:

```text title="The request"
POST /v1/ask
Authorization: Bearer key-of-second-shop
X-Tenant: demo_shop

{"customer_id": "cust_001", "question": "What did ord_0001 cost?", "tenant": "demo_shop"}
```

```text title="The answer"
Order ord_0001 is delivered and cost INR 7010.
```

INR 7,010 is the amount of second_shop. At demo_shop, the order with this ID cost INR 510. The header and the field changed nothing, because no line of our code reads them.

### In production

**Users with a login page.** Many systems have people instead of API keys. The tenant then stands in the token that the login service has signed, often as an organization ID. The rule is the same: check the signature first, then believe the field.

**The model never chooses.** A tool with the parameter `tenant` would let a ticket pick the shop. In E2, the customer ID was fixed before the model started. The shop is fixed even earlier.

**Tell Anthropic apart what you tell apart.** If many end customers work through your API account, a restriction for one of them can hit all. Anthropic offers [user profiles](https://platform.claude.com/docs/en/manage-claude/user-profiles/how-user-profiles-work) for this: one profile for each end customer. You can also use [one workspace for each customer](https://platform.claude.com/docs/en/manage-claude/workspaces), with its own keys and limits. An organization can have 1,000 workspaces by default. ResolveDesk uses neither yet.

### Check yourself

@@hide The body also contains the name of the shop. Would you refuse the request if it differs from the key?
You can. It shows a mistake in the program of the caller early. But the check is a service for the caller, not a protection. The data comes from the shop of the key in both cases.
@@end

@@hide Why does our app refuse to start if two shops have the same key?
The key would no longer say which shop is calling, and the first match would win. This would be a leak from the first request on. A program that does not start is noticed at once, and nobody has lost data.
@@end

## Lesson 2. Every store needs the tenant {#lesson-2}

### The idea

The login is checked, and the database query has the right condition. Data can still mix, because a system stores things in many more places. Each one has a key: a file name, an ID, a cache key. If the tenant is missing there, two tenants share the entry.

**Think of pigeonholes for post in a house with two families called Rao.** One hole with the label "Rao" is wrong, even if the postman is very careful. The label needs the floor.

### Step by step

Go through your system and write down every place that remembers something:

| Place | What goes wrong without the shop | In ResolveDesk now |
|---|---|---|
| Saved answers | The second shop reads the answer of the first | The shop is the first part of the key |
| Queue and refunds | The same event ID counts as "already here", and the ticket is lost | One file for each shop |
| Daily limit of a customer | `cust_001` of one shop uses up the limit of the other | Same file |
| Idempotency key for refunds | A shared bank would pay only the first shop | The shop is part of the key |
| Ledger of costs | Nobody knows who pays | A column `tenant` |
| Login for the Orders API | One login opens both shops | One login for each shop |
| Logs and traces | After a leak, you cannot find who was affected | The shop in each summary line and at the root of each trace |
| Search index for texts | The search finds documents of others | We have none |

The last row is common in other AI systems. A vector index stores texts as lists of numbers and finds similar ones. Give each tenant its own area, often called a namespace. A filter after the search is worse: the ten best hits may all belong to others, and your tenant gets nothing. And one forgotten filter is a leak.

**What may be shared?** Things without data of a tenant. Our circuit breakers from E1 are shared on purpose. If Claude Sonnet is down, it is down for all shops, and the second one should not have to find out alone.

```mermaid
flowchart TD
  A["A place that remembers something"] --> B{"Does it hold data of a tenant?"}
  B -->|yes| C{"Does the key, row or file name the shop?"}
  B -->|no, like a circuit breaker| X["All shops may share it"]
  C -->|yes| D["The shops are separate"]
  C -->|no| Y["Add the shop"]
  Y --> C
```

### Worked example

Both shops ask the same question within 30 seconds:

```text title="Key: the question"
demo_shop    "How expensive was ord_0001?"   nothing saved   INR 510
second_shop  "How expensive was ord_0001?"   found           INR 510    a leak
```

```text title="Key: shop, customer, model, question"
demo_shop    "How expensive was ord_0001?"   nothing saved   INR 510
second_shop  "How expensive was ord_0001?"   nothing saved   INR 7010
```

The customer belongs in the key, too. `cust_002` of the same shop must not read what `cust_001` has asked. The [OWASP guide on multi-tenant security](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) also asks you to check the rights before you read a saved value. In our app, the key of the shop is checked before the function starts.

### In production

**The prompt cache is something else.** It keeps the processed beginning of a prompt, not an answer. According to [the documentation](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#cache-storage-and-sharing), organizations never share it. On the Claude API, each workspace also has its own. Our shops use one workspace, and both send the same system prompt. The second shop pays less for it, and no data moves.

**The noisy neighbour.** Data can be separate, and one shop can still make the others wait. The limit of dollars for each shop comes from E1. The worker takes one job of each shop in turn, so 10,000 tickets of one shop do not block the others. The challenge adds a limit for the places at the door.

**Leaving.** One day, a tenant ends the contract and wants its data deleted. With one file for each shop, you delete a file. In a shared table, you need the tenant in every row, and you have to remember the backups.

### Check yourself

@@hide Why do we not save an answer if a lookup of the order has failed?
Claude then writes something like "I could not check your order". This is true for a moment. Saved for 30 seconds, it would also go to customers who ask when the Orders API works again.
@@end

@@hide A colleague wants to share the saved answers of all shops for general questions such as "How do I reset my password?". Is that possible?
Yes, if the answer really does not depend on the shop, the customer or their data. That is hard to know when a model writes the answer with tools. A safe way is a separate list of texts that a person has written for all shops. Keep it apart from the answers for one customer.
@@end

## Lesson 3. The second wall {#lesson-3}

### The idea

Lesson 1 and 2 depend on careful code. A project has hundreds of queries, and one day somebody forgets a condition. Nothing crashes, and no test turns red. So you want a place that no query can walk around. The database is that place.

**Think of a bank vault with two doors.** The guard at the first door checks your pass. The second door opens only the room that belongs to it. If the guard has a bad day, the wrong person stands in the wrong corridor and still cannot open the box.

### Step by step

There are two common ways to build the wall:

| | One database for all | One database for each tenant |
|---|---|---|
| Often called | Pool | Silo |
| Separation | Each row has a tenant, and the database checks it | Other data is not in this database |
| A new tenant | One new row | A new database, with its login and its backup |
| Change a table | Once | Once for each tenant |
| Restore or delete one tenant | Difficult | Easy |
| Fits | Thousands of small tenants | Few large ones with strict rules |

ResolveDesk uses the right-hand way with SQLite: `jobs.db` for the first shop and `jobs.second_shop.db` for the second. SQLite has no users and no row-level security.

In a shared PostgreSQL database, the wall is called [row-level security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html):

```sql title="The core of rls.sql"
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders FORCE ROW LEVEL SECURITY;
CREATE POLICY one_shop ON orders
  USING (tenant = current_setting('app.tenant', true));
```

For each request, the program opens a transaction and names the shop: `SELECT set_config('app.tenant', 'second_shop', true)`. The last `true` limits it to this transaction.

### Worked example

Here is a query that forgets the shop, `SELECT * FROM orders WHERE id = 'ord_0001'`. Try the four settings together:

@@diagram walls

Three things to find in it:

- With the shop taken from the body, row-level security does not help against a lie. The database believes the shop that the app names.
- A saved answer never reaches the database. The second wall cannot protect it.
- The query without a condition is harmless only if the second wall is on.

We ran the file `rls.sql` on PostgreSQL 16. The part with the forgotten condition:

```text title="Output, shortened"
No shop is set: no rows
(0 rows)

A query that forgets the shop
  tenant   |    id    | amount_inr
 demo_shop | ord_0001 |        510
(1 row)

Writing for another shop: 0 rows are found, and a new row is refused
UPDATE 0
ERROR:  new row violates row-level security policy for table "orders"
```

### In production

The [documentation](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) names the traps:

- **Superusers and roles with `BYPASSRLS` always pass.** Many projects start with the superuser `postgres`. Then the wall exists and stops nobody. Give the program its own role.
- **The owner of the table passes, too,** unless you add `FORCE ROW LEVEL SECURITY`.
- **No policy means no rows.** That is a good failure. You notice it at once.

**Connection pools.** A program keeps some open connections and uses them for one request after the other. If the shop is set for the whole connection, the next request inherits it. That is why we set it for one transaction.

**Test the wall alone.** Run one test that leaves the condition out on purpose. Otherwise you see only that the first wall works.

### Check yourself

@@hide Why does the primary key of the table contain the tenant?
Both shops have an `ord_0001`. With the ID alone, the second shop could not save its order. The error message would also tell it that this ID exists somewhere else.
@@end

@@hide All queries run through one library that adds the tenant. Do you still need row-level security?
The library is a good first wall, and it prevents most mistakes. But people also write reports, repair data by hand and start a second service. These ways do not use the library. How much you need the second wall depends on what a leak would cost.
@@end

## Lesson 4. An audit log {#lesson-4}

### The idea

The table `refunds` shows the state now. When a refund goes from `pending` to `approved` to `paid`, each step overwrites the one before. Months later, somebody asks: "Why was this paid?" For that, you need a second record that keeps every step and loses none.

**Think of a paper cash book.** Each line is written with a pen. A mistake is not erased. You write a new line that corrects it, and both stay visible.

### Step by step

Five questions belong in the log of an AI agent:

| Question | In our log |
|---|---|
| Who asked? | `customer:cust_001`, with the ID of the event |
| What did the agent propose? | Order and amount, plus the model and the version of the prompt |
| Who decided? | `rules`, or `person:NAME` |
| What happened? | `refund.paid` or `refund.failed`, with the ID of the bank |
| When, and for which ticket? | A time in UTC, and the ticket in every entry |

The model and the prompt version are special to AI systems. The same ticket can lead to another proposal next month, because you have changed the prompt or the model. The version is the short hash from I6. It leads you to the text in your git history.

1. Write the entry **in the same transaction** as the change.
2. Refuse `UPDATE` and `DELETE` in the database. SQLite can do this with [a trigger that raises an error](https://www.sqlite.org/lang_createtrigger.html).
3. Put a hash into each entry, made from this entry and the hash before it. This is a **hash chain**.
4. Save IDs and numbers. Leave out the words of the customer and of the model.

```mermaid
sequenceDiagram
  participant A as Our code
  participant D as Database
  A->>D: begin a transaction
  A->>D: change the refund
  A->>D: add an entry: IDs, amounts, hash of the entry before
  A->>D: commit both
  D-->>A: saved
  A->>D: later, UPDATE or DELETE an entry
  D-->>A: error from the trigger
```

### Worked example

This is the whole story of one refund, from the audit log alone:

```text title="python audit.py apr_f9da208eb954"
2026-12-29T16:24:38  customer:cust_001  ticket.accepted  event_id=evt_ticket_911
2026-12-29T16:24:38  agent              refund.proposed  amount_inr=2500 model=claude-sonnet-5-6 order=ord_0241 prompt=refunds@e243d251f51e refund=apr_f9da208eb954
2026-12-29T16:24:38  rules              refund.pending   refund=apr_f9da208eb954
2026-12-29T16:24:41  person:meera       refund.approved  refund=apr_f9da208eb954
2026-12-29T16:24:41  system             refund.paid      paid_as=ref_6b50bc664989 refund=apr_f9da208eb954
```

You can read it to a customer on the phone. No other table was needed.

### In production

**What the chain can and cannot do.** If someone changes entry 3, its hash no longer fits. If someone deletes entry 3, entry 4 no longer fits. Two cases stay invisible: the newest entries are deleted, or someone computes the whole chain again. So copy the last hash regularly to a place where the same person cannot write. The [OWASP guide on logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) asks for both: a way to detect tampering, and a copy on read-only media as soon as possible.

**Delete and keep at the same time.** A person can ask you to delete their data, and a law can ask you to keep records of payments. The [GDPR has exceptions](https://gdpr-info.eu/art-17-gdpr/) for legal obligations. This is a question for your legal team. The technical part is yours: keep texts and evidence apart. We delete results of jobs after 30 days and keep the audit log. `cust_001` is still personal data, because we can find the person behind it.

**An audit log is no debug log.** Traces may be sampled, and log files are deleted after some weeks. If the audit entry cannot be written, the refund must not happen either.

### Check yourself

@@hide Why do we write the entry in the same transaction and not in a separate service?
Between two systems, a crash can always happen. Then money has moved without an entry, or there is an entry without a payment. In one transaction, both are saved or neither is. You can copy the finished entries to another system afterwards.
@@end

@@hide A colleague has approved the wrong refund. Can they correct the entry?
No. The approval did happen. They can add a new entry that explains the mistake. The story then shows both, and that is the truth.
@@end

## Lesson 5. Where is the data, and how long? {#lesson-5}

### The idea

"Our data must stay in the country" sounds like one requirement. It is at least three questions: where is the data **processed**, where is it **stored**, and **how long**? The answer can differ for each part of your system, and the strictest customer often has another contract than the first one. So these rules belong to the tenant, next to its name.

**Think of a letter to a translator abroad.** The letter crosses a border even if the translator burns it in the evening. "Not kept" and "not sent abroad" are two different promises.

### Step by step

First draw where the data goes. This is ResolveDesk:

| Step | What it sees | Place | How long |
|---|---|---|---|
| App and worker | Ticket, answer | Our server | While they work |
| `jobs.db` | Ticket, result | Our disk | 30 days after the end |
| Backups of it | The same | Often forgotten | Often forgotten |
| Audit log | IDs, amounts | Our disk | As long as the contract says |
| Traces and logs | IDs, times, no texts | Our disk, or a service for logs | Often forgotten |
| Claude API | Ticket without emails, phones and cards | See below | See below |
| Ollama | The same | Our machine | Not stored by us |

Then check the options of the provider. For the Claude API, as of December 2026:

- **Processing:** the parameter [`inference_geo`](https://platform.claude.com/docs/en/manage-claude/data-residency) is `"global"` (the default) or `"us"`. It works with Claude 4.6 and later. With `"us"`, all tokens cost 1.1 times as much. The answer says in `usage.inference_geo` where it ran.
- **Storage:** this is a setting of the workspace, the *workspace geo*. Only `"us"` is available, and you cannot change it later.
- **Retention:** by default, the API [does not keep the content](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) of conversations. Some models are different. For Claude Opus 5.6, the Fable 5 models and the Mythos 5 models, Anthropic keeps it for 30 days, unless your organization qualifies for zero retention with them. Without that, an organization with zero retention gets an error `400`.

So a customer who demands processing in India or in the EU cannot use these settings. The cloud platforms that offer Claude have regions of their own, with their own rules. Or you use a model on your own machine.

```mermaid
sequenceDiagram
  participant K as Customer
  participant A as App and worker
  participant D as Our disk
  participant C as Claude API
  K->>A: ticket
  A->>D: jobs.db: ticket and result, 30 days
  A->>C: ticket without emails, phones and cards
  C-->>A: answer
  A->>D: audit log: IDs and amounts
  A->>D: traces: IDs and times, no texts
  D->>D: backups. How long do they stay?
```

### Worked example

second_shop has a strict contract:

```python title="tenants.py"
Tenant("second_shop", frozenset({"claude", "ollama"}), 5.00, geo="us", zero_retention=True)
```

Sonnet is down. In E1, the gateway asked Opus next. For this shop, it no longer may:

```text title="The log of the gateway"
gateway found no model tenant=second_shop because=['claude-sonnet-5-6: 529', 'claude-opus-5-6: keeps data for 30 days', 'ollama/gemma4:e2b: no tools']
```

A question about an order needs tools, and our local model has none. The customer reads "The assistant is busy". For a triage, the local model would answer. demo_shop has no such rule and gets its answer from Opus.

This is the price of the contract, and the sales team should know it before they sign.

### In production

**Ask early.** A retention rule can remove your best model. A residency rule can remove the provider. Both are cheap to learn in the first meeting and expensive after six months.

**Check features, too.** The [retention page](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) lists each feature. Prompt caching works with zero retention. Code execution does not.

**Set the workspace as a second wall.** A workspace can have a list of allowed values for `inference_geo`. A request that forgets the parameter then cannot run elsewhere. And our gateway compares `usage.inference_geo` with the contract after each answer, and writes an error if they differ.

**Do not say "compliant".** You can say: "Prompts are processed in the US and not kept by the provider. Tickets are on our server for 30 days." Whether that fulfils a law is decided by the legal team.

### Check yourself

@@hide A shop demands that nothing is stored outside its country. You set inference_geo to "us" for a shop in the US. Are you done?
No. You have settled one step, the processing by Claude. Backups, traces, the service for error messages and the laptop of a colleague with a copy of the database are still open. The table of the data flow is the list that you have to go through.
@@end

@@hide Why is the rule in the gateway and not in each function that calls Claude?
Triage, support, receipts and the reply all call Claude, and a fallback can change the model in the middle. The gateway is the only place that knows the final model for each request. One check there covers all callers, also those that somebody writes next year.
@@end

## Code walkthrough {#code}

`tenants.py` knows the shops. `app.py` and `worker.py` find out which one they work for. `audit.py` keeps the evidence, and `leaks.py` tries to break the walls.

### The shops and their contracts

@@code solution/tenants.py#tenant

`refuses` returns the reason, not only `False`. It appears in the log when no model is left, and it saves you an hour of searching.

`own_systems` is there because our logins for Salesforce, Jira, SAP and the bank belong to demo_shop. `cust_001` of second_shop is another person. With the same tools, the agent would read the cases of a stranger.

### Settings and files for each shop

@@code solution/tenants.py#setting

**What breaks if you change it:** if `setting` used the value without the prefix when the right one is missing, second_shop would log in to the Orders API as demo_shop. Nothing would crash, and every answer would be a leak. A missing setting has to stop the program.

The file name comes from the table `TENANTS`, not from the text that somebody sends. A name such as `../demo_shop` raises a `KeyError`.

### Which shop is it?

@@code solution/app.py#keys

`keys_in` is the challenge of E2: each shop can have two keys during a change. The function now returns a `Tenant`. Each route names it as a parameter, `shop: Shop`, and FastAPI fills it in.

**What breaks if you change it:** if the function returned the first shop as a default, every wrong key would open demo_shop.

### Saved answers

@@code solution/app.py#ask

@@code solution/answers.py#answers

The cache lives in the memory of one process and ends with it. `MODEL` is in the key, because after a change of the model you want new answers.

**What breaks if you change it:** try it in [failure 1](#break).

### A connection that knows its shop

@@code solution/jobs.py#connect

Functions deep inside the code get `db`. They can ask it for its shop, and nobody has to pass the name through ten functions. A connection to one shop cannot see the file of another, so a query without a condition stays harmless.

### One gateway for each shop

@@code solution/gateway.py#shop

A copy shares everything that you do not replace. The HTTP client and the breakers stay the same objects. Only the tenant is new, and with it the approved models, the limit for the day and the place of processing.

**What breaks if you change it:** if you set `self.tenant = tenant` on the shared gateway, two requests at the same moment overwrite each other. The bill goes to the wrong shop, and a ticket can go to a model that its shop has forbidden.

@@code solution/gateway.py#one

### Write into the audit log

@@code solution/audit.py#write

`write` refuses to work outside a transaction. In Python's `sqlite3`, a transaction starts with the first change. The rule is therefore "change first, then write", and both are saved at the end of `with db:`. The first entry has no hash before it and takes the name of the shop. The log of one shop does not fit into the file of another.

@@code solution/approvals.py#decide

**What breaks if you change it:** without `if rows`, a second click would write a second approval that never happened.

### Read and check it

@@code solution/audit.py#read

`story` accepts the ID of a refund and finds its ticket first. That is how the entry `ticket.accepted` appears, which knows nothing about a refund.

### The worker

@@code solution/worker.py#main

### Ten doors

@@code solution/leaks.py#doors

Each door is a real request to the real app. Both shops have the same IDs everywhere, because different IDs would hide a leak.

### Small changes in the old files

| File | Change |
|---|---|
| `orders_auth.py`, `orders_api.py` | The part of the client name after `@` is the shop. The Orders API opens the file of this shop. It is a second wall of its own |
| `token_client.py` | `orders_http(tenant=...)` logs in as this shop |
| `agent.py` | A run remembers its model and the version of its prompt |
| `refund_tools.py`, `refund_job.py`, `order_tools.py` | The shop comes from the connection |
| `spend.py` | `month` adds up a month for each shop |
| `first_call.py` | `price` knows the factor 1.1 |
| `show_trace.py` | Shows the shop at the root of a trace |
| `mock_claude.py` | Knows `inference_geo` |
| `shop.py` | The pretend shop uses `TENANT` for its key and its secret. New: `python shop.py ask "..."` |

The setting `TENANT` has lost its old meaning. It no longer steers the app or the worker, which serve all shops at once. Only programs that you start by hand read it.

## Guided lab {#lab}

All places are marked with `TODO` and the number of the step.

### Step 1. Set up and try the doors

Unzip `E3_code.zip` and open a terminal in the `E3_code` folder.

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

```text title="Expected last line, after about 5 seconds. The number of warnings can differ"
47 failed, 30 passed, 1 skipped
```

Keep this **test terminal** in `E3_code`. Open a second one, the **lab terminal**, also in `E3_code`:

@@shell
cd starter
source ../.venv/bin/activate
python leaks.py
@@windows
cd starter
..\.venv\Scripts\Activate.ps1
python leaks.py
@@end

```text title="Expected"
ok    the Orders API itself
LEAK  an order with the same ID
LEAK  the name of the shop in the request
LEAK  the same question, asked before
LEAK  the result of a ticket
LEAK  a ticket with the same event ID
LEAK  the approval of a refund
LEAK  the daily limit of a customer
ok    the audit log
LEAK  the bill

8 of 10 doors are open.
```

The Orders API keeps its shops apart already. The audit log is "ok" only because it is still empty.

### Step 2. The shop comes from the login

Write the two places for step 2 in `app.py`: `shop_of_key`, and `receive` for the webhook. In the test terminal:

@@shell
python -m pytest -q tests/test_shops.py -k "key or signature"
@@windows
python -m pytest -q tests/test_shops.py -k "key or signature"
@@end

```text title="Expected last line"
17 passed, 22 deselected
```

In the lab terminal, `python leaks.py` now reports:

```text title="Expected last line"
6 of 10 doors are open.
```

second_shop now gets its own orders. But both shops still share the cache, the files and the ledger.

### Step 3. Every store gets the shop

Three places: `file_of` in `tenants.py`, `for_tenant` in `gateway.py`, and `key` in `answer_question` in `app.py`.

@@shell
python -m pytest -q tests/test_shops.py
@@windows
python -m pytest -q tests/test_shops.py
@@end

```text title="Expected last line"
39 passed
```

`python leaks.py` reports `0 of 10 doors are open.` Now look at it with your own eyes. In the lab terminal, create a login for each shop. Each command prints its secret once:

@@shell
python orders_auth.py add resolvedesk-refunds orders:read refunds:write
python orders_auth.py add resolvedesk-refunds@second_shop orders:read refunds:write
@@windows
python orders_auth.py add resolvedesk-refunds orders:read refunds:write
python orders_auth.py add resolvedesk-refunds@second_shop orders:read refunds:write
@@end

Open a third and a fourth terminal in `starter` with the environment activated, one for each server:

@@shell
export ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
python -m uvicorn orders_api:app --port 9001
@@windows
$env:ORDERS_FAIL_RATE="0"; $env:ORDERS_SLOW_RATE="0"
python -m uvicorn orders_api:app --port 9001
@@end

@@shell
python -m uvicorn mock_claude:app --port 9002
@@windows
python -m uvicorn mock_claude:app --port 9002
@@end

If port 9002 is taken, use another one here and in the next command. Set the lab terminal up. Put your two secrets in place of the dots:

@@shell
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002 ANTHROPIC_API_KEY=not-a-real-key
export ENTERPRISE_URL=http://127.0.0.1:9000
export ORDERS_CLIENT_ID=resolvedesk-refunds ORDERS_CLIENT_SECRET=...
export SECOND_SHOP_ORDERS_CLIENT_ID=resolvedesk-refunds@second_shop SECOND_SHOP_ORDERS_CLIENT_SECRET=...
python order_tools.py cust_001 "How much was ord_0001?"
TENANT=second_shop python order_tools.py cust_001 "How much was ord_0001?"
@@windows
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"; $env:ANTHROPIC_API_KEY="not-a-real-key"
$env:ENTERPRISE_URL="http://127.0.0.1:9000"
$env:ORDERS_CLIENT_ID="resolvedesk-refunds"; $env:ORDERS_CLIENT_SECRET="..."
$env:SECOND_SHOP_ORDERS_CLIENT_ID="resolvedesk-refunds@second_shop"; $env:SECOND_SHOP_ORDERS_CLIENT_SECRET="..."
python order_tools.py cust_001 "How much was ord_0001?"
$env:TENANT="second_shop"; python order_tools.py cust_001 "How much was ord_0001?"; Remove-Item Env:TENANT
@@end

```text title="Expected, shortened"
  turns: 2, tool calls: 1, cost: $0.0045
Order ord_0001 is shipped and cost INR 510.

  turns: 2, tool calls: 1, cost: $0.0026
Order ord_0001 is delivered and cost INR 7010.
gateway wrong place shop=second_shop wanted=us was=global
```

The same ID, the same customer ID, and two different orders. The second call is cheaper because the mock already knows the beginning of the prompt. The last line is an alarm that you will repair in step 5.

### Step 4. The audit log

Write the places for step 4. In `audit.py`: the two triggers, `write` and `check`. In `approvals.py`: the entries in `propose`, `decide` and `pay`.

@@shell
python -m pytest -q tests/test_audit.py
@@windows
python -m pytest -q tests/test_audit.py
@@end

```text title="Expected last line"
20 passed
```

Now propose a refund as demo_shop, and let second_shop try to approve it:

@@shell
python refund_tools.py cust_001 ticket_911 "Please refund INR 2,500 for ord_0241."
TENANT=second_shop python approvals.py approve apr_f9da208eb954
python approvals.py approve apr_f9da208eb954
python worker.py
@@windows
python refund_tools.py cust_001 ticket_911 "Please refund INR 2,500 for ord_0241."
$env:TENANT="second_shop"; python approvals.py approve apr_f9da208eb954; Remove-Item Env:TENANT
python approvals.py approve apr_f9da208eb954
python worker.py
@@end

```text title="Expected, shortened"
A colleague will decide about the refund for order ord_0241.
apr_f9da208eb954 does not wait for a decision.
apr_f9da208eb954  ticket_911   cust_001  ord_0241  INR   2500  approved
worker started. Claude: http://127.0.0.1:9002, shop: demo_shop, callbacks: none
worker started. Claude: http://127.0.0.1:9002, shop: second_shop, callbacks: none
job id=apr_f9da208eb954 kind=refund attempt=1 status=done calls=2 shop=demo_shop
```

Stop the worker with Ctrl+C. Rebuild the story from the audit log alone:

@@shell
python audit.py apr_f9da208eb954
TENANT=second_shop python audit.py apr_f9da208eb954
python audit.py check
@@windows
python audit.py apr_f9da208eb954
$env:TENANT="second_shop"; python audit.py apr_f9da208eb954; Remove-Item Env:TENANT
python audit.py check
@@end

```text title="Expected. Times, names and hashes differ"
2026-12-29T16:28:22  agent              refund.proposed  amount_inr=2500 model=claude-sonnet-5-6 order=ord_0241 prompt=refunds@179bda087364 refund=apr_f9da208eb954
2026-12-29T16:28:22  rules              refund.pending   refund=apr_f9da208eb954
2026-12-29T16:28:22  person:meera       refund.approved  refund=apr_f9da208eb954
2026-12-29T16:28:23  system             refund.paid      paid_as=ref_a59bb7f67531 refund=apr_f9da208eb954
second_shop has no entry about apr_f9da208eb954
demo_shop: 4 entries fit together. Last hash: 37f28d706dd3c9cf
```

In place of `meera`, you see your own user name. The entry `ticket.accepted` is missing, because you have started the agent by hand and not with a webhook. It appears in the project step.

### Step 5. Where may the data go?

First look at the problem. Sonnet is down, and second_shop asks:

@@shell
python mock_claude.py down claude-sonnet-5-6
TENANT=second_shop python order_tools.py cust_001 "How much was ord_0001?"
@@windows
python mock_claude.py down claude-sonnet-5-6
$env:TENANT="second_shop"; python order_tools.py cust_001 "How much was ord_0001?"; Remove-Item Env:TENANT
@@end

```text title="Expected, shortened"
  turns: 2, tool calls: 1, cost: $0.0090
Order ord_0001 is delivered and cost INR 7010.
```

It looks like a success. The cost gives it away: Opus has answered, and Anthropic may keep this prompt for 30 days. The contract forbids that.

Write the places for step 5: `refuses` in `tenants.py`, `one` in `gateway.py` and `price` in `first_call.py`.

@@shell
python -m pytest -q tests/test_residency.py -k "retention or geo"
@@windows
python -m pytest -q tests/test_residency.py -k "retention or geo"
@@end

```text title="Expected last line"
13 passed, 4 deselected
```

Ask again as second_shop, with the same command:

```text title="Expected, shortened"
gateway found no model tenant=second_shop because=['claude-sonnet-5-6: 529', 'claude-opus-5-6: keeps data for 30 days', 'ollama/gemma4:e2b: no tools']
The assistant is busy. Please try again in a minute.
```

An honest "busy" is right here. Bring Sonnet back and ask once more:

@@shell
python mock_claude.py down
TENANT=second_shop python order_tools.py cust_001 "How much was ord_0001?"
@@windows
python mock_claude.py down
$env:TENANT="second_shop"; python order_tools.py cust_001 "How much was ord_0001?"; Remove-Item Env:TENANT
@@end

```text title="Expected, shortened"
  turns: 2, tool calls: 1, cost: $0.0029
Order ord_0001 is delivered and cost INR 7010.
```

The alarm "wrong place" is gone. The price has gone up from $0.0026 to $0.0029, which is the factor 1.1.

### Step 6. The bill and the test for CI

Write `month` in `spend.py`. It is one query.

@@shell
python -m pytest -q tests/test_residency.py tests/test_leaks.py
python -m pytest -q tests
@@windows
python -m pytest -q tests/test_residency.py tests/test_leaks.py
python -m pytest -q tests
@@end

```text title="Expected last lines"
18 passed
77 passed, 1 skipped
```

The skipped file belongs to the challenge. In the lab terminal, use the current month:

@@shell
python spend.py 2026-12
python leaks.py
@@windows
python spend.py 2026-12
python leaks.py
@@end

```text title="Expected, the first two lines. Your numbers differ"
demo_shop      10 calls  $0.019307
second_shop    11 calls  $0.017146
```

`leaks.py` ends with exit code 1 if a door is open. A CI system, which runs your tests after every push, stops at that. Look at the file `cross_tenant.yml`:

```yaml title="cross_tenant.yml, shortened"
on: [push, pull_request]
jobs:
  leaks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - run: python leaks.py
```

It needs no key, because the test starts its own mocks. The file is for [GitHub Actions](https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions). We have run `leaks.py`, but not the workflow on GitHub.

### Step 7. Optional: the real API

This step costs money. Each question cost $0.004 in our run. Set a spend limit in the [Claude Console](https://platform.claude.com) first. The Orders API must run, and this terminal needs the logins of both shops from step 3. The program reads your key from the file `.env`, as in F3.

@@shell
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
python order_tools.py cust_001 "How much was ord_0001?"
TENANT=second_shop python order_tools.py cust_001 "How much was ord_0001?"
python spend.py
@@windows
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
python order_tools.py cust_001 "How much was ord_0001?"
$env:TENANT="second_shop"; python order_tools.py cust_001 "How much was ord_0001?"
Remove-Item Env:TENANT
python spend.py
@@end

```text title="From our run on 30 December 2026. Your answer will differ"
Order ord_0001 was ₹510. It was ordered on 20 November 2026 (UTC), has been shipped, and nothing has been refunded on it.
Order ord_0001 was ₹7,010. It has been delivered, and nothing has been refunded on it.
demo_shop    claude-sonnet-5-6       2 calls  $0.003925
second_shop  claude-sonnet-5-6       2 calls  $0.004145
```

The order ID is the same, but each shop sees its own order. We left out the lines of the tools. The second shop pays 10% more for each token, because its requests carry `inference_geo="us"`. Afterwards, set the two lab variables again.

## Break it on purpose {#break}

Undo each change afterwards. All commands run in the lab terminal.

### Failure 1. The question as the key

This is the mistake from the syllabus. In `answer_question` in `app.py`, change the key:

```python title="Change this line in app.py"
    key = (body.question,)
```

@@shell
python leaks.py
@@windows
python leaks.py
@@end

```text title="Expected, shortened"
ok    an order with the same ID
ok    the name of the shop in the request
LEAK  the same question, asked before

1 of 10 doors are open.
```

**Symptom:** the first two questions about the same order are right. Only a question that the other shop has asked in the last 30 seconds gets a wrong answer. **Diagnosis:** the log of the app shows no new line `claude request_id` for this request. The answer came from memory, and neither the login nor the Orders API had a chance to stop it. **Correction:** put everything that changes the answer into the key. In real life, this mistake appears rarely and at random. Two shops must ask the same thing within seconds, and one of them must notice. That is why the test uses the same words on purpose.

### Failure 2. Change the evidence

You have approved a refund. Now you want the log to say that the rules did it. Save this small program in `starter`:

```python title="tamper.py"
import sys

import jobs

with jobs.connect() as db, db:
    if "--drop" in sys.argv:
        db.execute("DROP TRIGGER audit_no_update")
    db.execute("UPDATE audit SET actor = 'rules' WHERE event = 'refund.approved'")
```

@@shell
python tamper.py
python tamper.py --drop
python audit.py apr_f9da208eb954
python audit.py check
@@windows
python tamper.py
python tamper.py --drop
python audit.py apr_f9da208eb954
python audit.py check
@@end

```text title="Expected, shortened"
sqlite3.IntegrityError: the audit log is append-only
2026-12-29T16:28:22  rules              refund.approved  refund=apr_f9da208eb954
demo_shop: entry 3 was changed, or an entry before it is missing
```

**Symptom:** the first attempt fails. The second one prints nothing, and the story now looks harmless. **Diagnosis:** the trigger protects against mistakes in the code. Somebody with full rights can remove it. The chain of hashes finds the change, because the hash of entry 3 was made with your name in it. **Correction:** you cannot bring the old text back from the hash. You need a backup. Run `check` every day, and keep the last hash in another place.

The next program that opens the file creates the trigger again. After the attack, everything looks as before, and only `check` tells the truth. To go on with a clean file, stop all programs and delete `jobs.db`.

### Failure 3. A missing login

@@shell
(unset SECOND_SHOP_ORDERS_CLIENT_ID; TENANT=second_shop python order_tools.py cust_001 "How much was ord_0001?")
@@windows
$old = $env:SECOND_SHOP_ORDERS_CLIENT_ID; Remove-Item Env:SECOND_SHOP_ORDERS_CLIENT_ID
$env:TENANT="second_shop"; python order_tools.py cust_001 "How much was ord_0001?"
Remove-Item Env:TENANT; $env:SECOND_SHOP_ORDERS_CLIENT_ID = $old
@@end

```text title="Expected last line"
KeyError: 'SECOND_SHOP_ORDERS_CLIENT_ID'
```

**Symptom:** the program stops and names the missing setting. **Diagnosis:** this is what we want. A default value would have logged in as demo_shop, and the answer would have been INR 510. **Correction:** set the variable. Never give a setting of one tenant as the default for another.

## Challenge: one shop must not take all places {#challenge}

The app has 20 places for running requests and 20 for waiting ones. If demo_shop sends 40 requests at once, second_shop gets a `503`, although it has sent only one. Its data is safe, and its customers are still angry.

Give each shop at most 20 of the 40 places. Write the class in `share.py`. `app.py` already uses it.

```python title="The frame"
class Share:
    def __init__(self, most: int = MOST): ...

    @contextmanager
    def __call__(self, shop: str) -> Iterator[None]:
        """At most `most` requests of this shop at the same time."""
```

Rules:

1. Count the requests of each shop in `self.inside`, a `Counter`.
2. If a shop has reached its limit, raise `Full` from `reliability.py`. The app turns it into a `503` with `Retry-After`.
3. The other shops notice nothing.
4. A place comes back after a success, an error and a cancelled request.
5. A refused request takes no place and gives none back.

Test with `python -m pytest -q tests/test_share.py`. You need `4 passed`.

@@hide Hint 1: do you need a lock?
No. All requests of the app run in one thread, and the event loop changes between them only at an `await`. There is no `await` between your check and your counting.
@@end

@@hide Hint 2: how does a place come back after an error?
Put the `yield` into `try`, and the counting down into `finally`.
@@end

@@hide Hint 3: what is wrong if refused requests give a place back?
Then the check stands inside the `try`. A refused request would run the `finally` without having counted up, and the number becomes too small. Check and count up before the `try`.
@@end

Think about the limit, too. Two shops with 20 places each fill the app exactly. What would you choose for 40 shops, most of them quiet?

## Solutions {#solutions}

Try the tasks first. Everything here is also in the `solution/` folder.

**Lab solution:** the important parts are shown in the [code walkthrough](#code). Check the supplied version from the `E3_code` folder with:

@@shell
python -m pytest -q tests --target solution
@@windows
python -m pytest -q tests --target solution
@@end

```text title="Expected last line"
81 passed
```

@@hide Show the challenge solution
@@code solution/share.py#share

- **For 40 shops,** a limit of 20 still works if few shops are busy at the same time. The sum of all limits may be larger than the number of places. You then accept that three busy shops together can fill the app. Measure first, and lower the limit if it happens.
- **It counts for one process.** With four copies of the app, each shop has 80 places. For an exact number, the counter has to be in a shared store.
@@end

@@hide Show the full `tenants.py`
@@code solution/tenants.py
@@end

@@hide Show the full `audit.py`
@@code solution/audit.py
@@end

@@hide Show the full `approvals.py`
@@code solution/approvals.py
@@end

@@hide Show the full `app.py`
@@code solution/app.py
@@end

@@hide Show the full `gateway.py`
@@code solution/gateway.py
@@end

@@hide Show the full `worker.py`
@@code solution/worker.py
@@end

@@hide Show `spend.py`, `answers.py` and `leaks.py`
@@code solution/spend.py
@@code solution/answers.py
@@code solution/leaks.py
@@end

@@hide Show the new tests
@@code tests/test_shops.py
@@code tests/test_audit.py
@@code tests/test_residency.py
@@code tests/test_leaks.py
@@code tests/test_share.py
@@end

## Common mistakes {#mistakes}

### Use only the question as the key

```python title="Wrong"
key = body.question
```

The second tenant gets the answer of the first one.

```python title="Right"
key = shop.name, body.customer_id, MODEL, body.question
```

### Believe the tenant in the request

```python title="Wrong"
shop = request.headers["X-Tenant"]
```

Everybody can write a header. The key was checked, and then nobody used what it says.

```python title="Right"
async def answer_question(body: QuestionIn, request: Request, shop: Shop): ...
```

`Shop` comes from the key.

### Use a default tenant

```python title="Wrong"
login = os.getenv(f"{shop.upper()}_ORDERS_CLIENT_ID", os.environ["ORDERS_CLIENT_ID"])
```

A forgotten setting opens the data of the first shop, and no error appears.

```python title="Right"
if value is None:
    raise KeyError(full)
```

### Change the tenant on a shared object

```python title="Wrong"
gateway.tenant = shop
await gateway.create(...)
```

During the `await`, another request sets another shop. This goes well in each test with one user.

```python title="Right"
await gateway.for_tenant(shop).create(...)
```

### Connect as a superuser

```sql title="Wrong"
-- the program logs in as postgres
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
```

A superuser passes every policy. Your test is green only if it uses the same role as the program.

```sql title="Right"
ALTER TABLE orders FORCE ROW LEVEL SECURITY;
SET ROLE resolvedesk_app;
```

### Write the audit entry afterwards

```python title="Wrong"
with db:
    db.execute("UPDATE refunds SET status = 'approved' ...")
log_to_audit_service(id, who)
```

If the program dies between the two, there is an approval without evidence.

```python title="Right"
with db:
    db.execute("UPDATE refunds SET status = 'approved' ...")
    audit.write(db, ticket, f"person:{who}", "refund.approved", refund=id)
```

### Check the retention only for the first model

```python title="Wrong"
if tenant.zero_retention:
    model = "claude-sonnet-5-6"
```

The rule holds until the first outage. Then the fallback chooses another model.

```python title="Right"
reason = tenant.refuses(model)  # for each model, directly before the call
```

## Interview questions {#interview}

Say your answer aloud first. Aim for about 60 seconds.

@@interview

## Quiz {#quiz}

@@quiz

## One-page summary {#summary}

### Key rules

1. The tenant comes from the login or the signature. Nothing else names it.
2. Unknown proof: `401`. Data of another tenant: `404`, as if it did not exist.
3. No default tenant, and no setting of one tenant as a reserve for another.
4. Every place that remembers something has the tenant in its key.
5. The key of a saved answer contains everything that changes the answer.
6. Share only what holds no data of a tenant, such as breakers.
7. Never change the tenant on a shared object. Make a copy for each request.
8. A second wall: a database for each tenant, or row-level security.
9. The program is neither superuser nor owner of the table.
10. The audit entry is written in the same transaction as the change.
11. The audit log holds IDs, amounts, model and prompt version. No texts.
12. Entries are only added. A chain of hashes shows changes. A copy of the last hash shows a missing end.
13. Place, storage and retention are three questions, for each step of the data.
14. The rules of a tenant hold for the fallback models too.
15. One tenant must not be able to block the others.

### Decision table

| Situation | Do this |
|---|---|
| Thousands of small tenants | One database, a tenant in each row, row-level security |
| A few large tenants with strict rules | A database for each one |
| The name of the tenant is in the body | Ignore it, or refuse if it differs from the login |
| Same answer for all tenants | A fixed text that a person has written, stored separately |
| Vector search | A namespace for each tenant |
| Provider must keep nothing | Check each model and each feature. Opus 5.6 needs an exception |
| Processing in the US only | `inference_geo="us"`, factor 1.1, and a limit in the workspace |
| Processing in another country | Regions of a cloud platform, or an own model |
| "Are we compliant?" | Describe each step. The legal team decides |
| A tenant leaves | Delete its files, its backups and its keys. Keep what the law requires |
| Suspected leak | Stop the spread, inform, find the cause, search for all cases, add a test |

### Commands

| Task | Command |
|---|---|
| Try all doors between two shops | `python leaks.py` |
| History of a ticket or a refund | `python audit.py ticket_911`, `python audit.py apr_...` |
| Has somebody changed the log? | `python audit.py check` |
| Cost of a month for each shop | `python spend.py 2026-12` |
| Work as the second shop | `TENANT=second_shop python approvals.py` |
| Login for the second shop | `python orders_auth.py add resolvedesk@second_shop orders:read` |
| Ask the app as a shop | `python shop.py ask "How much was ord_0001?"` |
| Row-level security in PostgreSQL | `psql -v ON_ERROR_STOP=1 -f rls.sql YOUR_EMPTY_TEST_DATABASE` |

## Project step: ResolveDesk for two shops {#project}

### Put the files together

1. Copy these files from `starter/` into your `resolvedesk` folder. They replace existing ones: `agent.py`, `app.py`, `approvals.py`, `attack.py`, `first_call.py`, `gateway.py`, `jobs.py`, `lab_server.py`, `mock_claude.py`, `order_tools.py`, `orders_api.py`, `orders_auth.py`, `refund_job.py`, `refund_tools.py`, `shop.py`, `show_trace.py`, `spend.py`, `tenants.py`, `token_client.py` and `worker.py`. The new `gateway.py` and `app.py` contain the solutions of the challenges of E1 and E2.
2. Copy the new files: `answers.py`, `audit.py`, `leaks.py`, `rls.sql` and `share.py`. Do not copy `repair.py`. The version in your project is newer.
3. Copy all files from `tests/` into `resolvedesk/tests_f3`.
4. Copy `cross_tenant.yml` to `.github/workflows/` in the repository, if you use GitHub. It expects `requirements.txt` and `leaks.py` in the main folder.
5. Some older tests describe an app with one shop. This program changes nine lines in eight files:

@@shell
python tests_f3/update_tests_e3.py tests_f3
python -m pytest -q
@@windows
python tests_f3/update_tests_e3.py tests_f3
python -m pytest -q
@@end

The expected last line is `1164 passed, 9 skipped`. With the challenge of this module, it is `1168 passed, 8 skipped`. The challenges of I4, I5, I6 and I7 add 9, 16, 6 and 9 more.

Your databases keep working. demo_shop keeps its old files, and second_shop gets new ones at the first start. The audit log begins empty. It cannot know what happened before.

What changed compared with the project after E2:

| Old | New | Why |
|---|---|---|
| `TENANT` chose the shop for the whole program | The key or the signature chooses, for each request | One app serves all shops |
| One webhook secret | One for each shop | The signature also says who has sent the ticket |
| One `jobs.db` | One file for each shop | The same IDs do not meet |
| The state of a refund was overwritten | Every step is also in the audit log | Evidence |
| Opus was a fallback for all | Not for a shop with zero retention | The contract |
| Log lines without a shop | `shop=` in the summary lines of app and worker | After a leak, you can search |

### Run it with all parts

You need the terminals from the project step of E1. Create two logins and one webhook secret for the second shop:

@@shell
python orders_auth.py add resolvedesk@second_shop orders:read
python orders_auth.py add resolvedesk-refunds@second_shop orders:read refunds:write
python shop.py secret
@@windows
python orders_auth.py add resolvedesk@second_shop orders:read
python orders_auth.py add resolvedesk-refunds@second_shop orders:read refunds:write
python shop.py secret
@@end

Add these settings to the terminals and start the app and the worker again:

| Terminal | New settings |
|---|---|
| App | `SECOND_SHOP_RESOLVEDESK_KEY=dev-key-2`, `SECOND_SHOP_WEBHOOK_SECRET`, and the login `resolvedesk@second_shop` as `SECOND_SHOP_ORDERS_CLIENT_ID` and `SECOND_SHOP_ORDERS_CLIENT_SECRET` |
| Worker | The login `resolvedesk-refunds@second_shop` in the same two settings |
| Shop | `SECOND_SHOP_RESOLVEDESK_KEY=dev-key-2` and `SECOND_SHOP_WEBHOOK_SECRET`, the same as for the app |

Now both shops ask the same question. The commands run in the terminal of the shop:

@@shell
python shop.py ask "How much was ord_0001?"
TENANT=second_shop python shop.py ask "How much was ord_0001?"
@@windows
python shop.py ask "How much was ord_0001?"
$env:TENANT="second_shop"; python shop.py ask "How much was ord_0001?"; Remove-Item Env:TENANT
@@end

```text title="Expected. The status can differ in an older database"
Order ord_0001 is shipped and cost INR 510.
Order ord_0001 is delivered and cost INR 7010.
```

Then both send a ticket with the same ID. Approve the refund of the second shop, with the ID that `approvals.py` shows:

@@shell
python shop.py send ticket_931 "Please refund INR 2,500 for ord_0201."
export TENANT=second_shop
python shop.py send ticket_931 "Please refund INR 1,500 for ord_0201."
python shop.py poll evt_ticket_931
python approvals.py
python approvals.py approve apr_...
python audit.py ticket_931
unset TENANT
python audit.py ticket_931
@@windows
python shop.py send ticket_931 "Please refund INR 2,500 for ord_0201."
$env:TENANT="second_shop"
python shop.py send ticket_931 "Please refund INR 1,500 for ord_0201."
python shop.py poll evt_ticket_931
python approvals.py
python approvals.py approve apr_...
python audit.py ticket_931
Remove-Item Env:TENANT
python audit.py ticket_931
@@end

The story of second_shop has five entries, from `ticket.accepted` to `refund.paid`. If the last one is missing, wait a second and look again. The story of demo_shop has three and ends with `refund.pending`. At last, the check and the bill:

@@shell
python audit.py check
python spend.py 2026-12
python leaks.py
@@windows
python audit.py check
python spend.py 2026-12
python leaks.py
@@end

`spend.py` needs the same folder as the app, because the ledger is in `spend.db`.

### Done when

@@checklist
python leaks.py reports 0 of 10 open doors, and it runs in CI after every push
Both shops ask for ord_0001 and get their own order
A request with the name of another shop in the body or in a header changes nothing
The job of another shop and a job that never existed give the same 404
python audit.py shows the full history of one refund, with the model, the prompt version and the person
An UPDATE on the audit log fails, and a change without the trigger is found by python audit.py check
One query shows the cost of each shop for a month
With Sonnet down, no request of second_shop reaches Opus
You have a table with each step of the data, its place and its time
python -m pytest -q passes inside resolvedesk
@@end

**Next:** E4 is about evals and release. You have changed prompts, models and rules many times. You will measure whether a change makes the answers better or worse before the customers notice it.
