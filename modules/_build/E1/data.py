"""Interview questions, quiz and Markdown version of the diagram for module E1."""
TITLE = "LLM gateway and fallback"
LEAD = "Put one door in front of all models, so that an outage, a bill or a contract never surprises you."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What is an LLM gateway, and why would you want one?",
  "It is one place that all calls to a model pass through. It can be a module in my code or a separate service. Without it, each part of the system has its own client, its own retries and its own idea of what a call costs. With it, I decide in one place which model answers, what happens in an outage, how much each tenant may spend, and which provider may see which data. I also get one log line and one span for every call. In our project, it has the same two methods as the client of the SDK. Almost no other code had to change.",
  "What is the danger of a gateway?", "It is a single point of failure. A mistake in it hits every feature. So it stays small, has many tests with failures on purpose, and does not contain business rules. If it is a separate service, it needs several copies and its own monitoring.",
  "\"It is a proxy that lets us switch to another vendor easily.\"", "Switching is the smallest part. It leaves out budgets, permissions and visibility, which are the reasons companies pay for a gateway."),
 ("Basic", "When do you fall back to another model, and when not?",
  "I ask whether another model could do better with the same request. For 529, other 5xx codes, connection errors and timeouts, the answer is yes. For a 429 because of the rate limit, it is also yes, since limits are counted per model or model group. For 400, 401 and 403, it is no, because the mistake is on our side. There is one trap. A spend cap also comes as 429, and it holds for all models of the organization until next month. The Python SDK has its own exception class for it. A refusal is an answer with status 200 and not an outage.",
  "What if the fallback itself returns a 400?", "Then two things are true: the first model has a temporary problem, and our fallback is broken. The caller gets the first error, because the job can be repeated later. The log gets both, and somebody repairs the fallback.",
  "\"We catch any exception and try the next model.\"", "Wrong requests are sent several times, programming errors look like outages, and nobody repairs the cause."),
 ("Basic", "Explain a circuit breaker with its three states.",
  "It protects us and the other service during an outage. Closed is the normal state, and requests pass. After some failures in a row, for example five, it opens. Now requests are not sent at all, so nobody waits for a failure that we can predict. After a pause, for example 30 seconds, it is half-open. One request may pass as a test. If it succeeds, the breaker closes. If it fails, the pause begins again. I keep one breaker for each model, since one can be overloaded while another works.",
  "Why only one test request?", "If all waiting requests may pass after the pause, a service that has just recovered gets the full load at once and may fail again. One request is enough to find out.",
  "\"It retries with longer and longer pauses.\"", "That is backoff. It concerns one request. A breaker remembers the results of all requests and stops new ones."),
 ("Intermediate", "Your SDK retries, your gateway falls back and your queue retries too. How do you keep this under control?",
  "The numbers multiply, so each level gets one task. The SDK repeats once, for a short hiccup. The gateway goes to the next model, for an outage of one model. The queue repeats after minutes, for an outage of everything. Then I calculate the worst case: two attempts times two models are four requests for each call. I do the same with time. Our app has 90 seconds, so each model gets 40, including its repeat. With the default of the SDK, two repeats and a long timeout, the deadline would be over before the second model is asked. The breaker reduces the number of attempts further during a long outage.",
  "Why not set the retries of the SDK to zero?", "It is possible. Then every short network problem moves a request to the fallback, which costs twice as much and gives slightly different answers. One repeat is a good price for avoiding that.",
  "\"More retries make the system more reliable.\"", "During an overload, they add load and waiting time, and with three levels one ticket can cause dozens of requests."),
 ("Intermediate", "How do you enforce a daily spending limit per tenant?",
  "I check before the call. The exact cost is known only afterwards, so I reserve the most that the call can cost: an estimate for the prompt, and max_tokens for the answer. Checking and writing happen in one SQL statement. Otherwise 50 parallel calls would all see the same old sum. After the call, I replace the reservation by the real cost, with the price of the model that answered. A clear error status is settled with zero. After a timeout, the reservation stays, because the work may have been billed. The ledger is in a database, so the app and the worker see the same sum.",
  "The reservation is 20 times the real cost. Isn't that a problem?", "Only near the limit or with many parallel calls. If it hurts, I lower max_tokens for tasks with short answers, or I count the tokens exactly before the call. I don't reserve an average, because then the limit is no limit.",
  "\"We sum up the usage every night and send a warning.\"", "A loop that runs wild can spend the monthly budget before the night. That is a report and no limit."),
 ("Intermediate", "What can go wrong if you change the model in the middle of an agent's tool loop?",
  "The API allows it, and that makes it dangerous. The new model may be unable to read the thinking blocks of the old one. The API then drops them without an error, and the agent loses its plan between a tool call and its result. The prompt cache belongs to one model, so the whole prompt is paid for again. And a second model may choose other tools. So I fall back only at the start of a loop. After the first answer, the loop is pinned to the model in that answer. If this model fails later, the loop ends, and the queue starts the job again. Refunds have an idempotency key, so the restart does not pay twice.",
  "And with streaming?", "The same idea. Before the first word, I may change the model. After it, the user has already read a part, and a second model would write something different. I show an error and offer a new attempt.",
  "\"All models have the same API, so you can switch at any time.\"", "The format is the same, but the hidden state is not: thinking blocks and cache belong to a model."),
 ("Scenario", "At 10:00, your main model returns 529 for every request. Tell me what your system does, and what you do.",
  "The first five requests each try once more and then move to the second model. After that, the breaker is open and new tickets go to the second model at once. Every 30 seconds, one request tests the first model. An alarm fires because a breaker opened. I look at three things: the status page of the provider, the share of answers from the fallback, and the spending, since the second model costs twice as much. I also check that the second model's rate limit is enough for all our traffic. If it fails too, tenants with an approved second provider go there, and the jobs of all others wait in the queue. When the model is back, the breaker closes by itself. Afterwards I check a sample of the answers from the fallback, and if jobs died after their last attempt, I start them again.",
  "What do you tell a customer whose data may not go to another provider?", "That tickets are accepted and answered later, and roughly when. Nothing is lost. Then I offer to agree on a second provider in advance, for the next time.",
  "\"I would change the model name in the configuration and restart.\"", "That is a manual fallback. It needs a person who is awake, and it leaves out limits, contracts and the way back."),
 ("Scenario", "Your company has twelve teams that use three LLM providers. Do you build or buy a gateway?",
  "I would start with the requirements and not with the product. Twelve teams need separate keys, budgets, logs without personal data, and one place to switch a model off. That is more than I want to maintain, so I would first test an existing product, open source or paid. I check five things: where it runs and who can read the prompts, whether it passes new features through unchanged, such as thinking blocks and caching, what happens if the gateway itself is down, how much time it adds, and how hard it is to leave. The rules about which tenant may use which provider stay with us, whatever we buy. For one app with two providers, I would write it myself, as in my project, because a small module is easier to understand than another service.",
  "How would you find out if a product damages a feature?", "I send the same requests directly and through the product and compare the raw answers: content blocks, usage, stop reason and errors. I include a tool loop with thinking, a long cached prompt and a stream that breaks. This test stays in our pipeline for each update.",
  "\"Buy, because we should not build infrastructure.\"", "It names no requirement and no risk. An interviewer wants to hear what you would check, and when your answer would be different."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("Which failure should lead to another model?",
  ["400, because the request is too long", "401, because the key is wrong", "529, because the model is overloaded", "A refusal with status 200"], 2,
  "Only the overload concerns this one model. The others are our own mistakes, or an answer."),
 ("The API answers with 429 because the monthly spend cap is reached. What does the gateway do?",
  ["It stops, and a person looks", "It asks the next Claude model", "It waits for retry-after", "It opens the breaker"], 0,
  "The cap holds for all Claude models of the organization until the next month."),
 ("What does a rate limit (429) mean for the circuit breaker?",
  ["It counts as a failure", "It opens it at once", "It counts twice", "It does not count as a failure"], 3,
  "The model has answered that we are too fast. It works."),
 ("The pause of an open breaker is over. How many requests may pass?",
  ["All that are waiting", "One, as a test", "Five", "None until a person closes it"], 1,
  "A model that is recovering should not get the full load at once."),
 ("Sonnet returns 529, and then Opus returns 400. What does the caller get?",
  ["The 400, because it came last", "An empty answer", "The 529, because it will pass", "Both, as a list"], 2,
  "With the 529, the queue tries again later. With the 400, the job would be given up. The log has both."),
 ("Why is the cost calculated with msg.model?",
  ["The gateway may have changed the model", "It is shorter", "The request has no model", "The price depends on the time of day"], 0,
  "The answer names the model that did the work, and its price can be twice as high."),
 ("When do you check the daily limit?",
  ["At midnight", "After each call", "Once an hour", "Before each call, with the most that it can cost"], 3,
  "Only a check before the call can prevent the spending."),
 ("A call ends with a timeout. What happens to its reservation?",
  ["It is deleted", "It stays, because the call may have been billed", "It is doubled", "It moves to the next day"], 1,
  "We do not know if the model has worked. An open row is visible in the ledger and can be compared with the bill."),
 ("Both Claude models are down. The tenant has approved only Claude, and Ollama is running. What happens to a job?",
  ["It goes to Ollama, because it is an emergency", "It goes to Ollama without the name of the customer", "It is deleted", "It waits in the queue"], 3,
  "An emergency does not change the contract. Removing the name is not enough, since the text can contain other personal data."),
 ("An agent's second call in a tool loop fails with 529. What does our gateway do?",
  ["It ends the loop with the error, and the job is tried again later", "It continues with Opus", "It repeats the tool", "It asks all models at once"], 0,
  "In a tool loop, the model stays. The new attempt starts from the beginning, and the idempotency key protects the refund."),
]

