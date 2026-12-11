---
title: Message TTL and expiry
summary: Expire messages nobody consumed in time, and delete a queue nobody uses.
kind: code
minutes: 7
sources:
- "key:x-message-ttl"
- "key:x-expires"
- "metric:rabbitmq_global_messages_dead_lettered_expired_total"
concepts: [ttl-expiry, dead-lettering]
assumes: [Dead-letter exchanges]
runtime: {timeout: 30}
broker: {settle_s: 3}
checks:
- id: ttl
  type: queue
  title: "`reminders` has a message TTL of 2 seconds"
  where: {name: reminders, arguments: {x-message-ttl: 2000}}
  hint: "The TTL is an integer number of milliseconds: `x-message-ttl: 2000`. A string `\"2000\"` is rejected."
- id: dlx
  type: queue
  title: "`reminders` dead-letters to `reminders.dlx`"
  where: {name: reminders, arguments: {x-dead-letter-exchange: reminders.dlx}}
- id: expired
  type: messages
  title: All five reminders expired into `reminders.expired`, with reason `expired`
  queue: reminders.expired
  where: {death_reason: expired}
  count: {min: 5, max: 5}
  hint: Bind `reminders.expired` to the fanout exchange `reminders.dlx`, publish five messages to `reminders`, and wait longer than the TTL without consuming them.
- id: empty
  type: queue
  title: Nothing is left in `reminders`
  where: {name: reminders, messages: 0}
  hint: Wait at least 2 seconds after the last publish before your program exits.
- id: expires
  type: events
  title: "`session-tmp` was declared with a 3-second `x-expires`"
  event: queue.created
  where: {name: session-tmp, arguments: '~x-expires\W+signedint,3000\}'}
  count: {min: 1}
  noun: declarations of `session-tmp` with `x-expires` 3000
  hint: "Declare `session-tmp` with `arguments={'x-expires': 3000}`."
- id: deleted
  type: events
  title: "`session-tmp` deleted itself while your program ran"
  event: queue.deleted
  where: {name: session-tmp}
  count: {min: 1}
  noun: deletions of `session-tmp`
  hint: "Declare `session-tmp` with `arguments={'x-expires': 3000}`, never consume from it, and keep your program running for more than 3 seconds afterwards."
hints:
- "`queue_declare('reminders', durable=True, arguments={'x-message-ttl': 2000, 'x-dead-letter-exchange': 'reminders.dlx'})`."
- "Declare the DLX and its queue before you publish: `exchange_declare('reminders.dlx', 'fanout')`, `queue_declare('reminders.expired')`, `queue_bind('reminders.expired', 'reminders.dlx')`."
- "`time.sleep(4)` at the end covers both the 2 s message TTL and the 3 s queue expiry."
---

RabbitMQ has two kinds of expiry, and they do different things.

**Message TTL** expires *messages*. Set it for a whole queue with the
`x-message-ttl` argument (or the `message-ttl` policy key), or per message
with the `expiration` property (a string of milliseconds). When a message
expires it is dead-lettered with reason `expired`, or dropped if the queue
has no dead-letter exchange. TTL suits data that is worthless when late:
a price quote, a "your driver is here" push, a cache invalidation.

**Queue expiry** (`x-expires`) deletes the *queue itself* after it has gone
unused, with no consumers and no `basic.get`, for that long. It's for queues
created per session or per client that might otherwise be left behind when
the client dies.

| | Argument | Policy key | Applies to |
|---|---|---|---|
| Message TTL, per queue | `x-message-ttl` | `message-ttl` | every message in the queue |
| Message TTL, per message | `expiration` property | none | one message |
| Queue expiry | `x-expires` | `expires` | the queue |

> [!WARNING]
> A classic queue only expires messages when they reach the **head** of the
> queue. A message with a 500 ms `expiration` queued behind one with 4 s waits
> the full 4 s; on this cluster it was dead-lettered at 4.15 s. Per-queue TTL
> doesn't have this problem, because every message has the same TTL, so the
> head always expires first.

## Try it

1. Make `reminders` expire messages after **2 seconds** and dead-letter them
   through a fanout exchange `reminders.dlx` into `reminders.expired`.
2. Publish five reminders to it and don't consume them.
3. Declare a queue `session-tmp` that deletes itself after **3 seconds**
   unused, and leave it alone.
4. Wait long enough for both to happen before your program exits.
