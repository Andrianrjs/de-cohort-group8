# Data flows

Flows 1-7 exist today; flow 8 is what the business asks for and does not have yet.

| # | Source | Data | Consumer | Frequency | Format | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Web shop (checkout) | Orders, order items, payments, stock movements | PostgreSQL (production) | Continuous | Transactional writes (ACID) | One transaction per checkout; rolls back if stock would go below zero |
| 2 | Web shop (accounts) | Customers, addresses, saved cards, passwords, wishlists, subscriptions | PostgreSQL (production) | Continuous | Transactional writes | Contains personal data and secrets (`pwd`, `card_no`, `cvv`) |
| 3 | Web shop (reviews) | Ratings, review texts, links to product photos | PostgreSQL (production) | Continuous | Transactional writes | Text and image links: unstructured data |
| 4 | Sellers / catalogue | Products, categories, product details | PostgreSQL (production) | On change | Transactional writes; details stored as JSON | Semi-structured: two products need not share the same fields |
| 5 | PostgreSQL (production) | Orders, customers, products, reviews (any of the 25 tables) | Analysts | On demand, during shop hours | Ad-hoc SQL queries | Reads the same tables checkout writes to |
| 6 | PostgreSQL (production) | Selected tables | Analysts' spreadsheets | Nightly | CSV export | Opened by hand; no history kept, no quality checks |
| 7 | Web shop (front end) | Clickstream: page views, sessions, add-to-cart | Not stored for analysis today | Continuous | Events | Becomes the `clickstream` Kafka topic in L03 |
| 8 | *(Wanted)* data platform | Units sold per product, per country, per day | ML team (demand forecast) | Daily | Does not exist yet | The reason for the platform; see `model/star-daily-demand.md` |

## Under the matrix, answer

### Which flows carry personal data?

- **Flows 1 and 2**: customer identity, delivery addresses, payment details, and
  the secrets `pwd`, `card_no` and `cvv`.
- **Flow 3**: every review is linked to the customer who wrote it.
- **Flows 5 and 6**: analysts can read the customer and payment tables
  directly, and the nightly CSV copies personal data into spreadsheets that
  nothing protects or deletes. Under the GDPR this is the riskiest flow: the
  data leaves the database with no access control and no retention rule.
- **Flow 7**: `buyer_id` and `session_id` are pseudonymous identifiers. They
  stay personal data, because they can be linked back to a customer.

### Which consumers read directly from a system that also serves customers?

- **Analysts (flow 5)**: their queries scan a year of orders on the database
  checkout is writing to, so a heavy report slows down purchases.
- **The nightly CSV export (flow 6)**: it runs against the production database.
  Night-time lowers the impact, but the load still lands on the shop's system.

### Where could the same figure be computed twice, in two different ways?

- **Revenue**: once in the analysts' SQL queries (flow 5), and again in the
  spreadsheets fed by the CSV (flow 6). Duplicate orders exist in the source,
  and each report handles them its own way (or not at all), which is why the
  reports disagree.
- **Units sold**: if the ML team computes its own daily demand from the raw
  tables, it becomes a third definition. The platform must compute it once, in
  gold, and every consumer must read that one.
