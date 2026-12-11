---
title: Network partitions and pause_minority
summary: Cut one node off from the others and watch it pause itself, then rejoin.
kind: experiment
minutes: 12
concepts: [partitions, net-ticktime]
assumes: [Forming a cluster, Losing the leader]
sources:
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#cluster_partition_handling"
- "deploy/rabbitmq/rabbitmq.conf"
tools: [victoriametrics:explore]
console:
  examples:
  - rabbitmqctl cluster_status
  - rabbitmq-diagnostics -q check_running
experiment:
  hypothesis: The order publisher keeps publishing when rmq3 is cut off from the other two nodes.
  steady_state:
    backend: victoriametrics
    query: sum(rate(pipeline_published_total[30s]))
    label: orders published/s
    direction: below
    threshold: 25
  baseline_s: 30
  inject:
    cluster: {node_disconnect: rmq3}
  duration_s: 110
  recovery_s: 70
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, publishing carried on"}
    - {id: rejected, label: "No, publishing dropped below the limit"}
    - {id: aborted, label: The experiment was aborted}
    explanation: >-
      The publisher is connected to rmq1, which stayed in the majority, yet it
      published nothing for about a minute. It waits for a confirm on every
      message, and each order is routed to `shipping`, whose leader is on rmq3.
      A silent network closes no sockets, so rmq1 keeps waiting for rmq3 until
      Erlang distribution gives up on it (`net_ticktime`). Then the
      `shipping` mirror on the majority side is promoted and the confirms flow
      again. On a partition, a cluster that "stays up" still stalls its
      publishers for a net_ticktime.
  - id: what
    prompt: "What did rmq3 do once it noticed it could only see itself? (Its `cluster_status` during the fault, and `up` for rmq3 in Explore, tell you.)"
    options:
    - {id: paused, label: "It paused itself: stopped RabbitMQ and closed its client connections, but kept the Erlang VM running, checking for the others"}
    - {id: continued, label: It kept serving its clients as a cluster of one}
    - {id: crashed, label: It crashed and had to be restarted by hand}
    - {id: deleted, label: It deleted its queues}
    answer: paused
    explanation: "With `cluster_partition_handling = pause_minority`, a node that sees fewer than half the cluster stops itself. That prevents two halves both accepting writes (a split brain)."
  - id: when
    prompt: About how long after the cut did rmq3 pause?
    options:
    - {id: instant, label: Within a second or two}
    - {id: ticktime, label: "Tens of seconds: until Erlang distribution declared the others unreachable (`net_ticktime`, 60 s by default, gives 45 to 75 s)"}
    - {id: never, label: It never paused}
    answer: ticktime
    explanation: A silent network doesn't close sockets. The node only decides the others are gone after missing distribution ticks for net_ticktime. Lowering it detects faster and risks false partitions on a busy network.
  - id: after
    prompt: When the network came back, what did rmq3 need?
    options:
    - {id: nothing, label: Nothing; it rejoined by itself, and its mirrors came back empty and re-synchronised (automatic sync)}
    - {id: restart, label: A manual restart}
    - {id: reset, label: "`rabbitmqctl reset` and `join_cluster`"}
    answer: nothing
    explanation: "A paused node keeps probing and resumes when it sees the majority. Under `ignore` (the default!) or `autoheal` the story is different: with `ignore` both sides keep running and you must restart the losing side by hand, accepting its writes are lost."
---

Erlang distribution connects every node to every other. When a node can't
reach the others, the cluster is **partitioned**, and RabbitMQ needs a rule:

| `cluster_partition_handling` | What happens |
|---|---|
| `ignore` (default) | both sides keep running; you fix it by hand, and one side's changes are lost |
| `pause_minority` | a node that sees less than half the cluster pauses itself |
| `autoheal` | both sides run; when the network returns, the side with fewer clients restarts |

This lab, like most 3-node production clusters, uses **`pause_minority`**.
On VMs spread over availability zones, a zone that loses its link pauses
instead of serving stale data.

When you press **Start experiment**, the lab records 30 s of baseline,
disconnects **rmq3** from the cluster network for 110 s, reconnects it and
watches 70 s of recovery. Use the console during the fault: run
`rabbitmqctl cluster_status` with the node selector on **rmq1** and on
**rmq3**.

Watch the publish rate too. Before you start, decide whether it will carry
on: rmq1 stays in the majority, but some of the queues it routes to are led
from rmq3.

> [!WARNING]
> Never run `pause_minority` on a 2-node cluster: each node sees exactly half,
> so a partition pauses both.
