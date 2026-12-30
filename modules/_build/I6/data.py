"""Interview questions, quiz and Markdown version of the diagram for module I6."""
TITLE = "Testing and tracing"
LEAD = "Give each risk its own kind of test, and follow one ticket through every program that works on it."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "How do you test a system whose core is not deterministic?",
  "I split it into two parts. The code around the model is deterministic: the tool loop, the retries, the limits, the checks of the output. For this part, I use normal unit tests with a fake client that plays a script of answers. The same answer must always lead to the same action, and I check that exactly. The second part is the quality of the answers. There, a single run proves nothing, so I use an eval: a set of examples, a score, and a comparison between the old and the new prompt. Between the two, I have contract tests for the external APIs and a few live calls that show that the key, the model ID and the schemas work.",
  "What can you check exactly, even with the real model?", "Everything with a clear right answer: the category from a fixed list, an order ID that was copied from the ticket, the tool that was called, and that the output fits its schema.",
  "\"We set the temperature to zero and compare the text.\"", "Current Claude models such as Sonnet 5.6 refuse a changed temperature. Even where it is allowed, the wording can change with a new model version, and the test fails without a bug."),
 ("Basic", "What is a contract test, and what does it not find?",
  "It checks that an external API still gives answers in the shape that my code needs. I describe only the fields that I read, with their types, for example as a JSON Schema. Additional fields are allowed, because vendors add them all the time. A missing or renamed field is an error, and the message names its place. I hold the same contract against my mock with every commit and against the vendor's sandbox every night. The first keeps my mock honest within our code, and the second shows a change at the vendor. It does not find a change of meaning. If an amount is suddenly in cents, it is still an integer.",
  "Why is the test on the mock not enough?", "I wrote the mock and the code with the same idea of the API. If the idea is wrong or out of date, both agree, and the test is green.",
  "\"It is a test that calls the real API.\"", "This is an integration test. A contract test is about the shape, and it can run against a mock as well."),
 ("Basic", "What are a trace and a span?",
  "A span is a record of one piece of work: a name, a start, an end, a parent and some facts, such as a status code. A trace is the tree of all spans that belong to one request, even if several programs worked on it. The parent is the difference from a log line. It shows that this HTTP request was sent by this tool call, in this turn of the agent, for this ticket. In my project, a refund ticket gives 23 spans in three programs. I can see that it took 4.4 seconds, that four calls to Claude needed four of them, and what they cost.",
  "How does the trace get from one program to the next?", "The caller sends the address of its current span, usually in the HTTP header traceparent. For a queue, I store the address with the job.",
  "\"A trace is a log with more details.\"", "More details do not help if you cannot tell which lines belong together. The structure is the point."),
 ("Intermediate", "Which facts do you record for a call to Claude?",
  "Model, input and output tokens, stop reason, request ID, duration, status and error type. The Anthropic SDK writes these into a span of its own as soon as a tracer provider is registered, so I do not write them again. I add what the SDK cannot know: the name and version of my prompt, the cost, and a span for each attempt, because the SDK has only one for the whole call. Around it, I have spans for the agent, for each tool with the order ID, and for the job with its attempt number. The version of the prompt is a hash of system prompt, tool descriptions and output schema. With it, I can get from a wrong answer to the exact text that Claude was given.",
  "And the prompt and the answer themselves?", "Not by default. They contain customer data, and a tracing system has many readers. If a team needs them, I want a decision about access, deletion and redaction first.",
  "\"We log the whole request and the whole response, then we have everything.\"", "You then have a second copy of all customer data in a system that was not built for it."),
 ("Intermediate", "How do you know that your tests are any good?",
  "I break the code and see whether a test fails. In my project, a small script makes copies of the tool loop with one bug each: no limit for turns, one turn too many, lookups one after the other, a lost tool result. Then it runs the tests on each copy. At first, five of seven bugs were not noticed, although all tests were green. This shows more than code coverage, because a test can run a line and check nothing. I do it for rules that cost money or protect customers, not for each line.",
  "A bug is not caught. What do you do?", "I first ask whether the changed behavior matters. If yes, I write a test that fails with the bug and passes without it. If no, the line may be unnecessary, and I delete it.",
  "\"We have 95 percent coverage.\"", "Coverage counts the lines that ran. It does not count what was checked."),
 ("Intermediate", "How do you trace work that goes through a queue?",
  "There is no request between the two programs, so nothing passes the context on by itself. When the API stores the job, I save the address of the current span in the same row. The worker reads it and starts its span with this parent. If a job is repeated, the second attempt gets the same parent, and I see both attempts and the pause between them in one trace. Jobs from before the change have no address, and for them the worker starts a new trace. This works because my worker handles one job at a time. A worker that takes 50 messages at once has 50 origins, and then I would use span links.",
  "The API is public. Do you accept a traceparent from the caller?", "No. A stranger could choose my trace IDs, mix requests into one trace, or make me record everything. I remove the header at the public door and accept it only between my own services.",
  "\"I search for the ticket ID in both logs.\"", "This works for one ticket and two logs. It does not show the order of events, the waiting time or which attempt a line belongs to."),
 ("Scenario", "A customer reports that a ticket failed after 50 seconds. How do you find the cause?",
  "I look for the ticket ID in the traces and read the first line: duration, number of calls, cost, failures. Then I look at the attempts. In a case from my project, there were five attempts, and each ended after exactly 7.5 seconds. Outside systems do not fail with such regularity, so I looked for a limit of our own. The worker stops after three quarters of its lease, and the lease was 10 seconds. The work needed four calls of 3 seconds, so no attempt could ever finish. Each one started from the beginning and paid again: 15 calls for nothing. The correction was a longer lease. More attempts would only have made it more expensive.",
  "What would you add so that you hear about it before the customer does?", "An alarm on jobs that end as dead, and one on the cost per ticket. Traces explain a single case, and metrics show that there is one.",
  "\"I increase the number of retries.\"", "The sixth attempt has the same limit as the first five. You pay more and answer later."),
 ("Scenario", "All your tests are green, and production fails after a change at Salesforce. What do you change in your test strategy?",
  "First I repair the damage: my code should fail clearly when a field is missing, and not write empty values. Then I look at why nobody noticed. My tests asked a mock that we wrote ourselves. It knows only what we told it. So I add a contract with the fields that we read, and run it every night against the Salesforce sandbox, with the same function that checks the mock. With the live switch on, a missing URL or token is a failure, because a skipped test looks like a passed one. The result must reach a person who can act, and it must name the field. I would also ask which other systems have only a mock.",
  "The sandbox test is red this morning. Do you change the mock?", "Not yet. I ask whether the change is planned and when it reaches production. Then I make the code work with both versions, and change the contract and the mock last.",
  "\"I update the mock, so that the tests match again.\"", "The tests are green then, and you still do not know what the real system will do tomorrow."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("Which test finds a typing error in the model ID first?",
  ["A unit test with a fake client", "A contract test on the Salesforce mock", "A live test with a real call", "An eval with 200 examples"], 2,
  "A fake does not know which models exist. An eval would find it too, but a single live call is enough and much cheaper."),
 ("The loop has a limit of three turns, and Claude asks for a tool in every turn. How many tool calls run?",
  ["2", "3", "4", "None"], 0,
  "After the third answer there is no further turn, and nobody would read the result. So the third call does not run."),
 ("`break_it.py` reports `MISSED  one turn too many`. What does it mean?",
  ["The loop has a bug", "The loop takes too long", "A test has crashed", "Your tests would stay green if somebody made this mistake"], 3,
  "The script builds the bug into a copy. Your code is fine. Your tests do not protect it against this change."),
 ("The vendor adds a new field to its answers. A good contract test",
  ["fails, because the answer has changed", "stays green, because we do not read the field", "fails only at night", "adds the field to the contract"], 1,
  "New fields do not break our code. A test that fails without a problem will soon be ignored."),
 ("The contract test runs on an empty list of records. Why is that dangerous?",
  ["The API could answer with a 400", "It is too slow", "An empty list has no wrong items, so the test always passes", "The database could be deleted"], 2,
  "That is why our contract has minItems: 1."),
 ("A tracer provider is registered. Who records the tokens of a call to Claude?",
  ["The Anthropic SDK, in a span of its own", "Nobody, you must write it yourself", "FastAPI", "The API sends them by e-mail"], 0,
  "The SDK makes one span for each call. We add only prompt name, version, cost and attempts."),
 ("Which of these may be stored in a span?",
  ["The first 100 characters of the ticket", "The message of an exception", "The answer of Claude, but shortened", "The order ID and the prompt version"], 3,
  "IDs, numbers and names that we chose. The other three can contain personal data."),
 ("The worker takes a job from the database. How does it find the right trace?",
  ["By the time of the job", "By a traceparent that was stored with the job", "OpenTelemetry does it automatically", "By the process ID"], 1,
  "Between two programs, somebody has to pass the address on. Without a request, it goes into the job."),
 ("Each of five attempts ends after exactly 7.50 seconds. The most likely cause is",
  ["a limit in our own system", "an overloaded API", "a slow network", "chance"], 0,
  "Overload and networks give different times. A repeated, exact number points to a timeout that somebody has set."),
 ("A span has a parent that is not in the trace. What has probably happened?",
  ["The clocks are different", "The ticket was sent twice", "The program was killed before the parent span ended", "The prompt was too long"], 2,
  "A span is written when it ends. If the program dies, its children may be stored already, and the parent never is."),
]

