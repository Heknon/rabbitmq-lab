---
title: Where the memory went
summary: A node is in a memory alarm with almost no messages. Find what's using the memory and fix the cause.
kind: task
minutes: 12
sources:
- "cmd:rabbitmq-diagnostics memory_breakdown"
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#vm_memory_calculation_strategy"
concepts: [memory-breakdown, management-stats, memory-alarm]
assumes: [The memory watermark on a VM]
workspace:
  type: sandbox
  sandbox:
    nodes: 1
    config: |
      vm_memory_high_watermark.absolute = 380MB
    after_boot:
    - "sbx1 rabbitmqctl eval \"[rabbit_amqqueue:declare(rabbit_misc:r(<<\\\"/\\\">>, queue, list_to_binary(\\\"reply.\\\" ++ integer_to_list(N))), true, false, [], none, <<\\\"guest\\\">>) || N <- lists:seq(1, 5000)], ok.\""
console:
  nodes: [sbx1]
  timeout: 90
  examples:
  - rabbitmq-diagnostics memory_breakdown --unit MB
  - rabbitmq-diagnostics status
  - rabbitmqctl list_queues name messages consumers
checks:
- id: looked
  type: console
  title: You read the memory breakdown before changing anything
  regex: "memory_breakdown"
  before: set_policy|delete_queue|eval
  hint: "`rabbitmq-diagnostics memory_breakdown --unit MB` lists what the memory is used for, biggest first."
- id: cause-not-limit
  type: console
  title: You fixed the cause, not the limit
  regex: "set_vm_memory_high_watermark"
  count: {max: 0}
  pass: The watermark is where you left it.
  hint: Raising the watermark makes the alarm go away and leaves the leak growing until the OS kills the node. Find what holds the memory.
- id: cleared
  type: node
  title: The memory alarm has cleared
  where: {alarms: []}
  hint: >-
    Thousands of idle queues each cost a process, index state and
    management stats. A policy with `expires` deletes queues that have been
    unused for that long: `rabbitmqctl set_policy --apply-to queues
    expire-replies '^reply\.' '{"expires":1000}'`. Memory drops within
    half a minute.
hints:
- "Start with `rabbitmq-diagnostics memory_breakdown --unit MB`. `queue_procs` at the top with almost no messages means many queues, not big ones."
- "`rabbitmqctl list_queues name messages consumers` shows 5000 empty `reply.*` queues: an RPC client that declared a durable reply queue per request and never deleted them."
- "`rabbitmqctl set_policy --apply-to queues expire-replies '^reply\\.' '{\"expires\":1000}'`, then wait ~30 s and check `rabbitmqctl cluster_status` for alarms."
---

**#infra, 16:20**: *"sbx1 is in a memory alarm and blocking every
publisher. The queues are basically empty. Is it a RabbitMQ leak?"*

When the alarm fires, the first question is **what** the memory is for.
`rabbitmq-diagnostics memory_breakdown` splits the node's memory into
categories:

| Category | What it is | Usually big because |
|---|---|---|
| `queue_procs`, `queue_slave_procs` | classic queue processes (leaders, mirrors) | many queues, or messages held in memory |
| `connection_readers`, `connection_writers`, `connection_channels`, `connection_other` | per-connection and per-channel processes | many connections or channels (leaks, churn) |
| `binary` | message bodies and other shared binaries | messages in flight, large messages |
| `mgmt_db`, `metrics` | management and metrics data | many objects (queues, connections) to keep stats for |
| `plugins` | plugin processes, the management API among them | |
| `code`, `atom`, `other_system` | the Erlang VM itself | roughly fixed, ~100 MB |
| `reserved_unallocated` | memory the OS counts for the process that Erlang hasn't allocated to anything yet | |

The node compares its **resident set size** (RSS, as the OS sees it;
`vm_memory_calculation_strategy = rss`) with the watermark. So memory the
VM has freed but not yet returned to the OS still counts.

## Try it

`sbx1` has a 380 MB watermark and is in a memory alarm. Find where the
memory went, and fix the **cause** so the alarm clears. Don't touch the
watermark.

> [!TIP]
> The CLI can be slow on a node with thousands of objects. `list_queues`
> with `--formatter json` and a few columns is faster than the management UI
> page, which collects stats for every queue.
