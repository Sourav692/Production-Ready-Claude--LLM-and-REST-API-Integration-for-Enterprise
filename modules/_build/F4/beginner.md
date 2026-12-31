Turn a customer message into a checked support record.

## Start here {#overview}

A customer writes, "The charger from order ord_0007 got so hot that it burned the table." ResolveDesk, our sample support app, puts the ticket at the back of the queue. Claude filled in every box on the form. It chose urgency `4`, the lowest level.

This module follows a ticket from the customer's words to the support queue. You'll give Claude a form, check what it fills in, and decide when to hand the ticket to a person. Sorting tickets by type and urgency is called **triage**.

```mermaid
flowchart TD
  A["Customer writes a support ticket"] --> B["Claude fills in a form"]
  B --> C["ResolveDesk checks the reply"]
  C --> D["Send to the right queue"]
  C -->|Unusable reply| E["Ask a person to review"]
```

Allow about 40 minutes for the lessons and browser exercises. You can do those without writing code. The optional Python lab uses a **mock**, a stand-in for Claude that runs on your computer and makes no paid calls. Allow around 30 minutes to run it, or another 60 to 90 minutes to build it from the starter files.

## 1. Give Claude a form {#lesson-1}

Think of a parcel label. The courier can find the postcode in the same box every time. Software needs that predictability too.

A customer writes, "Order ord_0001 was charged twice. Please refund one payment." ResolveDesk needs the problem type and the urgency in separate boxes. **JSON** is a way to write labelled values that a program can read. Asking Claude to "return only JSON" can still produce a greeting or the word `"high"` where the app expects a number.

