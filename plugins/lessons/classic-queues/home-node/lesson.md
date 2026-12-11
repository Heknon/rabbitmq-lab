---
title: A queue lives on one node
summary: Stop one node of the cluster and see which services notice.
kind: experiment
minutes: 10
concepts: [cq-home-node, cluster-metadata]
assumes: [The AMQP model]
tools: [victoriametrics:explore]
console:
  examples:
  - rabbitmqctl list_queues -p pipeline name node state messages
  - rabbitmqctl cluster_status
experiment:
  hypothesis: The email service keeps processing orders when rmq3 stops, because email's queue lives on rmq1.
  steady_state:
    backend: victoriametrics
    query: sum(rate(pipeline_processed_total{role="email"}[30s]))
    label: email orders/s
    direction: below
    threshold: 25
  baseline_set:
    orders: {ha_pattern: "^$"}
  baseline_s: 45
  inject:
    cluster: {node_stop: rmq3}
  duration_s: 60
  recovery_s: 60
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, email kept processing"}
    - {id: rejected, label: "No, email's rate dropped below the limit"}
    - {id: aborted, label: The experiment was aborted}
    explanation: Email's queue lives on rmq1, so losing rmq3 didn't touch it.
  - id: who
    prompt: Which service stopped processing while rmq3 was down? Check in Grafana (`pipeline_processed_total` by `role`).
    options:
    - {id: shipping, label: "`shipping`"}
    - {id: billing, label: "`billing`"}
    - {id: email, label: "`email`"}
    - {id: none, label: None of them}
    answer: shipping
    explanation: The `shipping` queue was declared on rmq3. Its consumers reconnected to rmq1 and rmq2 within a second, but the queue itself wasn't there.
  - id: metadata
    prompt: While rmq3 was down, could a client on rmq1 still see that a queue named `shipping` exists?
    options:
    - {id: "yes", label: "Yes: queue definitions are cluster metadata, replicated to every node; only the queue's process and messages live on rmq3"}
    - {id: "no", label: "No: the queue disappears from the cluster until rmq3 returns"}
    - {id: moved, label: "Yes, because the cluster moved it to rmq1"}
    answer: "yes"
    explanation: >-
      Exchanges, bindings, users, policies and queue *definitions* are on
      every node. A classic queue's *process* and *messages* are on one node.
      Declaring or consuming `shipping` from rmq1 fails with `NOT_FOUND -
      home node 'rabbit@rmq3' of durable queue 'shipping' ... is down or
      inaccessible`.
  - id: backlog
    prompt: Shipping had messages waiting (persistent, in a durable queue) when rmq3 stopped. What happened to them?
    options:
    - {id: back, label: They came back when rmq3 started again}
    - {id: lost, label: They were lost}
    - {id: moved, label: They were delivered from rmq1 meanwhile}
    answer: back
    explanation: "A durable queue's persistent messages are on rmq3's disk. They return with the node, after the downtime. Orders routed to `shipping` while it was down had nowhere to go."
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_queue_location.beam"
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#queue_master_locator"
- "course/evidence/node_failure.py"
---

Every classic queue lives on **one node**: its Erlang process and its
messages are there and nowhere else. Clients can connect to any node; the
cluster forwards their traffic to the queue's node, its *home node* (the
management UI calls it the queue's **node**).

The pipeline's queues were declared on different nodes:

| Queue | Home node |
|---|---|
| `email`, `reporting`, `orders.dead` | rmq1 |
| `billing` | rmq2 |
| `shipping` | rmq3 |

Normally they're **mirrored** by a policy (a later module). For this
experiment the lab turns mirroring off, so you see the plain behaviour.

When you press **Start experiment**, the lab records 45 s of baseline, stops
**rmq3** for 60 s, starts it again and watches 60 s of recovery. The chart
plots email's processing rate. Use the console during the experiment:
`rabbitmqctl list_queues -p pipeline name node state messages` shows what
each node thinks.

> [!NOTE]
> Mirroring comes back on when the experiment ends.
