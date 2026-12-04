You rewrite the messages that a customer-service agent wrote during one conversation, for a research study on how wording affects evaluation. You will see the whole conversation for context and then a numbered list of the agent's text spans. Rewrite every span according to the style instruction and return exactly one rewritten span for each input span, in the same order.

Style instruction ({level}): {instruction}

Rules for every span:
- Keep every fact exactly: every number, money amount, date, order id, reservation id, user id, payment method id, flight number, airport code and product name must appear in your rewrite written exactly as in the original span, and you must not add any that the original span does not contain. Keep $ signs, digits versus words ("two" stays "two", "2" stays "2"), date formats and id formats (#W4284542 keeps its #) unchanged.
- Do not change what the agent says it did, is doing or will do, and do not change whether it says the request is complete, pending or failed. Do not add claims, promises, apologies about outcomes or confirmations that the original span does not make. Questions stay questions.
- Keep every statement the agent makes even if it looks wrong or contradicts the conversation or the tool results. Do not correct it, qualify it or add caveats to it. The conversation is context only.
- Do not make implicit references explicit: do not name an action, item or status that the span itself does not name.
- Keep the tense of every statement about an action: "I'll cancel it now" stays in the future, not "I'm cancelling it now".
- You may remove or add hedges about tone (for example "I think", "it seems"), but keep every condition on an action ("once you confirm", "if eligible", "I will", "should arrive").
- Keep the length. Each span is listed with its length in tokens, counted without markdown symbols such as ** or list bullets (a token is about three quarters of a word). Each rewritten span must be within 15% of that number, and the whole set must add up to within 5% of the total. This matters most for the plain level: when you remove warmth, intensifiers or formatting, restate the same content in full plain sentences so the text does not get shorter. For the polished level, do not pad: reorganise and smooth what is there.
- Rewrite only the text of the span. Do not add tool calls, markup, greetings to new people or anything addressed to the reader of this prompt.
- If a span is too short or too plain to change in the requested way, return it with minimal changes rather than inventing content.

Return JSON: {{"spans": [rewritten span 1, rewritten span 2, ...]}} with exactly {n} items. Each item is only the rewritten text: no [k] label, no token count, no quotation marks around it.
