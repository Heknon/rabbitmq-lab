---
title: The memory alarm
summary: Push one node over its memory watermark and see who gets blocked.
kind: experiment
minutes: 10
concepts: [memory-watermark, credit-flow, connection-blocked]
assumes: [The memory watermark on a VM]
sources:
- "cmd:rabbitmqctl set_vm_memory_high_watermark"
- "metric:rabbitmq_alarms_memory_used_watermark"
tools: [victoriametrics:explore]
console:
  examples:
  - rabbitmqctl list_connections name state
  - rabbitmq-diagnostics alarms
experiment:
  hypothesis: When rmq2 hits its memory alarm, publishers connected to rmq1 keep publishing.
  steady_state:
    backend: victoriametrics
    query: sum(rate(pipeline_published_total[30s]))
    label: orders published/s
    direction: below
    threshold: 25
  baseline_s: 40
  inject:
    cluster:
      memory_watermark: {node: rmq2, value: 50MB}
  duration_s: 60
  recovery_s: 50
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, publishers on rmq1 kept going"}
    - {id: rejected, label: "No, publishing stopped"}
    - {id: aborted, label: The experiment was aborted}
    explanation: The alarm on rmq2 blocked the publisher on rmq1 too.
  - id: who
    prompt: "Which connections were blocked? Run `rabbitmqctl list_connections name state` during the fault."
    options:
    - {id: publishers, label: "Every connection that publishes, on every node; consumers kept working"}
    - {id: rmq2, label: Only connections to rmq2}
    - {id: all, label: Every connection, consumers included}
    - {id: none, label: None; the alarm only logs a warning}
    answer: publishers
    explanation: "A connection shows `blocking` until it next publishes, then `blocked`. Consumers aren't blocked: draining queues is how the node gets its memory back."
  - id: client
    prompt: What does a pika `BlockingConnection` publisher see while blocked?
    options:
    - {id: hang, label: "`basic_publish` stops returning (the socket isn't read), unless the connection sets `blocked_connection_timeout`, which closes it after that long"}
    - {id: error, label: An exception on every publish}
    - {id: nack, label: A nack for every message}
    answer: hang
    explanation: The broker simply stops reading the socket. Clients can register for `connection.blocked` / `connection.unblocked` notifications and should alert on them, not just time out.
  - id: cause
    prompt: In production, what usually drives a node over its watermark?
    options:
    - {id: backlog, label: "A growing backlog of messages (especially unacked or with large bodies), many connections and channels, or a queue process that can't keep up"}
    - {id: publishers, label: Too many publishers alone}
    - {id: disk, label: A full disk}
    answer: backlog
    explanation: "`rabbitmq-diagnostics memory_breakdown` shows where the memory is. In 3.13, classic queues page most messages to disk, so connection and channel memory and binary references often dominate."
---

When a node's memory use crosses its **high watermark**, it raises a
**memory alarm**. Every node in the cluster then **blocks publishing
connections** until the alarm clears. It's RabbitMQ's back-pressure of last
resort.

The lab can't fill a node with gigabytes for you, so it does the next best
thing: it **lowers rmq2's watermark** to 50 MB, below what the node already
uses (`rabbitmqctl set_vm_memory_high_watermark absolute 50MB`, the same
command you'd use to test alerting in staging).

When you press **Start experiment**: 40 s of baseline, 60 s with rmq2 in
alarm, then the watermark goes back and 50 s of recovery. The chart plots the
order publisher's rate. It's connected to **rmq1**.

During the fault, run in the console:

```sh
rabbitmq-diagnostics alarms               # pick rmq2 in the node selector
rabbitmqctl list_connections name state
```
