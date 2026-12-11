---
title: Unsynchronised mirrors
summary: Find the queues whose mirrors are missing messages, and synchronise them.
kind: task
minutes: 8
concepts: [mirror-sync]
assumes: [Mirroring with a policy]
workspace:
  type: vhost
  setup:
    queues:
    - {name: payments}
    - {name: refunds}
    - {name: ledger}
    - {name: scratch}
    publish:
    - {routing_key: payments, count: 2000, body: "payment {i}"}
    - {routing_key: refunds, count: 500, body: "refund {i}"}
    - {routing_key: ledger, count: 1500, body: "entry {i}"}
    after_publish:
      policies:
      - {name: ha-money, pattern: "^(payments|refunds|ledger)$", definition: {ha-mode: exactly, ha-params: 2, ha-sync-mode: manual}}
console:
  examples:
  - rabbitmqctl list_queues -p $VHOST name messages slave_pids synchronised_slave_pids
checks:
- id: looked
  type: console
  title: You listed which mirrors were synchronised before changing anything
  regex: "list_queues.*synchronised_slave_pids"
  before: sync_queue|set_policy
  hint: Start with `rabbitmqctl list_queues -p $VHOST name messages slave_pids synchronised_slave_pids`.
- id: synced
  type: queue
  title: Every mirrored queue's mirror is synchronised
  where: {name: "~^(payments|refunds|ledger)$", mirror_count: 1, unsynced_mirror_count: 0}
  count: {min: 3, max: 3}
  hint: "`rabbitmqctl sync_queue -p $VHOST <queue>` copies the messages to the mirror. While it runs, the queue is blocked."
- id: kept
  type: queue
  title: "No messages were lost: `payments` still holds 2000"
  where: {name: payments, messages: 2000}
  hint: Synchronising never removes messages. Purging would, and so would deleting the queue.
hints:
- "A mirror added to a queue that already has messages starts empty. With `ha-sync-mode: manual` it stays unsynchronised until those old messages are consumed, or until you sync it."
- "`rabbitmqctl sync_queue -p $VHOST payments`, and the same for the others."
- "Or switch the policy to `ha-sync-mode: automatic`, which syncs existing unsynchronised mirrors too. Know what that costs on a 10-million-message queue first."
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_mirror_queue_sync.beam"
- "cmd:rabbitmqctl sync_queue"
---

A mirror that joins a queue after messages are already in it starts
**empty**. It receives every *new* message, so it's **unsynchronised**
until either:

- every older message has been consumed (then both copies match), or
- the queue is **synchronised**: the leader copies its messages to the mirror.

Until then, if the leader fails, the mirror can only be promoted by losing
the messages it doesn't have, and by default RabbitMQ refuses (next lesson).

This happens every time a node **restarts**: its mirrors come back empty.
With `ha-sync-mode: automatic` they sync at once; with `manual` (the
default) they wait. Synchronising **blocks the queue**: no publishes,
deliveries or acks until it finishes. That's quick for 1,000 messages and
can take many minutes for 10 million.

| | `automatic` | `manual` |
|---|---|---|
| After a node restart | full sync at once, queue blocked meanwhile | mirror stays unsynced until old messages drain |
| Risk | long blocks for long queues | a failover may refuse to promote |

## Try it

Someone added a mirroring policy to three queues that were already full,
with `ha-sync-mode: manual`. Find which mirrors aren't synchronised, then
synchronise them without losing a message.

> [!TIP]
> `rabbitmqctl list_queues ... slave_pids synchronised_slave_pids` lists all
> mirrors and the synchronised ones side by side. A pid in the first list but
> not the second is a mirror that's behind.
