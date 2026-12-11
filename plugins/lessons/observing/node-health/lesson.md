---
title: Memory and descriptor headroom
summary: How close is each node to its memory alarm? One query, one row per node.
kind: query
minutes: 6
concepts: [broker-red-use, memory-watermark, file-descriptors]
assumes: [Aggregated and per-object metrics, The memory watermark on a VM]
sources:
- "metric:rabbitmq_process_resident_memory_bytes"
- "metric:rabbitmq_resident_memory_limit_bytes"
query:
  backend: victoriametrics
  language: metricsql
  range_s: 900
  examples:
  - {label: File descriptors used / limit, query: 'rabbitmq_process_open_fds / rabbitmq_process_max_fds'}
  - {label: Free disk / limit, query: 'rabbitmq_disk_space_available_bytes / rabbitmq_disk_space_available_limit_bytes'}
checks:
- id: per-node
  type: query
  title: One row per node
  must_include: [rabbitmq_resident_memory_limit_bytes]
  expect:
    rows: {min: 3, max: 3}
    columns: [node]
- id: answer
  type: query
  title: The fraction of each node's memory watermark still unused
  reference: '1 - rabbitmq_process_resident_memory_bytes{job="rabbitmq"} / rabbitmq_resident_memory_limit_bytes{job="rabbitmq"}'
  tolerance: 0.1
  value_columns: [value]
  hint: "Headroom is 1 minus used over limit, per node: `1 - used / limit`."
  success: A node at 0.0 has its memory alarm on. Alert well before, for example below 0.2 for 5 minutes.
hints:
- "`rabbitmq_process_resident_memory_bytes`: what the node uses. `rabbitmq_resident_memory_limit_bytes`: its watermark in bytes."
- "Dividing two series with the same labels pairs them up node by node."
- "Answer: `1 - rabbitmq_process_resident_memory_bytes{job=\"rabbitmq\"} / rabbitmq_resident_memory_limit_bytes{job=\"rabbitmq\"}`"
---

USE (utilisation, saturation, errors) is the other half of the picture: how
close each **node** is to a limit. Three limits stop a RabbitMQ node:

| Resource | Used | Limit | At the limit |
|---|---|---|---|
| memory | `rabbitmq_process_resident_memory_bytes` | `rabbitmq_resident_memory_limit_bytes` | memory alarm: all publishers blocked |
| disk | (free) `rabbitmq_disk_space_available_bytes` | `rabbitmq_disk_space_available_limit_bytes` | disk alarm: all publishers blocked |
| file descriptors | `rabbitmq_process_open_fds` | `rabbitmq_process_max_fds` | new connections refused |

Because the limit is a metric too, you can alert on **headroom** rather
than a hard-coded byte count that breaks when someone resizes a VM.

## Try it

Write a query returning, for each node, the fraction of its memory
watermark that's still **unused** (1.0 = nothing used, 0.0 = alarm).

> [!TIP]
> The three nodes rarely use memory evenly. The node hosting the busiest
> queue leaders, or the most connections, gets there first, and one node's
> alarm blocks everyone.
