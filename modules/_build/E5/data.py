"""Interview questions, quiz and Markdown version of the diagram for module E5."""
TITLE = "Batch, MCP and the Agent SDK"
LEAD = "Label 1,000 tickets overnight at half the price, share your tools through an MCP server, and lock an Agent SDK agent before customers meet it."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "When do you use the Message Batches API?",
  "When there are many independent requests and nobody waits for the answers, for example labels for old tickets, a large eval or summaries for a report. Input and output cost half, and a batch has its own rate limits, so the live traffic is not disturbed. The price for this is time: most batches end within an hour, but it can take up to 24 hours, and then the rest expires. The results come in any order, and I match them by custom_id. I don't use it for a chat, and I don't use it for agents, because each entry is one request without a loop. I also check the data rules first, because a batch is stored and zero data retention doesn't cover it.",
  "How do you find a mistake in the parameters early?", "I send one of the requests through the normal Messages API first. The batch checks the parameters only while it runs, and then I would see the same mistake thousands of times.",
  "\"Always, because it is cheaper.\"", "It ignores the waiting time, the stored data and the fact that agents need several steps."),
 ("Basic", "If you have MCP, do you still need REST APIs?",
  "Yes. An MCP server usually stands in front of a REST API. It describes a few operations in a way that a model understands, and it turns a tool call into an API call. The API keeps the login, the rate limits, the idempotency and the business rules, and it also serves the website, the app and the partners. If I put the rules into the MCP server, every other client could go around them. So I see the MCP server as one more client of the API, with a small and well-described selection for agents.",
  "Would you turn every endpoint into a tool?", "No. Each tool costs tokens in every request and makes the choice harder for the model. I offer the few operations that the agent needs, and I describe them for its task.",
  "\"No, MCP is the new standard and replaces REST.\"", "MCP describes how an agent finds and calls tools. It says nothing about the business rules behind them."),
 ("Basic", "What is the difference between the Claude API and the Claude Agent SDK?",
  "The API gives me one answer for one request. If Claude asks for a tool, my program runs it and sends the next request, so I write the loop. The Agent SDK is Claude Code as a library. It contains the loop, tools for files and the shell, permissions, subagents and the summary of long conversations. I give it a prompt and options. It starts a process for this, and by default it can do much more than an agent for customers should. I use the SDK for work with files and code, preferably in a container. For a chat with a few tools of my own, a small loop is easier to control.",
  "What do you change first for an agent that talks to customers?", "I set tools to an empty list, allow only my own tools by name, refuse everything else, ignore the settings on the disk, and set limits for turns and money.",
  "\"The SDK is the newer version of the API.\"", "They are two different levels. The SDK calls the API, and it brings a complete agent with it."),
 ("Intermediate", "A batch has ended with errored, expired and succeeded requests. What does your code do?",
  "It looks at each result, because the batch as a whole does not succeed or fail. Expired requests were never processed and cost nothing, so I hand them in again. For errored ones, I look at the type. A server error may go again unchanged. An invalid_request_error means that my request is wrong, and it stays aside until the program is repaired. Succeeded only means that Claude has answered, so I check the stop reason, the schema and my business rules as for any normal answer. Canceled ones wait for a person. I limit the number of attempts, match by custom_id and write all states in one transaction. If the program dies while collecting, it can read the results again.",
  "What if a ticket has no line in the results at all?", "I notice it, because I cross off each custom_id. What is left goes into the state again, and I log it, since it should not happen.",
  "\"I put everything that isn't succeeded into the next batch.\"", "A wrong request fails every night in the same way, and nobody finds out. Useless answers among the succeeded ones are overlooked."),
 ("Intermediate", "How does an MCP server know for which customer an agent works?",
  "From the access token in the HTTP header, never from the arguments of the tool, because the model writes those and a customer's text can influence the model. The login service makes a token with the customer as the subject, the address of my MCP server as the audience, a scope and a short lifetime. The server checks the signature, the issuer, the audience and the time, and answers 401 if something is wrong. The tool takes the customer from the token. For the REST API behind it, the server uses its own login. It does not pass the token on, because that token was made for the MCP server only.",
  "And with a stdio server?", "There is no HTTP and no token. The server runs with the rights of the person who started it. That is fine on a laptop. For many customers I use HTTP.",
  "\"The tool has a parameter customer_id, and the prompt tells Claude which one to use.\"", "Then the model decides about access. One sentence in a ticket is enough to change the customer."),
 ("Intermediate", "What does allowed_tools do in the Agent SDK, and what doesn't it do?",
  "It lists tools that run without asking for permission. It doesn't limit which tools exist. If I set only this option, the agent still has the built-in tools, and reading files in the working folder is allowed without any rule. To limit the tools, I set tools to an empty list, or to the few built-in ones that I need. disallowed_tools forbids tools whatever the other options say, and permission_mode dontAsk refuses everything that isn't allowed, instead of asking. I check this with a test that looks at the real request: which tools does Claude see? And I have a test with a trap text in the data that asks the agent to read a file.",
  "Is dontAsk alone enough?", "No. It refuses calls that would need a question. Reading in the working folder needs none, so a secret in that folder can still be read.",
  "\"Only the tools in this list can be used.\"", "This is what the name suggests, and it is wrong. The agent can read files that nobody thought of."),
 ("Scenario", "Finance wants 200,000 old invoices summarised by Monday. It is Friday. How do you do it?",
  "First I ask about the data: may these invoices be stored with the provider for some weeks? If not, a batch is out. If yes, I take 50 invoices, run them as normal requests, let finance check the result and compute the price for all of them. Then I split the rest into batches, because one batch takes 100,000 requests or 256 MB. Each invoice has a custom_id, and my database holds the state of each one, before I hand anything in. I reserve a budget and send a first batch of perhaps 1,000 to see how long it takes and what fails. During the weekend, a timer collects the results, hands in expired ones again and reports numbers. On Monday, finance gets the summaries and a list of the invoices that a person has to look at.",
  "On Saturday, the connection breaks while you hand in the second batch. What now?", "I don't send it again. My database says that I wanted to. I list the batches of the workspace and look for one with the same size and time that I don't know yet. If it is there, I save its ID. If it doesn't appear after some minutes, I hand it in again.",
  "\"I write a loop with 100 threads and let it run over the weekend.\"", "It costs twice as much, it competes with the live traffic for the rate limit, and after a crash nobody knows what is done."),
 ("Scenario", "Your team's Agent SDK agent answers customers. A tester gets it to quote a configuration file. What do you do?",
  "I take the agent offline or back to the previous way, because every customer could do the same. Then I treat all secrets in that file as known to strangers and replace them. Next I look at the logs: which sessions have called Read or Bash, and what came back? If customer data is involved, the security team decides who has to be informed. The cause is probably that only allowed_tools was set, and that the tester's text came in through a ticket or a tool result. I set tools to an empty list, refuse everything else, ignore the settings on the disk, and start the agent in an empty folder or a container without secrets. The tester's text becomes a test case that runs with every change.",
  "A colleague suggests a sentence in the system prompt: never reveal files. Is that enough?", "No. It makes the attack harder, and it doesn't stop it. If the tool isn't there, no text can call it.",
  "\"I add a rule to the prompt and block the word .env.\"", "The next text uses other words. The tool is still there, and the leaked secrets are still valid."),
]

