---
title: Definitions backup and restore
summary: Export the topology, survive someone deleting part of it, and import it back.
kind: task
minutes: 10
sources:
- "cmd:rabbitmqadmin export"
- "cmd:rabbitmqctl export_definitions"
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#definitions.import_backend"
concepts: [definitions]
assumes: [Finding things with the CLI]
workspace:
  type: vhost
  setup:
    exchanges:
    - {name: orders, type: topic}
    queues:
    - {name: billing}
    - {name: shipping}
    bindings:
    - {source: orders, destination: billing, routing_key: "order.*"}
    - {source: orders, destination: shipping, routing_key: order.paid}
    policies:
    - {name: orders-cap, pattern: "^(billing|shipping)$", definition: {max-length: 100000}, apply_to: queues}
    publish:
    - {routing_key: billing, count: 50, body: "invoice"}
console:
  nodes: [rmq1]
  examples:
  - rabbitmqadmin -V $VHOST export /tmp/defs.json
  - rabbitmqadmin -V $VHOST import /tmp/defs.json
  - rabbitmqctl list_bindings -p $VHOST
checks:
- id: backup-first
  type: console
  title: You exported the definitions before anything was deleted
  regex: "rabbitmqadmin .*export"
  before: "delete exchange|clear_policy"
  hint: "`rabbitmqadmin -V $VHOST export /tmp/defs.json` writes this vhost's topology to a file on rmq1."
- id: accident
  type: console
  title: The cleanup script ran (exchange `orders` and policy `orders-cap` deleted)
  regex: "delete exchange name=orders"
  hint: "After the backup, run the two \"cleanup\" lines from the task: `rabbitmqadmin -V $VHOST delete exchange name=orders` and `rabbitmqctl clear_policy -p $VHOST orders-cap`."
- id: policy-gone
  type: console
  title: The policy was cleared too
  regex: "clear_policy .*orders-cap"
- id: exchange
  type: exchange
  title: "`orders` is back as a topic exchange"
  where: {name: orders, type: topic, durable: true}
  hint: "`rabbitmqadmin -V $VHOST import /tmp/defs.json` recreates everything in the file that's missing."
- id: billing-binding
  type: binding
  title: "`billing` is bound to `orders` with `order.*` again"
  where: {source: orders, destination: billing, routing_key: "order.*"}
- id: shipping-binding
  type: binding
  title: "`shipping` is bound to `orders` with `order.paid` again"
  where: {source: orders, destination: shipping, routing_key: order.paid}
- id: policy
  type: policy
  title: "The `orders-cap` policy is back"
  where: {name: orders-cap, definition: {max-length: 100000}}
- id: messages-kept
  type: queue
  title: "`billing` still holds its 50 messages"
  where: {name: billing, messages: 50}
  hint: Importing definitions doesn't touch queues that already exist, or their messages.
hints:
- "Export first: `rabbitmqadmin -V $VHOST export /tmp/defs.json`. Look at it: `rabbitmqctl` can't cat files, but the import will tell you what it read."
- "Deleting an exchange deletes its bindings too. `rabbitmqctl list_bindings -p $VHOST` shows only the default-exchange bindings after the cleanup."
- "`rabbitmqadmin -V $VHOST import /tmp/defs.json`. It only adds or updates; it never deletes anything."
---

Everything except messages (vhosts, users, permissions, exchanges,
queues, bindings, policies, parameters) is **definitions**: the
topology. You can export it as one JSON file and import it into the same
or another cluster. It's the cheapest backup you'll ever take and the
first thing you'll want after someone runs the wrong command.

| Command | Scope |
|---|---|
| `rabbitmqctl export_definitions /path/defs.json` | the whole cluster (every vhost, users, permissions) |
| `rabbitmqadmin export defs.json` | the whole cluster, through the HTTP API |
| `rabbitmqadmin -V orders export defs.json` | one vhost: exchanges, queues, bindings, policies, parameters |
| `rabbitmqadmin -V orders import defs.json` | add/update into that vhost |
| `rabbitmqctl import_definitions /path/defs.json` | add/update cluster-wide |

What to know before you rely on it:

- **No messages.** Definitions recreate an empty queue. Messages need
  replication (mirrors, quorum queues) or a shovel, not a backup file.
- **Import adds and updates, never deletes.** Things that exist and
  aren't in the file stay. Things that exist and match stay untouched,
  messages included.
- **Users come with password hashes.** A full export is a credentials
  file; store it like one.
- **Nodes can load a file at boot** with `definitions.local.path` in
  `rabbitmq.conf`. Handy for rebuilding a cluster from scratch; a trap
  if the file is stale and someone restarts a node.

Take a nightly `rabbitmqctl export_definitions` on one node and keep a
few days of them. It costs nothing.

## Try it

Your vhost has a topic exchange `orders` routing to `billing` and
`shipping`, and a policy `orders-cap`. A colleague is about to run a
"cleanup" that deletes things it shouldn't.

1. Take a backup of your vhost's definitions to `/tmp/defs.json` on rmq1.
2. Run the cleanup:
   ```
   rabbitmqadmin -V $VHOST delete exchange name=orders
   rabbitmqctl clear_policy -p $VHOST orders-cap
   ```
3. Restore what it deleted.
