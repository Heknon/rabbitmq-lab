---
title: Choosing an exchange type
summary: Pick the exchange and routing key design for real situations, and know what each choice costs.
kind: quiz
minutes: 5
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_exchange_type_topic.beam"
concepts: [exchange-types, topic-routing, default-exchange]
assumes: [Exchanges and bindings]
quiz:
  questions:
  - id: events
    prompt: >-
      The orders service emits `order.created`, `order.paid` and
      `order.cancelled`, for regions `eu`, `us` and `ap`. Today only billing
      consumes them; next quarter analytics wants everything and fraud wants
      only EU payments. What do you set up?
    options:
    - {id: topic, label: "One topic exchange `orders`, keys like `order.paid.eu`; each team binds the patterns it needs"}
    - {id: direct, label: "One direct exchange per event type, bound to billing"}
    - {id: default, label: "Publish straight to the `billing` queue through the default exchange; add more publishes when new teams arrive"}
    - {id: fanout, label: "A fanout exchange; consumers discard what they don't want"}
    answer: topic
    explanation: >-
      A topic exchange with a general-to-specific key lets each new consumer
      bind `order.#` or `order.paid.eu` without touching the publisher.
      Publishing to a queue by name couples the publisher to every consumer;
      fanout makes every consumer pay for every message.
  - id: broadcast
    prompt: Every instance of a service must drop its in-memory cache when prices change. What fits best?
    options:
    - {id: fanout, label: "A fanout exchange; each instance declares its own exclusive, auto-delete queue and binds it"}
    - {id: shared, label: "One shared queue that all instances consume from"}
    - {id: headers, label: "A headers exchange matching on `instance-id`"}
    - {id: default, label: "The default exchange, publishing once per instance"}
    answer: fanout
    explanation: >-
      A shared queue delivers each message to *one* consumer, so only one
      instance would drop its cache. A fanout exchange with one queue per
      instance gives every instance a copy, and exclusive auto-delete queues
      vanish when an instance stops.
  - id: competing
    prompt: You run 6 identical billing workers to process invoices faster. How many queues should they consume from?
    options:
    - {id: one, label: "One `billing` queue; the broker spreads messages across the 6 consumers"}
    - {id: six, label: "Six queues, one per worker, bound to the same key"}
    - {id: exchange, label: "Six queues behind a fanout exchange"}
    - {id: none, label: "None; workers should poll with `basic.get`"}
    answer: one
    explanation: >-
      Competing consumers on one queue share the work: each message goes to
      one worker. Six queues bound to the same key would give every worker a
      copy, and every invoice would be processed six times.
  - id: wildcard
    prompt: "A binding `audit.*` on a topic exchange. Which routing key does it match?"
    options:
    - {id: one, label: "`audit.login`"}
    - {id: deep, label: "`audit.login.failed`"}
    - {id: bare, label: "`audit`"}
    - {id: all, label: "All three"}
    answer: one
    explanation: "`*` matches exactly one word. `audit.#` would match all three."
  - id: cost
    prompt: At 50,000 msg/s, which choice most affects the broker's CPU per message?
    options:
    - {id: fanout-many, label: "A fanout to 30 queues: every message becomes 30 queue writes"}
    - {id: direct, label: "Using a direct exchange instead of a topic exchange with a handful of bindings"}
    - {id: name, label: "Long exchange names"}
    - {id: headers-unused, label: "Declaring a headers exchange that nobody publishes to"}
    answer: fanout-many
    explanation: >-
      Routing is cheap compared with what follows it: each copy is a separate
      enqueue, possibly a disk write and a delivery. Fan-out multiplies the
      work of every message. The exchange type matters far less than how
      many queues each message lands in.
---

No code this time: design decisions. Every answer has a reason, and the
explanations are worth reading even when you get it right.

A quick reference before you start:

| Exchange | Routes on | Typical use |
|---|---|---|
| default (`""`) | the queue's name | tests, request/reply to a known queue |
| direct | the whole routing key | commands to a named worker pool |
| topic | key patterns with `*` and `#` | events consumed by several teams |
| fanout | nothing: copies to every bound queue | broadcasts |
| headers | header values with `x-match` | rare; attribute-based routing |

Remember two things while you choose: a queue with several consumers splits
the work between them, and every extra queue a message lands in is another
copy for the broker to store and deliver.
