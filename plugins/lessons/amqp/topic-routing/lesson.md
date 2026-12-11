---
title: Topic routing with wildcards
summary: Route log events by region, service and level with `*` and `#`.
kind: code
minutes: 8
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_db_topic_exchange.beam"
concepts: [topic-routing, bindings]
assumes: [Exchanges and bindings]
runtime: {timeout: 20}
broker:
  setup:
    exchanges:
    - {name: logs, type: topic}
    queues:
    - {name: eu-all}
    - {name: errors}
    - {name: billing}
checks:
- id: eu
  type: messages
  title: "`eu-all` gets every EU event (6), at any depth"
  queue: eu-all
  count: {min: 6, max: 6}
  hint: "`eu.*` matches `eu.billing` but not `eu.billing.info`. Which wildcard matches any number of words?"
- id: eu-only
  type: messages
  title: "...all of them start with `eu.`"
  queue: eu-all
  where: {routing_key: "~^eu\\."}
  count: {min: 6}
- id: errors
  type: messages
  title: "`errors` gets every `<region>.<service>.error` event (6)"
  queue: errors
  count: {min: 6, max: 6}
  hint: "`*.error` matches two-word keys only. These keys have three words, and the level is the last one."
- id: errors-only
  type: messages
  title: "...and only errors"
  queue: errors
  where: {routing_key: "~\\.error$"}
  count: {min: 6}
- id: billing
  type: messages
  title: "`billing` gets every billing event (5), including `eu.billing.debug.trace`"
  queue: billing
  count: {min: 5, max: 5}
  hint: "`*.billing.*` needs exactly one word after `billing`. One key has two."
- id: billing-only
  type: messages
  title: "...and nothing from other services"
  queue: billing
  where: {routing_key: "~^[^.]+\\.billing(\\.|$)"}
  count: {min: 5}
- id: published
  type: stats
  title: All 12 events were published
  published: {min: 12, max: 12}
hints:
- "A topic routing key is words separated by dots. In a binding, `*` matches exactly one word and `#` matches zero or more."
- "`eu.#` for the region, `*.*.error` for the level."
- "For billing at any depth: `*.billing.#`."
---

A **topic** exchange routes on patterns. Routing keys are words separated by
dots, usually from general to specific: `<region>.<service>.<level>`. In a
binding key:

| Pattern | Matches | Doesn't match |
|---|---|---|
| `eu.*.error` | `eu.billing.error` | `eu.billing.db.error` |
| `eu.#` | `eu`, `eu.billing`, `eu.billing.db.error` | `us.billing` |
| `*.billing.#` | `eu.billing`, `us.billing.error` | `billing.error` |

`*` is exactly one word. `#` is zero or more words. Getting them wrong
doesn't raise an error: the message just doesn't arrive.

Topic exchanges are the usual choice for events: publishers describe what
happened in the key, and each consumer team binds the patterns it cares
about. They cost a little more CPU per message than direct exchanges, which
matters only at very high rates with many bindings.

## Try it

The lab has declared a topic exchange `logs` and three queues. The starter
publishes twelve events. Bind the queues so that:

- `eu-all` gets every event from region `eu`;
- `errors` gets every event whose level is `error`, from any region and service;
- `billing` gets every event from the billing service, including the
  four-word `eu.billing.debug.trace`.

> [!NOTE]
> Bindings are idempotent: binding the same queue with the same key twice
> leaves one binding. Removing a wrong binding needs `queue_unbind`; a fresh
> run starts with a fresh vhost, so here you don't need it.
