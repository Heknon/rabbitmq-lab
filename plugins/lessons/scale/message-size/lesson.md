---
title: Message size
summary: Compare 1 KB and 100 KB messages through the same queue.
kind: experiment
minutes: 8
concepts: [message-size]
assumes: [Benchmarking with PerfTest]
sources:
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#max_message_size"
- "metric:rabbitmq_queue_messages_bytes"
tools: [victoriametrics:explore]
experiment:
  hypothesis: Larger messages cost proportionally more per message.
  steady_state:
    backend: victoriametrics
    query: sum(rate(rabbitmq_global_messages_received_total[15s]))
    label: messages/s
  baseline_set:
    cluster:
      perf_test:
        seconds: 50
        args: [--uri, "amqp://guest:guest@rmq1:5672", -x, "2", -y, "2", -u, perf.size, -s, "1000", -c, "100", --auto-delete, "true"]
  baseline_s: 50
  inject:
    cluster:
      perf_test:
        seconds: 50
        args: [--uri, "amqp://guest:guest@rmq1:5672", -x, "2", -y, "2", -u, perf.size, -s, "100000", -c, "100", --auto-delete, "true"]
  duration_s: 50
  recovery_s: 20
quiz:
  questions:
  - id: rate
    kind: ratio
    prompt: The 100 KB messages are 100 times bigger. What was their message rate as a fraction of the 1 KB rate?
    numerator: [65, 98]
    denominator: [15, 48]
    options:
    - {id: hundredth, label: "About 1/100 or less (below 0.03)", max: 0.03}
    - {id: tenth, label: "Around 1/20 (0.03 to 0.1)", min: 0.03, max: 0.1}
    - {id: fifth, label: "Between 1/10 and 1/2 (0.1 to 0.5)", min: 0.1, max: 0.5}
    - {id: same, label: "More than half (above 0.5)", min: 0.5}
    explanation: Each message has a fixed cost (routing, a queue operation, a confirm, a delivery, an ack) plus a cost per byte. Big messages amortise the fixed part, so bytes per second go up even as messages per second fall.
    hint: Compare the two plateaus.
  - id: store
    prompt: Where does a 100 KB persistent message's body go on a 3.13 node?
    options:
    - {id: store, label: "Into the node's shared message store; the queue's index keeps a small reference (bodies under `queue_index_embed_msgs_below`, 4 KB by default, stay in the index)"}
    - {id: index, label: Into the queue's index like every message}
    - {id: memory, label: It stays in memory until consumed}
    answer: store
    explanation: Large bodies are written once to the message store and shared by every queue the message was routed to. That's why fanout of big messages is cheaper than it looks, and why one queue's backlog of big messages fills the node's disk, not just its own files.
  - id: limit
    prompt: A team wants to send 50 MB files through RabbitMQ. What should you tell them?
    options:
    - {id: claim, label: "Store the file elsewhere (object storage) and send a message with its location; 3.13 caps messages at 128 MB (`max_message_size`) and big bodies hurt memory, latency and mirroring for everyone"}
    - {id: fine, label: "Fine, as long as it's under the 128 MB limit"}
    - {id: compress, label: Compress them and it's fine}
    answer: claim
    explanation: This is the claim-check pattern. A 50 MB message ties up the connection, the channel and every mirror while it moves, delaying every message behind it.
---

How much does a message's size matter? When you press **Start experiment**,
the lab runs PerfTest with 2 producers and 2 consumers through one queue
with confirms:

1. **baseline**: 1 KB messages for 50 s;
2. **inject**: 100 KB messages for 50 s;
3. 20 s of recovery.

The chart plots messages per second. Before it starts, guess: if messages
are 100× bigger, is the rate 100× lower?

> [!TIP]
> In Explore, `sum(rate(rabbitmq_global_messages_received_total[15s]))`
> counts messages. For bytes, look at the network traffic of the node
> (`rate(rabbitmq_tcp_socket... )` isn't exposed per node, but the
> management UI's Overview shows data rates).
