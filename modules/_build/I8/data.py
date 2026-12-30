"""Interview questions, quiz and Markdown version of the diagram for module I8."""
TITLE = "Legacy systems: SOAP and files"
LEAD = "Connect a warehouse that speaks XML and a bank that sends a file every night, and let the agent say how old its data is."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What is SOAP, and how does a call differ from a REST call?",
  "SOAP is an older protocol for calling operations on another system. Every request is an XML envelope with a body, sent by POST, usually to one single address. The name of the operation is in the body, and in SOAP 1.1 there is also a header called SOAPAction. A WSDL file describes all operations and types, so it plays the role of an OpenAPI file. Errors come as a Fault element inside the envelope. In SOAP 1.1 over HTTP, each fault has the status 500, even if my question was wrong. So I cannot decide by the method or the status, as I would with REST. I have to look into the answer.",
  "Would you use a library?", "For one operation with two fields, httpx and a safe XML parser are enough, and I see every byte. For a large WSDL with nested types or signed messages, I take zeep. In both cases, it stays behind my own small function.",
  "\"SOAP is REST with XML instead of JSON.\"", "It misses the two points that break programs: one address with POST for everything, and status 500 for mistakes of the caller."),
 ("Basic", "How do you import a CSV file that a partner puts on a server every night?",
  "First I make sure that the file is finished. The partner uploads it and then adds a second file, for example with the ending .done, which holds the number of rows. I then check a checksum to see if I have loaded this file before. I read it with a real CSV parser and one fixed encoding, and compare the columns and the number of rows with the agreement. I check each row and put bad ones into a separate table with the reason. The good rows, the bad rows and the checksum are saved in one transaction. So a crash leaves nothing behind, and a second run is harmless. And I store the day that the file covers.",
  "The partner cannot send a marker. What now?", "A final rename also works: they upload under another name and rename at the end. If they can do neither, I wait until the size has not changed for some minutes. This is a guess, so I also want a last line with the number of rows.",
  "\"A job runs at 2:00, reads the file with split(',') and inserts the rows.\"", "At 2:00, the upload may be half done. A comma inside a name moves all columns, and a second run inserts everything twice."),
 ("Basic", "Your agent answers from a file that arrived last night. What does it have to say?",
  "It has to say which day the data covers. The tool gives the date in each result, in a field as_of, and also the age in days. The description of the tool and the prompt say that Claude must always name the date and may not say now or today. The date comes from the file and not from the time of the import, since an old file can arrive late. If nothing was found, the sentence is: until this date, the bank had not reported a payment. It is not: you have not paid. If the newest file is older than two days, the result has a field outdated, and Claude says that newer payments may be missing.",
  "Who checks that Claude does this?", "Tests on the tool prove that the date is in the result. If Claude leaves it out, only an evaluation with real answers shows it. For an important case, my own code can add the sentence with the date.",
  "\"The agent answers from our database, so the data is current.\"", "The database is current only for the moment of the import. The customer paid at noon, and the agent tells them that they did not."),
 ("Intermediate", "A SOAP call returns status 500. Do you retry?",
  "I read the body first. If it is a Fault with the code Client, my question is wrong, for example an unknown product number. The same message will fail again, so I do not repeat it. I turn it into a clear answer for the agent: there is no such product. If the code is Server, the problem is on their side, and a second attempt may work. The same holds for a 502 with an HTML page from a proxy, or for a timeout. But I repeat only if the operation changes nothing. SOAP sends everything as POST, so the method does not tell me. In my client, each call has to say whether it is only reading.",
  "Who guarantees that the code is right?", "Nobody. Some servers send Server for everything. Then I need a list of their own error codes from the detail element. Until I have it, reading calls are repeated at most three times, which costs time and breaks nothing.",
  "\"Yes, 5xx errors are always temporary.\"", "In SOAP 1.1, an unknown product is a 500 as well. The program asks three times, waits in between, and then tells the customer that the system is down."),
 ("Intermediate", "What are the security risks of XML, and what do you do about them?",
  "There are two directions. When I write XML, a value could contain a tag. I escape each value, and for an ID I also check its exact form before. When I read XML, the danger is the DTD, a part at the top that can define entities. Entities can grow to gigabytes from a few lines, or in some parsers read local files or call other addresses. SOAP does not allow a DTD, so I refuse every message that has one. In Python, defusedxml does this. Python's own parser uses Expat, and new versions of Expat limit the growth. I do not want to depend on the version that happens to be installed. The size and the time limit of the request matter too.",
  "Is defusedxml still maintained?", "The last stable release is from 2021. The code is small and does one thing: refuse DTDs, entities and external references. I would check once a year whether it still works with our Python version.",
  "\"The warehouse is an internal system, so its answers are safe.\"", "Internal systems get attacked too, and their answers contain text that came from outside. The check is one parameter."),
 ("Intermediate", "Why do you need a transaction for the import, if you already have a checksum?",
  "They protect against different things. The checksum stops the same file from being loaded twice. The transaction makes sure that the file is there completely or not at all. The two have to be together. If I save the checksum first and the program dies after half of the rows, the next run says that it has seen this file, and the other half is missing for ever. If I save the checksum afterwards in a second transaction, the rows may be there twice, or a counter may be wrong. In one transaction, both appear at the same moment. I test this by killing a process in the middle and looking at the database.",
  "The file has 50 million rows. Do you still use one transaction?", "I would load it into an empty side table in pieces, check it there, and then switch or merge in one short transaction. The rule stays the same: readers never see half a file.",
  "\"I use upserts, so I can simply run it again.\"", "That repairs the rows only if somebody runs it again. With a saved checksum nobody does. And in between, the agent answers from half a file."),
 ("Scenario", "A bank's core system only has SOAP and a nightly file. Can you still build an agent on it?",
  "Yes, if we promise only what the data allows. I would put a small REST service in front of the old system. It uses SOAP for the few questions that need a live answer, for example the status of one card, and the nightly file for the rest. So the agent sees clean tools, and the old system sees one well-behaved caller. That service limits the load: a short cache, one request for many equal questions, and a fixed number at the same time. Before that, I ask the owners how much traffic the core can take, and when its maintenance window is. Every answer from the file names its date. I start with reading only. Writing comes later, for one operation, with an approval and a key against duplicates.",
  "The business wants live balances for all customers. What do you say?", "I show what is possible: a live question for one customer who is asking, and not for all. If they need more, the core has to send events or a second system has to hold the balances. That is a separate project with its own cost.",
  "\"No, first the bank has to modernise its core system.\"", "That can take years. A careful adapter gives value in weeks, and it is also the first step of the replacement."),
 ("Scenario", "On Monday morning, the agent tells hundreds of customers that their payment has not arrived. They paid on Friday. How do you investigate?",
  "First I stop the damage: I switch the payment tool off, so that the agent says that it cannot check payments. Then I look at the age of the data. Is there a file for Friday, Saturday and Sunday? If one is missing, I ask if the partner sends files at the weekend at all. If a file is there, was it refused, and why? The log and the exit code of the import tell me. Then I compare the number of rows with the days before. A file that is half as long points to an upload that broke off. Then I take one real order and follow it: is it in the file, in the rejects, in the table? In the end, I change the cause and add a test. I also want an alarm for a missing file, because customers should not be the ones who find it.",
  "The file was there and complete, but older than expected. What was wrong with the answer?", "The agent did not name the date, or it named the day of the import. With \"as of Thursday\", every customer would have understood it.",
  "\"I import the file again.\"", "Without the cause, it happens again. If the file is marked as seen, the second import also does nothing."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("A SOAP 1.1 answer has status 500 and the fault code Client. What do you do?",
  ["Repeat it after a pause", "Do not repeat it. Something in the question is wrong", "Repeat it with GET", "Tell the customer that the system is down"], 1,
  "SOAP 1.1 sends every fault with 500. Client means that the same message will fail again."),
 ("Which value decides if a SOAP call may be repeated after a timeout?",
  ["The HTTP method", "The SOAPAction header", "The number of attempts so far", "Whether the operation changes something"], 3,
  "All calls are POST. Only you know that GetStock reads and ReserveStock does not."),
 ("Why does our parser refuse every answer with a DTD?",
  ["SOAP does not allow one, and attacks with entities need it", "It makes the answer longer", "Python cannot read it", "The WSDL forbids it"], 0,
  "A real SOAP answer never has one, so the strict rule costs nothing."),
 ("When is the file from the bank ready to be read?",
  ["As soon as it appears", "After five minutes", "When the .done file is there and the number of rows is right", "When it is larger than zero bytes"], 2,
  "The marker says that the upload has ended. The number shows whether everything has arrived."),
 ("The import dies after half of the rows, inside a transaction. What does the next run find?",
  ["Half of the rows", "The state from before the import", "All rows without the checksum", "A locked database"], 1,
  "The rows, the rejects and the checksum were not committed, so none of them exists."),
 ("One row of 2,000 has no amount. What is right?",
  ["Refuse the whole file", "Set the amount to 0", "Ask Claude for the amount", "Set the row aside with its line and reason, and load the others"], 3,
  "One bad row should not stop 1,999 good ones. If a quarter of all rows is bad, the file itself is the problem."),
 ("A file from last Thursday arrives today, after Friday's file. What happens to an order that is in both?",
  ["Friday's row stays", "Thursday's row wins, because it came last", "The order is deleted", "Both rows are stored"], 0,
  "The day of the file decides, and not the time of the import."),
 ("The payment file has no entry for ord_0777. What should the agent say?",
  ["\"You have not paid.\"", "\"Your payment has failed.\"", "\"As of December 28, the bank had not reported a payment.\"", "\"Your payment arrives today.\""], 2,
  "The file knows only what the bank reported until its day. Everything else is a guess."),
 ("Two rows for ord_0004 have different amounts. What does our import do?",
  ["It takes the last one", "It sets both aside", "It takes the higher one", "It adds them up"], 1,
  "The file contradicts itself. A person at the bank can say which row is right, and our code cannot."),
 ("In which case is zeep a better choice than your own envelope?",
  ["One operation with two fields", "The answers are in JSON", "The server is slow", "A WSDL with forty operations and nested types"], 3,
  "The library reads the types from the WSDL. For one small call, it brings more code than it saves."),
]

