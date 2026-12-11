---
title: Losing the leader
summary: Kill the node that leads billing's mirrored queue, and watch billing carry on.
kind: experiment
minutes: 10
concepts: [ha-policies, mirror-promotion]
assumes: [Mirroring with a policy]
tools: [victoriametrics:explore]
console:
  examples:
  - rabbitmqctl list_queues -p pipeline name pid slave_pids synchronised_slave_pids
experiment:
  hypothesis: Billing keeps processing orders when the node leading its queue is killed.
  steady_state:
    backend: victoriametrics
    query: sum(rate(pipeline_processed_total{role="billing"}[30s]))
    label: billing orders/s
    direction: below
    threshold: 10
    abort_at: 0.5
  baseline_s: 45
  inject:
    cluster: {node_kill: rmq2}
  duration_s: 60
  recovery_s: 75
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, billing kept processing"}
    - {id: rejected, label: "No, billing's rate dropped below the limit"}
    - {id: aborted, label: The experiment was aborted}
    explanation: The mirror took over within seconds and billing's consumers reconnected to another node.
  - id: leader
    prompt: Where is billing's leader now? Run `rabbitmqctl list_queues -p pipeline name pid slave_pids` and pick what's true.
    options:
    - {id: mirror, label: "On the node that held billing's mirror before the kill"}
    - {id: rmq2, label: "Back on rmq2, now that it's running again"}
    - {id: random, label: On a random node chosen at promotion}
    answer: mirror
    explanation: The oldest synchronised mirror is promoted. When rmq2 comes back, it doesn't take the queue back; it gets a new mirror (and syncs it, since the policy says `automatic`).
  - id: lost
    prompt: Which messages could the kill have lost?
    options:
    - {id: inflight, label: "Only messages not yet confirmed to the publisher; everything confirmed was already on the mirror"}
    - {id: all, label: Everything in the queue on rmq2}
    - {id: none, label: "Nothing at all, ever"}
    - {id: acked, label: Messages the consumers had already acked}
    answer: inflight
    explanation: >-
      A publisher confirm for a mirrored queue arrives only after every
      mirror has the message. A publisher that waits for confirms and
      republishes on failure loses nothing; one that doesn't can lose what
      was in flight. Consumers also see redeliveries: unacked messages on the
      old leader are delivered again by the new one.
  - id: consumers
    prompt: What did billing's consumers on rmq1 and rmq3 (not rmq2) experience?
    options:
    - {id: cancel, label: "Their consumers were cancelled (or kept going if they asked for `x-cancel-on-ha-failover: false`) and unacked messages were redelivered"}
    - {id: nothing, label: Nothing; they were on other nodes}
    - {id: closed, label: Their connections were closed by the broker}
    answer: cancel
    explanation: A consumer can ask for a `basic.cancel` notification on failover so it re-consumes deliberately. Either way, expect redelivered messages after a failover and make the handler idempotent.
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_mirror_queue_slave.beam"
- "course/evidence/node_failure.mirror.out"
- "course/evidence/node_failure.plain.out"
---

The pipeline's queues are mirrored with `exactly 2`: each has a leader and
one mirror on another node. `billing`'s leader is on **rmq2**.

When you press **Start experiment**, the lab records 45 s of baseline,
**kills rmq2** (no clean shutdown: the process just dies, like a VM crash),
waits 60 s, starts it again and watches 75 s of recovery. The chart plots
billing's processing rate.

Before you start, note billing's mirror: `rabbitmqctl list_queues -p
pipeline name pid slave_pids synchronised_slave_pids`. Run it again during
the fault and after recovery.

> [!TIP]
> A 30 s rate window smooths over a short dip. Look at the raw counter in
> Explore (`increase(pipeline_processed_total{role="billing"}[10s])`) to see
> how long the gap really was.
