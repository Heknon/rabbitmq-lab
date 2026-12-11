---
title: What mirroring costs
summary: Measure one queue's confirmed publish rate with no mirror, with exactly 2, and with all.
kind: experiment
minutes: 10
concepts: [mirroring-cost]
assumes: [Mirroring with a policy, Publisher confirms]
tools: [victoriametrics:explore]
experiment:
  hypothesis: A mirror costs the publisher some throughput, and every extra mirror costs more.
  steady_state:
    backend: victoriametrics
    query: sum(rate(rabbitmq_global_messages_confirmed_total[15s]))
    label: confirmed messages/s
  baseline_set:
    cluster:
      perf_test:
        seconds: 200
        args: [--uri, "amqp://guest:guest@rmq1:5672", -x, "2", -y, "2", -u, perf.cost, -s, "1000", -f, persistent, -c, "200", --auto-delete, "true"]
  baseline_s: 60
  inject:
    cluster:
      policy: {vhost: /, name: lab-cost, pattern: "^perf\\.cost$", definition: {ha-mode: exactly, ha-params: 2, ha-sync-mode: automatic}}
  steps:
  - at: 120
    set:
      cluster:
        policy: {vhost: /, name: lab-cost, pattern: "^perf\\.cost$", definition: {ha-mode: all, ha-sync-mode: automatic}}
  duration_s: 120
  recovery_s: 20
quiz:
  questions:
  - id: two
    kind: ratio
    prompt: "With `exactly 2` (one mirror), the confirmed rate was what fraction of the unmirrored rate?"
    numerator: [75, 115]
    denominator: [15, 55]
    options:
    - {id: same, label: "About the same (above 0.85)", min: 0.85}
    - {id: some, label: "Noticeably lower (0.35 to 0.85)", min: 0.35, max: 0.85}
    - {id: half, label: "A third or less (below 0.35)", max: 0.35}
    explanation: Every message is now sent to a second node and confirmed only when both have it.
    hint: Compare the first plateau with the second.
  - id: all
    kind: ratio
    prompt: "With `all` (two mirrors on this 3-node cluster), compared with `exactly 2`?"
    numerator: [135, 175]
    denominator: [75, 115]
    options:
    - {id: same, label: "About the same (above 0.9)", min: 0.9}
    - {id: lower, label: "Lower again (below 0.9)", max: 0.9}
    explanation: A third copy means more replication traffic and a confirm that waits for the slowest of three nodes.
    hint: Compare the second plateau with the third.
  - id: choose
    prompt: On your team's 3-node cluster, why is `exactly 2` usually better than `all`?
    options:
    - {id: same-safety, label: "Both survive one node failure; `all` pays for a second copy that only helps if two nodes fail at once, and a 3-node cluster with `pause_minority` stops then anyway"}
    - {id: faster, label: "`all` is faster because reads come from any mirror"}
    - {id: nosync, label: "`all` never needs to synchronise"}
    answer: same-safety
    explanation: Consumers never read from mirrors; all traffic goes through the leader. Extra mirrors add cost, not read capacity.
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_mirror_queue_master.beam"
- "course/evidence/node_failure.mirror.out"
---

Mirroring isn't free. With a mirror, the leader sends every publish (and
every ack) to the mirror's node, and a publisher **confirm** waits until
every mirror has the message. More mirrors, more traffic, slower confirms.

When you press **Start experiment**, the lab runs PerfTest against one queue
`perf.cost` on rmq1 (persistent 1 KB messages, confirms with up to 200
outstanding) for the whole run, and changes only its policy:

| Time | Mirroring |
|---|---|
| 0 to 60 s | none |
| 60 to 120 s | `ha-mode: exactly`, `ha-params: 2` |
| 120 to 180 s | `ha-mode: all` (2 mirrors) |

The chart plots the cluster's confirmed messages per second. The first two
questions are graded against this run's numbers.

> [!NOTE]
> Persistent messages also mean disk writes on every node holding a copy,
> and this lab's nodes share one disk. On VMs with their own disks the
> network is usually the larger cost.
