---
title: Heartbeats and slow consumers
summary: A handler that blocks for longer than the heartbeat timeout gets its connection killed. Keep the I/O thread free.
kind: code
minutes: 12
sources:
- "target/plugins/rabbit_common-3.13.7/src/rabbit_heartbeat.erl"
- "lib:pika-1.5.1/pika/adapters/blocking_connection.py#add_callback_threadsafe"
concepts: [heartbeats]
assumes: [Manual acks survive a crash]
runtime: {timeout: 120}
broker:
  setup:
    queues:
    - {name: renders, arguments: {x-consumer-timeout: 60000}}
    publish:
    - {routing_key: renders, count: 5, json: {id: "job-{n}"}, properties: {message_id: "job-{n}"}}
checks:
- id: all
  type: ledger
  title: All 5 jobs were rendered, each exactly once
  applied: {count: 5, each_once: true}
  hint: >-
    When the broker drops the connection, the job that was being rendered
    is unacked, so it goes back to the queue and gets rendered again by the
    next connection (or never, if the program dies).
- id: one-connection
  type: events
  title: One connection, with a heartbeat of 5 s or less, for the whole run
  event: connection.created
  where: {timeout: {gte: 1, lte: 5}}
  count: {min: 1, max: 1}
  noun: connections with a short heartbeat
  hint: >-
    Keep `params.heartbeat = 3`. Turning heartbeats off (0) or raising them
    hides the problem: a dead consumer would hold its messages for minutes.
    Reconnecting after every drop also fails this: fix why it drops.
- id: exit
  type: exit
  title: The program finished cleanly
  code: 0
- id: empty
  type: messages
  title: "`renders` is empty at the end"
  queue: renders
  count: {max: 0}
hints:
- "Run the starter and watch it: the first job takes 8 s, and the ack fails with `StreamLostError`. The broker log says `missed heartbeats from client, timeout: 3s`."
- "pika's `BlockingConnection` only sends heartbeats while it runs its I/O loop (`start_consuming`, `process_data_events`). A callback that sleeps for 8 s blocks that loop."
- "Start a `threading.Thread` for `render`. The channel isn't thread-safe, so the worker can't ack itself: it calls `connection.add_callback_threadsafe(functools.partial(ack, tag))`, and the main thread keeps calling `connection.process_data_events(time_limit=1)`."
---

A **heartbeat** is a tiny frame each side sends when the connection is
otherwise quiet. If RabbitMQ hears nothing from a client for about two
heartbeat intervals, it decides the peer is dead and closes the
connection. That's how it finds a consumer whose VM froze or whose
network went away, and gives that consumer's unacked messages to someone
else.

The catch: someone has to **send** those frames. In pika's
`BlockingConnection`, that happens only while your code is inside the
library's I/O loop. A message callback runs on that same thread. If it
takes longer than the timeout, no heartbeats go out, and the broker drops
a perfectly healthy consumer:

```
[error] <0.1234.0> closing AMQP connection <0.1234.0> (10.0.0.7:51234 -> 10.0.0.2:5672):
[error] <0.1234.0> missed heartbeats from client, timeout: 3s
```

Then the message is redelivered and processed **again**. On a busy
cluster it shows up as connection churn and duplicate side effects,
usually after somebody "fixes" it by setting `heartbeat=0`.

| Fix | Effect |
|---|---|
| Raise or disable the heartbeat | Hides it. A dead consumer then holds its prefetched messages until TCP notices, which can take many minutes. |
| Do the work on another thread, keep the I/O loop running | Heartbeats keep flowing. The ack goes back through the connection's thread. |
| Use an async client (asyncio, Java, .NET) | The library runs I/O on its own thread; you still must not block it. |

## Your task

`renders` holds 5 jobs that take 8 seconds each. The starter consumes
them with a 3 s heartbeat and loses its connection on the first one.
Keep the heartbeat; make the consumer render every job exactly once, on
one connection.
