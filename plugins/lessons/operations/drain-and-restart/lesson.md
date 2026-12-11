---
title: Draining a node for maintenance
summary: Before you restart a node, make sure no queue depends on it alone, move its clients away, restart, and bring it back.
kind: task
minutes: 15
sources:
- "cmd:rabbitmq-diagnostics check_if_node_is_mirror_sync_critical"
- "cmd:rabbitmq-upgrade drain"
- "cmd:rabbitmq-upgrade revive"
- "cmd:rabbitmqctl sync_queue"
concepts: [maintenance-mode, mirror-sync, rolling-restart]
assumes: [Health checks that tell the truth, Unsynchronised mirrors]
workspace:
  type: sandbox
  sandbox:
    nodes: 3
    cluster: true
    after_boot:
    - "sbx2 rabbitmqadmin declare queue name=orders durable=true"
    - "sbx2 rabbitmqadmin publish routing_key=orders payload=order-1 properties='{\"delivery_mode\":2}'"
    - "sbx2 rabbitmqadmin publish routing_key=orders payload=order-2 properties='{\"delivery_mode\":2}'"
    - "sbx1 rabbitmqctl set_policy --apply-to queues ha-two '^orders$' '{\"ha-mode\":\"exactly\",\"ha-params\":2,\"ha-sync-mode\":\"manual\"}'"
console:
  nodes: [sbx1, sbx2, sbx3]
  timeout: 90
  examples:
  - rabbitmq-diagnostics check_if_node_is_mirror_sync_critical
  - rabbitmqctl list_queues name pid slave_pids synchronised_slave_pids messages
  - rabbitmqctl sync_queue orders
  - rabbitmq-upgrade drain
  - lab restart sbx2
checks:
- id: safe
  type: console
  title: sbx2 passed the mirror-sync-critical check before you restarted it
  regex: "check_if_node_is_mirror_sync_critical"
  before: "lab (restart|stop|kill) sbx2"
  hint: >-
    Run `rabbitmq-diagnostics check_if_node_is_mirror_sync_critical` on
    sbx2. It fails while a queue led by sbx2 has no synchronised mirror,
    which means restarting sbx2 would lose that queue's messages.
- id: drained
  type: console
  title: You drained sbx2 before restarting it
  regex: "rabbitmq-upgrade .*drain"
  before: "lab (restart|stop|kill) sbx2"
  hint: "`rabbitmq-upgrade drain` on sbx2 closes its client connections, moves its queue leaders elsewhere and stops it accepting new clients."
- id: restarted
  type: console
  title: sbx2 was restarted
  regex: "lab (restart|stop) sbx2"
- id: not-drained
  type: node
  node: sbx2
  title: sbx2 is back in service (not in maintenance mode)
  where: {"maintenance.rabbit@sbx2": not under maintenance}
  hint: "If you drained sbx2 and didn't restart it, `rabbitmq-upgrade revive` on sbx2 puts it back in service."
- id: resynced
  type: console
  title: You synced `orders` again after the restart
  regex: "sync_queue orders"
  count: {min: 2}
  hint: >-
    After the restart, `orders` has a new mirror, and with manual sync it's
    empty again. Before the next node, `rabbitmqctl list_queues name pid
    slave_pids synchronised_slave_pids` and `rabbitmqctl sync_queue orders`.
- id: cluster
  type: node
  title: All three nodes are running in one cluster
  where: {running: true, member_count: 3}
  members: {min: 3}
hints:
- "On sbx2: `rabbitmq-diagnostics check_if_node_is_mirror_sync_critical`. Then `rabbitmqctl list_queues name pid slave_pids synchronised_slave_pids` shows why."
- "`ha-sync-mode` is `manual`, so the new mirror never copies the existing messages. `rabbitmqctl sync_queue orders` does it now (it blocks the queue while it syncs). Check again."
- "On sbx2: `rabbitmq-upgrade drain`, then `lab restart sbx2`. Once it's back, look at `orders` again: where's the leader now, and is its mirror synchronised?"
---

Restarting a node (to patch the OS, change config, upgrade) is routine.
Doing it without losing messages or dropping traffic takes three steps.

**1. Is it safe?** With classic mirrored queues, a queue survives its
leader's restart only if a **synchronised** mirror can take over. A
mirror that joined later and never synced doesn't have the old
messages; promoting it loses them (or, with the default
`ha-promote-on-shutdown: when-synced`, the queue just stops until the
leader returns).

```
$ rabbitmq-diagnostics check_if_node_is_mirror_sync_critical
Error:
There are classic mirrored queues without online synchronised mirrors
(queues that would potentially lose data if the target node is shut down)
```

The quorum queue version is `check_if_node_is_quorum_critical`.

**2. Drain it.** `rabbitmq-upgrade drain` puts the node in
**maintenance mode**: it stops accepting client connections, closes the
ones it has (clients reconnect to the other nodes), and hands its queue
leaders (mirrored classic, quorum, stream) to other nodes. Your load
balancer sees the listener go away. `cluster_status` shows the node as
`marked for maintenance`.

**3. Restart, then check again.** In 3.13 a node **clears its own
maintenance flag when it boots**, so it serves clients again as soon as
it's up. (If you drain and then decide not to restart,
`rabbitmq-upgrade revive` undoes the drain.) The node that comes back
holds no queue leaders, and the mirrors it now hosts start empty: with
`ha-sync-mode: manual` they stay unsynchronised until you sync them.

```
$ rabbitmq-diagnostics check_if_node_is_mirror_sync_critical   # on the node
$ rabbitmq-upgrade drain                                       # on the node
$ systemctl restart rabbitmq-server
$ rabbitmq-diagnostics check_running && rabbitmq-diagnostics check_local_alarms
$ rabbitmqctl list_queues name pid slave_pids synchronised_slave_pids
```

Do one node at a time, and wait for mirrors to sync (or quorum queue
members to catch up) before the next.

## Try it

This 3-node 3.13 cluster has a mirrored queue `orders` (2 messages)
whose leader is on **sbx2**. Restart sbx2 without losing those messages,
leave the cluster fully back in service, and make sure the next node
could be restarted safely too.
