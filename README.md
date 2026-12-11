# RabbitMQ Lab

An interactive, auto-graded course for becoming a RabbitMQ expert: the AMQP
model, reliable publishing and consuming, classic queues and mirroring,
running a cluster on VMs, observing it, sizing it, and investigating incidents.
Every exercise runs against a real RabbitMQ 3.13 cluster and is graded on what
the broker actually did.

It is built with the [interactive-course-builder](https://github.com/heknon/signal-lab/tree/master/skills/interactive-course-builder)
method and reuses the Signal Lab platform.

## Start

```bash
docker compose up -d          # 3-node RabbitMQ 3.13.7 cluster, the lab, the pipeline, VictoriaMetrics, Grafana
open http://localhost:8000    # the course
```

| URL | What |
|---|---|
| http://localhost:8000 | the course |
| http://localhost:15672 | management UI (guest / guest) |
| http://localhost:3000 | Grafana, with the RabbitMQ overview dashboard |
| http://localhost:8428 | VictoriaMetrics |

## The course

| Pack | Lessons |
|---|---|
| AMQP model | exchanges, routing, acks, prefetch, confirms, mandatory, permissions |
| Reliability | dead-lettering, TTL, delayed retries, max-length, poison messages, idempotency, client recovery |
| Classic queues | one queue = one process, storage and paging, sharding, mirroring, sync, promotion, failover, placement |
| Operations | cluster formation, what's replicated, partitions, memory and disk alarms, the CLI |
| Observing | Prometheus endpoints, PromQL for queues and nodes, logs, scrape cost, dashboards, alerts |
| Throughput and capacity | PerfTest, confirm windows, prefetch, connection churn, channel leaks, flow control, sizing |
| Incidents | 8 capstone investigations on a live order pipeline with a fault injected at a random time |

## Repository

| Path | What it is |
|---|---|
| [`course/environment.md`](course/environment.md) | what this machine has, and the decisions it forces |
| [`course/concept-map.md`](course/concept-map.md) | concepts, scored, each tied to a real config key, command, metric or lab result |
| [`course/outline.md`](course/outline.md) | tracks, lessons and capstone incidents |
| [`course/adapter.md`](course/adapter.md) | how lessons are written and graded: kinds, check types, faults |
| [`course/platform.md`](course/platform.md) | how the platform is built, and runner isolation |
| [`course/evidence/`](course/evidence) | scripts run against the live cluster, with their output |
| `plugins/lessons/` | the lesson packs |
| `plugins/scenarios/pipeline/` | the order pipeline that experiments and incidents break |
| `server/rabbit_lab/` | the lab server, runner and controller |
| `web/` | the React UI |
| `scripts/` | lesson, experiment and incident test drivers |

## Citation checks

```bash
./scripts/extract-target.sh                        # copy /opt/rabbitmq into target/ for citation checks
```
