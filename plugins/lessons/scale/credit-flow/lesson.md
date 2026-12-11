---
title: Flow control
summary: Publish faster than one queue can take, and watch RabbitMQ slow the publishers down.
kind: experiment
minutes: 8
concepts: [credit-flow, flow-control]
assumes: [Benchmarking with PerfTest, One queue, one core]
sources:
- "target/plugins/rabbit_common-3.13.7/ebin/credit_flow.beam"
- "cmd:rabbitmqctl list_connections name state"
tools: [victoriametrics:explore]
console:
  examples:
  - rabbitmqctl list_connections -p / name state
experiment:
  hypothesis: One queue accepts 100,000 messages a second when publishers send that many.
  steady_state:
    backend: victoriametrics
    query: sum(rate(rabbitmq_global_messages_received_total[15s]))
    label: messages/s accepted
    direction: below
    threshold: 80000
  baseline_s: 30
  inject:
    cluster:
      perf_test:
        seconds: 60
        args: [--uri, "amqp://guest:guest@rmq1:5672", -x, "4", -y, "1", -r, "25000", -u, perf.flow, -s, "200", --auto-delete, "true"]
  duration_s: 60
  recovery_s: 20
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, the queue took 100k/s"}
    - {id: rejected, label: "No, the accepted rate stayed well below"}
    - {id: aborted, label: The experiment was aborted}
    explanation: Four producers asked for 25,000/s each; the queue took what it could and the rest of the time the publishers waited.
  - id: state
    prompt: "During the run, what did `rabbitmqctl list_connections -p / name state` show for PerfTest's publishing connections?"
    options:
    - {id: flow, label: "`flow`, flipping back to `running`: the broker briefly stops reading from them"}
    - {id: blocked, label: "`blocked`, until the run ended"}
    - {id: closed, label: They were closed for publishing too fast}
    answer: flow
    explanation: >-
      Credit flow is per-process back-pressure: the connection reader, the
      channel and the queue each grant a limited number of messages
      ("credit") to the one upstream. When the queue falls behind, credit
      runs out, the connection stops reading its socket for a moment, and
      shows `flow`. TCP back-pressure does the rest. Nothing is dropped.
  - id: alarm
    prompt: How is `flow` different from a resource alarm's `blocked`?
    options:
    - {id: local, label: "`flow` is local, short and automatic, for one connection whose path is busy; `blocked` is cluster-wide and lasts until the alarm clears"}
    - {id: same, label: They're the same thing with different names}
    - {id: flowworse, label: "`flow` drops messages; `blocked` doesn't"}
    answer: local
    explanation: "Occasional `flow` is normal at peak. Connections in `flow` most of the time mean a queue or the node is at capacity: shard, add consumers, or slow publishers down."
  - id: signal
    prompt: Which signal tells you flow control is costing your publishers latency?
    options:
    - {id: confirm, label: "Publisher confirm latency rises while the publish rate flattens, and connections show `flow` in the management UI"}
    - {id: errors, label: Publish errors in the application logs}
    - {id: redeliver, label: The redelivery rate}
    answer: confirm
    explanation: Flow never errors. It shows up as publishers that are slower than they want to be.
---

What happens when publishers send faster than a queue can accept? RabbitMQ
doesn't drop messages and doesn't buffer them without limit. It slows the
publishers down with **credit flow**: each stage (connection, channel,
queue) may send only a limited number of messages to the next before it
gets more credit. When a queue falls behind, its upstream stages run out of
credit and the connection stops reading from its TCP socket for a moment.

When you press **Start experiment**, the lab records 30 s of baseline, then
runs PerfTest with **4 producers each trying to send 25,000 msg/s** (200
bytes, one queue, one consumer) for 60 s. The chart plots messages per
second the cluster actually accepted.

During the run, look at the connections:

```sh
rabbitmqctl list_connections -p / name state
```

Run it a few times; the state changes quickly.
