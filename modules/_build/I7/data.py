"""Interview questions, quiz and Markdown version of the diagram for module I7."""
TITLE = "Enterprise systems: Salesforce, ServiceNow, Jira and SAP"
LEAD = "Hide four query languages, four ways to turn a page and four logins behind one tool with one parameter."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "How do you connect an agent to several enterprise systems?",
  "I write one adapter for each system. It knows the query language, the pages, the field names and the login, and it returns one small shape that I have defined: system, ID, title and status. The agent gets a single narrow tool, for example find_cases with the system as its only parameter. Claude chooses from a fixed list. The customer comes from the login and is translated into the ID of each system with a table, so Claude never sees it. Results are short, at most eight cases, and they say when there are more. For a fifth system, I add an adapter and one line in a table. In my project, the agent code did not change for that.",
  "Why not one tool for each system?", "That works too, as long as each one is narrow. With one tool, the description and the shape exist once, and the prompt does not grow with each system. If the systems answer different questions, separate tools are better.",
  "\"I give Claude the API documentation, and it calls the right endpoint.\"", "Each mistake in a query is then a mistake in production, with an account that can see all customers."),
 ("Basic", "What is query injection in a REST API, and how do you prevent it?",
  "SaaS APIs often take a whole query as text, such as SOQL in Salesforce or JQL in Jira. If I put a value into that text without care, the value can add conditions. With a quote and an OR, somebody gets the cases of all customers. I prevent it in two ways. If the value is an ID, I allow only its exact form, for example 32 hexadecimal characters, and refuse everything else before the request. If it must be free text, I escape it by the rule of that language. In SOQL, this is a backslash before a backslash and before a quote. And Claude never writes a query.",
  "The HTTP library encodes the parameters. Is that not enough?", "No. It makes sure that the text arrives in one piece. The other system then reads it as a query, with the attack inside.",
  "\"This is only a problem with SQL databases.\"", "Every language that mixes instructions and values has it. The effect in Salesforce is the same: rows of other customers."),
 ("Basic", "How do you read all pages of a list from an API?",
  "I look up how this system marks its last page, because all of them differ. Salesforce sends a link and a field done. Jira sends a token, and the last page has none. SAP sends a link in a field called __next. ServiceNow works with an offset and has the total in a header. I never decide by the number of rows. ServiceNow removes rows that I may not see after it has cut the page, so a page can be empty and the next one full. I also sort by a unique field, and I stop early when the agent has enough.",
  "The next page comes as a full link. What do you look out for?", "My request carries a login. I take only the path and the query from the link and keep my own host. Otherwise, a changed answer could send my login to another server.",
  "\"I read until a page has fewer rows than the limit.\"", "In ServiceNow and Jira, a short page can be in the middle. You lose the rest without an error."),
 ("Intermediate", "ServiceNow answers with 200 and rows that you did not ask for. How can that happen, and what do you do?",
  "By default, ServiceNow leaves out a part of the query that is invalid. A typing error in a field name means that there is no filter, and the answer has the rows of everybody. So I treat the filter as a wish. I request the fields that I filter by, and compare them in each row with my question. If one row does not fit, the adapter stops with an error. I do not remove the row and go on, because then nobody learns about the mistake, and other rows may be missing. I also have a test that misspells the field on purpose and expects the error. There is a system property that returns no rows for invalid queries, but it belongs to the administrators.",
  "Is that check not expensive?", "It is a comparison of two texts for each row. The request itself takes far longer.",
  "\"I test the query carefully before the release.\"", "Somebody can rename or remove a field in ServiceNow next year. Your tested query is then invalid, and you get everything."),
 ("Intermediate", "How do you handle limits that are shared by the whole company?",
  "First I find out what is counted. In Salesforce, it is all API requests of the company in 24 hours. If my agent uses them up, the sales team stops working too. Salesforce sends the used and the allowed number with each answer. My client reads them and pauses at 90 percent, so that the rest is left to the others. After five minutes, it lets one request through to look again. At the limit itself, Salesforce sends a 403 with an error code and not a 429, and I do not repeat it. Jira sends a 429 with a time, and there I wait. During a pause, the agent says that it could not check this system.",
  "And if there are ten workers?", "Each reads the same header, so each one stops by itself. If I need an exact share for our program, I count in a common store, as I would for the limits of the Claude API.",
  "\"I repeat with exponential backoff.\"", "This helps with a limit for seconds. A daily limit is still there after a minute, and each repeat makes it worse where refused requests are counted."),
 ("Intermediate", "Which account does your integration use in the other systems?",
  "A separate integration user for each system, and never the account of a person. It gets only the rights that the adapter needs, for example reading cases. Then an error in my code can do limited damage, the log of the other system shows which program was there, and nothing breaks when an employee leaves. For Salesforce, I use the OAuth client credentials flow: the client ID and the secret give an access token, and the token acts as the integration user. Such a user sees many customers. So the separation between customers is the job of my code: the customer comes from the login, and each row is checked.",
  "When would you act in the name of the person who asks?", "If employees use the agent and each may see different things. Then I want the other system to check the rights, and I use a login flow with the consent of the person. You built that in the challenge of F2.",
  "\"I use an administrator account, so that there are no problems with rights.\"", "Every bug and every stolen secret then has the power of the administrator."),
 ("Scenario", "A customer exists in Salesforce and in ServiceNow, with two different addresses. Which one does your agent use?",
  "That is a decision of the business and not of the code. I ask who is responsible for the address, and we write down one system of record for each field. The billing address could belong to SAP and the location of a device to ServiceNow. Until there is a decision, the agent shows both values with their source and marks the conflict for a person. It does not take the newer one, because newer does not mean right. For changes, the agent writes only to the system of record, after a check by our policy, and the other systems get the value from there. It never writes to both. If the second write fails, we have created the difference ourselves.",
  "The business says that the newest value always wins. What do you ask?", "How we know which one is newer. A nightly import can set a new date on an old address. I would show them ten real conflicts before we decide.",
  "\"I let Claude decide which address looks more plausible.\"", "Claude cannot know it, and nobody could explain the decision later."),
 ("Scenario", "SAP answers with a 504 when your agent creates an order. What does your code do?",
  "It does not send the order again. A 504 means that the answer got lost, and the order may exist. Before the first attempt, I have stored a reference of our own and sent it in a field of the order. After the error, I search for an order of this customer with this reference. If there is one, I take its number. If not, I get a new CSRF token with its cookies and create the order. The first run works in the same way, so there is no special path for errors. If the search itself does not work, the state is unknown, and a person has to look. The customer gets a message that we are checking the order, and not that it failed.",
  "Two workers do this at the same moment. What happens?", "Both could find nothing, and both would write. So only one worker may handle a ticket. In my project, the job queue does this with a lease.",
  "\"I retry three times. SAP will notice a duplicate.\"", "SAP does not know that both requests mean the same order. Two orders are perfectly valid."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("A fifth system is added. Which file of the agent has to change?",
  ["None. The tool is built from the table of systems", "agent.py", "The system prompt", "mock_claude.py"], 0,
  "The list in the schema and the descriptions come from SYSTEMS. You write an adapter and add a line."),
 ("ServiceNow gets a query with a misspelled field. By default, what does it do?",
  ["It sends a 400", "It sends an empty list", "It guesses the right field", "It ignores this condition and sends the other rows"], 3,
  "The answer has status 200 and too many rows. Only a check of the rows shows it."),
 ("The first page has a limit of 20 and contains 0 rows. The total is 22. What do you do?",
  ["Finish, nothing was found", "Ask again with a smaller limit", "Ask for the rows from offset 20", "Repeat the same request"], 2,
  "The rows at the first 20 positions are hidden from our account. Two positions are left."),
 ("Which value may go into a ServiceNow query without escaping?",
  ["An ID that consists of 32 characters from 0-9 and a-f", "An e-mail address", "Everything that httpx has encoded", "Text from Claude"], 0,
  "An ID in this exact form cannot contain a character of the query language."),
 ("One of 50 rows belongs to another customer. The adapter should",
  ["remove the row and go on", "stop with an error", "ask Claude whether the row fits", "write a log line and send all 50"], 1,
  "The filter did not work. Then the other rows cannot be trusted either, and somebody must find out why."),
 ("Salesforce answers 403 with REQUEST_LIMIT_EXCEEDED. What does it mean?",
  ["The integration user has too few rights", "The token has expired", "The company has used its requests for the last 24 hours", "The query has too many conditions"], 2,
  "It looks like a problem with rights. The error code says what it is, and repeating does not help."),
 ("SAP refuses a write with 403 and x-csrf-token: Required. The token was sent. What is missing?",
  ["A role in SAP", "A newer API version", "An API key", "The cookies that came with the token"], 3,
  "The token is only valid together with its session. Use the same client for both requests."),
 ("The answer to a POST was lost. What comes first?",
  ["Look for an order with our reference", "Send the POST again", "Tell the customer that the order failed", "Get a new access token"], 0,
  "The order may exist. Only a search can tell."),
 ("Why does the client ignore the host in the link to the next page?",
  ["The host is always wrong", "Our login would be sent to whatever host the answer names", "httpx cannot follow full links", "It saves time"], 1,
  "The link is data from outside. Path and query are enough to get the next page."),
 ("Two systems have a different e-mail address for one customer. Who decides which is right?",
  ["Claude", "The system with the newer date", "The business, for each field", "The first system that answers"], 2,
  "Each field has one system of record. The agent shows a conflict and does not solve it."),
]

