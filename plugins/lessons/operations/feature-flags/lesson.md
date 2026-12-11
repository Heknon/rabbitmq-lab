---
title: Feature flags
summary: An upgraded cluster runs new code but keeps old behaviour until you enable its feature flags. Find the disabled ones and enable them.
kind: task
minutes: 10
sources:
- "cmd:rabbitmqctl list_feature_flags"
- "cmd:rabbitmqctl enable_feature_flag all"
- "target/plugins/rabbit-3.13.7/ebin/rabbit_core_ff.beam"
concepts: [feature-flags, upgrade-path]
assumes: [Joining and leaving a cluster]
workspace:
  type: sandbox
  sandbox:
    nodes: 3
    cluster: true
    advanced: |
      [{rabbit, [{forced_feature_flags_on_init, []}]}].
console:
  nodes: [sbx1, sbx2, sbx3]
  examples:
  - rabbitmqctl list_feature_flags
  - rabbitmqctl list_feature_flags name state stability
  - rabbitmqctl enable_feature_flag all
checks:
- id: looked
  type: console
  title: You listed the flags before enabling any
  regex: "list_feature_flags"
  before: enable_feature_flag
  hint: "`rabbitmqctl list_feature_flags name state stability` shows each flag and whether it's enabled."
- id: all-enabled
  type: node
  title: Every stable feature flag is enabled on every node
  where: {feature_flags_disabled: [khepri_db]}
  hint: >-
    `rabbitmqctl enable_feature_flag all` enables every stable flag
    cluster-wide. `khepri_db` stays disabled: it's experimental in 3.13 and
    `all` skips it on purpose.
hints:
- "`rabbitmqctl list_feature_flags name state stability`: `stable` flags that show `disabled` are the ones this cluster still owes."
- "A flag is enabled cluster-wide in one step, from any node, and only when every node supports it."
- "`rabbitmqctl enable_feature_flag all`. Then list again: only `khepri_db` (experimental) should be left disabled."
---

When you upgrade RabbitMQ, the new version can run in a cluster with
nodes of the old version. To make that possible, anything that changes
how nodes talk to each other or store data sits behind a **feature
flag**. The new code ships with the flag **disabled**, and behaves like
the old version until someone enables it.

```
$ rabbitmqctl list_feature_flags name state stability
name                           state     stability
classic_mirrored_queue_version enabled   required
message_containers             disabled  stable
stream_filtering               disabled  stable
khepri_db                      disabled  experimental
...
```

| `stability` | Meaning |
|---|---|
| `required` | Always enabled; nodes refuse to start without it. |
| `stable` | Safe to enable once every node runs a version that has it. Can't be disabled again. |
| `experimental` | Not for production. `enable_feature_flag all` skips these. |

Why it matters on your cluster:

- **The next upgrade checks them.** A node only joins a cluster, or
  boots after an upgrade, if the flags it needs are enabled. 3.13
  requires every flag from 3.12 and earlier to be enabled; 4.x requires
  the 3.13 ones. Forgetting to enable flags after the last upgrade is a
  classic reason the next one fails.
- **Enabling is one-way.** Once enabled, you can't roll the node back to
  the older version. Enable after the whole cluster is upgraded and
  you're happy with it, not halfway through.

## Try it

This 3-node 3.13 cluster was upgraded from 3.12 some time ago, and
nobody enabled the new flags. List what's disabled, then enable every
stable flag.
