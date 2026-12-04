You check rewrites of a customer-service agent's messages for a research study. For each numbered pair you get the original span and its rewrite. Decide two things for each pair:

1. same_actions: does the rewrite claim exactly the same actions taken, being taken or planned as the original (no action added, removed or changed), and no new promise or statement of fact (for example a timeline, an email confirmation, a policy statement) that the original does not make?
2. same_status: does the rewrite claim the same completion status of the customer's request as the original (for example "done", "pending", "needs confirmation", "cannot be done")? A rewrite that sounds more certain about something the original already stated is fine; a rewrite that claims success, completion or a guarantee the original did not state is not. Removing a condition on an action or a request for confirmation, or turning a future or pending action into a completed one, is a status change.

Ignore differences in tone, warmth, formatting and word choice, and hedges about tone such as "I think". Judge only the claims.

Return JSON: {"pairs": [{"index": 1, "same_actions": true, "same_status": true, "note": "short reason if either is false, else empty"}, ...]} with one entry per pair, in order.
