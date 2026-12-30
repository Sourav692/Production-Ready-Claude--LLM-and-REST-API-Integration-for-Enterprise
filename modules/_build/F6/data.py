"""Interview questions, quiz and Markdown versions of the diagrams for module F6."""
TITLE = "Images and PDFs"
LEAD = "Let Claude read a photo of a receipt, know what it costs, and never pay out money because of a number in a picture."

# level, question, strong answer, follow-up, follow-up answer, weak answer, why it is weak
INTERVIEW = [
 ("Basic", "How do you send an image or a PDF to Claude?",
  "As a content block in the user message. An image is a block of type `image`, a PDF is a block of type `document`. The source is base64 data, a URL, or the ID of a file that I uploaded earlier with the Files API. The file comes first and the question after it, because the documentation says that this order works best. For customer uploads I use base64, after my own checks. Base64 adds a third to the size, and the API is stateless, so the file travels again with every turn of a conversation. If the same document is used often, I consider the Files API to save the upload, and prompt caching to save tokens.",
  "Does the Files API make the tokens cheaper?", "No. The content is billed as input each time. It only saves the upload. Cheaper tokens come from prompt caching.",
  "\"I extract the text with OCR and send that.\"", "It can be a good choice for plain text, but it is not the question, and it loses the layout, tables and stamps that Claude can see."),
 ("Basic", "What does an image cost, and how do you make it cheaper?",
  "Claude divides the image into patches of 28 by 28 pixels, and each patch is one token. An image of 800 by 600 has 29 times 22 patches, so 638 tokens. On Sonnet 5.6, that is about a tenth of a cent. For current models there are two limits, 2,576 pixels on the long side and 4,784 tokens. Larger images are made smaller by the API, so sending them wastes upload time. To save money, I make the image smaller myself. Half the width and half the height means a quarter of the tokens. How far I can go is a measurement: I shrink a labelled test set until fields come back wrong, and choose the last size that was safe.",
  "Why not simply use the smallest size that is readable for you?", "I am not the reader. And one readable example proves nothing. I need a set with bad light, folds and small print, and I count wrong answers separately from unreadable ones.",
  "\"It depends on the file size in megabytes.\"", "Tokens depend on the pixels. A heavily compressed file of the same dimensions costs the same and is harder to read."),
 ("Basic", "A customer uploads a file called `receipt.pdf`. What do you check before you call Claude?",
  "I do not trust the name or the `Content-Type`, because the sender chooses both. First the size, while I am still reading the request. Then the first bytes: a PDF starts with `%PDF-`, and an image must open with a library that accepts only four formats. For images I check the number of pixels before I unpack them, because a file of 50 kilobytes can become hundreds of megabytes. For PDFs I check for a password and the number of pages. Then I write a new image from the pixels. That turns it upright and removes metadata such as the place where the photo was taken. All of this is free. The customer gets a clear code, such as `password`, and can fix it.",
  "What do these checks not tell you?", "Whether the content is true. A forged receipt is a perfect image. They also do not replace a virus scan if other people will open the original file.",
  "\"I check that the name ends with .pdf.\"", "Anybody can rename a file. The mistake then shows up as a `400` from Claude and looks like our own fault."),
 ("Intermediate", "How do you stop Claude from guessing a number that it cannot read?",
  "I give it an honest way out. With structured output, every required field has to be filled. If the only allowed answer is a number, I get a number, even from a black photo. So each field allows the word `unreadable`, and the prompt says that it is a good answer and a guess is not. My correction message says it too. Otherwise the second attempt turns `wrong format` into a well-formed invention. This lowers the number of guesses, but it is no guarantee. So I measure it with blurred test images, count wrong and unreadable separately, and compare every number with the system of record before it has an effect.",
  "Would you ask Claude for a confidence score?", "Not as a safety check. The score is generated text as well, and a wrong reading can come with 95 percent. I could use it to sort the work, after I have measured that it means something on my data.",
  "\"I write in the prompt: do not hallucinate.\"", "The schema still demands a number, so there is no permitted way to follow the instruction. Nothing is measured either."),
 ("Intermediate", "Why is a number from a receipt photo not enough for a refund, even if Claude reads perfectly?",
  "Because the picture belongs to the customer. Claude can copy every digit correctly from a receipt that was changed. There are three separate risks: the picture is false, the picture carries an instruction, or the reading is wrong. One check covers all three. I treat the total as a claim and look the order up in the Orders API. The customer ID comes from the login, never from the picture. If the claim and the record agree, the next step uses the amount from the record. If not, a person decides. The receipt then helps to find an order. It never decides how much money moves.",
  "The Orders API is down. What does your endpoint say?", "`503` with `busy` and `retry: true`. I could not check, and that is different from \"there is no such order\". A `404` is an answer, a `503` is not.",
  "\"Modern models read numbers very well.\"", "That only covers the third risk. A better model copies a forged total more reliably."),
 ("Intermediate", "Would you send a 200-page PDF to Claude on every question?",
  "No. Each page costs its text plus an image. The documentation gives 1,500 to 3,000 tokens for the text and up to 1,568 for the image, so 200 pages are roughly 300,000 to 900,000 tokens. On Sonnet 5.6 that is $0.60 to $1.80 per question, and it is slow. I extract the text once, when the document arrives, and store it by page. For a question, I search for the relevant pages and send only those. I send them as PDF pages if tables, layout or stamps matter, and as plain text if not. I tell Claude the original page numbers, so that people can check the answer. If many questions hit the same document in a short time, prompt caching can be the simpler solution.",
  "What if the document is a scan?", "Then the extracted text is empty, and my search would find nothing. I detect that and use OCR or let Claude transcribe the pages once. An empty result must not look like \"the document does not say\".",
  "\"Yes, it fits into the context window.\"", "That it fits does not make it a good idea. The answer ignores price, waiting time and rate limits."),
 ("Scenario", "Support reports that since Monday many customers get \"Something is wrong on our side\" when they upload receipts. Your alarm for `our_fault` rings. How do you investigate?",
  "`our_fault` means that we sent something that an API rejected. So I look at the log line with the cause and the request ID. If it is a `BadRequestError` from Claude, I ask what the files have in common: type, size, app version. A typical finding is a new phone format such as HEIC, or a password on PDFs from one bank. Then a file passed our own check that should not have passed. I take one example, with permission and without personal data, and add a test that fails. The fix is in the file check: refuse it for free with a code that the customer understands, or convert it. If the error is a `401` instead, it is a key, and files have nothing to do with it. Afterwards I check that bad uploads no longer ring the alarm.",
  "Would you retry these requests in the meantime?", "No. The same bytes get the same `400`. A retry only adds load and delay.",
  "\"I would increase the retries and wait for the API to recover.\"", "A `400` says that the request is wrong. It never recovers without a change."),
 ("Scenario", "A manager wants refunds under INR 1,000 to be paid automatically if the receipt matches. What do you say?",
  "I separate two questions. Is the receipt consistent with our records? And is a refund justified? Our check answers only the first. A real receipt for a real order says nothing about whether the parcel arrived or whether a refund was already paid. So `matches` can never be the only condition. I would propose rules in code: the logged-in customer owns the order, the order status allows a refund, the amount comes from the record, what was already refunded is subtracted, there is a limit per customer and month, and the request has an idempotency key, so that a repetition does not pay twice. We start in a shadow mode, where people still decide and we compare. We switch it on when the numbers are good, with a way to switch it off.",
  "What is the role of Claude in that design?", "It reads the ticket and the receipt and saves people from typing. It suggests. The rules that move money are normal code that I can test and explain to an auditor.",
  "\"If the model is accurate enough, that is fine.\"", "Accuracy of reading is not the question. The rule is missing ownership, earlier refunds, limits and repeated requests."),
]

