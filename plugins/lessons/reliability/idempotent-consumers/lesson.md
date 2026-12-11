---
title: Idempotent consumers
summary: Messages can arrive twice. Make sure each invoice is still sent once.
kind: code
minutes: 10
sources:
- "metric:rabbitmq_global_messages_redelivered_total"
concepts: [at-least-once, redelivery]
assumes: [Manual acks survive a crash]
runtime: {timeout: 30}
ledger: {latency_ms: 100}
broker:
  settle_s: 3
  setup:
    queues:
    - {name: invoices}
    publish:
    - routing_key: invoices
      count: 80
      json: {id: "inv-{n}", amount: 120}
      properties: {content_type: application/json, message_id: "inv-{n}"}
  during:
  - {at_s: 2, action: close_connections, say: "closed your connection (a network blip); unacked messages go back to the queue"}
  - {at_s: 5, action: close_connections, say: "closed your connection (a network blip); unacked messages go back to the queue"}
  - {at_s: 8, action: close_connections, say: "closed your connection (a network blip); unacked messages go back to the queue"}
  - {at_s: 11, action: close_connections, say: "closed your connection (a network blip); unacked messages go back to the queue"}
  - {at_s: 14, action: close_connections, say: "closed your connection (a network blip); unacked messages go back to the queue"}
  - {at_s: 17, action: close_connections, say: "closed your connection (a network blip); unacked messages go back to the queue"}
checks:
- id: blip
  type: events
  title: Your consumer reconnected after the lab dropped its connection
  event: connection.created
  count: {min: 2}
  noun: connections opened
  hint: Keep the starter's reconnect loop; the point is to survive the redeliveries, not to avoid them.
- id: once
  type: ledger
  title: Each of the 80 invoices was applied exactly once
  applied: {count: 80, each_once: true}
  hint: >-
    Before applying, look the message id up in the store
    (`GET $LEDGER_URL/kv/<id>`: 200 means already done). After applying,
    record it (`PUT`), then ack. A redelivered invoice is then skipped.
- id: drained
  type: queue
  title: "`invoices` is empty at the end"
  where: {name: invoices, messages: 0}
hints:
- "`message_id` (or an id in the body) is your deduplication key. The publisher must set it; the broker never invents one."
- "`GET $LEDGER_URL/kv/inv-7` answers 404 if you haven't recorded it, 200 if you have. `PUT` with any body records it."
- "Order matters: check, apply, record, ack. If you record before applying, a crash in between loses the invoice."
---

A consumer acks after it finishes. If the connection drops after the work is
done but before the broker has the ack, the broker can't tell the difference
from "not done yet", so it **redelivers**, with `redelivered=True`. The same
happens when a consumer crashes, when a channel is closed for a timeout, and
when a mirrored queue fails over. RabbitMQ gives you **at-least-once**
delivery. Exactly-once is something the consumer builds:

- **Idempotent work**: setting a status to `paid` twice is harmless.
- **Deduplication**: remember which message ids you've applied, in the same
  store as the side effect if you can (a unique key in the database), and
  skip ones you've seen.

`redelivered=True` is a hint, not a guarantee: a message you never saw can
carry it (another consumer died holding it), and a duplicate can arrive
without it (the publisher retried after a lost confirm). Deduplicate on the
id, always.

Batching acks (`multiple=True` every N messages) is a common throughput
trick, and it widens the window: up to N messages are done but unacked at
any moment.

## Try it

`invoices` holds 80 invoices. The starter applies each one to the ledger
(100 ms each), acks in batches of 10, and reconnects when its connection
drops. Every 3 s the lab closes the connection, and the unacked invoices are
delivered again and invoiced twice.

Make the consumer idempotent with the lab's key-value store at
`$LEDGER_URL/kv/<key>`, which stands in for your database.
