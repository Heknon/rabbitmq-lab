---
title: Publisher confirms
summary: Find out whether the broker actually took each message, and do something about the ones it refused.
kind: code
minutes: 8
sources:
- "metric:rabbitmq_global_messages_confirmed_total"
- "course/evidence/node_failure.plain.out"
concepts: [publisher-confirms]
assumes: [Your first message]
runtime: {timeout: 30}
broker:
  setup:
    queues:
    - {name: orders, arguments: {x-max-length: 10, x-overflow: reject-publish}}
    - {name: overflow}
checks:
- id: published
  type: stats
  title: 30 orders were published to `orders`
  published: {min: 30}
- id: kept
  type: messages
  title: "`orders` holds the 10 it accepted"
  queue: orders
  count: {min: 10, max: 10}
- id: confirm-mode
  type: output
  title: "Your program reports 20 nacked orders"
  regex: "(?i)nacked:?\\s*20\\b"
- id: rescued
  type: messages
  title: "The 20 refused orders were republished to `overflow`, none lost"
  queue: overflow
  where: {properties: {message_id: "~^ord-(1[1-9]|2[0-9]|30)$"}}
  count: {min: 20, max: 20}
  hint: >-
    Without confirms, `basic_publish` returns as soon as the bytes are
    written to the socket, so the program can't tell which orders the queue
    refused. Put the channel in confirm mode; then a refused publish raises
    `pika.exceptions.NackError`, and you can send that order to `overflow`.
hints:
- "`channel.confirm_delivery()` once, after opening the channel."
- "In confirm mode, `basic_publish` waits for the broker's answer and raises `NackError` if it refused the message."
- "Catch `pika.exceptions.NackError`, count it, and publish the same body and properties to `overflow`."
---

`basic_publish` returns as soon as the client has written the message to
its socket. The message might still be lost: the connection drops before
the broker reads it, the node fails before writing it, or the queue refuses
it. Without **publisher confirms**, the publisher never knows.

In confirm mode, the broker answers every publish:

- **ack**: it has taken responsibility. For a persistent message to a
  durable queue, that means written to disk (and to every mirror).
- **nack**: it refused or couldn't handle it. Here, because the queue is full
  and set to `reject-publish`; in production, also on internal errors.

What to do with a nack is a business decision: retry, park it somewhere,
alert. What's never right is not knowing.

Confirms cost throughput if you wait for each one before the next publish
(pika's `BlockingChannel` does exactly that). At scale, publishers keep a
window of unconfirmed messages in flight; the *Throughput* module measures
the difference.

## Try it

`orders` accepts at most 10 messages, then refuses more (`x-max-length: 10`,
`x-overflow: reject-publish`). The starter publishes 30 orders and reports
none refused, because it can't see refusals.

Enable confirms. Print how many were nacked (`nacked: 20`), and republish
each refused order, with its properties, to queue `overflow`.
