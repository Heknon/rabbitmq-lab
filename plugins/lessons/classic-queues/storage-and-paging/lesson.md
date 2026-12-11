---
title: Storage versions and paging
summary: Move two queues to the version 2 storage format without losing a message.
kind: task
minutes: 10
concepts: [cq-storage-version, lazy-queues, msg-store-index, policies]
assumes: [A queue lives on one node, Policies vs arguments]
workspace:
  type: vhost
  setup:
    queues:
    - {name: invoices}
    - {name: audit, arguments: {x-queue-version: 1}}
    publish:
    - {routing_key: invoices, count: 3000, body: "invoice {i}"}
    - {routing_key: audit, count: 2000, body: "audit {i}"}
console:
  examples:
  - rabbitmqctl list_queues -p $VHOST name arguments messages
  - rabbitmqctl list_policies -p $VHOST
checks:
- id: invoices-v2
  type: queue
  title: "`invoices` uses storage version 2 and still holds its 3000 messages"
  where: {name: invoices, storage_version: 2, messages: 3000}
  hint: A policy with `queue-version` converts a queue in place, as long as the queue wasn't declared with its own `x-queue-version`.
- id: policy
  type: policy
  title: A policy sets `queue-version` 2 for the vhost's queues
  where: {definition: {queue-version: 2}}
  applies_to: [invoices]
- id: audit-moved
  type: queue
  title: "The audit messages are in a version 2 queue named `audit.v2`: all 2000 of them"
  where: {name: audit.v2, storage_version: 2, messages: 2000}
  hint: >-
    `audit` was declared with `x-queue-version: 1`, and a queue's own
    argument beats any policy. You can't change an argument on an existing
    queue; move the messages to a new queue with a shovel.
hints:
- "`rabbitmqctl set_policy -p $VHOST --apply-to queues cqv2 '.*' '{\"queue-version\":2}'` converts every queue that doesn't pin its own version."
- "Check with `rabbitmqctl list_queues -p $VHOST name arguments messages`, then look at the queue's page in the management UI: *Features* shows the version."
- "A dynamic shovel moves messages: `rabbitmqctl set_parameter -p $VHOST shovel move-audit '{\"src-uri\":\"amqp:///$VHOST\",\"src-queue\":\"audit\",\"dest-uri\":\"amqp:///$VHOST\",\"dest-queue\":\"audit.v2\",\"src-delete-after\":\"queue-length\"}'`"
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_classic_queue_index_v2.beam"
- "target/plugins/rabbit-3.13.7/ebin/rabbit_classic_queue_store_v2.beam"
- "target/plugins/rabbit-3.13.7/ebin/rabbit_variable_queue.beam"
---

A classic queue stores its messages in one of two formats:

| | Version 1 (the 3.x default) | Version 2 (default from 4.0) |
|---|---|---|
| Index | a journal plus segment files per queue | one sequential file per queue |
| Memory | keeps more per message | keeps less, writes less |
| How to choose | `x-queue-version` argument or `queue-version` policy key | same |

Small messages (under 4 KB by default, `queue_index_embed_msgs_below`) live
in the queue's own **index**. Larger ones go into the node-wide **message
store**, shared by all queues on the node, and the index keeps a pointer.

What about **lazy queues** (`x-queue-mode: lazy`)? Since 3.12 every classic
queue pages messages to disk early and keeps only a small window in memory,
so the lazy flag does nothing. You'll still find it in old definitions.

## Try it

Your vhost has two queues full of persistent messages:

- `invoices`, 3000 messages, declared with no arguments;
- `audit`, 2000 messages, declared with `x-queue-version: 1`.

Put both on version 2 without losing a message. Start with a policy, then
look at what each queue reports.

> [!NOTE]
> This is the same move you'll make before upgrading to 4.x, where version 1
> is gone. Queues that pin a version with an argument are the ones that need
> work.
