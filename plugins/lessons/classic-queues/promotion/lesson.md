---
title: When the queue refuses to fail over
summary: Stop the leader of a queue whose mirror is behind, and see why RabbitMQ won't promote it.
kind: experiment
minutes: 12
concepts: [mirror-promotion, mirror-sync, maintenance-mode]
assumes: [Unsynchronised mirrors, Losing the leader]
tools: [victoriametrics:explore]
console:
  examples:
  - rabbitmqctl list_queues -p pipeline name state messages slave_pids synchronised_slave_pids
experiment:
  hypothesis: Billing keeps processing when its leader's node is stopped for maintenance.
  steady_state:
    backend: victoriametrics
    query: sum(rate(pipeline_processed_total{role="billing"}[20s]))
    label: billing orders/s
    direction: below
    threshold: 3
  baseline_set:
    orders: {ha_pattern: "^(shipping|email|reporting)$"}
    billing: {slow_ms: 200}
  steps:
  - at: 30
    set:
      cluster:
        policy: {vhost: pipeline, name: billing-ha, pattern: "^billing$", priority: 1, definition: {ha-mode: exactly, ha-params: 2, ha-sync-mode: manual, dead-letter-exchange: orders.dlx}}
  baseline_s: 60
  inject:
    cluster: {node_stop: rmq2}
  duration_s: 60
  recovery_s: 60
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, billing kept processing"}
    - {id: rejected, label: "No, billing stopped"}
    - {id: aborted, label: The experiment was aborted}
    explanation: Billing stopped for as long as rmq2 was down, even though its queue had a mirror.
  - id: why
    prompt: Why wasn't billing's mirror promoted?
    options:
    - {id: unsynced, label: "The mirror was unsynchronised, and with the default `ha-promote-on-shutdown: when-synced`, a cleanly stopped leader is not replaced by a mirror that's missing messages"}
    - {id: nomirror, label: Billing had no mirror}
    - {id: slow, label: Promotion takes longer than a minute}
    - {id: quorum, label: The cluster lost quorum}
    answer: unsynced
    explanation: >-
      The policy added a mirror while billing had a backlog, so the mirror
      lacked those messages. On a **clean stop**, RabbitMQ prefers
      unavailability to message loss: the queue goes down until its leader
      returns. On a **crash** the default for `ha-promote-on-failure` is
      `always`: the mirror would be promoted and the missing messages lost.
  - id: always
    prompt: "What would `ha-promote-on-shutdown: always` have done here?"
    options:
    - {id: lose, label: "Promoted the mirror at once; billing keeps going, and the messages the mirror lacked are lost"}
    - {id: same, label: Nothing different}
    - {id: sync, label: Synchronised the mirror first, then promoted it}
    answer: lose
    explanation: Availability or no message loss; for an unsynchronised mirror you can't have both.
  - id: runbook
    prompt: Before stopping a node for patching, what should the runbook do?
    options:
    - {id: check, label: "Check every mirrored queue with a leader on that node is synchronised (sync them if not), or drain the node with `rabbitmq-upgrade drain`, which moves leaders away first"}
    - {id: nothing, label: "Nothing: mirrors handle it"}
    - {id: purge, label: Purge the queues on that node}
    answer: check
    explanation: "`rabbitmq-upgrade drain` puts the node in maintenance mode: it transfers classic mirrored queue leaders to synchronised mirrors on other nodes and closes client connections, so clients reconnect elsewhere before the stop."
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_mirror_queue_misc.beam"
- "course/evidence/unsynced_promotion.py"
---

In the last lesson, killing a leader was fine: its mirror was synchronised.
This time the mirror is **behind**.

When you press **Start experiment**, the lab:

1. turns the pipeline's normal mirroring off for `billing` and slows billing's
   consumers, so a backlog builds;
2. after 30 s adds a policy that mirrors `billing` to a second node with
   `ha-sync-mode: manual`: the new mirror starts empty;
3. at 60 s **stops rmq2** cleanly, the way you would for patching, for 60 s;
4. starts it again and watches 60 s of recovery.

Watch the queue in the console during the fault: `rabbitmqctl list_queues -p
pipeline name state messages slave_pids synchronised_slave_pids`.

> [!NOTE]
> This is the classic surprise of a 3.x maintenance window: the cluster
> "has mirrors", the node goes down for 5 minutes, and a queue is down for
> exactly those 5 minutes.
