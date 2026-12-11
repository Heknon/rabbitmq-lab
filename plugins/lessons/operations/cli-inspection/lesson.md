---
title: Finding things with the CLI
summary: Use rabbitmqctl to find the queue nobody reads and nothing routes to, and purge it.
kind: task
minutes: 8
sources:
- "target/sbin/rabbitmqctl"
- "cmd:rabbitmqctl list_consumers"
concepts: [cli-inspection]
assumes: [Joining and leaving a cluster]
workspace:
  type: vhost
  setup:
    exchanges:
    - {name: orders, type: topic}
    - {name: orders.retry, type: direct}
    - {name: notifications, type: fanout}
    queues:
    - {name: billing}
    - {name: shipping}
    - {name: email}
    - {name: orders.retry.30s}
    - {name: export.2023}
    bindings:
    - {source: orders, destination: billing, routing_key: "order.#"}
    - {source: orders, destination: shipping, routing_key: "order.#"}
    - {source: notifications, destination: email}
    - {source: orders.retry, destination: orders.retry.30s, routing_key: retry}
    publish:
    - {routing_key: billing, count: 50, body: "order {i}"}
    - {routing_key: orders.retry.30s, count: 300, body: "retry {i}"}
    - {routing_key: export.2023, count: 4000, body: "row {i}"}
console:
  examples:
  - rabbitmqctl list_queues -p $VHOST name messages consumers
  - rabbitmqctl list_bindings -p $VHOST source_name destination_name routing_key
  - rabbitmqctl list_consumers -p $VHOST
checks:
- id: listed
  type: console
  title: You listed queues with their message and consumer counts
  regex: "list_queues.*messages.*consumers|list_queues.*consumers.*messages"
  before: purge_queue
  hint: "`rabbitmqctl list_queues -p $VHOST name messages consumers` shows both columns. Look before you purge."
- id: bindings
  type: console
  title: You checked the bindings before purging
  regex: "list_bindings"
  before: purge_queue
  hint: A queue with messages and no consumers might still be fed by an exchange. `rabbitmqctl list_bindings -p $VHOST` tells you.
- id: purged
  type: queue
  title: "The forgotten queue `export.2023` is empty, and still exists"
  where: {name: export.2023, messages: 0}
  hint: "`rabbitmqctl purge_queue -p $VHOST <queue>` removes its messages and keeps the queue. `delete_queue` would remove the queue too."
- id: retry-kept
  type: queue
  title: "`orders.retry.30s` still holds its 300 messages"
  where: {name: orders.retry.30s, messages: 300}
  hint: That queue has no consumers either, but an exchange routes to it. It's a delay queue, part of the retry path; its messages are waiting on purpose.
- id: billing-kept
  type: queue
  title: "`billing` still holds its 50 messages"
  where: {name: billing, messages: 50}
hints:
- "`list_queues` takes column names: `name messages consumers` is the classic first look."
- "Every queue has a binding from the default exchange (`source_name` empty). Ignore that one: it's the queue's name as a routing key."
- "The queue with thousands of messages, no consumers and only the default binding is `export.2023`: `rabbitmqctl purge_queue -p $VHOST export.2023`."
---

The management UI is fine for one queue. On call, at 3 a.m., with hundreds
of queues over several vhosts, the CLI is faster, scriptable, and works when
the management plugin is struggling. Everything in `rabbitmqctl list_*`
takes the columns you want:

```sh
rabbitmqctl list_queues -p <vhost> name messages messages_unacknowledged consumers
rabbitmqctl list_bindings -p <vhost> source_name destination_name routing_key
rabbitmqctl list_consumers -p <vhost>        # queue, channel, prefetch, ack mode
rabbitmqctl list_connections name user peer_host channels state
```

`list_queues` reads each queue process directly, so `messages` is current.
The management UI's numbers are sampled every few seconds. Every
`list_*` command also takes `--formatter json` for scripts. `--help` on any
command lists its columns.

A queue that holds messages but has **no consumers** and **nothing routed
to it** is usually left over: a feature that was turned off, or a consumer
that was renamed. It costs disk, and it makes node restarts slower.

## Try it

Disk use on the node with your vhost keeps creeping up. Using only the
console:

1. find which queue holds messages, has no consumers, and has no binding
   except the default one;
2. **purge** it. The data team wants the queue kept, empty.

Leave every other queue's messages alone.

> [!NOTE]
> A queue with no consumers isn't always garbage. Delay queues (messages
> that wait for a TTL, then dead-letter back) and batch-job queues look
> idle by design. The bindings tell them apart.
