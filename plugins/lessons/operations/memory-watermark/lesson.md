---
title: The memory watermark on a VM
summary: Set the memory high watermark so the node blocks publishers before the OS kills it.
kind: config
minutes: 8
concepts: [memory-watermark, flow-control]
assumes: [The cluster]
sandbox:
  image: rabbitmq:3.13-management
checks:
- id: boots
  type: exit
  title: The node boots with your configuration
  code: 0
  hint: Read the node's last log lines in the output. A typo in a key name stops the node at boot.
- id: limit
  type: node
  title: The memory alarm fires at 384 MiB (within 5%)
  where:
    vm_memory_high_watermark_limit: {gte: 382520524, lte: 422785843}
  hint: >-
    This VM has 768 MiB, but the node reads the host's RAM. Tell it how much
    memory it really has (`total_memory_available_override_value`) and use a
    relative watermark of 0.5.
- id: no-paging-early
  type: node
  title: The watermark is set as a fraction, not an absolute number
  where:
    vm_memory_high_watermark_setting.relative: {gte: 0.5, lte: 0.5}
  hint: >-
    An absolute watermark is easy to forget when the VM is resized. Prefer
    `vm_memory_high_watermark.relative = 0.5` with the real memory size.
hints:
- "`rabbitmq-diagnostics status` shows `vm_memory_high_watermark_limit`: the byte count at which the alarm fires."
- "`total_memory_available_override_value = 768MB` tells the node how much memory it may assume."
- "Add `vm_memory_high_watermark.relative = 0.5` and the limit becomes 384 MiB."
sources:
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#vm_memory_high_watermark.relative"
- "metric:rabbitmq_resident_memory_limit_bytes"
- "deploy/rabbitmq/rabbitmq.conf"
---

When a node's memory use crosses the **high watermark**, it raises a memory
**alarm** and **blocks every publishing connection in the cluster** until
memory drops again. Consumers keep working, so the backlog drains and the
alarm clears. That is RabbitMQ protecting itself. If the watermark is set too
high, the kernel's OOM killer gets there first and the node dies with every
message still in memory.

The watermark is a fraction of the memory the node *thinks* it has:

```ini
vm_memory_high_watermark.relative = 0.6   # the 3.13 default is 0.4
```

On a VM, the node normally reads the VM's RAM correctly. It gets it wrong
when the VM sits in a cgroup or container smaller than the machine (common
with some VM-image tooling and on Kubernetes), or when other processes share
the VM. Then the node computes a limit that the OS will never let it reach.

## Try it

The sandbox node runs with **768 MiB** of memory, but on this machine it will
read the host's RAM (several GB). Write a `rabbitmq.conf` so that the alarm
fires at **384 MiB**, half the real memory, with the watermark given as a
fraction. **Run** boots a fresh node with your file and reads
`rabbitmq-diagnostics status` from it.

> [!NOTE]
> Leave headroom on purpose. Garbage collection can briefly double a
> process's memory, and the OS needs page cache for the message store. 0.4 to
> 0.6 of real RAM is the usual range; 4.0 raised the default to 0.6.
