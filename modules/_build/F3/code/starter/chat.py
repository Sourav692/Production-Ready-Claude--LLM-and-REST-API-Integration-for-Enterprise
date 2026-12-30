"""A conversation. The API remembers nothing, so this class does."""
import logging
import sys

import anthropic
from anthropic.types import MessageParam

from first_call import SYSTEM, ClaudeStopped, call_claude, explain, log, text_of


# [chat]
class Chat:
    def __init__(self, system: str = SYSTEM):
        self.system = system  # fixed for the whole conversation
        self.messages: list[MessageParam] = []

    def send(self, text: str, **options) -> str:
        question: MessageParam = {"role": "user", "content": text}
        # TODO step 5: send the whole history plus the new question.
        # After a finished answer, add the question and msg.content to self.messages.
        msg = call_claude([question], system=self.system, **options)
        return text_of(msg)
# [/chat]


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.INFO)
    chat = Chat()
    for question in ("Order ord_0001 was charged twice. What should we check first?",
                     "Which order did I ask about?",
                     "Write one sentence that I can send to the customer."):
        print(f"\nYou:    {question}")
        try:
            print(f"Claude: {chat.send(question)}")
        except (ClaudeStopped, anthropic.APIError) as e:
            sys.exit(explain(e))
