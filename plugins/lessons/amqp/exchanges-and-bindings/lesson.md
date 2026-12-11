---
title: Exchanges and bindings
summary: Publish to an exchange and let bindings decide which queues get a copy.
kind: code
minutes: 8
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_binding.beam"
- "api:/api/bindings/{vhost}"
concepts: [exchange-types, bindings]
assumes: [Your first message]
runtime: {timeout: 20}
checks:
- id: exchange
  type: exchange
  title: A durable direct exchange named `events` exists
  where: {name: events, type: direct, durable: true}
  hint: "`channel.exchange_declare('events', exchange_type='direct', durable=True)`."
- id: invoices-binding
  type: binding
  title: "`invoices` is bound to `events` with key `invoice`"
  where: {source: events, destination: invoices, routing_key: invoice}
  routes: {key: invoice, to: invoices}
- id: emails-bindings
  type: binding
  title: "`emails` is bound to `events` twice: `invoice` and `signup`"
  where: {source: events, destination: emails}
  count: {min: 2, max: 2}
  hint: A queue can have several bindings to the same exchange, one per routing key it wants.
- id: invoices-got
  type: messages
  title: "`invoices` holds exactly the 5 invoice events"
  queue: invoices
  where: {routing_key: invoice}
  count: {min: 5, max: 5}
  hint: Only messages published with key `invoice` should reach `invoices`.
- id: invoices-only
  type: messages
  title: "...and nothing else"
  queue: invoices
  count: {max: 5}
  hint: "`invoices` got messages with other keys. Check its bindings: a direct exchange compares the whole key."
- id: emails-got
  type: messages
  title: "`emails` holds the 5 invoices and the 3 signups, 8 in all"
  queue: emails
  count: {min: 8, max: 8}
  hint: "`emails` needs one binding for `invoice` and one for `signup`. `refund` should go nowhere."
- id: published
  type: stats
  title: All 10 events were published to the exchange
  published: {min: 10, max: 10}
hints:
- "Declare the exchange, then the queues, then `channel.queue_bind(queue, 'events', routing_key=...)` for each binding."
- "`emails` needs two `queue_bind` calls: one with `invoice`, one with `signup`."
- "Publish with `exchange='events'`: the publisher names the exchange and a key, never a queue."
---

In your first lesson the publisher sent to the **default exchange**, which
routes by queue name. Real systems almost never do that. A publisher sends to
a named **exchange** with a **routing key**, and **bindings** decide which
queues get a copy:

```text
publisher --(key: invoice)--> [events] --binding "invoice"--> invoices
                                       \--binding "invoice"--> emails
                                       \--binding "signup" --> emails
```

A **direct** exchange delivers a message to every queue bound with exactly
the message's routing key. One message can land in several queues (each gets
its own copy) or in none: a key nobody bound is **dropped**, silently.

The point is decoupling. The billing team can add a queue and a binding for
`invoice` tomorrow, and the publisher doesn't change.

## Try it

The starter publishes ten events: 5 `invoice`, 3 `signup`, 2 `refund`. Declare
a durable direct exchange `events`, durable queues `invoices` and `emails`,
and bind them so that:

- `invoices` gets the invoice events, and only those;
- `emails` gets invoices *and* signups;
- refunds go nowhere (nobody wants them yet).

Don't consume: when your program ends, the lab reads what each queue holds.

> [!TIP]
> Open the run's vhost in the management UI (link in the broker tab) and look
> at the exchange's **Bindings** section. It draws the routing table you built.
