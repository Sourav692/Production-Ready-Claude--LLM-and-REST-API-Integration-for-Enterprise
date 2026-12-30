TITLE = "Authentication"
LEAD = "Put a login on the Orders API, then keep 50 requests logged in with a single token."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "What is the difference between authentication and authorization?",
  "Authentication answers who you are. Authorization answers what you may do. They fail differently. If a token is missing or expired, the API returns 401, and the client may get a new token and try once more. If the token is fine but lacks permission, the API returns 403, and a new token will not help. I keep them apart in code too. One function turns a token into a caller. Another checks that this caller has the scope, and that the record belongs to them.",
  "Why might an API return 404 when a user asks for someone else's order?",
  "A 403 confirms that the order exists. With 404 the answer is the same for a foreign order and for one that does not exist, so nobody can search for valid IDs.",
  "\"They are both about logging in. 401 and 403 mean access denied.\"",
  "It misses that one can be fixed by a new token and the other cannot, which decides what the client should do."),
 ("Basic", "What must an API check in a JWT before it trusts it?",
  "First the signature, with an algorithm that my code fixes and never takes from the token's header. Then exp, so that it is still valid. Then iss, so that it comes from the login server I trust. Then aud, so that it was meant for my API and not for another one. A missing claim must count as a failure. I also check the type, so that an ID token is not accepted as an access token. Only after that do I read the scopes and the subject.",
  "Is the content of a JWT secret?",
  "No. It is Base64, which anyone can decode. The signature shows that nobody changed it. Personal data does not belong in it.",
  "\"I decode it and check that it has not expired.\"",
  "Decoding proves nothing. Anyone can write a token with any user in it and a date in the future."),
 ("Basic", "When would you use an API key, and when OAuth client credentials?",
  "A key is fine for simple service-to-service calls, especially when the provider offers nothing else. I keep it in a secret manager, give it the smallest rights and rotate it. With client credentials, the long-lived secret goes only to the token endpoint, and all other calls carry a token that lives for minutes and has limited scopes. A leaked token is then a small problem. The cost is a login step, a cache and a refresh. If the platform supports workload identity, I prefer that, because there is no stored secret at all.",
  "How do you rotate a secret without downtime?",
  "Two must work at the same time. I create the new one, roll it out, check in the logs that the old one is unused, and then revoke it.",
  "\"OAuth is more secure, so I would always use OAuth.\"",
  "It gives no reason and ignores the cost. A client secret in a public repository is as bad as a leaked key."),
 ("Intermediate", "Fifty concurrent requests find an expired token. What happens, and how do you prevent it?",
  "Without care, all fifty ask for a new token. The login server limits them with 429, and requests fail although the credentials are right. I keep one cached token per process. If it is still good, I return it without a lock. If not, I take an asyncio.Lock, look at the cache again, and only then fetch. The second look matters, because the other 49 were waiting while the first one refreshed. I also refresh some seconds early, and I remember a failed login briefly so that the waiting requests do not each try again.",
  "What changes with ten processes?",
  "Each process has its own lock and token, so there are ten refreshes. That is usually fine. Adding some randomness to the refresh time spreads them. A shared cache is possible, but it puts a live token in one more system.",
  "\"I add a lock around the refresh.\"",
  "With a lock alone, the fifty requests refresh one after another. That is still fifty logins, and it is slower."),
 ("Intermediate", "Your client gets a 401 although its token has not expired. What do you do?",
  "I get a new token and repeat the request once. The server may have changed its signing key or revoked the token. A repeat is safe even for a POST, because a 401 is given before any work is done. If the second answer is also 401, I stop and return the error, because the cause is something else: a wrong audience, a disabled client or a clock problem. Under load, I tell the cache which token was refused. Then the first request refreshes, and the others use the result.",
  "How do you find the cause?",
  "From the server's log. It records the kind of failure, such as an expired token or a bad signature, with the request ID and without the token itself.",
  "\"I retry with exponential backoff until it works.\"",
  "Waiting does not repair a wrong credential, and repeated failed logins can lock the account."),
 ("Intermediate", "Explain authorization code with PKCE. What does PKCE protect against?",
  "The app creates a random verifier and sends only its SHA-256 hash, the challenge, with the browser to the login page. The person logs in there, so the app never sees the password. The browser comes back with a short-lived code. The app then sends the code and the original verifier straight to the token endpoint, which hashes the verifier and compares. PKCE protects against a stolen code. The code travels through the browser and may leak, but without the verifier it is useless. I also check the state value and register the exact redirect address.",
  "Is PKCE needed when the app has a client secret?",
  "RFC 9700 recommends it there too. The secret proves which app is calling. PKCE proves that it is the same login attempt that started the flow.",
  "\"PKCE encrypts the code so nobody can read it.\"",
  "Nothing is encrypted. The code can be read, but it cannot be used without the verifier."),
 ("Scenario", "Whose identity should an agent use to call an external API, its own or the user's?",
  "For the user's data, the user's delegated token. Then the API itself enforces what this person may see. If a prompt injection makes the model ask for another customer's order, the API says no. For work that belongs to nobody in particular, such as a nightly sync, a service account with narrow scopes is right. If only a service account exists for user data, my code must check the user's permission on every call, with the identity from the verified session. The model never supplies the user ID or the tenant.",
  "The user's token expires in the middle of a long agent run. What then?",
  "If I hold a refresh token, stored encrypted on the server, I renew it. If not, I stop at a safe point, save the state and ask the user to log in again. I do not switch to the service account, because that would silently widen the rights.",
  "\"The agent has a service account, and the system prompt tells it to look only at the user's own data.\"",
  "A prompt is not a permission check. One successful injection opens every customer's data."),
 ("Scenario", "You find an access token and a client secret in the application logs. What do you do?",
  "I treat both as leaked. First I limit the damage: I create a new client secret, roll it out and revoke the old one. The token expires on its own within minutes. If it lives longer, I revoke it or rotate the signing key. Then I check who could read those logs and whether the credentials were used from unusual places. Next I fix the cause, usually a line that logs whole requests or headers, and remove the values from the stored logs. Last, I add a test that runs the login with debug logging and fails if a secret appears.",
  "Why not only delete the log lines?",
  "Copies exist in backups, exports and other people's searches. Deleting does not take back what somebody has read. Only revoking does.",
  "\"I delete the logs and tell the team to be careful.\"",
  "The secret still works, and nothing stops the same line from being written tomorrow."),
]

