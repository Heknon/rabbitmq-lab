---
title: Health checks that tell the truth
summary: Two of three nodes are sick, and `ping` says all three are fine. Find the checks that notice.
kind: task
minutes: 12
sources:
- "target/sbin/rabbitmq-diagnostics"
- "cmd:rabbitmq-diagnostics check_local_alarms"
concepts: [health-checks, pause-minority, memory-alarm]
assumes: [Network partitions]
workspace:
  type: sandbox
  sandbox:
    nodes: 3
    config: |
      cluster_partition_handling = pause_minority
      net_ticktime = 10
    after_boot:
    - "sbx2 rabbitmqctl set_vm_memory_high_watermark absolute 50MB"
    - "lab disconnect sbx3"
console:
  nodes: [sbx1, sbx2, sbx3]
  examples:
  - rabbitmq-diagnostics ping
  - rabbitmq-diagnostics check_running
  - rabbitmq-diagnostics check_local_alarms
  - rabbitmq-diagnostics check_port_connectivity
checks:
- id: alarms-check
  type: console
  title: You ran a check that sees resource alarms
  regex: "check_local_alarms|check_alarms"
  succeeded: false
  hint: "`rabbitmq-diagnostics check_local_alarms` fails on a node with a memory or disk alarm."
- id: running-check
  type: console
  title: You ran a check that sees whether RabbitMQ itself is running
  regex: "check_running|is_running"
  succeeded: false
  hint: "`rabbitmq-diagnostics check_running` fails if the Erlang VM is up but the RabbitMQ application isn't, which is what a paused node looks like."
- id: no-alarms
  type: node
  title: No node has a resource alarm
  where: {alarms: []}
  hint: "sbx2's watermark was set to 50 MB, far below what any node uses. `rabbitmqctl set_vm_memory_high_watermark 0.4` on sbx2 puts it back."
- id: all-running
  type: node
  title: All three nodes are running RabbitMQ and see each other
  where: {running: true, member_count: 3}
  members: {min: 3}
  hint: "sbx3 lost its network and, under `pause_minority`, paused itself. Give it its network back (`lab connect sbx3`); it resumes on its own once it sees the majority."
hints:
- "Run `rabbitmq-diagnostics ping`, then `check_running`, then `check_local_alarms` on each node (switch nodes with the selector). Note which ones pass where."
- "sbx2: the alarm. sbx3: paused. `ping` passes on both, because it only asks whether the Erlang VM answers."
- "`rabbitmqctl set_vm_memory_high_watermark 0.4` on sbx2, then `lab connect sbx3`, and wait ~20 s."
---

**#infra, 02:40**: *"Load balancer health checks are green on all three
nodes, but publishers on two of them hang. What is the LB actually
checking?"*

The LB runs `rabbitmq-diagnostics ping`. That only proves the Erlang VM is
up and answering, which stays true for a node that is useless to clients.
RabbitMQ's health checks go from cheap to thorough:

| Command | Fails when |
|---|---|
| `rabbitmq-diagnostics ping` | the Erlang VM doesn't answer |
| `rabbitmq-diagnostics check_running` | the RabbitMQ application isn't running (e.g. paused by `pause_minority`, or `stop_app`) |
| `rabbitmq-diagnostics check_local_alarms` | this node has a memory or disk alarm |
| `rabbitmq-diagnostics check_port_connectivity` | a listener (AMQP, management...) doesn't accept connections |
| `rabbitmq-diagnostics check_virtual_hosts` | a vhost failed to start on this node |
| `rabbitmq-diagnostics check_if_node_is_mirror_sync_critical` | stopping this node would leave a mirrored queue without a synchronised copy (for maintenance, not LBs) |

Pick by what the check is for. An LB or a monitoring probe wants "can a
client do useful work here?": `check_running` plus `check_local_alarms`
(and `check_port_connectivity`). Don't use cluster-wide checks such as
`check_alarms` for an LB: one bad node would mark every node unhealthy and
take the whole cluster out of rotation.

## Try it

Your sandbox cluster has a problem on two of its three nodes. Find which
health checks pass and which fail on each node, then fix both nodes. Every
check here reads the nodes' real state.

> [!TIP]
> A health check that times out must count as a failure. A VM that's frozen
> (swap storm, hypervisor stall) doesn't return an error; it returns nothing.
