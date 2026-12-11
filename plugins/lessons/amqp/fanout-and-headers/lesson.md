---
title: Fanout and headers exchanges
summary: Broadcast to every bound queue, and route on message headers instead of the key.
kind: code
minutes: 6
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_exchange_type_headers.beam"
concepts: [exchange-types]
assumes: [Exchanges and bindings]
runtime: {timeout: 20}
broker:
  setup:
    queues:
    - {name: audit}
    - {name: cache}
    - {name: pdf-eu}
    - {name: urgent}
checks:
- id: fanout
  type: exchange
  title: A fanout exchange `broadcast` exists
  where: {name: broadcast, type: fanout}
- id: audit
  type: messages
  title: "`audit` got all 4 broadcasts, whatever their routing key"
  queue: audit
  count: {min: 4, max: 4}
  hint: A fanout exchange ignores the routing key and copies every message to every bound queue.
- id: cache
  type: messages
  title: "`cache` got the same 4"
  queue: cache
  count: {min: 4, max: 4}
- id: headers
  type: exchange
  title: A headers exchange `docs` exists
  where: {name: docs, type: headers}
- id: all-binding
  type: binding
  title: "`pdf-eu` is bound with `x-match: all` on format and region"
  where: {source: docs, destination: pdf-eu, arguments: {x-match: all, format: pdf, region: eu}}
- id: pdf-eu
  type: messages
  title: "`pdf-eu` got only the 2 documents that are PDFs *and* from the EU"
  queue: pdf-eu
  count: {min: 2, max: 2}
  hint: "With `x-match: any`, one matching header is enough. You want both."
- id: urgent
  type: messages
  title: "`urgent` got the 3 documents with `priority: high` *or* `sla: gold`"
  queue: urgent
  count: {min: 3, max: 3}
  hint: "Bind `urgent` with `x-match: any` and both headers."
hints:
- "`channel.exchange_declare('broadcast', exchange_type='fanout')`, then bind both queues with any key (it's ignored)."
- "A headers binding puts the match in the binding's arguments: `arguments={'x-match': 'all', 'format': 'pdf', 'region': 'eu'}`."
- "For `urgent`: `arguments={'x-match': 'any', 'priority': 'high', 'sla': 'gold'}`."
---

Two more exchange types:

**Fanout** copies every message to every bound queue and ignores the routing
key. Use it for broadcasts: cache invalidations, config reloads, an audit
copy of everything. It is the cheapest exchange per message.

**Headers** routes on the message's headers instead of its key. Each binding
lists header values and an `x-match` argument:

| `x-match` | A message matches when |
|---|---|
| `all` | every listed header has that value |
| `any` | at least one listed header has that value |

Headers exchanges are rare in practice. They are slower than topic exchanges,
and most routing fits in a well-designed topic key. Reach for one when the
attributes you route on don't have a natural order.

## Try it

The lab has declared four queues. The starter publishes four broadcasts and
five documents with headers. Declare the exchanges `broadcast` (fanout) and
`docs` (headers), and bind:

- `audit` and `cache` to `broadcast`;
- `pdf-eu` to `docs`, for documents with `format: pdf` **and** `region: eu`;
- `urgent` to `docs`, for documents with `priority: high` **or** `sla: gold`.