MD_DIAGRAMS = {
"trace": '''```mermaid
flowchart LR
  S[Shop] -- "no traceparent accepted" --> A[resolvedesk-api: webhook]
  A -- "column trace in the job" --> W[worker: process ticket]
  W -- "header traceparent" --> O[orders-api]
  W -- "header traceparent, from the SDK" --> C[Claude]
```

A shortened trace of one ticket, with Claude needing one second for each answer. The first columns are the choices, the last ones the result:

| What happens | Job keeps the address | Orders API gets it | Span for each attempt | Traces | What you can see |
|---|---|---|---|---|---|
| Everything works | Yes | Yes | Yes | 1 | 3.4 seconds, 3 of them for Claude |
| Claude is overloaded twice | Yes | Yes | Yes | 1 | Two `529` answers, the pauses, and the third attempt that worked |
| Claude is overloaded twice | Yes | Yes | No | 1 | One long call with `resend_count=2`. The pauses are invisible |
| The Orders API needs 6 seconds | Yes | Yes | Yes | 1 | The time was lost inside the Orders API |
| The Orders API needs 6 seconds | Yes | No | Yes | 2 | The call was slow. API or network? You cannot tell |
| The worker is killed during attempt 1 | Yes | Yes | Yes | 1 | "(parent missing)" for the first attempt, a pause of 18 seconds, then attempt 2 |
| The worker is killed during attempt 1 | No | Yes | Yes | 3 | The webhook ends with `202`, and each attempt has a trace of its own |
| Everything works | No | No | Yes | 3 | Three separate parts that nobody has connected |
'''}
TURNS = []
