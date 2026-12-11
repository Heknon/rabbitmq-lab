---
title: Where leaders live
summary: Every order queue's leader is on rmq1. Spread them over the cluster without downtime.
kind: task
minutes: 8
concepts: [leader-placement, connection-placement]
assumes: [Mirroring with a policy]
workspace:
  type: vhost
  setup:
    policies:
    - {name: ha-orders, pattern: "^orders\\.", definition: {ha-mode: exactly, ha-params: 2, ha-sync-mode: automatic}}
    queues:
    - {name: orders.1, node: rabbit@rmq1}
    - {name: orders.2, node: rabbit@rmq1}
    - {name: orders.3, node: rabbit@rmq1}
    - {name: orders.4, node: rabbit@rmq1}
    - {name: orders.5, node: rabbit@rmq1}
    - {name: orders.6, node: rabbit@rmq1}
console:
  allow: [rebalance]
  examples:
  - rabbitmqctl list_queues -p $VHOST name pid slave_pids
  - rabbitmq-queues rebalance classic --vhost-pattern "^$VHOST$"
checks:
- id: spread
  type: spread
  title: No node leads more than half of the `orders.*` queues
  where: {name: "~^orders\\."}
  by: node
  max_share: 0.5
  hint: "`rabbitmq-queues rebalance classic --vhost-pattern \"^$VHOST$\"` moves leaders of mirrored classic queues to balance them."
- id: mirrored
  type: queue
  title: Every order queue still has a synchronised mirror
  where: {name: "~^orders\\.", mirror_count: 1, synced_mirror_count: 1}
  count: {min: 6}
- id: scoped
  type: console
  title: You rebalanced only your own vhost
  regex: "rebalance .*--vhost-pattern"
  hint: Without `--vhost-pattern`, rebalance moves leaders in every vhost on the cluster, someone else's included.
hints:
- "Leaders were all declared on rmq1. Mirrors don't spread load: every publish, delivery and ack for a queue goes through its leader."
- "`rabbitmq-queues rebalance classic` moves leaders onto the nodes with the fewest."
- "`rabbitmq-queues rebalance classic --vhost-pattern \"^$VHOST$\"`"
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_queue_location_min_masters.beam"
- "cmd:rabbitmq-queues rebalance"
---

Every operation on a mirrored queue goes through its **leader**: mirrors
only receive copies. So the node that leads most queues does most of the
work, and the others mostly hold spare copies.

Where does a leader start? A classic queue is placed when it's declared,
by `queue_leader_locator` (`client-local` by default: the node the declaring
client is connected to). An app that declares all its queues at startup
through one node, or behind a load balancer that favours one node, puts
**every** leader there. After a failover, leaders also stay wherever they
were promoted.

| Setting | Values | Effect |
|---|---|---|
| `queue_leader_locator` (rabbitmq.conf), `x-queue-leader-locator`, policy `queue-leader-locator` | `client-local`, `balanced` | where new queues' leaders go |
| `rabbitmq-queues rebalance classic` | | moves existing leaders of mirrored classic queues |

## Try it

All six `orders.*` queues in your vhost lead on **rmq1**. Spread them so no
node leads more than half, keeping a synchronised mirror for each.

> [!TIP]
> Spreading leaders spreads load only if clients reach the leader cheaply:
> a consumer on rmq1 for a queue led by rmq3 sends every message across the
> cluster link. At high rates, connect consumers to their queue's node.