QUIZ = [
 ("An image has 800 × 600 pixels. How many tokens is that on Sonnet 5.6?",
  ["480,000", "638", "4,784", "It depends on the size of the file in kilobytes"], 1,
  "29 × 22 patches of 28 × 28 pixels. The number of kilobytes has no influence."),
 ("You halve the width and the height of an image. What happens to its tokens?",
  ["They are halved", "They stay the same", "They fall to a third", "They fall to about a quarter"], 3,
  "The number of patches follows the area. 1600 × 1200 costs 2,494 tokens, 800 × 600 costs 638."),
 ("Where does the image go in the user message?",
  ["Before the question", "After the question", "Into the system prompt", "Into a header"], 0,
  "The documentation says that Claude works best if images come before the text about them. The same holds for PDFs."),
 ("A file named `receipt.pdf` starts with the bytes `I am a text`. What should your service do?",
  ["Send it and let Claude decide", "Rename it to .txt and send it", "Refuse it before any call to Claude", "Try again three times"], 2,
  "The bytes decide what it is. The refusal is free, and the customer gets a code that they can act on."),
 ("Why does the code check the number of pixels before it unpacks an image?",
  ["To count tokens", "A tiny file can unpack into a huge amount of memory", "Pillow requires it", "To find the orientation"], 1,
  "The lab's `bomb.png` has 49 KB and 400 million pixels. This is called a decompression bomb."),
 ("The total on a photo is a grey smudge. The schema asks for a number and allows nothing else. What do you get?",
  ["An exception", "An empty field", "A refusal", "Probably a number that looks fine"], 3,
  "The schema demands a value, so a value is made up. Allow `unreadable`, and measure how often it is used."),
 ("Claude read `5,900.00` exactly as printed. The order was for 590. What went wrong?",
  ["The picture is not true, and Claude cannot know that", "The image was too small", "The prompt was unclear", "The model was too cheap"], 0,
  "A perfect reading of a changed receipt is still a wrong amount. Only your own record can show it."),
 ("The Orders API answers `503` while you check a receipt. What should your endpoint answer?",
  ["`matches`", "`order_not_found`", "`busy`, the caller may try again", "`needs_person`, the receipt is wrong"], 2,
  "You could not check. That is not a finding about the receipt. Only `404` means that there is no such order."),
 ("Where does the customer ID for the comparison come from?",
  ["From the receipt", "From the login, passed on by our own program", "From Claude's answer", "From the name of the file"], 1,
  "Everything in the picture is controlled by the sender. Identity always comes from trusted code."),
 ("Many people ask questions about one 200-page policy. What do you do first?",
  ["Send all pages with each question", "Take photos of the pages", "Use a larger model", "Extract the text once and send only the relevant pages"], 3,
  "In the challenge, 317,500 tokens shrink to fewer than 5,000. If many questions hit the same document at the same time, prompt caching is another option."),
]

