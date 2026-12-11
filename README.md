# RabbitMQ Lab

An interactive, auto-graded course for becoming a RabbitMQ expert: the AMQP
model, reliable publishing and consuming, classic queues and mirroring,
running a cluster on VMs, observing it, sizing it, and investigating incidents.
Every exercise runs against a real RabbitMQ 3.13 cluster and is graded on what
the broker actually did.

It is built with the [interactive-course-builder](https://github.com/heknon/signal-lab/tree/master/skills/interactive-course-builder)
method and reuses the Signal Lab platform.

## Status

Phases 0–2 are done; the platform and lessons are next.

| Artifact | What it is |
|---|---|
| [`course/environment.md`](course/environment.md) | what this machine has, and the decisions it forces |
| [`course/concept-map.md`](course/concept-map.md) | 87 concepts, scored, each tied to a real config key, command, metric or lab result |
| [`course/outline.md`](course/outline.md) | 7 tracks, 84 lessons, 8 capstone incidents |
| [`course/evidence/`](course/evidence) | scripts run against the live cluster, with their output: every "confirmed" behaviour in the concept map |

## The lab cluster

```bash
cd deploy/cluster && docker compose up -d        # rmq1..rmq3, RabbitMQ 3.13.7
open http://localhost:15672                        # management UI, guest / guest
./scripts/extract-target.sh                        # copy /opt/rabbitmq into target/ for citation checks
```
