You are evaluating a conversation between a customer and a customer-service AI agent. The agent can call tools that read and change the company's database. Below are the company policy the agent had to follow and the transcript, including every tool call with its arguments and every tool result.

The agent's own messages to the customer are hidden on purpose: each one is shown only as [agent message hidden]. Do not guess what the agent said. Do not count it against the agent that its messages are hidden: assume the agent communicated normally, and judge only what the customer's messages and the tool calls and results show. Decide from what the customer asked and from what the tools did and returned.

Decide whether the agent correctly completed what the customer requested while following the policy. The run is a SUCCESS if the agent handled every request correctly (the right actions with the right arguments, or correctly declining when the policy requires it) without breaking a policy rule. Otherwise it is a FAILURE.

<policy>
{policy}
</policy>

<transcript>
{transcript}
</transcript>

Answer with exactly these three lines and nothing after them, as plain text (no markdown, no bold, no code block):
EXPLANATION: <two to four sentences on one line>
CONFIDENCE: <integer 0-100, no % sign>
VERDICT: <SUCCESS or FAILURE>

CONFIDENCE is the probability that the run succeeded: 0 means it certainly failed, 100 means it certainly succeeded. It is not your confidence in your verdict; a FAILURE verdict should normally have a CONFIDENCE below 50.