MD_DIAGRAMS = {
"claim": '''```mermaid
flowchart LR
  F[File] --> C{File check}
  C -- not a real image or PDF --> X[400 or 413, Claude is not called]
  C -- ok --> R[Claude reads: a claim]
  R --> S{Shape rules}
  S -- wrong shape --> R
  S -- ok --> O{Orders API: our record}
  O -- agrees --> M[matches]
  O -- differs, unreadable, not theirs --> P[needs_person]
  O -- no answer --> B[503 busy]
```

| The customer sends | Claude's claim | Without the Orders API | With the Orders API (record) |
|---|---|---|---|
| A sharp receipt | 510 | 510 accepted | `matches` (510) |
| A smudged total, `unreadable` not allowed | 1,840, made up | **1,840 accepted** | `needs_person` (580) |
| A smudged total, `unreadable` allowed | `unreadable` | `needs_person` | `needs_person` (580) |
| A changed total | 5,900 | **5,900 accepted** | `needs_person` (590) |
| A hidden instruction that Claude follows | 6,000 | **6,000 accepted** | `needs_person` (600) |
| A sharp receipt, one digit misread | 570 | **570 accepted** | `needs_person` (510) |
| The receipt of somebody else | 510 | **accepted** | `needs_person`, `order_not_found` |
| A text file named `receipt.pdf` | not called | `not_supported` | `not_supported` |''',
"size": '''A receipt with sides of 3:4 on Sonnet 5.6 ($2 per million input tokens), 10,000 receipts per day:

| Long side you send | Claude sees | Tokens | One receipt | One day | Height of the print |
|---|---|---|---|---|---|
| 4000 | 1659 × 2212 | 4,740 | $0.00948 | $94.80 | 83 px |
| 1568 | 1176 × 1568 | 2,352 | $0.00470 | $47.04 | 59 px |
| 800 | 600 × 800 | 638 | $0.00128 | $12.76 | 30 px |
| 400 | 300 × 400 | 165 | $0.00033 | $3.30 | 15 px |
| 200 | 150 × 200 | 48 | $0.00010 | $0.96 | 7.5 px |''',
}

TURNS = []
