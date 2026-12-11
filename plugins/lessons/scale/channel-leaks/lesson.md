---
title: Channel leaks
summary: A handler that opens a channel per request and never closes it runs out of channels.
kind: code
minutes: 7
sources:
- "metric:rabbitmq_channels"
- "metric:rabbitmq_connection_channels"
concepts: [channel-leaks]
assumes: [One connection, many channels]
runtime: {timeout: 20}
broker: {drain: []}
checks:
- id: finished
  type: exit
  title: The program handles all 3,000 requests and exits cleanly
  hint: Read the error in the output. Channels are numbered per connection, and the numbers ran out.
- id: published
  type: stats
  title: Every request published its audit event (3,000)
  published: {min: 3000, max: 3000}
- id: queued
  type: stats
  title: Every audit event was routed to a queue
  unroutable_dropped: {max: 0}
- id: channels
  type: events
  title: The program opened at most two channels
  event: channel.created
  count: {max: 2}
  noun: channels
  hint: Create one channel next to the connection and reuse it for every request.
hints:
- The connection allows 2,047 channels (`channel_max`). The handler opens one per request and keeps it.
- "Create one channel next to the connection and use it in `handle_request`."
- "Closing the channel at the end of each request also stops the leak, but every request then pays for `channel.open` and `channel.close`: two round trips. Reuse it."
---

A **channel** is a lightweight session inside a connection: on the broker
it is an Erlang process with its own state (unacked messages, prefetch,
confirm mode). Channels are cheap to *use* and not free to *keep*. Each one
costs memory on the node, a row in the management database (with its
statistics, emitted every collection interval) and a slot in the
connection's channel table.

A connection may open at most `channel_max` channels, negotiated at
connect time. RabbitMQ 3.13 offers 2,047 by default. A leak (a channel
opened per request and never closed) looks harmless until it hits that
number; then opening a channel fails, usually inside some unrelated request,
hours or days after the deploy.

On a production cluster, watch:

- `rabbitmq_channels` per node growing while `rabbitmq_connections` stays
  flat. The ratio of channels to connections should be small and steady;
- the per-connection channel count in the management UI (*Connections*,
  column *Channels*);
- node memory creeping up with no backlog to explain it.

## Try it

`handle_request` simulates a web handler: for each of 3,000 requests it
publishes one audit event. It opens a fresh channel each time and never
closes it. Run it and read the error.

Fix the handler so it reuses one channel. The checks count the
`channel.created` events the broker emitted for your vhost.

> [!NOTE]
> pika's `BlockingConnection` and its channels are not thread-safe. In a
> threaded web server, give each worker thread its own connection and
> channel (or a small pool of them), created once and reused.
