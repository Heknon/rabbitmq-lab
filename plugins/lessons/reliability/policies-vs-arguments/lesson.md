---
title: Policies instead of arguments
summary: Move dead-lettering and length limits from queue arguments into a policy you can change later.
kind: task
minutes: 8
sources:
- "cmd:rabbitmqctl set_policy"
- "api:/api/policies/{vhost}"
concepts: [policies]
assumes: [Dead-letter exchanges]
workspace:
  type: vhost
  setup:
    exchanges:
    - {name: orders.dlx, type: fanout}
    queues:
    - {name: orders.billing}
    - {name: orders.shipping}
    - {name: orders.legacy, arguments: {x-max-length: 100}}
    - {name: audit}
    policies:
    - {name: old-limits, pattern: "^orders\\.", priority: 5, definition: {max-length: 1000}}
console:
  examples:
  - rabbitmqctl list_policies -p $VHOST
  - rabbitmqctl list_queues -p $VHOST name policy arguments
  - "rabbitmqctl set_policy -p $VHOST --priority 10 --apply-to queues NAME PATTERN '{\"key\": value}'"
checks:
- id: policy
  type: policy
  title: "A policy `orders-limits` sets the DLX, a length limit and `reject-publish` on every `orders.*` queue"
  where:
    name: orders-limits
    apply_to: queues
    definition: {dead-letter-exchange: orders.dlx, overflow: reject-publish, max-length: {gte: 1}}
  applies_to: [orders.billing, orders.shipping, orders.legacy]
  not_applies_to: [audit]
  hint: >-
    Policy keys have no `x-` prefix: `dead-letter-exchange`, `max-length`,
    `overflow`. Anchor the pattern (`^orders\.`) so `audit` isn't caught.
- id: effective
  type: queue
  title: "`orders.billing` really dead-letters to `orders.dlx`"
  where: {name: orders.billing, effective: {dead-letter-exchange: orders.dlx, overflow: reject-publish}}
  hint: "`effective_policy_definition` shows what applies. If it's still the old policy, yours has a lower priority."
- id: legacy-args
  type: queue
  title: "`orders.legacy` no longer carries its own `x-max-length` argument"
  where: {name: orders.legacy, durable: true, arguments_absent: [x-max-length]}
  hint: >-
    A queue argument wins over a policy for the same setting, and arguments
    can't be changed on an existing queue. Delete the queue and declare it
    again without arguments (`rabbitmqctl delete_queue -p $VHOST orders.legacy`,
    then `rabbitmqadmin -V $VHOST declare queue name=orders.legacy durable=true`).
hints:
- "Only one policy applies to a queue: of those whose pattern matches, the one with the highest priority. `old-limits` has priority 5."
- "`rabbitmqctl set_policy -p $VHOST --priority 10 --apply-to queues orders-limits \"^orders\\.\" '{\"dead-letter-exchange\":\"orders.dlx\",\"max-length\":50000,\"overflow\":\"reject-publish\"}'`"
- "Then fix `orders.legacy`: `rabbitmqctl delete_queue -p $VHOST orders.legacy` and `rabbitmqadmin -V $VHOST declare queue name=orders.legacy durable=true`."
---

Queue arguments (`x-dead-letter-exchange`, `x-max-length`, `x-message-ttl`)
are fixed when the queue is declared. To change one you delete the queue and
declare it again, and every client that declares it must agree, or it gets
`PRECONDITION_FAILED - inequivalent arg`. A **policy** sets the same things
from the outside, for every queue whose name matches a pattern, and you can
change it at any time without touching a client:

```bash
rabbitmqctl set_policy -p prod --priority 10 --apply-to queues \
  orders-limits "^orders\." '{"dead-letter-exchange":"orders.dlx","max-length":50000}'
```

Rules worth knowing before you rely on them:

- **One policy per queue.** If several match, the highest `priority` wins
  and the others are ignored entirely; their keys don't merge.
- **Arguments beat policies** for the same setting. A queue declared with
  `x-max-length: 100` keeps 100 whatever the policy says, and the management
  UI still shows the policy as applied.
- Policy keys drop the `x-` prefix: `dead-letter-exchange`, `max-length`,
  `message-ttl`, `overflow`, `expires`, and on 3.x `ha-mode`.
- Operators can also set **operator policies**, which cap a few limits
  (`max-length`, `message-ttl`, `expires`) on top of the user policy: the
  stricter value wins.

## Try it

Your vhost has three `orders.*` queues and an `audit` queue. An old policy,
`old-limits` (priority 5), sets only a length limit, and `orders.legacy` was
declared long ago with its own `x-max-length: 100`.

1. Add a policy `orders-limits` that gives every `orders.*` queue the
   dead-letter exchange `orders.dlx`, a length limit and
   `overflow: reject-publish`, and that actually wins over `old-limits`.
2. Get rid of `orders.legacy`'s argument, so the policy governs it.

**Check** reads every queue's effective policy and arguments.

> [!TIP]
> In production, give policies a priority scheme your team agrees on (for
> example 0 for defaults, 10 for per-application, 100 for emergency
> overrides), and keep them in a definitions file under version control.