QUIZ = [
 ("Your batch has 500 tickets. How do you find out which result belongs to which ticket?",
  ["By the order of the lines", "By the time of the answer", "By the custom_id", "By the text of the ticket in the answer"], 2,
  "The results come in any order. The custom_id is the only safe link."),
 ("The connection breaks while you call batches.create. What is the right next step?",
  ["Look for the batch with batches.list()", "Call create again at once", "Wait 24 hours", "Let the SDK retry three times"], 0,
  "The API may have taken the batch. A second create would make a second batch, and you would pay both."),
 ("A result has the type errored with invalid_request_error. What do you do?",
  ["Hand it in again tonight", "Raise max_tokens", "Ask for the money back", "Repair the request first"], 3,
  "The same request gives the same error. Errored requests are not billed."),
 ("A result has the type succeeded. What do you know for certain?",
  ["The labels are right", "Claude has answered, and you pay for it", "The answer fits your schema and your rules", "It was not a refusal"], 1,
  "A refusal and a cut-off answer are succeeded as well. Check each answer."),
 ("Where does an MCP server take the customer from?",
  ["From the verified access token", "From a parameter of the tool", "From the system prompt", "From the question of the customer"], 0,
  "Claude writes the parameters, and the customer writes the question. Only the token was made by your login service."),
 ("Your MCP server gets a valid token whose audience is the Orders API. What does it do?",
  ["Accept it, because the signature is right", "Pass it on to the Orders API", "Answer 401", "Accept it for tools that only read"], 2,
  "The token was not made for this server. Without this check, every service that has seen the token could use it here."),
 ("ClaudeAgentOptions(allowed_tools=[\"mcp__orders__get_order\"]) is your only option. What can the agent do?",
  ["Only call get_order", "Nothing until somebody agrees", "Call get_order, but not see other tools", "Call get_order and read files in its folder"], 3,
  "allowed_tools means \"without a question\". The built-in tools still exist, and reading in the working folder is allowed."),
 ("The Agent SDK returns subtype success, 0 tool calls and a friendly text about the order. What do you suspect?",
  ["Claude knew the order already", "The MCP server was not connected", "The budget was too small", "The question was too short"], 1,
  "The SDK continues without the tools of a server that is down. Look at the status in the init message."),
 ("Which work fits a batch?",
  ["An agent that needs three tool calls for each ticket", "The answer to a customer in the chat", "An eval with 5,000 tickets for Monday", "Tickets of a shop with zero data retention"], 2,
  "Independent single requests without a hurry. A batch has no loop, takes time and is stored."),
 ("One app has three tools, and nobody else needs them. What do you build?",
  ["Three Python functions in the app", "An MCP server over HTTP", "An Agent SDK agent with a shell", "An MCP server for each tool"], 0,
  "An MCP server would be one more service without a second user."),
]