MD_DIAGRAMS = {"gateway": '''```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Closed: success, count is 0 again
    Closed --> Open: 5 failures in a row
    Open --> Open: nobody asks the model
    Open --> HalfOpen: 30 seconds are over
    HalfOpen --> Closed: the one test request succeeds
    HalfOpen --> Open: it fails, wait again
```

The interactive version sends 18 tickets, one after the other, with 5 seconds between them. The trouble lasts from ticket 3 to ticket 14. The times are assumptions: 2 seconds for an answer from Claude, 6 for one from Ollama, 0.5 for a refusal with one repeat, and 40 until we give up a silent model.

| Trouble | Setting | Answered | Wait in the queue | Need a person | Requests that Sonnet fails |
|---|---|---|---|---|---|
| Sonnet `529` | with breaker | 18 | 0 | 0 | 6 |
| Sonnet `529` | without breaker | 18 | 0 | 0 | 12 |
| Sonnet silent | with breaker | 18 | 0 | 0 | 6, at 40 seconds each |
| Sonnet silent | without breaker | 18 | 0 | 0 | 12, at 40 seconds each |
| Sonnet and Opus `529` | with breaker, Ollama not approved | 2 | 16 | 0 | 6 |
| Sonnet and Opus `529` | without breaker, Ollama not approved | 6 | 12 | 0 | 12 |
| Sonnet and Opus `529` | with breaker, Ollama approved | 18 | 0 | 0 | 7 |
| Sonnet `429`, rate limit | with or without breaker | 18 | 0 | 0 | 12 |
| Spend cap or `400` | any | 6 | 0 | 12 | 12 |'''}

TURNS = []
