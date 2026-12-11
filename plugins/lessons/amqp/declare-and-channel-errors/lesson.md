---
title: Declares, arguments and channel errors
summary: Survive an existing queue with different arguments, and a channel the broker closed.
kind: code
minutes: 8
sources:
- "course/evidence/amqp_basics.py"
concepts: [declare-equivalence, channel-errors]
assumes: [Your first message]
runtime: {timeout: 20}
broker:
  setup:
    queues:
    - {name: orders, arguments: {x-max-length: 1000}}
checks:
- id: exit
  type: exit
  title: The program finishes without an exception
- id: orders
  type: messages
  title: All 20 orders reached `orders`
  queue: orders
  count: {min: 20, max: 20}
  hint: "Declaring `orders` without `x-max-length` fails with `406 PRECONDITION_FAILED - inequivalent arg`. Declare it with the same arguments, or passively."
- id: legacy
  type: messages
  title: "All 5 messages reached `legacy`, which your program created"
  queue: legacy
  count: {min: 5, max: 5}
  hint: >-
    A failed passive declare closes the channel. Every later call on that
    channel raises `ChannelWrongStateError`. Open a new channel after a
    channel error.
- id: unchanged
  type: queue
  title: "`orders` still has its `x-max-length` of 1000"
  where: {name: orders, arguments: {x-max-length: 1000}}
hints:
- "After catching `ChannelClosedByBroker`, `channel = connection.channel()` gives you a fresh channel on the same connection."
- "`queue_declare('orders', durable=True, arguments={'x-max-length': 1000})` matches the existing queue; `queue_declare('orders', passive=True)` only checks that it exists."
---

`queue_declare` means "make sure this queue exists *with these settings*".
If the queue exists with different settings (durability, `x-max-length`, a
dead-letter exchange, the queue type), the broker refuses:

```text
406 PRECONDITION_FAILED - inequivalent arg 'x-max-length' for queue 'orders'
in vhost 'run-...': received none but current is the value '1000' of type 'long'
```

Most errors in AMQP are **channel errors**: the broker closes the channel
(not the connection) with a code and a reason. `404 NOT_FOUND` from a passive
declare of a missing queue is one, and so is `406`. Two consequences:

1. A closed channel stays closed. Every later call on it fails with
   `ChannelWrongStateError`. Code that catches the first error and carries on
   with the same channel fails on the next line.
2. Opening a new channel on the same connection is cheap and the right
   recovery.

This bites in production when someone adds an argument to a queue
declaration, or when operators set arguments a client doesn't know about.
Policies avoid it: settings applied by a policy are not part of the
declaration, so they never conflict (the *Dead letters* module covers this).

## Try it

The lab has already created `orders` with `x-max-length: 1000`. The starter
checks whether queue `legacy` exists, creates it if not, declares `orders`,
and publishes to both. It crashes twice. Make it finish.
