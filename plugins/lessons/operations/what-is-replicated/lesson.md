---
title: What the cluster shares
summary: Which things exist on every node, and which live on exactly one.
kind: quiz
minutes: 5
sources:
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#mnesia_table_loading_retry_timeout"
- "cmd:rabbitmqctl cluster_status"
concepts: [cluster-metadata]
assumes: [A queue lives on one node, Joining and leaving a cluster]
quiz:
  questions:
  - id: metadata
    prompt: Someone runs `rabbitmqctl add_user reports s3cret` on rmq2. Where can `reports` log in?
    options:
    - {id: all, label: "On every node: users, vhosts, permissions, exchanges, bindings, policies and queue definitions are cluster metadata, stored on every node"}
    - {id: rmq2, label: Only on rmq2, until the change is copied}
    - {id: disk, label: On the disk nodes only}
    answer: all
    explanation: Metadata changes are transactions applied on every running node (Mnesia in 3.x). A user added anywhere exists everywhere.
  - id: messages
    prompt: A durable classic queue `invoices` on rmq3 (no mirroring policy) holds 10,000 persistent messages. Where are they stored?
    options:
    - {id: home, label: "Only on rmq3's disk"}
    - {id: all, label: On every node's disk}
    - {id: two, label: On rmq3 and one other node}
    answer: home
    explanation: Messages are not metadata. Without mirroring (or a quorum queue), a queue's messages live on its home node and nowhere else.
  - id: down-node-delete
    prompt: "rmq3 is down. Someone deletes the exchange `orders` from rmq1. What happens when rmq3 comes back?"
    options:
    - {id: sync, label: "rmq3 syncs metadata from the running nodes on boot; `orders` is gone there too"}
    - {id: conflict, label: "rmq3 still has `orders`, and the cluster now disagrees"}
    - {id: refuse, label: rmq3 refuses to start until someone resolves it}
    answer: sync
    explanation: >-
      A restarting node loads metadata from the nodes that kept running
      (it waits for them, up to `mnesia_table_loading_retry_timeout` ×
      retries). That's why you should start the **last node that stopped**
      first after a full-cluster shutdown: it has the newest metadata.
  - id: last-stopped
    prompt: You stopped all three nodes for maintenance in the order rmq1, rmq2, rmq3. You start rmq1 first and it waits, then fails to boot after a few minutes. Why?
    options:
    - {id: last, label: "rmq1 stopped first, so it waits for a peer with newer metadata (rmq2 or rmq3) to come up; start rmq3 (the last to stop) first, or start them all together"}
    - {id: cookie, label: The Erlang cookie changed during maintenance}
    - {id: disk, label: rmq1's disk is full}
    answer: last
    explanation: "Starting all nodes at about the same time works too. Forcing a node up alone (`rabbitmqctl force_boot`) is the last resort: it may discard newer metadata."
  - id: mgmt
    prompt: "The management UI on rmq1 shows message rates for a queue on rmq3. Where do those numbers come from?"
    options:
    - {id: agg, label: "Each node collects stats for its own objects; the UI node asks the others and aggregates the answers"}
    - {id: central, label: A central statistics database on the first node of the cluster}
    - {id: replicated, label: Stats are replicated to every node like metadata}
    answer: agg
    explanation: "Since 3.6.7 stats are kept on the node that owns the object and queried on demand. A node that is slow or partitioned makes the UI slow or incomplete, not the queue."
---

A cluster shares some things everywhere and keeps others on one node. Get
this straight and most "why did that happen?" questions answer themselves.

| Shared by every node (metadata) | On one node (unless replicated) |
|---|---|
| vhosts, users, permissions | a classic queue's process and messages |
| exchanges, bindings | connections and channels (on the node the client connected to) |
| queue *definitions* (name, arguments, home node) | management statistics for local objects |
| policies, runtime parameters (shovels, federation) | the node's own config files and logs |

In 3.13, metadata lives in **Mnesia**, a replicated database inside the
Erlang runtime, on every node. (4.x can move it to **Khepri**, a
Raft-based store.) Messages are only replicated if you ask:
classic mirroring by policy in 3.x, or quorum queues.

Config files are **not** shared: each VM has its own `rabbitmq.conf`,
`advanced.config` and `enabled_plugins`. Keeping them identical is your
configuration management's job, not RabbitMQ's.

Answer the questions. Use the console on the lab cluster if you want to try
something (`rabbitmqctl cluster_status`).
