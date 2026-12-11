---
title: Will the cluster survive a consumer outage?
summary: Let a backlog build as if every consumer were down, and watch memory headroom on the queue's node.
kind: experiment
minutes: 10
concepts: [capacity-planning, long-queues]
assumes: [Why queues should be short, The memory alarm]
sources:
- "metric:rabbitmq_alarms_memory_used_watermark"
- "metric:rabbitmq_queue_messages_paged_out"
tools: [victoriametrics:explore]
experiment:
  hypothesis: A backlog of persistent 1 KB messages building at full speed for a minute keeps rmq1's memory below 80% of its watermark.
  steady_state:
    backend: victoriametrics
    query: max(rabbitmq_process_resident_memory_bytes{node="rmq1"} / rabbitmq_resident_memory_limit_bytes{node="rmq1"})
    label: rmq1 memory / watermark
    threshold: 0.8
    abort_at: 0.95
  baseline_s: 30
  inject:
    cluster:
      perf_test:
        seconds: 60
        args: [--uri, "amqp://guest:guest@rmq1:5672", -x, "2", -y, "0", -u, perf.backlog, -s, "1000", -f, persistent, -c, "200", -ad, "false"]
  duration_s: 60
  recovery_s: 30
quiz:
  questions:
  - id: outcome
    kind: outcome
    prompt: Did the hypothesis hold?
    options:
    - {id: held, label: "Yes, memory stayed below 80% of the watermark"}
    - {id: rejected, label: "No, it crossed 80%"}
    - {id: aborted, label: The experiment was aborted}
    explanation: The backlog grew by hundreds of thousands of messages and rmq1's memory barely moved.
  - id: where
    prompt: Where did the backlog go? (Look at `rabbitmq_detailed_queue_messages_paged_out` or the queue's page in the management UI.)
    options:
    - {id: disk, label: "To disk: 3.13 classic queues keep only a small window of messages in memory and page the rest out early"}
    - {id: memory, label: It stayed in memory, close to the watermark}
    - {id: dropped, label: Most of it was dropped}
    answer: disk
    explanation: "That changed in 3.12. On older 3.x versions, a non-lazy classic queue kept messages in memory until memory pressure forced paging, which is why lazy queues existed."
  - id: limit
    prompt: So what limits how long your cluster survives a consumer outage at 50,000 msg/s?
    options:
    - {id: disk, label: "Mostly free disk on the queue's node (and its mirror's): at 50k/s of 2 KB that's about 100 MB/s, 360 GB an hour, against `disk_free_limit`"}
    - {id: memory, label: Memory, as before}
    - {id: nothing, label: Nothing; queues are unlimited}
    answer: disk
    explanation: "Work it out before you need it: rate × size × outage length, per node, with mirrors counted. Then decide whether a `max-length` / `max-length-bytes` policy with dead-lettering or `reject-publish` should cap it instead of a disk alarm stopping everything."
  - id: other
    prompt: Besides space, what does a huge backlog cost when consumers come back?
    options:
    - {id: io, label: "Disk reads to page messages back in, slower restarts (index rebuild) and, for mirrored queues, a long blocking sync on any mirror that restarts"}
    - {id: none, label: Nothing; it drains at the normal rate}
    - {id: order, label: Messages are delivered out of order}
    answer: io
    explanation: Drain rate after an outage is often lower than normal throughput because every message comes off disk.
---

Your consumers are down: a bad deploy, a database outage. Publishers keep
going. Messages pile up. How long until RabbitMQ is in trouble, and what
kind of trouble?

When you press **Start experiment**, the lab records 30 s of baseline, then
runs PerfTest with **2 producers and no consumers** into a durable queue on
**rmq1** for 60 s: persistent 1 KB messages, with confirms. The chart plots
rmq1's resident memory as a fraction of its memory watermark. If it ever
crosses 0.95, the lab stops the producers.

Watch the queue grow in the management UI while it runs. The lab deletes it
afterwards.
