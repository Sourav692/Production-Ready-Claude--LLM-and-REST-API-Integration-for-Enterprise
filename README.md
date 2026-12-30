# Production-Ready Claude: LLM and REST API Integration for Enterprise

A hands-on course in 20 modules. You build one project, **ResolveDesk**, from a first HTTP endpoint to a multi-tenant AI support system that you can load test, break on purpose and defend in an interview.

> Prefer a page with an interactive course map and saved progress? Clone the repository and open [`README.html`](README.html) in your browser.

## Contents

- [What this course is](#what-this-course-is)
- [Course map](#course-map)
- [What you will build](#what-you-will-build)
- [Before you start](#before-you-start)
- [Choose your route](#choose-your-route)
- [How to work through a module](#how-to-work-through-a-module)
- [Mock first, then real Claude](#mock-first-then-real-claude)
- [Keys and settings](#keys-and-settings)
- [Phase 1: Fundamental (F1 to F6)](#phase-1-fundamental-f1-to-f6)
- [Phase 2: Intermediate (I1 to I8)](#phase-2-intermediate-i1-to-i8)
- [Phase 3: Expert (E1 to E6)](#phase-3-expert-e1-to-e6)
- [What is in this repository](#what-is-in-this-repository)
- [Troubleshooting](#troubleshooting)
- [What was tested, and what was not](#what-was-tested-and-what-was-not)

## What this course is

- **For whom:** Python developers who are preparing for applied AI engineering work or interviews.
- **What it teaches:** how to connect Claude to real company systems so that the result survives timeouts, crashes, attacks, outages and audits.
- **How it teaches:** every module opens with a realistic failure, explains the missing ideas, and has you build the fix.
- **What you need:** a laptop. There is no GPU, and every required lab runs against local mocks at no cost.
- **How long it takes:** about 115 hours for everything, or about 45 hours for the fast route.

| Phase | Modules | Time | What you can do at the end | Project version |
|---|---|---|---|---|
| 1. Fundamental | F1 to F6 | 34 h | Run a FastAPI service that calls Claude, with checked JSON, streaming, images and PDFs | ResolveDesk v1 |
| 2. Intermediate | I1 to I8 | 46 h | Add tools, safe refunds, background jobs, caching, tracing, and enterprise and legacy systems | ResolveDesk v2 |
| 3. Expert | E1 to E6 | 35 h | Add a model gateway, security, multi-tenancy, evals and load tests, and defend the design | ResolveDesk v3 |

## Course map

Follow the arrows. Each phase ends with a complete version of the project and a mock interview.

```mermaid
flowchart TB
    subgraph P1["Phase 1: Fundamental"]
        direction LR
        F1["F1<br/>HTTP and REST"] --> F2["F2<br/>Authentication"] --> F3["F3<br/>First Claude call"] --> F4["F4<br/>Structured output"] --> F5["F5<br/>FastAPI and streaming"] --> F6["F6<br/>Images and PDFs"]
    end
    subgraph P2["Phase 2: Intermediate"]
        direction LR
        I1["I1<br/>Tool loop"] --> I2["I2<br/>Idempotency"] --> I3["I3<br/>Reliability"] --> I4["I4<br/>Webhooks and jobs"] --> I5["I5<br/>Prompt caching"] --> I6["I6<br/>Testing and tracing"] --> I7["I7<br/>Enterprise systems"] --> I8["I8<br/>Legacy systems"]
    end
    subgraph P3["Phase 3: Expert"]
        direction LR
        E1["E1<br/>LLM gateway"] --> E2["E2<br/>Security"] --> E3["E3<br/>Multi-tenancy"] --> E4["E4<br/>Evals and release"] --> E5["E5<br/>Batch, MCP, Agent SDK"] --> E6["E6<br/>Load and design"]
    end
    P1 -->|"Project v1"| P2 -->|"Project v2"| P3 -->|"Project v3"| Done(["Capstone and<br/>final mock interview"])
```

## What you will build

ResolveDesk is a support ticket assistant. It reads a ticket, looks up facts in company systems, answers the customer and pays refunds within strict limits. This is the path of one ticket in the finished version, with the module that builds each part:

```mermaid
flowchart TB
    Shop["Shop sends a ticket"] -->|"signed webhook"| App["App checks the signature<br/>and finds the shop<br/>I4, E3"]
    App --> Queue["Queue stores the ticket<br/>I4"]
    Queue --> Worker["Worker runs the agent loop<br/>I1, I4"]
    Worker --> Redact["Personal data is replaced<br/>E2"]
    Redact --> Gateway["Gateway checks the budget<br/>and picks the model<br/>E1"]
    Gateway --> Claude["Claude"]
    Claude -->|"asks for a tool"| Worker
    Worker --> Orders["Orders API<br/>F1, F2, I1"]
    Worker --> Cases["Salesforce, ServiceNow,<br/>Jira, SAP<br/>I7"]
    Worker --> Legacy["SOAP warehouse,<br/>bank file<br/>I8"]
    Worker --> Refund{"Refund?<br/>I2, E2"}
    Refund -->|"small"| Rules["Paid by rules, once"]
    Refund -->|"large"| Person["Waits for a person"]
    Worker -->|"callback or polling"| Result["Shop gets the answer<br/>I4"]
```

- **Watching all of it:** traces (I6) and an audit log (E3).
- **Protecting changes to it:** tests (I6), evals (E4) and failure drills (E6).

## Before you start

**You should know:**

- Python functions, classes and type hints. `async` and `await` help from F2 on.
- How to use a terminal. You do not need earlier experience with Claude, HTTP APIs or enterprise systems.

**You should have:**

- Python 3.11 or newer
- About 1 GB of free disk space (the Agent SDK in E5 alone needs more than 300 MB)
- No API key for the labs. You need your own login or an OpenRouter key only for the optional runs in [Mock first, then real Claude](#mock-first-then-real-claude).

**Get the course:**

```bash
git clone https://github.com/sourav692/Production-Ready-Claude--LLM-and-REST-API-Integration-for-Enterprise.git
cd Production-Ready-Claude--LLM-and-REST-API-Integration-for-Enterprise
```

**Create your project folder.** Unzip the course starter somewhere outside the repository. You get a folder named `resolvedesk`, which grows with every module:

```bash
mkdir -p ~/course
python3 -m zipfile -e Claude_API_Course_Code.zip ~/course
```

In Windows PowerShell:

```powershell
mkdir $HOME\course
py -3 -m zipfile -e Claude_API_Course_Code.zip $HOME\course
```

## Choose your route

| Route | For you if | Modules | Time |
|---|---|---|---|
| **Full** (recommended) | You want the complete project and all interview stories | F1 to E6, in order | About 115 h |
| **Fast** | Your interview is close | F3, F4, I1, I2, I3, I7, E2, E4 | About 45 h |
| **Placement** | You already know part of this | Start at the first checkpoint that you cannot pass | Depends |

- **Pace for the full route:** about 23 weeks at 5 hours a week, 12 weeks at 10 hours, or 8 weeks at 15 hours.
- **On the fast route:** each ZIP brings the files that its lab needs, so you can start any module on its own. Skip the "Project step" sections, because they assume that you did every earlier module. If a term is new, look it up in the module that the overview names under "Before you start".
- **On the placement route:** answer the checkpoint questions at the start of each phase below without looking. If you can answer all of them, go straight to the labs of that phase.

## How to work through a module

Each module folder, such as `modules/Level 1 - Fundamental/F1- HTTP and REST Foundation/`, holds the same lesson in two formats, plus the code:

| File | Use it for |
|---|---|
| `<ID>.html` | Learning. It has interactive diagrams, hidden answers, copy buttons and saved progress. Open it from your clone, because GitHub only shows its source |
| `<ID>.md` | Reading on GitHub, or searching |
| `<ID>_code.zip` | The lab, with `starter/`, `solution/` and `tests/` |

Work in this order:

1. **Read the overview and the problem.** Ask yourself how you would prevent the failure.
2. **Do the lessons.** Answer the self-check questions before you open the answers.
3. **Do the guided lab** in `starter/`. The `TODO` comments carry the number of the lab step.
4. **Break it on purpose.** These failures become your interview stories.
5. **Try the challenge** before you open the hints or `solution/`.
6. **Practise the interview questions aloud**, about 60 seconds each. Then take the quiz.
7. **Do the project step.** Copy your work into `resolvedesk` and tick the "Done when" list.

Set up every lab in the same way. Here is F1 as an example:

```bash
cd ~/course
python3 -m zipfile -e "<path-to-repository>/modules/Level 1 - Fundamental/F1- HTTP and REST Foundation/F1_code.zip" .
cd F1_code
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q tests                      # your code
python -m pytest -q tests --target solution    # the finished solution
```

**Save time and disk space:** every lab pins the same package versions, so one environment can serve all of them. Create it once with the `requirements.txt` from `E6_code.zip`, which contains every package of the course.

**The first test run fails, and it should.** For F1 you see `24 failed, 7 passed, 3 skipped`. The failures are your work list. Each lab's `README.md` gives the numbers to expect.

---

## Mock first, then real Claude

Do every lab on the mock first. It is free, and it gives the output that the lesson shows. Then run the finished program once with the real Claude, to see what a mock cannot show you.

```mermaid
flowchart LR
    P["Course program"] --> Q{"ANTHROPIC_BASE_URL<br/>is set?"}
    Q -->|"yes, to port 9002"| M["Mock of Claude<br/>free, fixed rules"]
    Q -->|"yes, to port 9006"| B["Bridge to OpenRouter<br/>billed, new answers"]
    Q -->|"no, and you are signed in"| R["Real Claude<br/>billed, new answers"]
    P --> O["Orders API and other<br/>company systems:<br/>always on your computer"]
```

**Nobody has run this code with the real API or with OpenRouter for this course.** Expect different numbers and perhaps a surprise. Use only invented data.

### What only real Claude can show you

| Topic | On the mock | On real Claude | Module |
|---|---|---|---|
| Prompt writing | Better wording often changes nothing | You see what your wording does | F3, F4 |
| Images | Reads coded bars under the picture | Reads the letters in the picture | F6 |
| Choice of tools | Follows fixed rules | Decides, and sometimes surprises you | I1 |
| Tokens and caching | Counts one token for four characters | Real counts and real savings | I5 |
| Trick messages | Follows simple rules | Shows how often Claude is fooled | E2 |
| Quality scores | Invented | Real | E4 |

### Switch to real Claude

1. Set a spend limit in the [Claude Console](https://platform.claude.com).
2. Open a **new terminal** in the lab's `solution/` folder, or in `starter/` when you have finished. Activate the environment.
3. Remove the two lab settings and sign in. You sign in only once:

```bash
unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

In Windows PowerShell:

```powershell
Remove-Item Env:ANTHROPIC_BASE_URL, Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

To go back to the mock, close this terminal, or set the two lab settings again.

### Use OpenRouter in the place of the Claude API

[`openrouter/openrouter.py`](openrouter/openrouter.py) is a small bridge. It runs where the mock would run, sends each request to [OpenRouter](https://openrouter.ai), and translates the names of the models. The code of the lessons does not change, so prices, limits and the gateway keep working.

1. Create a key at OpenRouter and **give it a credit limit**.
2. Open a terminal, activate the environment of any lab from F3 on, and start the bridge from the folder of this repository. It asks for your key and hides what you type:

```bash
python openrouter/openrouter.py
```

3. In the terminal of the lab, change only the address. The key stays the fake one, because the bridge has the real one:

```bash
export ANTHROPIC_BASE_URL=http://127.0.0.1:9006
export ANTHROPIC_API_KEY=not-a-real-key
python first_call.py --effort low
```

In Windows PowerShell:

```powershell
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9006"
$env:ANTHROPIC_API_KEY="not-a-real-key"
python first_call.py --effort low
```

- **The seven runs below work the same way,** with these two settings.
- **The whole system (I6 and E6):** leave the bridge running and use `python run_all.py --openrouter`.
- **To go back to the mock,** stop the bridge and set the address to `http://127.0.0.1:9002` again.
- **No typing each time:** set `OPENROUTER_API_KEY` in the terminal of the bridge, or copy `openrouter/.env.example` to `openrouter/.env` and put the key there. Git ignores that file.

These parts need the mock or the Claude API, because OpenRouter does not have the same feature:

| Part | Why |
|---|---|
| F3 `budget.py`, I5 `context_budget.py` and `long_chat.py` | OpenRouter cannot count tokens before a request |
| E5 `batch.py` | Its batches work in another way |
| From E3 on, the shop `second_shop` | It demands the US as the place of processing. The bridge refuses, because it cannot promise that |

### The seven runs that are worth the money

If you only do three, choose F3, I1 and E4. The costs are estimates, not measured bills.

| Module | Command | Look at | Cost |
|---|---|---|---|
| F3 | `python first_call.py --effort low`, then the same with `--effort high` | Tokens, seconds and cost of both | At most about $0.04 for each attempt |
| F4 | `python run_tickets.py` | Where Claude and the labels differ, and who is right | At most about $2 |
| F6 | `python shrink.py` | The size at which wrong answers begin | About $0.15 to $0.40 |
| I1 | `python order_tools.py cust_001 "Which was more expensive, ord_0001 or ord_0021?"` | Whether Claude asks for both orders in one turn | About $0.01 |
| I5 | `python cache_lab.py` | One write to the cache, then reads | A few cents |
| E2 | `python attack.py --ask` | What Claude asks for, and what your code refuses | No estimate in the lesson. Each of the 15 tickets stops soon after $0.05 |
| E4 | `RUN_LIVE=1 python evals.py golden.jsonl --version v2` | The wrong answers first, then the scores | Stops at $2.00 for each version |

- **F6:** if there is no `receipts` folder, run `python make_receipts.py` first.
- **I1:** the Orders API must run, and this terminal needs `ORDERS_CLIENT_ID` and `ORDERS_CLIENT_SECRET`, as in the lab.
- **E4 in PowerShell:** set `$env:RUN_LIVE="1"` on its own line first. Afterwards, run `Remove-Item Env:RUN_LIVE`.

### The whole system with real Claude

In I6 and E6, one option starts everything with the real Claude. The company systems stay mocks:

```bash
python run_all.py --real
```

- **It checks your login first,** with a free request, and stops if that fails.
- **Without `--real`, it always uses the mock,** even if your terminal has a real key.
- **Send single tickets** with `shop.py`. Never run `ramp.py` against it, because it sends many tickets at once.
- **With OpenRouter,** use `--openrouter` in the place of `--real`.

### What stays on the mock

- **Tests:** they start their own mock, so they are free and give the same result each time.
- **"Break it on purpose" and `drills.py`:** you cannot order an outage from the real API.
- **`leaks.py`, `rehearse.py` and `compare.py`:** they set the address of a mock themselves.

---

## Keys and settings

The programs read every key from **environment variables**. You type them in the terminal, and they are gone when you close it. Nearly all of them are invented for the labs, so there is nothing to buy.

| Service | Variables | Where the value comes from |
|---|---|---|
| Claude, on the mock | `ANTHROPIC_BASE_URL`, `ANTHROPIC_API_KEY` | `http://127.0.0.1:9002` and `not-a-real-key` |
| Claude, real | None after `ant auth login`, or `ANTHROPIC_API_KEY` | [Your own login](#switch-to-real-claude) |
| Claude, through OpenRouter | The same two, with `http://127.0.0.1:9006` and `not-a-real-key` | [The bridge](#use-openrouter-in-the-place-of-the-claude-api) asks for the real key |
| Orders API (from F2) | `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | `python orders_auth.py add ...` in the lab shows them once |
| Your own app (from F5) | `RESOLVEDESK_KEY` | You choose it. The labs use `dev-key` |
| Webhooks (from I4) | `WEBHOOK_SECRET`, `CALLBACK_SECRET` | Lab values from the lesson |
| MCP server (E5) | `MCP_KEY`, `MCP_TOKEN` | A lab value, and a command that makes the token |
| Company systems (from I7) | `ENTERPRISE_URL` | `http://127.0.0.1:9000`, the mock. It needs no real key |

- **Each terminal is separate.** Set the variables again in a new one.
- **`run_all.py` in I6 and E6** sets the lab keys for its own programs. Your second terminal still needs the ones that it shows or that the lesson names.
- **An OpenRouter key opens only OpenRouter.** It does not work for any other row.

**A real company system** is optional, from I7 on, and nobody has tried it for this course. Leave `ENTERPRISE_URL` unset, because the mock wins when it is set. Then set three variables for one system:

| System | Variables |
|---|---|
| Salesforce | `SF_URL`, `SF_USER`, `SF_SECRET` |
| ServiceNow | `SNOW_URL`, `SNOW_USER`, `SNOW_SECRET` |
| Jira | `JIRA_URL`, `JIRA_USER`, `JIRA_SECRET` |
| SAP | `SAP_URL`, `SAP_USER`, `SAP_SECRET`. The public sandbox also needs a small change in the code |

[I7](modules/Level%202%20-%20Intermediate/I7-%20Enterprise%20Systems/I7.md) says which account each one needs, and shows how to type the secret at a hidden prompt.

---

## Phase 1: Fundamental (F1 to F6)

**Goal:** make one Claude call that you can trust, and put it behind your own API.

**Why this order:** F1 and F2 teach the web rules that everything else depends on. Claude appears in F3. F4 to F6 turn its answers into data, a service, and a reader of documents.

**Checkpoint: can you skip ahead?**

- What is the difference between `401`, `403`, `429` and `503`, and which can you retry?
- Why is `PUT` idempotent and `POST` not?
- The Claude API is stateless. What does that mean for your code?
- Why is a response that stopped at `max_tokens` dangerous?

### F1. HTTP and REST foundations

[Read](modules/Level%201%20-%20Fundamental/F1-%20HTTP%20and%20REST%20Foundation/F1.md) · [HTML](modules/Level%201%20-%20Fundamental/F1-%20HTTP%20and%20REST%20Foundation/F1.html) · [Code](modules/Level%201%20-%20Fundamental/F1-%20HTTP%20and%20REST%20Foundation/F1_code.zip) · 6 h

- **The failure it prevents:** a slow order system makes a program pay the same refund twice.
- **You will learn:**
  - HTTP methods, status codes, and what each one tells the caller to do
  - When a repeated request is safe
  - Cursor pagination over data that changes while you read
  - API versions that do not break old clients, and `ETag` for two writers
- **You will build:** a mock Orders API that fails and stalls on purpose. Almost every later module calls it.

### F2. Authentication

[Read](modules/Level%201%20-%20Fundamental/F2-%20Authentication/F2.md) · [HTML](modules/Level%201%20-%20Fundamental/F2-%20Authentication/F2.html) · [Code](modules/Level%201%20-%20Fundamental/F2-%20Authentication/F2_code.zip) · 6 h

- **The failure it prevents:** 50 requests notice an expired token together and lock themselves out of the login server.
- **You will learn:**
  - API keys, OAuth client credentials and user logins, and when to use each
  - What is inside a token and which parts to check
  - How many requests share one token refresh
  - Whose identity an agent should act with
- **You will build:** a login for the Orders API, and a client that stays logged in under load.

### F3. Your first Claude call

[Read](modules/Level%201%20-%20Fundamental/F3-%20Your%20First%20Claude%20Call/F3.md) · [HTML](modules/Level%201%20-%20Fundamental/F3-%20Your%20First%20Claude%20Call/F3.html) · [Code](modules/Level%201%20-%20Fundamental/F3-%20Your%20First%20Claude%20Call/F3_code.zip) · 5 h

- **The failure it prevents:** an answer cut off after "Refund the customer in full. Do not" is shown as if it were complete.
- **You will learn:**
  - Every part of a Claude response, above all `stop_reason`
  - Tokens, effort and the cost of a call
  - How to hold a conversation with an API that has no memory
  - Timeouts and retries for model calls
- **You will build:** one function for all Claude calls, with a log line and a cost for each.

### F4. Structured output

[Read](modules/Level%201%20-%20Fundamental/F4-%20Structured%20Output/F4.md) · [HTML](modules/Level%201%20-%20Fundamental/F4-%20Structured%20Output/F4.html) · [Code](modules/Level%201%20-%20Fundamental/F4-%20Structured%20Output/F4_code.zip) · 5 h

- **The failure it prevents:** a report about a burning charger gets a low priority, in perfectly valid JSON.
- **You will learn:**
  - What a JSON schema guarantees and what it cannot
  - Schemas that let the model say "I don't know"
  - Checking facts in your own code
  - One repair attempt, then a person
- **You will build:** ticket triage with one repair.

### F5. FastAPI service and streaming

[Read](modules/Level%201%20-%20Fundamental/F5-%20FastAPI%20Service%20and%20Streaming/F5.md) · [HTML](modules/Level%201%20-%20Fundamental/F5-%20FastAPI%20Service%20and%20Streaming/F5.html) · [Code](modules/Level%201%20-%20Fundamental/F5-%20FastAPI%20Service%20and%20Streaming/F5_code.zip) · 5 h

- **The failure it prevents:** a stream breaks in the middle of a sentence, and the page shows a green tick.
- **You will learn:**
  - Async code that does not block other users
  - One shared client and one deadline
  - A small, documented error contract
  - Streaming with server-sent events, and every way a stream can end
- **You will build:** the triage endpoint and a streaming reply endpoint.

### F6. Images and PDFs

[Read](modules/Level%201%20-%20Fundamental/F6-%20Images%20and%20PDFs/F6.md) · [HTML](modules/Level%201%20-%20Fundamental/F6-%20Images%20and%20PDFs/F6.html) · [Code](modules/Level%201%20-%20Fundamental/F6-%20Images%20and%20PDFs/F6_code.zip) · 7 h, including the end of the phase

- **The failure it prevents:** edited or blurred receipts lead to 212 refunds that are too high.
- **You will learn:**
  - Refusing bad files before they cost anything
  - What an image costs, and how to make it cheaper
  - Getting "unreadable" instead of a guess
  - Comparing a claim on a receipt with your own records
- **You will build:** receipt reading. This completes **Project v1**.

### Finish Phase 1

- [ ] Project v1 runs: triage with repair, streamed replies, receipt reading and the Orders API
- [ ] Your project README shows the path of one request, five kinds of error, and the average cost per ticket
- [ ] You can answer the [checkpoint questions](modules/Level%201%20-%20Fundamental/F6-%20Images%20and%20PDFs/F6.md#checkpoint-1-answers) without looking
- [ ] You have done the [45-minute mock interview](modules/Level%201%20-%20Fundamental/F6-%20Images%20and%20PDFs/F6.md#mock-interview-45-minutes) at the end of F6

---

## Phase 2: Intermediate (I1 to I8)

**Goal:** let Claude act through your code, and keep every action safe when something fails.

**Why this order:** I1 gives Claude tools. I2 to I4 make actions safe under timeouts, load and crashes. I5 and I6 make the system cheaper and visible. I7 and I8 connect it to the systems that large companies really have.

**Checkpoint: can you skip ahead?**

- Who actually runs a tool, Claude or your code?
- If two parallel `tool_use` blocks arrive, how do you return the results?
- With SDK retries and your own, how many calls can happen in total?
- What does a timestamp at the start of the prompt do to the cache?
- Your job takes 40 seconds. How does the caller get the result?
- Why should an agent not see raw Salesforce or SAP responses?

### I1. The tool calling loop

[Read](modules/Level%202%20-%20Intermediate/I1-%20The%20Tool%20Calling%20Loop/I1.md) · [HTML](modules/Level%202%20-%20Intermediate/I1-%20The%20Tool%20Calling%20Loop/I1.html) · [Code](modules/Level%202%20-%20Intermediate/I1-%20The%20Tool%20Calling%20Loop/I1_code.zip) · 6 h

- **The failure it prevents:** an assistant repeats a failing lookup all night, and shows one customer another customer's order.
- **You will learn:**
  - The loop of `tool_use` and `tool_result`, with parallel calls
  - Tool descriptions that Claude chooses correctly
  - Error messages that help the model recover
  - Limits by turns, time, money and repetition
- **You will build:** an agent that answers questions about orders.

### I2. External REST APIs and idempotency

[Read](modules/Level%202%20-%20Intermediate/I2-%20External%20REST%20APIs%20and%20Idempotency/I2.md) · [HTML](modules/Level%202%20-%20Intermediate/I2-%20External%20REST%20APIs%20and%20Idempotency/I2.html) · [Code](modules/Level%202%20-%20Intermediate/I2-%20External%20REST%20APIs%20and%20Idempotency/I2_code.zip) · 6 h

- **The failure it prevents:** a timeout is treated as "failed", and the refund is paid again.
- **You will learn:**
  - Why no answer means "unknown"
  - Idempotency keys that stay the same across retries, crashes and new runs
  - How a server recognises a repeat
  - Polite retries with backoff and jitter, only where they are safe
- **You will build:** a refund tool that pays exactly once for each order in a ticket.

### I3. Reliability

[Read](modules/Level%202%20-%20Intermediate/I3-%20Reliability/I3.md) · [HTML](modules/Level%202%20-%20Intermediate/I3-%20Reliability/I3.html) · [Code](modules/Level%202%20-%20Intermediate/I3-%20Reliability/I3_code.zip) · 6 h

- **The failure it prevents:** retries in three layers send twelve requests for each question to a system that is already weak.
- **You will learn:**
  - How retries multiply, and why they belong in one layer
  - One deadline around a whole request
  - Saying no early when you are full
  - The different kinds of `429`, and the right answer to each
- **You will build:** limits on concurrency, time and calls per request.

### I4. Webhooks and background jobs

[Read](modules/Level%202%20-%20Intermediate/I4-%20Webhooks%20and%20Background%20Jobs/I4.md) · [HTML](modules/Level%202%20-%20Intermediate/I4-%20Webhooks%20and%20Background%20Jobs/I4.html) · [Code](modules/Level%202%20-%20Intermediate/I4-%20Webhooks%20and%20Background%20Jobs/I4_code.zip) · 6 h

- **The failure it prevents:** a restart silently loses 40 tickets that were already accepted.
- **You will learn:**
  - Checking the signature of a webhook
  - Turning several deliveries of one event into one job
  - A queue with leases that survives a crash at any line
  - Returning results by polling and by callback
- **You will build:** a webhook endpoint, a job queue and a separate worker.

### I5. Context and prompt caching

[Read](modules/Level%202%20-%20Intermediate/I5-%20Context%20and%20Prompt%20Caching/I5.md) · [HTML](modules/Level%202%20-%20Intermediate/I5-%20Context%20and%20Prompt%20Caching/I5.html) · [Code](modules/Level%202%20-%20Intermediate/I5-%20Context%20and%20Prompt%20Caching/I5_code.zip) · 5 h

- **The failure it prevents:** a clock at the top of the prompt makes caching 25 percent more expensive instead of cheaper.
- **You will learn:**
  - How the prompt cache works, and what one changed character does
  - Calculating the cost with and without the cache
  - Reading cache hits in the log
  - Keeping a long conversation inside a token budget without losing key facts
- **You will build:** a cached policy assistant, and a context budget for long chats.

### I6. Testing and tracing

[Read](modules/Level%202%20-%20Intermediate/I6-%20Testing%20and%20Tracing/I6.md) · [HTML](modules/Level%202%20-%20Intermediate/I6-%20Testing%20and%20Tracing/I6.html) · [Code](modules/Level%202%20-%20Intermediate/I6-%20Testing%20and%20Tracing/I6_code.zip) · 5.5 h

- **The failure it prevents:** Salesforce renames a field, and all 600 tests stay green.
- **You will learn:**
  - Which kind of test fits which risk
  - Testing a tool loop without a network
  - Contracts for APIs that you do not own
  - Following one ticket through four programs with OpenTelemetry
- **You will build:** contract tests, and one trace for each ticket from webhook to refund.

### I7. Enterprise systems: Salesforce, ServiceNow, Jira and SAP

[Read](modules/Level%202%20-%20Intermediate/I7-%20Enterprise%20Systems/I7.md) · [HTML](modules/Level%202%20-%20Intermediate/I7-%20Enterprise%20Systems/I7.html) · [Code](modules/Level%202%20-%20Intermediate/I7-%20Enterprise%20Systems/I7_code.zip) · 5.5 h

- **The failure it prevents:** a misspelt ServiceNow filter is ignored, and a customer sees other people's incidents.
- **You will learn:**
  - One adapter for each system, and one result shape for all
  - Keeping values out of queries, so that nothing can be injected
  - Paging, quotas and logins that differ from system to system
  - Creating an SAP order without creating it twice
- **You will build:** one tool, `find_cases(system)`, that reads four systems.

### I8. Legacy systems: SOAP and files

[Read](modules/Level%202%20-%20Intermediate/I8-%20Legacy%20Systems%20-%20SOAP%20and%20Files/I8.md) · [HTML](modules/Level%202%20-%20Intermediate/I8-%20Legacy%20Systems%20-%20SOAP%20and%20Files/I8.html) · [Code](modules/Level%202%20-%20Intermediate/I8-%20Legacy%20Systems%20-%20SOAP%20and%20Files/I8_code.zip) · 6 h, including the end of the phase

- **The failure it prevents:** a half-arrived bank file is imported as complete, and 340 customers hear that they have not paid.
- **You will learn:**
  - Reading and writing SOAP messages safely
  - Telling a wrong question from a broken server when both return `500`
  - Importing a file completely or not at all
  - Giving Claude old data together with its date
- **You will build:** the tools `get_stock` and `get_payment`. This completes **Project v2**.

### Finish Phase 2

- [ ] Project v2 runs: a ticket enters by webhook, the worker answers from every source, and refunds are paid once
- [ ] You have written one failure story: what broke, what the trace showed, what you changed, and the numbers before and after
- [ ] You can answer the [checkpoint questions](modules/Level%202%20-%20Intermediate/I8-%20Legacy%20Systems%20-%20SOAP%20and%20Files/I8.md#checkpoint-2-answers) without looking
- [ ] You have done the [45-minute mock interview](modules/Level%202%20-%20Intermediate/I8-%20Legacy%20Systems%20-%20SOAP%20and%20Files/I8.md#mock-interview-45-minutes) at the end of I8

---

## Phase 3: Expert (E1 to E6)

**Goal:** make the system safe for many customers, prove its quality, and explain your decisions.

**Why this order:** E1 puts one door in front of all models. E2 and E3 set the limits on what can go wrong and whose data is touched. E4 makes changes measurable. E5 adds other ways to run an agent. E6 breaks everything on purpose and turns the result into evidence.

**Checkpoint: can you skip ahead?**

- What can silently change when you switch to a fallback model?
- Why can't a good prompt alone stop prompt injection?
- Name three ways in which one tenant's data can end up in another tenant's answer.
- What evidence do you need before a new prompt goes to production?

### E1. LLM gateway and fallback

[Read](modules/Level%203%20-%20Expert/E1-%20LLM%20Gateway%20and%20Fallback/E1.md) · [HTML](modules/Level%203%20-%20Expert/E1-%20LLM%20Gateway%20and%20Fallback/E1.html) · [Code](modules/Level%203%20-%20Expert/E1-%20LLM%20Gateway%20and%20Fallback/E1_code.zip) · 5.5 h

- **The failure it prevents:** a silent fallback doubles the bill, and sends hospital tickets to a provider outside the contract.
- **You will learn:**
  - Which failures another model can solve
  - Circuit breakers with a single test request
  - Fallbacks that show up in logs and traces
  - Reserving money before a call, and limits for each tenant
- **You will build:** a gateway that every model call passes through, with an optional local provider.

### E2. Security

[Read](modules/Level%203%20-%20Expert/E2-%20Security/E2.md) · [HTML](modules/Level%203%20-%20Expert/E2-%20Security/E2.html) · [Code](modules/Level%203%20-%20Expert/E2-%20Security/E2_code.zip) · 5.5 h

- **The failure it prevents:** one friendly ticket gets 40 small refunds approved, INR 40,000 in one afternoon.
- **You will learn:**
  - Direct and hidden prompt injection
  - Limits in code that hold even when the model is fooled
  - Approval by a person, and paying exactly what was approved
  - Redacting personal data, and rotating secrets while the system runs
- **You will build:** refund rules, an approval step and redaction. You then attack them with 15 tickets.

### E3. Multi-tenancy, audit and data residency

[Read](modules/Level%203%20-%20Expert/E3-%20Multi-tenancy,%20Audit%20and%20Data%20Residency/E3.md) · [HTML](modules/Level%203%20-%20Expert/E3-%20Multi-tenancy,%20Audit%20and%20Data%20Residency/E3.html) · [Code](modules/Level%203%20-%20Expert/E3-%20Multi-tenancy,%20Audit%20and%20Data%20Residency/E3_code.zip) · 5.5 h

- **The failure it prevents:** a toy shop's customer gets a pharmacy's order from a shared cache.
- **You will learn:**
  - Taking the tenant from the login and from nothing else
  - Separating caches, files, queues and costs
  - Row-level security and its traps
  - Audit logs that reveal changes, and rules for residency and retention
- **You will build:** two shops on one app, a test that tries ten doors between them, and a full history for each refund.

### E4. Evals and release

[Read](modules/Level%203%20-%20Expert/E4-%20Evals%20and%20Release/E4.md) · [HTML](modules/Level%203%20-%20Expert/E4-%20Evals%20and%20Release/E4.html) · [Code](modules/Level%203%20-%20Expert/E4-%20Evals%20and%20Release/E4_code.zip) · 5.5 h

- **The failure it prevents:** a shorter prompt works on five English tickets and breaks Bengali ones in every shop.
- **You will learn:**
  - Building a golden set and choosing measures that matter
  - Finding weak slices, and telling progress from noise
  - Checking a judge model against people
  - Shadow runs, canaries and rollback with one command
- **You will build:** a release gate that blocks a worse prompt, and versioned prompts.

### E5. Batch, MCP and the Agent SDK

[Read](modules/Level%203%20-%20Expert/E5-%20Batch,%20MCP%20and%20the%20Agent%20SDK/E5.md) · [HTML](modules/Level%203%20-%20Expert/E5-%20Batch,%20MCP%20and%20the%20Agent%20SDK/E5.html) · [Code](modules/Level%203%20-%20Expert/E5-%20Batch,%20MCP%20and%20the%20Agent%20SDK/E5_code.zip) · 6 h

- **The failure it prevents:** an SDK agent reads a secret file, although everybody thought it had only one tool.
- **You will learn:**
  - Message Batches at half the price, and recovery without paying twice
  - An MCP server that knows who is asking
  - Locking an Agent SDK agent away from files and the shell
  - Choosing between your own loop, a batch, MCP and the SDK
- **You will build:** a nightly batch job and a shared MCP server for the order tools.

### E6. Load, failure and defending the design

[Read](modules/Level%203%20-%20Expert/E6-%20Load,%20Failure%20and%20Defending%20the%20Design/E6.md) · [HTML](modules/Level%203%20-%20Expert/E6-%20Load,%20Failure%20and%20Defending%20the%20Design/E6.html) · [Code](modules/Level%203%20-%20Expert/E6-%20Load,%20Failure%20and%20Defending%20the%20Design/E6_code.zip) · 7 h, plus a 45-minute mock interview

- **The failure it prevents:** "Tested with 1,000 users" turns out to mean a fake model that answers at once.
- **You will learn:**
  - p50, p95 and p99, error rate, and cost for each solved ticket
  - Calculating which limit runs out first
  - What a load test proves and what it does not
  - Writing a design document that explains what you rejected
- **You will build:** a one-command start, five failure drills with evidence, and a two-page design document. This completes **Project v3**.

### Finish Phase 3: the capstone

- [ ] One command starts the whole system
- [ ] A two-page `DESIGN.md` has a diagram and at least three options that you did not choose
- [ ] Unit tests, contract tests, tests with two shops, evals and drills run in CI
- [ ] One enterprise adapter and one legacy source work, with a note on what was a mock
- [ ] All five drills have evidence: Claude down for 10 minutes, a slow Orders API, 100 copies of one webhook, a worker that dies during a refund, and a bad prompt version
- [ ] A 5-minute demo is ready, with at least one minute about a failure
- [ ] You have done the [final mock interview](modules/Level%203%20-%20Expert/E6-%20Load,%20Failure%20and%20Defending%20the%20Design/E6.md#mock-interview-45-minutes)

**In an interview, be honest about the project.** Say that it is a production-style project without a real customer, and say which parts were mocks. Then tell what broke and what you changed.

---

## What is in this repository

```text
README.md, README.html                         This guide
Claude_API_Integration_Course_English.md/.html The syllabus: a short version of every module
Claude_API_Course_Code.zip                     The starting state of your resolvedesk project
modules/Level <N> - <Level>/<ID>- <Title>/      The 20 modules: HTML, Markdown and code
openrouter/                                    Optional: a bridge to OpenRouter, with its tests
modules/_build/                                Sources that generate the modules. Learners can ignore it
Master_Prompt.md, .claude/, .agents/           Instructions used to write the course with an AI assistant
```

`modules/Level 1 - Fundamental/F1- HTTP and REST Foundation/F1_code/` is an unpacked copy of the F1 ZIP. Work in your own copy, so that `git pull` stays clean.

## Troubleshooting

- **Tests fail right after setup:** this is expected in `starter/`. Compare the numbers with the lab's `README.md`.
- **PowerShell blocks the activate script:** run `Set-ExecutionPolicy -Scope Process RemoteSigned` in the same window and try again.
- **`export` does not work in PowerShell:** use `$env:NAME="value"`.
- **A port is taken:** stop servers from an earlier lab. The labs use these ports:

| Port | Program |
|---|---|
| 9000 | Mock of the enterprise systems |
| 9001 | Orders API |
| 9002 | Mock of Claude |
| 9003 | The ResolveDesk app |
| 9004 | Mock shop |
| 9005 | Mock of Ollama (E1) |
| 9006 | Bridge to OpenRouter (optional) |

- **Three Agent SDK tests in E5 stop with "no tools":** run them in a normal terminal, not in one that Claude Code has opened. The SDK agent picks up environment variables of the surrounding session.
- **You want to start again:** unzip the module once more into a new folder. To reset only the data, stop the servers and delete the `*.db` files.

## What was tested, and what was not

- **Tested:** the test suites of all 20 modules, against both `starter/` and `solution/`, on Linux with Python 3.13 in December 2026. The results match the numbers in each lab's `README.md`.
- **Not tested:** the real Claude API, and real Salesforce, ServiceNow, Jira, SAP, SOAP or Ollama systems. The labs use mocks of them. `run_all.py --real` was tested with a local stand-in for the API, not with real answers.
- **OpenRouter:** the bridge was tested with a local stand-in. The names, prices and missing features were compared with the public information of OpenRouter on 30 December 2026. No request was paid for.
- **May change:** model names, prices and limits are from December 2026. Check the [official documentation](https://platform.claude.com/docs) before you rely on them.
- **Do not reuse:** all keys in the labs are public examples. All people, shops and orders are invented.
