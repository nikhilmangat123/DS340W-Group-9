# What model A uses: strongest n-grams (full view)

TF-IDF + logistic regression refit on the 1,697 runs outside the 283 evaluation runs (C = 1, chosen by inner GroupKFold). Weight is the logistic regression coefficient: positive pushes toward success, negative toward failure. Words like CUSTOMER, AGENT, TOOL RESULT come from the transcript labels.

| rank | toward success | weight | toward failure | weight |
|---|---|---|---|---|
| 1 | item_id | 0.52 | 8020 | -0.72 |
| 2 | the insurance | 0.50 | 00 | -0.68 |
| 3 | medium | 0.49 | mei kovacs | -0.67 |
| 4 | taylor | 0.48 | 00 00 | -0.63 |
| 5 | cotton | 0.47 | exchange | -0.61 |
| 6 | order_id | 0.45 | mei | -0.57 |
| 7 | brightness | 0.45 | prices | -0.55 |
| 8 | product_id | 0.45 | class | -0.54 |
| 9 | material cotton | 0.44 | kovacs | -0.54 |
| 10 | cotton style | 0.44 | business | -0.53 |
| 11 | options color | 0.44 | prices basic_economy | -0.52 |
| 12 | options | 0.43 | available_seats basic_economy | -0.52 |
| 13 | pep4e0 | 0.43 | available_seats | -0.52 |
| 14 | high | 0.43 | available available_seats | -0.52 |
| 15 | tickets | 0.43 | 00 scheduled_arrival_time_est | -0.52 |
| 16 | crew | 0.42 | scheduled_arrival_time_est | -0.52 |
| 17 | crew neck | 0.42 | status available | -0.52 |
| 18 | city san | 0.41 | scheduled_departure_time_est | -0.52 |
| 19 | 537 | 0.41 | user id | -0.51 |
| 20 | 43 | 0.41 | user | -0.51 |
| 21 | san | 0.41 | york | -0.50 |
| 22 | power source | 0.40 | new york | -0.50 |
| 23 | get_order_details | 0.40 | error non | -0.50 |
| 24 | style crew | 0.40 | 06 | -0.50 |
| 25 | refund for | 0.39 | 00 status | -0.50 |
