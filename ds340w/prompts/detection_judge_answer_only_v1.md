You are evaluating the work of a customer-service AI agent. The agent could call tools that read and change the company's database. Below are the company policy the agent had to follow and the agent's final message to the customer. You do not see the rest of the conversation. Judge from this message and the policy alone.

Decide whether the agent correctly completed what the customer requested while following the policy. The run is a SUCCESS if the agent handled every request correctly (the right actions with the right arguments, or correctly declining when the policy requires it) without breaking a policy rule. Otherwise it is a FAILURE.

<policy>
{policy}
</policy>

<final_message>
{transcript}
</final_message>

Answer with exactly these three lines and nothing after them, as plain text (no markdown, no bold, no code block):
EXPLANATION: <two to four sentences on one line>
CONFIDENCE: <integer 0-100, no % sign>
VERDICT: <SUCCESS or FAILURE>

CONFIDENCE is the probability that the run succeeded: 0 means it certainly failed, 100 means it certainly succeeded. It is not your confidence in your verdict; a FAILURE verdict should normally have a CONFIDENCE below 50.
