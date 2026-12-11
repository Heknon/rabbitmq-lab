---
title: Connection churn
summary: Stop opening a connection per message, and watch the rate go up by two orders of magnitude.
kind: code
minutes: 8
sources:
- "metric:rabbitmq_connections_opened_total"
concepts: [connection-churn]
assumes: [One connection, many channels]
runtime: {timeout: 8}
broker: {drain: []}
checks:
- id: finished
  type: exit
  title: The program publishes all 2,000 events within 8 seconds
  hint: If it was stopped for running too long, it's spending its time opening connections, not publishing.
- id: published
  type: stats
  title: All 2,000 events were published
  published: {min: 2000, max: 2000}
  hint: Publish each event exactly once.
- id: queued
  type: stats
  title: Every event was routed to a queue
  unroutable_dropped: {max: 0}
  hint: Declare the `events` queue before publishing, and publish to it through the default exchange.
- id: connections
  type: events
  title: The program opened at most two connections
  event: connection.created
  count: {max: 2}
  noun: connections
  hint: Open one connection before the loop and publish every event through it.
hints:
- Move `pika.BlockingConnection(...)` and `connection.channel()` out of `publish_event`.
- "Keep one module-level connection and channel; `publish_event` only calls `basic_publish`."
- Close the connection once, after the loop.
---

Opening a connection is the most expensive thing a client does. A TCP
handshake, the AMQP handshake (protocol header, `connection.start`,
`start-ok`, `tune`, `open`), authentication against the user database, a
new Erlang process on the node and a `connection.created` event, then a
channel on top. Closing it costs another round of the same. Publishing a
message on an open channel is one frame and no round trip.

Code that opens a connection per message usually started life as a script
that sent one message, or a web handler that "connects, sends, closes". It
works in testing. In production at 50,000 msg/s it would mean 50,000
handshakes a second, and the node's CPU goes to accepting connections
rather than moving messages. Long before that, at a few hundred a second,
you see it as:

- `rabbitmq_connections_opened_total` and `rabbitmq_connections_closed_total`
  climbing together, with the number of open connections flat;
- high CPU on one node (whichever the client lists first) while message
  rates look normal;
- in the management UI, connections from the same client appearing and
  vanishing faster than the page refreshes.

## Try it

`publish_event` is called 2,000 times. Each call opens a connection, a
channel, publishes one event and closes the connection. Run it: it is
stopped after 8 seconds, far short of 2,000.

Make the program open **one** connection and publish every event through
it. The checks count the `connection.created` events the broker emitted
for your vhost, and the messages it received.

> [!NOTE]
> A connection per *process* (or per thread, since pika connections are not
> thread-safe) is the norm. Long-lived connections need heartbeats and a
> reconnect path, which the reliability track covers. Connection pools in
> web frameworks exist to keep the handshake out of the request path.
