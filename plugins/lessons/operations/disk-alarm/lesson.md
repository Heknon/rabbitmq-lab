---
title: The disk alarm
summary: Raise one node's free-disk limit above what it has, and see the cluster stop accepting messages.
kind: experiment
minutes: 10
concepts: [disk-alarm, connection-blocked]
assumes: [The memory alarm]
sources:
- "cmd:rabbitmqctl set_disk_free_limit"
- "metric:rabbitmq_alarms_free_disk_space_watermark"
tools: [victoriametrics:explore]
console:
  examples:
  - rabbitmq-diagnostics status
  - rabbitmq-diagnostics alarms
experiment:
  hypothesis: A disk alarm on rmq3 only affects publishers connected to rmq3.
  steady_state:
    backend: victoriametrics
    query: sum(rate(pipeline_published_total[30s]))
    label: orders published/s
    direction: below
    threshold: 25
  baseline_s: 40
  inject:
    cluster:
      disk_limit: {node: rmq3, value: 1000GB}
  duration_s: 60
  recovery_s: 50
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, only rmq3's publishers were affected"}
    - {id: rejected, label: "No, publishing stopped everywhere"}
    - {id: aborted, label: The experiment was aborted}
    explanation: Like the memory alarm, a disk alarm on any node blocks publishers on every node.
  - id: why
    prompt: Why does a disk alarm block publishers that never touch rmq3's disk?
    options:
    - {id: anywhere, label: "Any message can be routed to a queue on any node; the only safe rule is to stop accepting messages everywhere"}
    - {id: bug, label: It's a long-standing bug}
    - {id: mirrors, label: Only because of mirrored queues}
    answer: anywhere
    explanation: The publisher's node doesn't know in advance which queues a message will reach. Blocking all publishers is what keeps a node from running out of disk and crashing.
  - id: default
    prompt: "On a VM with a 100 GB data disk, what's wrong with RabbitMQ 3.13's default `disk_free_limit` of 50 MB?"
    options:
    - {id: low, label: "It fires far too late: by 50 MB free, the node may not be able to write what's in memory to disk; set something like 2-5 GB, or `disk_free_limit.relative = 1.5` (times RAM)"}
    - {id: high, label: It fires too early}
    - {id: fine, label: Nothing; it's tuned for VMs}
    answer: low
    explanation: "Production checklists say set the limit at least to the node's RAM (`disk_free_limit.relative = 1.0`), so a full page-out of memory still fits. The lab's nodes use 1 GB."
  - id: check
    prompt: How does the node measure free disk?
    options:
    - {id: poll, label: "It polls free space on the partition holding its data directory, every few seconds (faster as it gets close)"}
    - {id: count, label: It adds up the size of its message store}
    - {id: quota, label: It reads the disk quota from the VM's hypervisor}
    answer: poll
    explanation: Anything else filling that partition (logs, core dumps, another service) triggers the alarm too. Give the data directory its own volume on VMs.
---

RabbitMQ also watches **free disk space** on the partition holding its data
directory. When free space falls below `disk_free_limit`, the node raises a
**disk alarm** and, like a memory alarm, every node blocks publishers.

The lab fakes a full disk by raising rmq3's limit to 1000 GB, more than the
disk has (`rabbitmqctl set_disk_free_limit 1000GB`). That's also a safe way
to test your alerts and client behaviour in staging.

When you press **Start experiment**: 40 s of baseline, 60 s with rmq3 in
alarm, then the limit goes back and 50 s of recovery. The order publisher is
connected to **rmq1**.

> [!TIP]
> `rabbitmq-diagnostics status` on rmq3 shows `disk_free` and
> `disk_free_limit` side by side during the fault.
