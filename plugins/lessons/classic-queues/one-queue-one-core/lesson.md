---
title: One queue, one core
summary: Push as hard as you can through one queue, then through four, on the same node.
kind: experiment
minutes: 10
concepts: [queue-process, sharding]
assumes: [A queue lives on one node]
tools: [victoriametrics:explore]
experiment:
  hypothesis: Four queues on the same node carry more messages per second than one queue.
  steady_state:
    backend: victoriametrics
    query: sum(rate(rabbitmq_global_messages_received_total[15s]))
    label: messages/s into the cluster
  baseline_set:
    cluster:
      perf_test:
        seconds: 55
        args: [--uri, "amqp://guest:guest@rmq1:5672", -x, "2", -y, "2", -u, perf.one, -s, "100", --auto-delete, "true"]
  baseline_s: 55
  inject:
    cluster:
      perf_test:
        seconds: 55
        args: [--uri, "amqp://guest:guest@rmq1:5672", -x, "4", -y, "4", --queue-pattern, "perf.many-%d", --queue-pattern-from, "1", --queue-pattern-to, "4", -s, "100", --auto-delete, "true"]
  duration_s: 55
  recovery_s: 20
quiz:
  questions:
  - id: ratio
    kind: ratio
    prompt: How did the rate through four queues compare with one queue?
    numerator: [70, 108]
    denominator: [15, 52]
    options:
    - {id: same, label: About the same (less than 1.3×), max: 1.3}
    - {id: more, label: "Clearly more (1.3× to 2.5×)", min: 1.3, max: 2.5}
    - {id: lots, label: "Much more (2.5× or above)", min: 2.5}
    explanation: >-
      Each queue is one Erlang process, and one process runs on one scheduler
      (one core) at a time. Four queues can only go faster if there are idle
      cores for them. In this lab three nodes and the load generator share one
      small machine, so the gain is often small or nothing; on a dedicated
      node with many cores, spreading one hot queue over several is how you
      lift its ceiling. Whichever you saw, check the node's CPU before you
      blame the queue.
    hint: Compare the plateau in the baseline with the plateau during the inject phase.
  - id: why
    prompt: Why does one queue have a ceiling at all?
    options:
    - {id: process, label: "A classic queue is a single Erlang process: every enqueue, delivery and ack for that queue goes through it, one at a time"}
    - {id: disk, label: Each queue has its own file and the disk is the bottleneck}
    - {id: network, label: One queue gets one TCP connection}
    - {id: license, label: RabbitMQ limits each queue's rate}
    answer: process
    explanation: >-
      The queue process serialises its work. Once it's busy all the time, more
      publishers or consumers on that queue only make it slower. More queues
      means more processes, spread over all the node's cores (and, with
      different home nodes, over the cluster).
  - id: real
    prompt: Your team sees one queue at a steady 12,000 msg/s and its node at 30% CPU. What does that suggest?
    options:
    - {id: ceiling, label: "The queue may be at its single-process ceiling even though the node has idle cores; sharding the work over more queues would raise the limit"}
    - {id: fine, label: "Plenty of headroom: 30% CPU"}
    - {id: bigger, label: A bigger VM would let the queue go faster}
    answer: ceiling
    explanation: Node CPU is the average over all cores. A queue pinned at one core shows as a fraction of the total. Look at the queue's own reductions, or try a second queue.
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_amqqueue_process.beam"
- "course/evidence/spike.out"
---

How fast can one classic queue go? Each queue is **one Erlang process**, and
one Erlang process runs on one core at a time. Publishers, consumers and acks
for that queue all go through it.

When you press **Start experiment**, the lab runs
[PerfTest](https://perftest.rabbitmq.com/) against **rmq1**:

1. **baseline**: 2 publishers and 2 consumers on **one** queue, 100-byte
   messages, as fast as they can go;
2. **inject**: 4 publishers and 4 consumers spread over **four** queues on
   the same node;
3. it stops, and the rate drops back to the pipeline's background traffic.

The chart plots the cluster's total publish rate. Then answer the questions:
the first is graded against what this run measured.

> [!NOTE]
> Absolute numbers depend on the machine (this lab's three nodes share one
> host). The ratio is what carries over to your production VMs.
