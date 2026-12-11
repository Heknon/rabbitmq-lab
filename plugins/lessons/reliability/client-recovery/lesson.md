---
title: Reconnecting after failure
summary: Connections drop. Write a consumer that reconnects, redeclares and carries on by itself.
kind: code
minutes: 12
sources:
- "api:/api/connections/{name}"
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#heartbeat"
concepts: [client-recovery, heartbeats]
assumes: [Manual acks survive a crash]
runtime: {timeout: 45}
ledger: {latency_ms: 100}
broker:
  settle_s: 3
  setup:
    queues:
    - {name: tasks}
  during:
  - at_s: 1
    action: publish
    routing_key: tasks
    count: 40
    json: {id: "a-{n}"}
    properties: {content_type: application/json, message_id: "a-{n}"}
    say: published 40 tasks
  - {at_s: 3, action: close_connections, say: "dropped every connection in your vhost (a node restart, a load balancer, a network blip)"}
  - {at_s: 6, action: close_connections, say: "dropped every connection again"}
  - at_s: 8
    action: publish
    routing_key: tasks
    count: 20
    json: {id: "b-{n}"}
    properties: {content_type: application/json, message_id: "b-{n}"}
    say: published 20 more tasks
  - {at_s: 10, action: close_connections, say: "dropped every connection again"}
checks:
- id: reconnected
  type: events
  title: The consumer came back after the drops
  event: consumer.created
  where: {queue: tasks}
  count: {min: 2}
  noun: consumers registered on `tasks`
  hint: "Catch `pika.exceptions.AMQPConnectionError` and `AMQPChannelError` around the whole connect-and-consume block, wait a moment, and start again."
- id: all
  type: ledger
  title: All 60 tasks were processed
  applied: {count: 60}
  hint: The 20 tasks published at 8 s only reach a consumer that is still running and connected by then.
- id: drained
  type: queue
  title: "`tasks` is empty at the end"
  where: {name: tasks, messages: 0}
- id: exit
  type: exit
  title: The program stopped by itself, cleanly
hints:
- "Put connect, declare, `basic_qos` and consume inside one function, and call it in a `while True:` loop with `try`/`except`."
- "Give pika every node: `pika.BlockingConnection([pika.ConnectionParameters(host, port, vhost, creds) for host, port in nodes])` tries them in order."
- "Stop when you've been connected and idle for a few seconds, not when the connection drops."
---

Connections to RabbitMQ drop: a node restarts for patching, a load balancer
recycles idle sockets, a VM migrates, a network blip outlasts the heartbeat.
Not every client library recovers by itself, and **pika does not**: when the
connection closes, the next call raises and your consumer is gone. Messages
it hadn't acked go back to the queue, which is safe, but nothing consumes
them until someone restarts the process.

A recovering consumer needs four things:

1. **A loop** around connect, declare and consume that catches connection
   and channel errors, backs off briefly, and starts again.
2. **Every node** in its address list, so it doesn't wait for one node to
   come back.
3. **Redeclaring** what it depends on (queues, bindings, `basic_qos`) after
   each reconnect. Exclusive and auto-delete queues are gone; channel
   settings always are.
4. **Heartbeats**, so a dead peer is noticed in seconds rather than when TCP
   finally gives up. pika's default accepts the server's 60 s; a timeout of
   two missed heartbeats closes the connection.

Everything that was in flight when the connection dropped is redelivered,
so recovery and idempotence go together.

## Try it

`tasks` gets 40 tasks right away and 20 more at 8 s. The lab drops every
connection in your vhost at 3, 6 and 10 s. The starter consumes until
`tasks` has been quiet for a while, but dies at the first drop.

Make it recover: reconnect (trying every node), redeclare, and keep
consuming. It should stop by itself once everything is processed.
