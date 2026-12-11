---
title: Forming a cluster
summary: Three standalone nodes, one cluster. Join them by hand, the way a VM rollout does.
kind: task
minutes: 10
concepts: [clustering, cluster-metadata, erlang-cookie]
assumes: [A queue lives on one node]
workspace:
  type: sandbox
  sandbox: {nodes: 3, cluster: false}
console:
  nodes: [sbx1, sbx2, sbx3]
  examples:
  - rabbitmqctl cluster_status
  - rabbitmqctl stop_app
  - rabbitmqctl reset
  - rabbitmqctl join_cluster rabbit@sbx1
  - rabbitmqctl start_app
checks:
- id: looked
  type: console
  title: You looked at a node's cluster status first
  regex: "cluster_status"
  before: join_cluster
  hint: "`rabbitmqctl cluster_status` on any node shows what it thinks the cluster is."
- id: three
  type: node
  title: Every node sees a cluster of three
  where: {member_count: 3}
  hint: On sbx2 and sbx3, run `stop_app`, `reset`, `join_cluster rabbit@sbx1`, `start_app`.
- id: running
  type: node
  title: All three nodes are running
  where: {running: true}
  members: {min: 3}
  hint: A node that has joined but not been started again shows as a member but not running. Run `rabbitmqctl start_app` on it.
hints:
- "Pick the node with the console's node selector, or put `@sbx2` in front of a command."
- "`join_cluster` refuses to run while the app is running: `stop_app` first. `reset` wipes the node's own data so it can take the cluster's."
- "On sbx2, then on sbx3: `rabbitmqctl stop_app`, `rabbitmqctl reset`, `rabbitmqctl join_cluster rabbit@sbx1`, `rabbitmqctl start_app`."
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_peer_discovery_classic_config.beam"
- "cmd:rabbitmqctl join_cluster"
---

A RabbitMQ **cluster** is a group of nodes that share metadata: users,
vhosts, exchanges, bindings, policies and queue definitions. (Messages are
not shared: each classic queue lives on one node, as you saw.) Nodes talk
over Erlang distribution, and they only accept each other if they share the
same **Erlang cookie**, a secret in `/var/lib/rabbitmq/.erlang.cookie`.

On VMs, clusters are usually formed one of two ways:

- **Peer discovery** in `rabbitmq.conf` (`classic_config` with a fixed node
  list, DNS, AWS, Consul, etcd...): nodes find each other at first boot.
- **By hand** (or by Ansible/Chef doing the same): boot each node alone, then
  join it to an existing member.

Joining by hand is four commands on the joining node:

```sh
rabbitmqctl stop_app          # stop RabbitMQ, keep the Erlang VM running
rabbitmqctl reset             # forget this node's own data
rabbitmqctl join_cluster rabbit@sbx1
rabbitmqctl start_app
```

`reset` matters: a node that joins takes the cluster's metadata and throws
away its own. Never join a node that holds messages you need.

## Try it

You have three **standalone** sandbox nodes, `sbx1`, `sbx2` and `sbx3`, with
the same cookie. Look at what each one thinks first, then make them one
cluster of three. The sandbox is yours: break it and press **Reset** to get
fresh nodes.
