---
title: What's different in 4.x
summary: Classic mirroring is gone. See what breaks, and rebuild a poison-message setup with quorum queues on a 4.1 node.
kind: task
minutes: 15
sources:
- "cmd:rabbitmqctl set_policy"
- "cmd:rabbitmqadmin --version"
- "cmd:rabbitmqctl list_queues name type messages"
concepts: [v4-changes, quorum-queues, dead-lettering]
assumes: [A rolling upgrade, 3.12 to 3.13]
workspace:
  type: sandbox
  sandbox:
    nodes: 1
    image: rabbitmq:4.1-management
console:
  nodes: [sbx1]
  timeout: 60
  examples:
  - "rabbitmqctl set_policy ha-all '.*' '{\"ha-mode\":\"all\"}'"
  - rabbitmqadmin --non-interactive declare queue --name orders --type quorum
  - rabbitmqadmin --non-interactive declare exchange --name dlx --type fanout
  - "rabbitmqadmin --non-interactive declare binding --source dlx --destination-type queue --destination orders.dead --routing-key ''"
  - rabbitmqadmin --non-interactive publish message -k orders -m poison
  - rabbitmqadmin --non-interactive get messages -q orders -a reject_requeue_true
  - rabbitmqctl list_queues name type messages
checks:
- id: ha-refused
  type: console
  title: You saw 4.x refuse a mirroring policy
  regex: "set_policy .*ha-mode"
  succeeded: false
  output_regex: "not recognised policy settings"
  hint: "Try the policy your 3.13 cluster uses: `rabbitmqctl set_policy ha-all '.*' '{\"ha-mode\":\"all\"}'`."
- id: dlx-policy
  type: console
  title: A policy sets a delivery limit and a dead-letter exchange on `orders`
  regex: "set_policy .*delivery-limit.*dead-letter-exchange|set_policy .*dead-letter-exchange.*delivery-limit"
  hint: "`rabbitmqctl set_policy --apply-to quorum_queues orders-dlx '^orders$' '{\"delivery-limit\":3,\"dead-letter-exchange\":\"dlx\"}'`."
- id: dead-lettered
  type: console
  title: The poison message ended up in `orders.dead`, and `orders` is a quorum queue with nothing left in it
  regex: "list_queues"
  output_regex: "(?ms)(^orders\\s+quorum\\s+0\\s*$.*^orders\\.dead\\s+\\w+\\s+1\\s*$)|(^orders\\.dead\\s+\\w+\\s+1\\s*$.*^orders\\s+quorum\\s+0\\s*$)"
  hint: >-
    Reject-and-requeue the message until it passes the delivery limit
    (`rabbitmqadmin --non-interactive get messages -q orders -a
    reject_requeue_true`, a few times), then `rabbitmqctl list_queues name
    type messages`.
hints:
- "Start with the mirroring policy you know, and read the error."
- "Quorum queue: `rabbitmqadmin --non-interactive declare queue --name orders --type quorum`. Then a fanout exchange `dlx` and a queue `orders.dead` bound to it. rabbitmqadmin 2.x takes `--name`-style flags; `rabbitmqadmin help declare` lists them."
- "Policy: `--apply-to quorum_queues`, definition `{\"delivery-limit\":3,\"dead-letter-exchange\":\"dlx\"}`. Publish with `publish message -k orders -m poison` and reject it with `get messages -q orders -a reject_requeue_true` until `orders` is empty."
---

RabbitMQ 4.0 removed **classic queue mirroring**. Classic queues still
exist, but only on one node. Replicated queues are **quorum queues**
(and streams). For a cluster like yours, that's the whole upgrade story:
everything that depends on `ha-mode` has to move to quorum queues
**before** you go to 4.x.

What you'll notice on a 4.x node:

| Area | 3.13 | 4.x |
|---|---|---|
| `ha-*` policy keys | mirror classic queues | rejected: "not recognised policy settings" |
| Definitions with `ha-*` policies | import fine | the import fails as a whole |
| Quorum queue redelivery | unlimited unless you set `delivery-limit` | **default `delivery-limit` of 20**; past it the message is dropped or dead-lettered |
| Metadata store | Mnesia | Mnesia by default; Khepri (Raft) can be enabled |
| `rabbitmqadmin` | Python script, `name=value` arguments | a new standalone tool (2.x), `--name value` flags |
| AMQP 1.0 | plugin | built into the core |

The upgrade path is **3.13.x (latest patch) → 4.0 or 4.1**, rolling,
with every 3.13 feature flag enabled first. A node with mirroring
policies in place upgrades, but the policies stop doing anything, so
those queues just stop being replicated. `rabbitmq-diagnostics
check_if_cluster_has_classic_queue_mirroring_policy` on 3.13 tells you
if you're ready.

## Delivery limits and poison messages

A message that crashes its consumer every time gets requeued forever,
unless something counts. Quorum queues count deliveries
(`x-delivery-count`). With a `delivery-limit`, once a message has been
returned more times than the limit, the queue dead-letters it (or drops
it if there's no dead-letter exchange). That's the standard poison
message setup on 4.x.

## Try it

This sandbox is a single 4.1 node.

1. Try to set a mirroring policy, as on your 3.13 cluster.
2. Build `orders` as a quorum queue, with a fanout exchange `dlx` and a
   queue `orders.dead` bound to it.
3. Add a policy on `orders`: delivery limit 3, dead-letter exchange `dlx`.
4. Publish one message to `orders` and keep rejecting it with requeue
   until it lands in `orders.dead`. Show it with `list_queues name type
   messages`.