# question, options, index of the right one, explanation
QUIZ = [
 ("A valid token lacks the scope `refunds:write`. What should the API answer to a refund?",
  ["`401`", "`403`", "`404`", "`429`"], 1,
  "The caller is known, and may not do this. A `401` would tell the client to get a new token, which would have the same scopes."),
 ("Which statement about a signed JWT is true?",
  ["Only the server can read its content", "Its content cannot be changed without breaking the signature", "It stays valid until the user logs out", "It must be stored in the database"], 1,
  "The signature shows changes. It does not hide anything, and without an extra lookup the token works until `exp`."),
 ("Your API accepts a correctly signed, unexpired token with `aud: billing-api`. What is wrong?",
  ["Nothing, the signature is valid", "The token is too old", "A token meant for another system works on yours", "The scope is missing"], 2,
  "The audience names the API the token is for. Without that check, a leak in the billing system opens yours too."),
 ("Fifty tasks wait for a lock, and each fetches a token once it gets the lock. How many logins?",
  ["1", "2", "10", "50"], 3,
  "The lock only puts them in a queue. Each one must look at the cache again after it gets the lock."),
 ("Why take the algorithm from your own code and not from the token's header?",
  ["The sender controls the header", "The header is encrypted", "It is faster", "Headers have no algorithm field"], 0,
  "Whoever writes the token also writes its header. A header that says `none` would otherwise switch the check off."),
 ("A refund `POST` gets `401`. The client fetches a new token and sends the refund once more. Is this safe?",
  ["No, a `POST` must never be repeated", "Only on weekdays with low traffic", "Yes, a `401` is given before any work is done", "Only if the refund is small"], 2,
  "The API refused the request at the door, so no refund was made. That differs from a timeout, where the work may be done."),
 ("Where may a client secret appear?",
  ["In the URL of the token request", "In the system prompt", "In a debug log, if the log is internal", "In a secret manager and in the `Authorization` header to the token endpoint"], 3,
  "URLs and logs are read by many systems and people, and a prompt can be repeated by the model."),
 ("What makes a stolen authorization code useless under PKCE?",
  ["It is encrypted", "The thief lacks the verifier", "The code contains the thief's address", "The browser deletes it"], 1,
  "The server hashes the verifier it receives and compares it with the challenge from the start of the login."),
 ("An agent works for customer A. The model calls a tool with `customer_id` set to B. What decides whose data is read?",
  ["The model's argument", "The last message in the chat", "The identity in the verified session or the user's token", "The system prompt"], 2,
  "The model's output is untrusted input. Identity comes from your login code only."),
 ("Why does the client replace a 60-second token after 50 seconds?",
  ["So that it does not expire on the way to the API", "Because OAuth requires it", "To use up the rate limit evenly", "Because clocks run 10 seconds fast"], 0,
  "A token that is valid when you send it can expire before the API checks it. The margin costs a few extra logins."),
]

MD_DIAGRAMS = {
"jwt": '''Each row is one token. The last column shows what happens if you leave out the check that catches it.

| Token | Caught by | Without that check |
|---|---|---|
| Good token | Nothing, it passes | It passes |
| Someone edited the scope | Signature | **The attacker chooses their own rights** |
| Header says `alg: none`, no signature | Fixed algorithm | **Anyone can write a token** |
| Expired an hour ago | `exp` | **A leaked token works forever** |
| Signed for the staging login server | `iss` | **Staging users get into production** |
| Issued for the billing API | `aud` | **Billing's tokens open the orders** |

Each check catches one kind of bad token, and the others do not notice it. If the signature is not checked, the fixed algorithm does not help either, because nobody looks at the signature.''',
"refresh": '''```mermaid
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

The third row shows why the last step exists. When the login fails, the second look finds no token, so every waiting request tries again. (The real client also retries a few times inside each login. That is left out here.)''',
}

TURNS = [
 ("App", "creates a verifier, and sends the browser to the login page with the challenge and a random state"),
 ("Person", "logs in at the login server and agrees"),
 ("Login server", "sends the browser back to the app with a code and the same state"),
 ("App", "checks the state, then sends the code and the verifier straight to the login server"),
 ("Login server", "hashes the verifier, compares it with the challenge, and returns a token for this person"),
]
