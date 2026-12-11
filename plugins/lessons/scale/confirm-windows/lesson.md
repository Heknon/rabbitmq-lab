---
title: Confirms without the wait
summary: Keep hundreds of confirms in flight instead of waiting for each one.
kind: code
minutes: 10
sources:
- "metric:rabbitmq_channel_messages_unconfirmed"
- "metric:rabbitmq_global_messages_confirmed_total"
concepts: [confirm-throughput, publisher-confirms]
assumes: [Publisher confirms]
runtime: {timeout: 8}
broker: {drain: []}
checks:
- id: finished
  type: exit
  title: The program publishes and confirms 20,000 messages within 8 seconds
  hint: With one confirm outstanding, every message costs a full round trip. Widen the window.
- id: confirmed
  type: output
  title: Your publisher counted 20,000 confirms
  regex: '^confirmed 20000, '
  hint: Keep publishing until every message is confirmed, retrying any nack, and leave the final `print` as it is.
- id: published
  type: stats
  title: Nothing was published twice unless the broker nacked it
  published: {min: 20000, max: 20100}
  hint: Publish each sequence number once; republish only what was nacked.
- id: queue
  type: queue
  title: The `events` queue is durable
  where: {name: events, durable: true}
- id: persistent
  type: stats
  title: Every message was published persistent and routed to a queue
  persistent_published: {min: 20000}
  unroutable_dropped: {max: 0}
hints:
- "Raise `WINDOW` to a few hundred. Then run it: it stalls. Work out which confirms it is still waiting for."
- "A confirm with `multiple=True` covers every outstanding tag up to `delivery_tag`, not just that one."
- "`tags = [t for t in self.outstanding if t <= m.delivery_tag] if m.multiple else [m.delivery_tag]`"
---

A **publisher confirm** is the broker telling you it has taken
responsibility for a message: routed it, and for a persistent message to a
durable queue, written it to disk (and to the mirrors). Waiting for each
confirm before the next publish is correct and slow. Every message costs a
full network round trip plus the broker's disk batching interval, so a
publisher that waits gets maybe 1,000 to 3,000 msg/s however fast the
broker is. At 50,000 msg/s that is not one service, it is twenty.

The fix is a **window**: keep up to *N* publishes unconfirmed, and publish
the next one as confirms come back. The broker numbers the messages on a
confirm-mode channel 1, 2, 3... (the delivery tag) and confirms them in
batches: one `basic.ack` with `multiple=true` and `delivery_tag=812` means
"everything up to 812 is safe". A `basic.nack` means the broker could not
take those messages (an internal error, or a queue at its length limit with
`reject-publish`); publish them again.

How big a window? Big enough to cover the round trip: rate × latency. At
10,000 msg/s and 5 ms between a VM and the broker that's 50; a few hundred
covers most networks. Bigger windows mean more messages to republish after
a connection drops, and more memory if the broker slows down.

On the broker, `rabbitmq_channel_messages_unconfirmed` shows how many
confirms are outstanding, and `rabbitmq_global_messages_confirmed_total`
how many it has sent.

## Try it

The starter is an asynchronous pika publisher (`SelectConnection`) with a
window of one: correct, and too slow to confirm 20,000 messages in the 8
seconds the run is allowed. Widen the window and handle confirms that
cover several messages at once.

> [!NOTE]
> pika's `BlockingConnection` waits for each confirm inside `basic_publish`,
> so it can only ever have a window of one. Throughput-sensitive publishers
> use an asynchronous client: `SelectConnection` here, the Java client's
> `waitForConfirms` in batches or its confirm listener, or a library that
> wraps one.