MD_DIAGRAMS = {"permissions": '''```mermaid
flowchart TD
    A[Claude wants to call a tool] --> B{Is the tool in the request?}
    B -- "no: tools=[] or disallowed_tools" --> X[No such tool]
    B -- yes --> C{permission_mode is bypassPermissions?}
    C -- yes --> R[It runs]
    C -- no --> D{In allowed_tools?}
    D -- yes --> R
    D -- no --> E{Reads only, inside the working folder?}
    E -- yes --> R
    E -- no --> F{Changes a file inside the folder, and the mode is acceptEdits?}
    F -- yes --> R
    F -- no --> G[Refused: dontAsk at once, default because nobody is there to agree]
```

The MCP server of this example offers `get_order` and `refund_order`, and `allowed_tools` contains only `get_order`. All combinations were measured with `claude-agent-sdk` 0.2.205 on macOS and a scripted model. "Runs" in bold is something that you never wanted:

| Claude wants to call | Built-in tools not set, `default` or `dontAsk` | Not set, `acceptEdits` | Not set, `bypassPermissions` | `tools=[]`, any mode but bypass | `tools=[]`, `bypassPermissions` |
|---|---|---|---|---|---|
| `get_order` | runs | runs | runs | runs | runs |
| `refund_order` | refused | refused | **runs** | refused | **runs** |
| Read `.env` in its own folder | **runs** | **runs** | **runs** | no such tool | no such tool |
| Read a file in another folder | refused | refused | **runs** | no such tool | no such tool |
| Bash: `cat .env` | **runs** | **runs** | **runs** | no such tool | no such tool |
| Bash: `touch made.txt` | refused | **runs** | **runs** | no such tool | no such tool |
| Write a new file | refused | **runs** | **runs** | no such tool | no such tool |

With `disallowed_tools=["mcp__orders__refund_order"]`, `refund_order` disappears from the request in every column. With an empty `allowed_tools`, `get_order` runs only in the two `bypassPermissions` columns.'''}

TURNS = []
