---
title: A rolling upgrade, 3.12 to 3.13
summary: Upgrade a cluster one node at a time without downtime, and enable the new feature flags only at the end.
kind: task
minutes: 20
sources:
- "cmd:rabbitmq-upgrade drain"
- "cmd:rabbitmqctl list_feature_flags"
- "cmd:rabbitmq-diagnostics check_if_node_is_mirror_sync_critical"
- "cmd:rabbitmqctl cluster_status"
concepts: [upgrade-path, feature-flags, maintenance-mode]
assumes: [Feature flags, Draining a node for maintenance]
workspace:
  type: sandbox
  sandbox:
    nodes: 3
    cluster: true
    images: [rabbitmq:3.13-management, rabbitmq:3.13-management, rabbitmq:3.12-management]
    advanced: |
      [{rabbit, [{forced_feature_flags_on_init, []}]}].
console:
  nodes: [sbx1, sbx2, sbx3]
  timeout: 90
  examples:
  - rabbitmqctl cluster_status
  - rabbitmqctl list_feature_flags name state stability
  - rabbitmq-diagnostics check_if_node_is_mirror_sync_critical
  - rabbitmq-upgrade drain
  - lab upgrade sbx3 rabbitmq:3.13-management
  - rabbitmqctl enable_feature_flag all
checks:
- id: looked
  type: console
  title: You checked versions and flags before changing anything
  regex: "cluster_status|server_version|list_feature_flags"
  before: "lab upgrade|enable_feature_flag|drain"
  hint: "`rabbitmqctl cluster_status` lists each node's RabbitMQ and Erlang version."
- id: drained
  type: console
  title: You drained sbx3 before upgrading it
  regex: "rabbitmq-upgrade .*drain"
  before: "lab upgrade sbx3"
  hint: "On sbx3: `rabbitmq-diagnostics check_if_node_is_mirror_sync_critical`, then `rabbitmq-upgrade drain`."
- id: flags-last
  type: console
  title: You enabled the new feature flags only after every node ran 3.13
  regex: "lab upgrade sbx3"
  before: "enable_feature_flag"
  hint: Enabling flags is one-way and only possible once every node supports them. Upgrade every node first.
- id: versions
  type: node
  title: Every node runs 3.13
  where: {version: "~^3\\.13\\."}
  hint: "`lab upgrade sbx3 rabbitmq:3.13-management` replaces sbx3's binaries and keeps its data directory, like a package upgrade on a VM."
- id: flags
  type: node
  title: Every stable feature flag is enabled
  where: {feature_flags_disabled: [khepri_db]}
  hint: "Once all nodes are on 3.13: `rabbitmqctl enable_feature_flag all`."
- id: cluster
  type: node
  title: All three nodes are running in one cluster
  where: {running: true, member_count: 3}
  members: {min: 3}
hints:
- "`rabbitmqctl cluster_status`: sbx1 and sbx2 are already on 3.13, sbx3 is still 3.12. `list_feature_flags name state` shows the 3.13 flags as `unavailable`: the cluster runs at 3.12 level while it's mixed."
- "On sbx3: check it's safe (`check_if_node_is_mirror_sync_critical`), `rabbitmq-upgrade drain`, then `lab upgrade sbx3 rabbitmq:3.13-management`. The upgraded node boots out of maintenance mode."
- "When `cluster_status` shows three 3.13 nodes: `rabbitmqctl enable_feature_flag all`."
---

A **rolling upgrade** replaces one node at a time while the others keep
serving. RabbitMQ supports it between adjacent minor versions (3.12 →
3.13) and from the last 3.13 to 4.x. It is not supported across several
minors at once: 3.11 → 3.13 means going through 3.12.

While the cluster is mixed, the new nodes behave like the old version:
the new version's **feature flags** stay disabled until you enable them,
and you can only enable them once every node has the new version. In a
mixed cluster `list_feature_flags` shows them as `unavailable`, and
`rabbitmqctl enable_feature_flag all` fails with an error.

The per-node routine is the one from the previous lesson, with the
package upgrade in the middle:

```
# on each node, one at a time
rabbitmq-diagnostics check_if_node_is_mirror_sync_critical   # (or _quorum_critical)
rabbitmq-upgrade drain
apt-get install rabbitmq-server=3.13.7-1                      # or yum, or a new VM image
systemctl restart rabbitmq-server                             # if the package didn't
rabbitmq-diagnostics check_running && rabbitmq-diagnostics check_local_alarms
# wait for mirrors to sync, then the next node

# once every node is on 3.13
rabbitmqctl enable_feature_flag all
```

Before you start on a production cluster:

- **Every flag from the old version must be enabled.** 3.13 refuses to
  boot a node whose cluster still has 3.12-era flags disabled.
- **Erlang has to suit both versions.** Upgrade Erlang to a release both
  the old and the new RabbitMQ support, as its own rolling step, first.
- **Take a definitions export.** It's your rollback for the topology.
- **Upgrade the node with the fewest queue leaders last** or drain them
  all first; every drain moves leaders onto nodes you still have to
  upgrade.

## Try it

This cluster is halfway through: sbx1 and sbx2 run 3.13, sbx3 still runs
3.12. Finish the upgrade without taking the cluster down, and leave it
running at full 3.13 level.