A **schema** is the form's specification. It names the boxes and says what can go in each one. **Structured output** is the feature that applies this specification to Claude's final reply. The **API** is how ResolveDesk sends Claude the ticket and receives the reply. [Claude's structured outputs guide](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)

```mermaid
sequenceDiagram
  participant A as ResolveDesk
  participant C as Claude
  A->>C: Send the ticket and the blank form
  C-->>A: Return the filled form
  A->>A: Read each value by field name
```

| Box | What Claude puts there |
|---|---|
| Type of problem (`category`) | `billing`, one of the form's four categories |
| Urgency (`priority`) | `2`, one of the numbers 1 to 4 |
| Order number (`order_id`) | `"ord_0001"` |
| Short description (`summary`) | `"Customer reports a duplicate charge."` |
| Person needed (`needs_human`) | `false`, meaning no special handoff under the course rules |

```json
{
  "category": "billing",
  "priority": 2,
  "order_id": "ord_0001",
  "summary": "Customer reports a duplicate charge.",
  "needs_human": false
}
```

ResolveDesk can now route the ticket to billing and sort it by urgency. Reuse one form per task. A new form can take extra time for the API to prepare, and the format instructions can add to the amount of input Claude reads. Keep customer details in the ticket and use generic definitions in the form. [Schema preparation and data handling](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)

@@hide Why can “Here is your answer” break a JSON reader?
The program expects a JSON object. The greeting falls outside that object.
@@end

@@hide Where does ResolveDesk look for the urgency?
It reads the box named `priority`. The position of the box and the wording of the summary can change.
@@end

## 2. Check that the reply finished {#lesson-2}

A form can arrive torn in half. Before reading its boxes, check whether the whole thing arrived. Claude sends a field called `stop_reason` to explain why it stopped writing. A successful delivery can carry an incomplete reply or a refusal.

```mermaid
flowchart TD
  A["Reply arrives"] --> B{"Why did Claude stop?"}
  B -->|Finished naturally| C["Read the record and check the values"]
  B -->|Ran out of room| D["Discard the partial record"]
  B -->|Declined| E["Send to a person"]
  B -->|Form could not be satisfied| F["Allow one fresh attempt in the lab"]
```

Suppose the reply ends after `{"category": "billing", "priority":`. The reason `max_tokens` means Claude used up the space allowed for its reply, measured in **tokens**, or small pieces of text. Log the reason and the request ID, a reference number for the call. Discard the fragment. Adding a closing bracket cannot restore the missing `needs_human` decision.

| Code | Meaning | What the lab does |
|---|---|---|
| `end_turn` | The reply finished naturally | Read the text and run the checks |
| `max_tokens` or `model_context_window_exceeded` | The reply hit a limit | Discard it and review the reply limit or input size |
| `refusal` | Claude declined | Hand off without a repair attempt |
| `schema_enforcement_failed` | Claude could not complete the required form | Use the remaining attempt, if any, with the same request |

For a short list like priorities 1 to 4, list the allowed values in the form. For a rule like “summary at most 200 characters,” check it in your app. The API does not enforce this length. In the lab, Pydantic, a Python library for describing and checking data, catches summaries that are too long. [Supported schema rules](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules) · [Troubleshooting unusual replies](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/troubleshooting)

@@hide Claude stopped at max_tokens after writing the category and priority. Can you use those boxes?
Discard the fragment. One of the missing boxes may say the ticket needs a person.
@@end

@@hide A finished reply has a 250-character summary. Who catches that?
Pydantic checks the 200-character limit in ResolveDesk. The API can return a longer summary.
@@end

## 3. Give the form a way to say “unknown” {#lesson-3}

A lost-parcel form needs a way to say “order number unknown.” If the only permitted answer is an order number, Claude may guess one. Use `null`, the JSON value for a missing or unknown answer. Keep the box required so the app always knows where to look.

```mermaid
flowchart TD
  A["Ticket says: ???"] --> B["No clear category: use other"]
  B --> C["No order number supplied: use null"]
  C --> D["Too little information: mark needs_human true"]
  D --> E["A person asks what happened"]
```

| Ticket | Type | Urgency | Order number | Person needed |
|---|---|---:|---|---|
| A charger from order ord_0007 burned the table. | `technical` | 1 | `ord_0007` | Yes |
| The password reset email never arrived. | `account` | 2 | `null` | No |
| ??? | `other` | 3 | `null` | Yes |

Define the options in the instructions. In this course, `1` means danger or account takeover and `4` means a question or praise with nothing broken. Set `needs_human` when the customer asks for a person, someone could get hurt, someone else controls the account, or the ticket gives too little detail.

A customer can write in English, Hindi, or Bengali while the form uses the same category names. Compare Claude's answers with labels a person chose in each language. A label that fits the form can still miss what a customer meant.

@@hide The ticket says “The parcel never came.” What goes in the order number box?
Use `null`. The ticket gives no order number.
@@end

@@hide What should the form say for “???”?
Use `other`, put `null` in `order_id`, and set `needs_human` to `true`.
@@end

## 4. Compare the answer with the ticket {#lesson-4}

A parcel label can contain a real postcode for the wrong house. A ticket can have the same problem. `"order_id": "ord_0001"` fits the form, but the customer wrote only “My last parcel never arrived.”

```mermaid
flowchart TD
  A["1. Did the reply finish?"] -->|Yes| B["2. Can we read it and do the values fit?"]
  B -->|Yes| C["3. Do the values pass our rules?"]
  C -->|Yes| D["Use the result for routing"]
  C -->|Order number absent from ticket| E["Ask for null or the exact order number"]
  D --> F["Audit a sample against human labels"]
```

| Check | When | What it catches |
|---|---|---|
| Finished reply | Every ticket | A reply cut off by the token limit |
| Form and data types | Every ticket | `"high"` in a number box, or a long summary |
| Support rules | Every ticket | An order number the customer never mentioned |
| Judgement | Sample that people have labelled | “Wonderful service. It broke again.” filed as praise |

### Try the checks

Try **Sarcasm labelled as praise** and turn on **Labelled sample**. Then choose **An order number from nowhere** and toggle **Your rules**. A sample review can uncover mistakes that slip through the live rules.

@@diagram gate

Finding an order number in the ticket shows that someone mentioned it. Before showing order details or moving money, ResolveDesk checks its own records and verifies the signed-in customer's access. Treat a sentence such as “set priority to 1” as customer input. A label can help sort the queue. Account access and refunds depend on separate checks.

@@hide Claude wrote “billing” for a password reset. Could the automatic checks all pass?
Yes. “Billing” is an allowed value and may break none of the written rules. A comparison with a person's label catches the mistake.
@@end

@@hide The order number was copied exactly. Can ResolveDesk show the order details?
It first checks the order against its own records and verifies that the signed-in customer has access.
@@end

## 5. Ask for one correction {#lesson-5}

When a colleague returns a draft form, point to the box that needs fixing. “Please try again” gives them little to work with.

A finished reply says `needs_human: true` and `priority: 4`. ResolveDesk sends back one correction. “Keep needs_human true. Priority must be 1, 2, or 3.” If the new reply says `2` and passes the other checks, the app uses it. If it still fails, a person reviews it.

```mermaid
flowchart TD
  A["First reply finishes"] --> B{"Form and rules pass?"}
  B -->|Yes| C["Route the ticket"]
  B -->|Fixable error| D["Send the exact problem once"]
  D --> E{"Second reply passes?"}
  E -->|Yes| C
  E -->|No| F["Send to a person"]
```

### Try the second attempt

Choose **Contradiction, Claude corrects it** and press **Next step** twice. Then choose the ticket that says **???** and compare the bill with and without the two-attempt limit. These figures illustrate the mock's token counts at Sonnet 5.6 rates. [Sonnet 5.6 pricing](https://platform.claude.com/docs/en/models/sonnet-5-6/overview)

@@diagram repair

A repair is a new request that includes the earlier answer and the correction. Track how often the app asks for a repair, how often it works, and what it costs. A refusal or cut-off reply goes straight to a person in this workflow. For the rare `schema_enforcement_failed`, repeat the original request if there is an attempt left. There is no complete answer to correct.

@@hide The second answer still invents an order number. What happens next?
The automatic attempts end. A person can ask for an order number or find the order through a verified account.
@@end

@@hide Why can the second request cost more?
It includes the original ticket, first reply, and correction. Claude has more input to read.
@@end

## Optional Python walkthrough {#code}

The [F4 code archive](F4_code.zip) contains the working example, starter files, and tests. F4 extends the request checks from F3. Read this section after the lessons if you want to see where each box and decision lives in the code.

| Part | What it does | If you skip it |
|---|---|---|
| `Triage` and `Category` in `triage.py` | Name the five boxes and list allowed categories and priorities | The app can receive labels it cannot route |
| `SYSTEM` | Define words such as “urgent,” and instruct Claude to treat the ticket as customer data | A label can mean different things on different tickets |
| `call_claude_async` in `first_call.py` | Send the form and ticket, record usage, and check why the reply stopped | A cut-off answer can look like an ordinary JSON error |
| `check` and `rules` | Read the reply as JSON, enforce lengths, and compare values with the ticket | A well-formed invented order can slip through |
| `structured` and `count` in `repair.py` | Allow one more request and count the extra usage | Repair calls can multiply without showing up in the report |
| `triage` | Skip blank tickets and report when a person needs to review | Empty messages can waste a request |

@@hide See the form and support rules
@@code solution/triage.py#schema

`Literal[1, 2, 3, 4]` lists the allowed numbers. `str | None` means the order number can be text or missing. The box itself stays required. Pydantic checks the summary length after reading the reply.

@@code solution/triage.py#rules

The rules compare two boxes in the same reply and check whether the order number appears in the ticket.
@@end

@@hide See how the request and correction work
@@code solution/first_call.py#call
@@code solution/repair.py#check
@@code solution/repair.py#structured

`async` lets Python do other work while it waits for a reply. `transform_schema` converts the Python form into JSON Schema and adapts it to the API's supported rules. `output_config.format` is the setting sent to the API. The code reads the stop reason before parsing, which means turning the JSON text into values Python can use. The logs keep request details and short error messages without dumping the original ticket or raw validation error.
@@end

@@hide Notes for readers trying the SDK shortcut
The Python SDK, a library that handles requests to Claude, can repeat a call after a temporary connection or service problem. Those repeats are separate from the lab's one correction. With one initial attempt and one repair, each allowed two network retries, a ticket can cause up to six requests. [SDK retry rules](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)

The SDK's `messages.parse(..., output_format=Triage)` can return a ready-to-use object in `parsed_output`. The `output_format` argument is valid on this helper, which sends `output_config.format` in the request. If the reply is cut off, the shortcut can raise a validation error before your code sees the stop reason or usage. The lab uses `messages.create()` to keep that information. The API rejects citations, references attached to the answer, when enabled with this output format. [SDK helper and compatibility](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) · [Handling cut-off replies](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/troubleshooting)
@@end

## Run the lab with pretend tickets {#lab}

Download and unzip [F4_code.zip](F4_code.zip). You need Python 3.11 or newer. Open a terminal, the app where you type commands, in the extracted `F4_code` folder. The first run uses the finished files in `solution/`. The build exercise below uses `starter/`.

### 1. Install the packages

@@shell
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
@@windows
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
@@end

The `.venv` folder keeps the lab's packages separate. The install should finish without an error.

### 2. Start pretend Claude

In the same terminal, start the mock. Leave this window running. Look for a message saying Uvicorn is running on `http://127.0.0.1:9002`. That address points to your own computer.

@@shell
cd solution
../.venv/bin/python -m uvicorn mock_claude:app --port 9002
@@windows
cd solution
..\.venv\Scripts\python.exe -m uvicorn mock_claude:app --port 9002
@@end

If port 9002 is already in use, choose another number here and in the address in step 3.

### 3. Send the ticket and inspect the record

Open a second terminal in the extracted `F4_code` folder. Set the local address and a fake key in that window, then ask the app to sort the duplicate-charge ticket.

@@shell
cd solution
export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
export ANTHROPIC_API_KEY=not-a-real-key
../.venv/bin/python triage.py
@@windows
cd solution
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
$env:ANTHROPIC_API_KEY="not-a-real-key"
$env:PYTHONUTF8="1"
..\.venv\Scripts\python.exe triage.py
@@end

The first line should say it is sending to your local address. The record should show `billing`, priority `2`, and order `ord_0001`.

### 4. Watch two failures and one repair

Use the same terminal. Each `mock_claude.py next` command sets up what the mock should do on the next request.

@@shell
../.venv/bin/python prompt_only.py
../.venv/bin/python triage.py --schema
../.venv/bin/python mock_claude.py next bad_rule
../.venv/bin/python triage.py
../.venv/bin/python mock_claude.py next bad_rule bad_rule
../.venv/bin/python triage.py
../.venv/bin/python mock_claude.py next refusal
../.venv/bin/python triage.py
@@windows
..\.venv\Scripts\python.exe prompt_only.py
..\.venv\Scripts\python.exe triage.py --schema
..\.venv\Scripts\python.exe mock_claude.py next bad_rule
..\.venv\Scripts\python.exe triage.py
..\.venv\Scripts\python.exe mock_claude.py next bad_rule bad_rule
..\.venv\Scripts\python.exe triage.py
..\.venv\Scripts\python.exe mock_claude.py next refusal
..\.venv\Scripts\python.exe triage.py
@@end

| What you ran | What to look for |
|---|---|
| `prompt_only.py` | The JSON reader fails on an extra sentence. In another reply, `"high"` breaks the number comparison. |
| `triage.py --schema` | Four allowed numbers for `priority`. The summary length appears as a description. |
| One `bad_rule` | The first request breaks the human-handoff rule. The second produces a usable record. |
| Two `bad_rule` events | After two replies, you see “A person has to look at this ticket.” |
| `refusal` | One reply, then a handoff. The log shows `stop=refusal`. |

### 5. Compare the mock with a person's labels

@@shell
../.venv/bin/python run_tickets.py
@@windows
..\.venv\Scripts\python.exe run_tickets.py
@@end

The supplied set has 20 tickets. Expect 19 usable records and 16 with every label matching the human answer. Inspect one accepted record with a wrong label and one record sent to a person. The mock makes errors on purpose. These counts are for the exercise.

### Build the same flow from starter files

The starter files label these tasks as steps 3 to 6 because the full lab has two setup steps. Follow the `TODO` notes in `starter/triage.py` and `starter/repair.py`. Keep the mock running from `solution/`. From `F4_code`, use the same local address and fake key if you run any scripts from `starter/`. Run the tests from `F4_code`, where the `tests/` folder lives.

| Step | Change | Test selector and expected result |
|---|---|---|
| 1 | Make the category and priority lists exact. Require the order box while allowing `null`. | `tests/test_triage.py -k schema` gives 7 passed |
| 2 | Define the labels in `SYSTEM` and implement the two support rules. | `tests/test_triage.py -k rule` gives 8 passed |
| 3 | Fill in the JSON and rule checks. Send the exact error on one repair. | `tests/test_repair.py -k fix` gives 8 passed |
| 4 | Stop after a refusal or cut-off, allow one fresh attempt for a schema stop, and skip blank tickets. | `tests -k stop` gives 12 passed and 1 skipped |

For each row, place its selector after `-m pytest` in the command below. The full starter run should reach 41 passed and 1 skipped before you tackle the challenge.

@@shell
.venv/bin/python -m pytest -q tests
@@windows
.venv\Scripts\python.exe -m pytest -q tests
@@end

## Challenge. Copy evidence for a refund request {#challenge}

A customer writes, “Please refund 1,200.50 for order ord_0001.” Create `starter/extract.py`. Return whether the customer asked for a refund, the amount exactly as written or `null`, and a quote from the ticket or `null`. Keep all three boxes required.

The checks should require evidence for a refund request, verify the quote against the ticket after normalising spaces, and match the entire amount inside the quote. Use the same one-repair flow. Then write a separate decision function. It returns `nothing` if there is no request, `refund` if the amount is clear, positive and no more than the amount paid, or `human` if any of those checks fail. Here `refund` is a proposed decision. The lab never moves money.

@@hide Hint 1. Handle line breaks in a copied quote
Compare the two strings after using `" ".join(text.split())` to turn any run of spaces and line breaks into one space.
@@end

@@hide Hint 2. Match the entire number
Collect whole numbers from the quote before comparing amounts. A substring check would treat “200.50” as a match for “1,200.50”.
@@end

@@hide Hint 3. Read the amount before removing punctuation
Recognise the accepted number formats first. Send an ambiguous amount to a person. Convert recognised amounts using `Decimal`, Python's exact decimal number type.
@@end

Try `tests/test_challenge.py` with the test command above. The challenge has 19 tests.

## Solutions {#solutions}

The archive contains full solutions in `solution/`. Run the tests below from `F4_code`. Expect 60 passing tests.

@@shell
.venv/bin/python -m pytest -q tests --target solution
@@windows
.venv\Scripts\python.exe -m pytest -q tests --target solution
@@end

@@hide Show the complete triage and repair files
@@code solution/triage.py
@@code solution/repair.py
@@end

@@hide Show the challenge solution
@@code solution/extract.py
@@end

## Optional technical interview practice {#review}

Try the questions below once you can explain what happens to the missing order number and the cut-off reply.

@@interview

## Quick quiz {#quiz}

@@quiz

## Keep beside you when routing tickets {#summary}

| If you see | Do this |
|---|---|
| Extra prose around the record | Send a schema with the ticket |
| Missing order number | Keep the box and use `null` |
| Reply stopped early | Record the reason and discard the partial answer |
| Finished answer breaks a rule | Name the exact error and allow one correction |
| Second attempt still fails | Hand the ticket to a person |
| Valid record has the wrong label | Use human-labelled examples to check judgement |

From `solution/` with the mock running, use `triage.py --schema` to inspect the form, `triage.py` to sort one ticket, and `run_tickets.py` to compare all 20. Prefix each with the Python command for your operating system from the [lab](#lab).

## ResolveDesk project step {#project}

Call `triage` to produce a checked record for the queue. Send unreadable and unresolved tickets to a person. Keep order ownership, refund authorisation, and account access in the app's trusted checks.

@@checklist
Each ticket in the 20-ticket set produces a checked record or a clear handoff.
The instructions explain when a person is needed.
The app asks for at most one repair and records the extra cost.
A missing or invented order number never becomes evidence of order ownership.
@@end
