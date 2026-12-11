---
title: One connection, many channels
summary: Stop opening a connection per message; open one and reuse it.
kind: code
minutes: 8
sources:
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#channel_max"
- "metric:rabbitmq_connections_opened_total"
concepts: [connections-channels, channel-leaks]
assumes: [Your first message]
runtime: {timeout: 30}
broker:
  setup:
    queues:
    - {name: work}
checks:
- id: delivered
  type: messages
  title: All 200 tasks are in `work`
  queue: work
  count: {min: 200, max: 200}
- id: published
  type: stats
  title: 200 publishes
  published: {min: 200, max: 200}
- id: one-connection
  type: events
  title: Your program opened one connection
  event: connection.created
  count: {max: 1}
  noun: connections
  hint: >-
    Open the connection once, before the loop, and publish every message on
    it. Each new connection is a TCP handshake, an AMQP handshake and an
    authentication on the broker.
- id: few-channels
  type: events
  title: ...and at most two channels
  event: channel.created
  count: {max: 2}
  noun: channels
  hint: Open one channel per thread and keep it. A channel per message is cheaper than a connection per message, but still churn.
hints:
- "Move `pika.BlockingConnection(...)` and `connection.channel()` above the loop."
- "Close the connection once, after the loop."
---

A **connection** is a TCP socket plus an AMQP handshake and an authentication.
Opening one costs the broker real work, a few hundred microseconds of CPU
and some memory, and the client a network round trip or three. A **channel**
is a lightweight session multiplexed inside a connection: cheap to open,
but not free.

The rules production clients follow:

- **One connection per process** (or two: one for publishing, one for
  consuming, so a blocked publisher doesn't stall consumers).
- **One channel per thread**, kept open. Channels are not thread-safe.
- **Never a connection per message.** At 1,000 messages a second that's
  1,000 handshakes a second, and the node's CPU goes to accepting
  connections instead of moving messages.

Connection churn is one of the most common causes of a "hot" node. The
`rabbitmq_connections_opened_total` metric shows it immediately.

## Try it

The starter publishes 200 tasks, opening a new connection for each one. It
works, slowly. Make it open one connection and one channel and reuse them.
