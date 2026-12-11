---
title: Migrating a mirrored queue to a quorum queue
summary: Move a live classic mirrored queue to a quorum queue without losing or duplicating a message.
kind: task
minutes: 15
sources:
- "cmd:rabbitmqctl set_parameter shovel"
- "cmd:rabbitmqadmin declare queue queue_type=quorum"
- "cmd:rabbitmq-diagnostics check_if_cluster_has_classic_queue_mirroring_policy"
concepts: [quorum-queues, shovel]
assumes: [What's different in 4.x]
workspace:
  type: vhost
  setup:
    exchanges:
    - {name: orders, type: direct}
    queues:
    - {name: orders}
    bindings:
    - {source: orders, destination: orders, routing_key: order}
    policies:
    - {name: orders-ha, pattern: "^orders$", definition: {ha-mode: exactly, ha-params: 2, ha-sync-mode: automatic}, apply_to: queues}
    publish:
    - {routing_key: orders, count: 3000, body: "order-{n}"}
console:
  nodes: [rmq1, rmq2, rmq3]
  examples:
  - rabbitmqadmin -V $VHOST declare queue name=orders.q queue_type=quorum durable=true
  - rabbitmqadmin -V $VHOST declare binding source=orders destination=orders.q routing_key=order
  - rabbitmqadmin -V $VHOST delete binding source=orders destination_type=queue destination=orders properties_key=order
  - "rabbitmqctl set_parameter -p $VHOST shovel drain-orders '{\"src-uri\":\"amqp:///$VHOST\",\"src-queue\":\"orders\",\"dest-uri\":\"amqp:///$VHOST\",\"dest-queue\":\"orders.q\",\"src-delete-after\":\"queue-length\"}'"
  - rabbitmqctl list_queues -p $VHOST name type messages
  - rabbitmqctl shovel_status
checks:
- id: bind-first
  type: console
  title: New messages could reach `orders.q` before `orders` stopped getting them
  regex: "declare binding .*orders\\.q"
  before: "delete binding"
  hint: >-
    Bind the new queue first, then unbind the old one. The other way round,
    anything published in between matches no binding and is dropped.
- id: new-queue
  type: queue
  title: "`orders.q` is a quorum queue holding all 3000 messages, exactly once"
  where: {name: orders.q, type: quorum, messages: 3000}
  hint: >-
    `orders.q` should end with exactly the 3000 messages `orders` had. More
    means something copied twice; fewer means something was lost or is
    still in `orders`.
- id: new-binding
  type: binding
  title: "The `orders` exchange routes `order` to `orders.q`"
  where: {source: orders, destination: orders.q, routing_key: order}
- id: old-unbound
  type: binding
  title: "The `orders` exchange no longer routes to the old queue"
  where: {source: orders, destination: orders}
  count: {max: 0}
  hint: "`rabbitmqadmin -V $VHOST delete binding source=orders destination_type=queue destination=orders properties_key=order`."
- id: old-empty
  type: queue
  title: The old `orders` queue is empty
  where: {name: orders, messages: 0}
  hint: >-
    A dynamic shovel moves the backlog: `rabbitmqctl set_parameter -p $VHOST
    shovel drain-orders '{...}'` with `src-queue` `orders`, `dest-queue`
    `orders.q` and `src-delete-after` `queue-length`, so it stops (and
    removes itself) once it has moved what was there.
hints:
- "Quorum queues are declared, not converted: `rabbitmqadmin -V $VHOST declare queue name=orders.q queue_type=quorum durable=true`. A queue's type can't change, and a policy can't make a classic queue a quorum queue."
- "Switch the routing: bind `orders.q` to the `orders` exchange with key `order`, then delete the old binding. New messages now go to `orders.q` only."
- "Move the backlog with a shovel (the example line in the console). `rabbitmqctl list_queues -p $VHOST name type messages` until `orders` is 0, and `orders.q` is 3000."
---

Every classic mirrored queue has to become a quorum queue before 4.x.
The queue type is fixed when a queue is declared, so there's no
in-place conversion: you create a new queue and move traffic and
backlog onto it.

The usual way, queue by queue:

1. **Declare the quorum queue** next to the old one (new name, or a new
   vhost with the same names if clients can't change names).
2. **Switch publishers**: bind the new queue to the exchange, then
   unbind the old one. With exchange-based publishing that's a broker
   change; publishers that send straight to the queue name need a config
   change instead.
3. **Drain the backlog** into the new queue with a **shovel** (or just
   let the old consumers finish it before they move).
4. **Switch consumers** to the new queue, then delete the old one.

A dynamic shovel is a parameter: it runs inside the broker, consumes
from one queue and republishes to another, acking each source message
only after the destination confirms it (`ack-mode: on-confirm`, the
default). That makes it safe: no message is acked before it's stored.
`src-delete-after: queue-length` means "move what's there now, then stop
and delete the shovel".

Quorum queues behave differently enough to test first: they're always
durable, they keep message bodies on disk, they have a default delivery
limit in 4.x, `exclusive`, lazy mode and global QoS don't apply, and
priorities differ (none in 3.13, two levels in 4.x). Check with your consumers before you move a queue.

When the last mirrored queue is gone and the `ha-*` policies are
deleted, `rabbitmq-diagnostics
check_if_cluster_has_classic_queue_mirroring_policy` passes, and the
cluster is ready for 4.x.

## Try it

`orders` is a classic queue mirrored to two nodes, with 3000 messages
waiting. Publishers send to the `orders` exchange with routing key
`order`. Move everything to a quorum queue `orders.q`: new messages and
the backlog, none lost, none twice.
