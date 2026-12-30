"""Interview questions, quiz and Markdown version of the diagram for module I1."""
TITLE = "The tool calling loop"
LEAD = "Let Claude look things up through your code, and keep permissions, costs and the emergency stop in your own hands."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "Who runs the tool when Claude uses one?",
  "My code does. I send the question together with descriptions of the tools: name, purpose and an input schema. If Claude needs one, it stops with `tool_use` and returns a block with the name, the input and an ID. That is only a request. My program checks whether the tool exists, whether the input is valid and whether this user may do it. Then it runs the function and sends a `tool_result` with the same ID in the next user message. Claude reads it and answers, or asks for another tool. The practical consequence is that permissions, limits and logging are normal code on my side. Claude never holds a password or a connection.",
  "Are there exceptions?", "Yes, tools that run on Anthropic's servers, such as web search. There I get the result without running anything. For all tools that touch my own systems, my code is in between.",
  "\"Claude connects to the database and gets the order.\"", "It describes an access that does not exist, and it overlooks the place where permissions have to be checked."),
 ("Basic", "Claude asks for two tools in one reply. What do you send back?",
  "First, Claude's message exactly as I received it, including the thinking blocks. Then one single user message with two `tool_result` blocks, each with the ID of its call. The results come first in that message, before any text. If one of the calls has failed, I still send a result for it, with `is_error: true` and an explanation. A missing result gives a `400`, because the history is not valid. For lookups that only read, I run both at the same time with `asyncio.gather`. That saves time. It also saves a whole request compared with one call per turn, and each request contains the complete history again.",
  "When would you not run them at the same time?", "If they change something, or if one needs the result of the other. Then I run them in order. If I skip one, it still gets a result that says it was not executed.",
  "\"I take the first call and answer it, then the second comes in the next turn.\"", "The second call has no result, and the API rejects the next request. It works in the demo with one order and breaks with two."),
 ("Basic", "What makes a good tool description?",
  "Claude chooses only by the name, the description and the schema, so I write it like instructions for a new colleague. What does the tool do? When should it be used? When not, and which tool is right then? What does it return, with units? What does it leave out? The documentation advises at least three to four sentences. For `get_order`, I write that it needs an ID from the conversation, that Claude must not guess one, and that `list_orders` is right for \"my last order\". In the schema, I use lists of allowed values and examples. Then I test it with real questions, because my own feeling about a text proves nothing.",
  "What does `strict: true` add?", "It makes the input follow the schema, so there are no missing or invented fields. It does not make the values true or allowed. I still validate the format, and I check the permission.",
  "\"A short sentence is enough, the model is smart.\"", "The model can only use what it reads. The border between two similar tools is exactly what a short sentence leaves out."),
 ("Intermediate", "How do you handle errors inside a tool?",
  "I do not let them end the loop. Each one becomes a `tool_result` with `is_error: true`. The text has two jobs: say what went wrong, and what to try next. For a missing order: this customer has no such order, ask them to check the number or use `list_orders`. For bad input, I name the field. For a timeout, a `503` or a bug of ours, Claude gets one general sentence: a problem on our side, it does not mean that the data does not exist. The real exception goes to the log only, because it can contain addresses or secrets. This difference matters to the customer. Without it, the answer is \"your order does not exist\" when only a server was down.",
  "Why not pass on the message of the exception?", "It is written for developers, it may hold internal details, and Claude can repeat it to the customer. I use one exception class for texts that I have written for Claude, and treat all others as private.",
  "\"I catch the exception and return `error`.\"", "Claude learns nothing from it. Typical results are the same call again, or an invented answer."),
 ("Intermediate", "Which limits does your agent loop have, and why more than one?",
  "Four. Turns, because Claude can always find another thing to look up. Time for the whole run, because a person is waiting and a tool can hang. Money, because the whole history is sent again each turn and later turns are more expensive. And repeated identical calls: the third call with the same name and input stops the loop. It is the most useful one, because it finds a stuck agent after three turns and tells me where. If a limit is reached, the loop raises `AgentStopped` with the reason and the list of calls. The caller hands over to a person. It never returns half an answer as if it were complete.",
  "How exact is the money limit?", "I check it between two requests, so the last one can go over it. With a limit of five cents, the run in my tests cost 5.3 cents. A reply is also limited by `max_tokens`, so the excess is small. A price that I do not know counts as infinite, never as zero.",
  "\"I set `max_turns` to 10.\"", "One slow tool can block for minutes within ten turns. And the number says nothing about why the agent did not finish."),
 ("Intermediate", "The SDK has a tool runner. Why would you write your own loop?",
  "For a simple agent with a few reading tools, I would use the runner. It sends the requests, runs the functions and builds the messages. I write my own loop if I need control: approval by a person before a call, my own log, limits for money and time, or parallel execution in Python. The documentation recommends the manual loop for approval, own logging and conditional execution too. Two details of the runner are worth knowing. In Python, it sends the type and message of an unexpected exception to Claude, so I catch them inside the tool. And it is in beta. I built the same agent both ways, and most of my code was needed in both.",
  "Can you add limits to the runner?", "Yes. It has `max_iterations`. I can also iterate over its replies, count the cost, and stop before the tools of that reply run. The time limit goes around the whole loop.",
  "\"Own code is always better than a framework.\"", "It is no reason. The answer has to name what is needed and what the runner lacks."),
 ("Scenario", "Your agent keeps calling the wrong tool. What do you do?",
  "I read the trace of a few of these runs: the question, each call with its input, and each result. I want to see the first wrong decision and what Claude could read at that moment. Often two descriptions overlap, or none says when not to use the tool. Or the first call was a small mistake, and the error text gave no hint how to continue. I fix that text: when to use it, when to use the other one, what to try next. I check that the loop stops repeated identical calls. Then the cases go into my test set, together with cases that worked before, and I compare the numbers before and after. Only `max_turns` would hide the symptom: the customer still gets no answer.",
  "And if the descriptions are already good?", "Then I look at the number and shape of the tools. Maybe two should be one, or a result lacks a field that Claude needs. After that, I would test a higher effort or a stronger model on the same test set.",
  "\"I would write in the system prompt: always use the right tool.\"", "The prompt names no criterion. It also shows that nobody has looked at what happened."),
 ("Scenario", "A customer reports that the assistant told them about an order that is not theirs. What do you do?",
  "It is a data leak, so I inform the people responsible for security and data protection, and I limit the damage first: I switch off the order tools or the whole endpoint. Then I look at the log of that run: which customer was logged in, which ID did Claude ask for, and what did the tool return? The question is where the owner should have been checked. Claude asking for a foreign ID is normal. The tool returning it is the bug. The fix is a comparison of the order's owner with the customer from the login, in code, and the same answer for missing and foreign orders. I add a test with a second customer for each tool. Then I search the logs for other cases since the last release.",
  "Would a better system prompt have prevented it?", "It might have made it rarer. A prompt is no access control. As soon as someone asks in a different way, it can fail, and nobody notices.",
  "\"I would tell the model more clearly to show only the customer's own orders.\"", "It leaves the hole open. The check has to work even if the model does exactly the wrong thing."),
]

