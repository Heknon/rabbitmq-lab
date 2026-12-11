---
title: A node that won't join
summary: A new VM fails to join the cluster with a vague error. Find out why and get it in.
kind: task
minutes: 10
sources:
- "cmd:rabbitmqctl join_cluster"
- "cmd:rabbitmq-diagnostics erlang_cookie_sources"
concepts: [clustering, erlang-cookie]
assumes: [Joining and leaving a cluster]
workspace:
  type: sandbox
  sandbox:
    nodes: 3
    cluster: false
    after_boot:
    - "sbx2 rabbitmqctl stop_app"
    - "sbx2 rabbitmqctl reset"
    - "sbx2 rabbitmqctl join_cluster rabbit@sbx1"
    - "sbx2 rabbitmqctl start_app"
    - "sbx3 rabbitmqctl eval \"erlang:set_cookie('rabbit@sbx1', 'vm-template-cookie'), erlang:set_cookie('rabbit@sbx2', 'vm-template-cookie').\""
console:
  nodes: [sbx1, sbx2, sbx3]
  examples:
  - rabbitmqctl cluster_status
  - rabbitmq-diagnostics check_port_connectivity
  - rabbitmq-diagnostics erlang_cookie_sources
  - lab restart sbx3
checks:
- id: tried
  type: console
  title: You saw the join fail before changing anything
  regex: "join_cluster"
  succeeded: false
  hint: "On sbx3: `rabbitmqctl stop_app`, then `rabbitmqctl join_cluster rabbit@sbx1`. Read the error."
- id: restarted
  type: console
  title: You restarted sbx3 so it picks up the right cookie
  regex: "lab (restart|stop|start) sbx3"
  hint: "A node reads its cookie when it starts. Here the lab keeps the right cookie file on every node, so `lab restart sbx3` is the same as fixing `/var/lib/rabbitmq/.erlang.cookie` and running `systemctl restart rabbitmq-server` on a VM."
- id: three
  type: node
  title: Every node sees a cluster of three
  where: {member_count: 3}
  hint: "After the restart: on sbx3 run `stop_app`, `reset`, `join_cluster rabbit@sbx1`, `start_app`."
- id: running
  type: node
  title: All three nodes are running
  where: {running: true}
  members: {min: 3}
  hint: "A node that joined but wasn't started shows as a member but not running: `rabbitmqctl start_app` on it."
hints:
- "`noconnection` when the CLI on the same machine works fine means the *nodes* can't authenticate to each other, or can't reach port 25672. `rabbitmq-diagnostics check_port_connectivity` rules out the network."
- "sbx3 was built from the old VM template, which baked in its own Erlang cookie. Nodes with different cookies refuse each other."
- "`lab restart sbx3`, then on sbx3: `rabbitmqctl stop_app`, `rabbitmqctl reset`, `rabbitmqctl join_cluster rabbit@sbx1`, `rabbitmqctl start_app`."
---

**#infra, 11:05**: *"new VM rmq-sbx3 won't join. `join_cluster` just says
`noconnection`. Network team says the firewall is open."*

Two RabbitMQ nodes cluster only if they can reach each other on the
**inter-node port** (25672 by default, plus epmd on 4369) **and** share the
same **Erlang cookie**. The cookie is a shared secret in
`/var/lib/rabbitmq/.erlang.cookie` (mode 400, owned by `rabbitmq`); the
node reads it once, at start-up. A node that presents the wrong cookie is
rejected, and the error the joining side sees is just a lost connection.

Typical causes on VMs:

- the VM image or config management created a fresh random cookie;
- the cookie was copied with a trailing newline or wrong permissions, so
  the node made its own;
- the CLI and the node use different cookie files (`rabbitmqctl` run as
  another user reads that user's `~/.erlang.cookie`).

The receiving node logs the truth: `Connection attempt from node
'rabbit@sbx3' rejected. Invalid challenge reply.`

## Try it

`sbx1` and `sbx2` already form a cluster. `sbx3` was built from the old VM
template. Try to join it to the cluster, work out why it fails, fix it and
finish the join.

> [!NOTE]
> `rabbitmq-diagnostics erlang_cookie_sources` shows which cookie file the
> **CLI** uses and whether it's readable: the first thing to run when
> `rabbitmqctl` itself can't reach the local node.
