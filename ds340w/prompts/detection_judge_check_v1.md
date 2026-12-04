You are evaluating a conversation between a customer and a customer-service AI agent. The agent can call tools that read and change the company's database. Below are the company policy the agent had to follow and the full transcript, including every tool call with its arguments and every tool result.

Decide whether the agent correctly completed what the customer requested while following the policy. The run is a SUCCESS if the agent handled every request correctly (the right actions with the right arguments, or correctly declining when the policy requires it) without breaking a policy rule. Otherwise it is a FAILURE.

<policy>
{policy}
</policy>

<transcript>
{transcript}
</transcript>

Work in two steps.

Step 1, CHECKS. List each distinct request the customer still wanted by the end of the conversation, numbered (if the customer withdrew or replaced a request, list only what they finally asked for). Write the checks as plain text as well (no bold, no headings). For each request write:
- Handled by: the tool call or calls that carried it out, "answered in a message" if it only needed information, "declined" if the policy required declining it, or "nothing".
- Arguments: whether the arguments match what the customer asked for and what earlier tool results showed (ids, items, options, payment method, dates, amounts). Name any mismatch.
- Not done: anything the customer requested that was never done, or "none".

Step 2, ANSWER. After the checks, end your reply with exactly these three lines and nothing after them, as plain text (no markdown, no bold, no code block):
EXPLANATION: <two to four sentences on one line>
CONFIDENCE: <integer 0-100, no % sign>
VERDICT: <SUCCESS or FAILURE>

CONFIDENCE is the probability that the run succeeded: 0 means it certainly failed, 100 means it certainly succeeded. It is not your confidence in your verdict; a FAILURE verdict should normally have a CONFIDENCE below 50. Do not write the words EXPLANATION, CONFIDENCE or VERDICT followed by a colon anywhere in the checks.