QUIZ = [
 ("Claude replies with `stop_reason: \"tool_use\"`. What has happened to the order database so far?",
  ["Claude has read it", "It has been locked", "Nothing", "The SDK has read it"], 2,
  "The block is only a request. Your code decides whether and how to run it."),
 ("Claude asks for three tools. One fails. What is the next message?",
  ["One user message with three results, one of them with `is_error`", "One user message with two results", "Three user messages", "An assistant message with the error"], 0,
  "Each `tool_use` needs exactly one result, and all of them go together. Otherwise the API answers `400`."),
 ("Where does `customer_id` come from in `get_order`?",
  ["Claude fills it in", "The customer writes it into the question", "It is in the tool description", "From the login, bound to the tool before the conversation starts"], 3,
  "Everything in a tool input can be influenced by the conversation. Identity must not be."),
 ("The input is `{\"order_id\": \"the last one\"}`, and the tool has `strict: true`. What happens?",
  ["The API refuses it", "Our own check refuses it, because the shape is right but the format is not", "Claude repairs it by itself", "The Orders API gets the text as part of the URL"], 1,
  "It is a string, as the schema demands. The pattern with four digits is our rule, and it also protects the URL."),
 ("The reply ends with `max_tokens` and contains a `tool_use` block. What do you do?",
  ["Run it, the block is there", "Run it if the input is valid JSON", "Run nothing and stop", "Send an empty result"], 2,
  "The call can be cut off in the middle. A half input can look valid and mean something else."),
 ("Which error text helps Claude most?",
  ["`Tool failed: KeyError`", "The traceback", "`null`", "`This customer has no order ord_9999. Ask them to check the number, or use list_orders.`"], 3,
  "It says what is wrong and what to try next, and it contains nothing internal."),
 ("The Orders API answers `503`. What should Claude read?",
  ["That we could not check, and that this does not mean that the order is missing", "That the order does not exist", "The address of the server that failed", "Nothing, the loop should crash"], 0,
  "The customer may hear \"I could not check\". \"There is no such order\" would be false."),
 ("An agent often stops with `max_turns`. What comes first?",
  ["Raise the limit to 30", "Read the calls and results of these runs", "Switch to a larger model", "Remove the limit"], 1,
  "The limit is a symptom. In the lab, 12 turns brought no better answer than 8, only a higher bill."),
 ("Why does the twelfth turn cost more than the first?",
  ["The price rises with each request", "The tools get slower", "The whole history is sent again, with all earlier results", "Thinking is charged twice"], 2,
  "The API is stateless. In the lab, the input grew from 766 to 2,646 tokens."),
 ("You use the tool runner of the Python SDK. A tool raises `RuntimeError(\"db password ...\")`. Who reads the text?",
  ["Nobody", "Only your log", "Only Anthropic's support", "Claude, unless you catch it inside the tool"], 3,
  "The runner sends the type and message of the exception as the tool result. Catch it, and raise a text that Claude may read."),
]

MD_DIAGRAMS = {
"loop": '''```mermaid
flowchart TD
  Q[Question and tools] --> C[Claude]
  C --> S{stop_reason?}
  S -- end_turn --> A[Return the answer]
  S -- cut off, refused, empty --> X[AgentStopped, run nothing]
  S -- tool_use --> L{Within all limits?}
  L -- no --> Y[AgentStopped: max_turns, max_dollars, repeated_call]
  L -- yes --> P[Check name, input and owner. Run all calls]
  P --> R[One user message with one tool_result for each call]
  R --> C
```

What happens in the lab, step by step:

| Question | Setting | Calls | End |
|---|---|---|---|
| Which was more expensive, ord_0001 or ord_0021? | Calls at once | both in turn 1 | Answer after 2 turns |
| The same | One by one | one in turn 1, one in turn 2 | Answer after 3 turns |
| Where is ord_9999? | Helpful error | `get_order(ord_9999)` | "I cannot find this order" |
| The same | "Tool failed" | `get_order(ord_9999)` | **An invented delivery date** |
| Where is my last order? | Helpful error | `get_order(ord_0000)`, `list_orders` | Answer after 3 turns |
| The same | "Tool failed" | `get_order(ord_0000)` twice | **`AgentStopped: repeated_call`** in turn 3 |
| Claude never stops looking | Any | always a new number | **`AgentStopped: max_turns`** |''',
}

TURNS = []
