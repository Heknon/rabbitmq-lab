---
title: Mirroring with a policy
summary: Mirror the order queues to one other node with a policy, and leave everything else alone.
kind: task
minutes: 8
concepts: [ha-policies, policies]
assumes: [A queue lives on one node, Policies vs arguments]
workspace:
  type: vhost
  setup:
    queues:
    - {name: orders.eu}
    - {name: orders.us}
    - {name: orders.apac}
    - {name: orders-archive}
    - {name: audit}
console:
  examples:
  - rabbitmqctl list_queues -p $VHOST name policy pid slave_pids synchronised_slave_pids
  - rabbitmqctl list_policies -p $VHOST
checks:
- id: policy
  type: policy
  title: "A policy mirrors `orders.eu`, `orders.us` and `orders.apac` to exactly two nodes, with automatic sync"
  where: {definition: {ha-mode: exactly, ha-params: 2, ha-sync-mode: automatic}}
  applies_to: [orders.eu, orders.us, orders.apac]
  hint: "`ha-mode` `exactly` with `ha-params` 2 means one leader and one mirror."
- id: untouched
  type: policy
  title: "`audit` and `orders-archive` are not mirrored"
  where: {definition: {ha-mode: exactly}}
  not_applies_to: [audit, orders-archive]
  hint: "A policy pattern is an unanchored regular expression: `orders` also matches `orders-archive`. Anchor it and include the dot: `^orders\\.`"
- id: mirrored
  type: queue
  title: Each order queue has one synchronised mirror
  where: {name: "~^orders\\.", mirror_count: 1, synced_mirror_count: 1}
  count: {min: 3}
  hint: The policy takes effect within a second or two. If it applies but there's no mirror, check `ha-params` is the number 2, not the string "2".
hints:
- "`rabbitmqctl set_policy -p $VHOST --apply-to queues <name> <pattern> <json>`"
- "The definition: `{\"ha-mode\":\"exactly\",\"ha-params\":2,\"ha-sync-mode\":\"automatic\"}`"
- "`rabbitmqctl set_policy -p $VHOST --apply-to queues ha-orders '^orders\\.' '{\"ha-mode\":\"exactly\",\"ha-params\":2,\"ha-sync-mode\":\"automatic\"}'`"
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_mirror_queue_mode_exactly.beam"
- "target/plugins/rabbit-3.13.7/ebin/rabbit_policy.beam"
- "cmd:rabbitmqctl set_policy"
---

In 3.x, a classic queue can be **mirrored**: a *leader* on one node (the
docs and the CLI still say *master*) and one or more *mirrors* (*slaves*)
on others. Every operation goes through the leader, which replicates it to
the mirrors. If the leader's node fails, the oldest synchronised mirror is
promoted.

Mirroring is configured only by **policy**, never by queue arguments:

| Key | Values | Meaning |
|---|---|---|
| `ha-mode` | `exactly`, `all`, `nodes` | how many copies, or which nodes |
| `ha-params` | a number (for `exactly`) or a node list (for `nodes`) | `exactly` counts the leader: 2 means leader + 1 mirror |
| `ha-sync-mode` | `manual` (default), `automatic` | does a new mirror copy the existing messages? |
| `ha-promote-on-shutdown`, `ha-promote-on-failure` | `when-synced`, `always` | may an unsynchronised mirror be promoted? |

`exactly 2` is the usual choice on a 3-node cluster: every queue survives one
node failure, and each message is copied once, not twice (`all` on three
nodes copies it twice for no extra safety against one failure).

## Try it

Your vhost has five queues. Mirror the three regional order queues to
exactly two nodes with automatic synchronisation. `orders-archive` and
`audit` must stay unmirrored.

> [!NOTE]
> Classic queue mirroring is deprecated in 3.x and **removed in 4.0**; the
> replacement is quorum queues (Operations track). Your team's cluster runs
> on it today, so this is how its queues are protected now.