MD_DIAGRAMS = {
"pages": '''```mermaid
flowchart LR
  Q["Query: caller_id = Asha"] --> F{"Condition valid?"}
  F -- "yes" --> M["Matching rows"]
  F -- "no" --> E["Condition ignored: rows of everybody"]
  M --> L["Cut the page: offset, limit"]
  E --> L
  L --> A["Remove rows that our account may not see"]
  A --> R["Answer with 200"]
  R --> C{"Our check: does each row fit?"}
  C -- "yes" --> N["Next offset, until the total is reached"]
  C -- "no" --> S["Stop with an error"]
```

ServiceNow has 12 incidents. Asha reported ten of them, and our account may see five of these. The first columns are the choices:

| Filter | The program stops at | Checks rows | Page size | Result |
|---|---|---|---|---|
| Correct | the total | Yes | 4 | 5 incidents, complete, after 3 requests |
| Correct | first empty page | Yes | 4 | "Nothing is open". The first page has only hidden rows |
| Correct | first page that is not full | Yes | 6 | 2 incidents. 3 are missing |
| Correct | first empty page | Yes | 20 | 5 incidents. A large page hides the mistake |
| Misspelled | the total | No | 4 | 7 incidents. 2 belong to other people |
| Misspelled | the total | Yes | 4 | Stopped with an error at "Laptop stolen, police report" |
| Misspelled | first empty page | Yes | 4 | "Nothing is open". Two mistakes hide each other |
'''}
TURNS = []