MD_DIAGRAMS = {"import": '''```mermaid
flowchart TD
    A[File appears] --> B{Is the .done file there?}
    B -- no --> W[Wait for the next run]
    B -- yes --> C{Seen before?}
    C -- yes --> X[Do nothing]
    C -- no --> D{Encoding, columns and<br/>number of rows right?}
    D -- no --> P[Load nothing, call a person]
    D -- yes --> E[Set bad rows aside]
    E --> F[One transaction:<br/>rows, rejects, checksum]
    F -- program dies --> A
    F -- done --> G[Agent says: as of the day of the file]
```

What happens if one rule is missing. Yesterday's file is already loaded, and today's has four orders:

| Tonight | Missing rule | What is in the database | Answers of the agent |
|---|---|---|---|
| We look while the file is still arriving | Wait for `.done` | Two of four rows | 2 of 4 wrong, "as of today" |
| The file is cut off, but marked as finished | Compare the number of rows | Two of four rows | 2 of 4 wrong, "as of today" |
| Our import dies in the middle | One transaction | Two rows and the note "seen", for ever | 2 of 4 wrong, "as of today" |
| Yesterday's file arrives after today's | An old file never replaces newer rows | Two old states | 2 of 4 wrong, "as of today" |
| Any of these | None | All rows, or the state of yesterday | All right for their date |'''}

TURNS = []
