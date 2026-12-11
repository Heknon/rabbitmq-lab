---
title: Messages that go nowhere
summary: Catch messages that match no binding instead of losing them silently.
kind: code
minutes: 8
sources:
- "metric:rabbitmq_global_messages_unroutable_dropped_total"
- "key:alternate-exchange"
concepts: [unroutable, alternate-exchange, bindings]
assumes: [Exchanges and bindings]
runtime: {timeout: 20}
checks:
- id: routed
  type: messages
  title: "`known` got the 8 orders for `eu` and `us`"
  queue: known
  count: {min: 8, max: 8}
- id: caught
  type: messages
  title: "The 4 orders for `ap` and `latam` are in `unrouted`, not lost"
  queue: unrouted
  where: {routing_key: "~^(ap|latam)$"}
  count: {min: 4, max: 4}
  hint: >-
    A message that matches no binding is dropped without an error, and with
    confirms it's even *acked*. Give `orders` an alternate exchange (a fanout
    bound to `unrouted`), or publish with `mandatory=True` and handle the
    returns by republishing them to `unrouted`.
- id: only-unrouted
  type: messages
  title: "...and `unrouted` holds nothing that had a home"
  queue: unrouted
  count: {max: 4}
  hint: An alternate exchange only receives messages the main exchange couldn't route. If `unrouted` got everything, it's bound to `orders` directly.
hints:
- "Declare a fanout exchange `orders.unrouted` and queue `unrouted`, and bind them."
- "Declare `orders` with `arguments={'alternate-exchange': 'orders.unrouted'}`."
- "In production, set the alternate exchange with a policy (`alternate-exchange` key) so you can add it to existing exchanges without redeclaring them."
---

A message whose routing key matches no binding is **unroutable**. By
default the exchange drops it. No error, no log line, and if the publisher
uses confirms, the broker **acks** it: from the publisher's point of view,
the message was delivered.

This is how messages get lost after a deploy changes a routing key, or when
a consumer's binding is removed. The only trace is a counter:
`rabbitmq_global_messages_unroutable_dropped_total`.

Two ways to catch them:

| | How | Who finds out |
|---|---|---|
| **Alternate exchange** | the exchange forwards anything it can't route to another exchange, usually a fanout with one queue | operators, by watching that queue |
| **`mandatory` flag** | the broker returns the message to the publisher (`basic.return`) | the publisher, which must handle returns |

The alternate exchange needs no client changes and catches every
publisher's mistakes, so it's the usual choice for shared exchanges.
`mandatory` is better when the publisher can do something useful with the
failure.

## Try it

The starter declares a direct exchange `orders` bound to queue `known` for
`eu` and `us`, then publishes twelve orders, four of them for regions nobody
consumes yet. Those four vanish. Catch them in a queue `unrouted`.
