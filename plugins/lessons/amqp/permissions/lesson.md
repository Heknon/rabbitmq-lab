---
title: Vhosts and permissions
summary: Give an application user exactly the access it needs, and no more.
kind: task
minutes: 6
sources:
- "cmd:rabbitmqctl set_permissions"
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#default_vhost"
concepts: [vhosts-permissions]
assumes: [Your first message]
workspace:
  type: vhost
  setup:
    users:
    - {name: "$VHOST.app", password: app}
    exchanges:
    - {name: orders, type: topic}
    - {name: audit, type: fanout}
    queues:
    - {name: billing}
    bindings:
    - {source: orders, destination: billing, routing_key: "order.#"}
console:
  examples:
  - rabbitmqctl list_permissions -p $VHOST
  - rabbitmqctl list_user_permissions $VHOST.app
checks:
- id: publish
  type: access
  title: "`$VHOST.app` can publish to `orders`"
  user: "$VHOST.app"
  password: app
  actions:
  - {publish: orders, routing_key: order.created, expect: ok}
  hint: Publishing needs **write** permission on the exchange.
- id: no-declare
  type: access
  title: It cannot declare queues or exchanges
  user: "$VHOST.app"
  password: app
  actions:
  - {declare_queue: sneaky, expect: denied}
  - {declare_exchange: sneaky, expect: denied}
  hint: Declaring a queue or exchange needs **configure** permission on its name. Make the configure regex match nothing.
- id: no-audit
  type: access
  title: It cannot publish to `audit`
  user: "$VHOST.app"
  password: app
  actions:
  - {publish: audit, expect: denied}
  hint: The write regex is matched against the exchange name. `^orders$` matches `orders` and nothing else.
- id: read-billing
  type: access
  title: It can read from `billing`
  user: "$VHOST.app"
  password: app
  actions:
  - {consume: billing, expect: ok}
  hint: Consuming needs **read** permission on the queue.
hints:
- "`rabbitmqctl set_permissions -p $VHOST <user> <configure> <write> <read>` takes three regular expressions."
- "An empty string matches nothing: `\"\"` for configure."
- "`rabbitmqctl set_permissions -p $VHOST $VHOST.app \"\" \"^orders$\" \"^billing$\"`"
---

A **vhost** is a namespace: its own exchanges, queues, bindings, policies and
permissions. Nothing crosses vhosts. A user can connect to a vhost only if it
has permissions there, and those permissions are three **regular expressions**,
matched against resource names:

| Permission | Lets the user | Matched against |
|---|---|---|
| configure | declare and delete queues and exchanges | the queue or exchange being declared |
| write | publish to an exchange; bind a queue *to* an exchange | the exchange (and, for bind, the queue) |
| read | consume from a queue; bind *from* an exchange | the queue (and, for bind, the exchange) |

The regexes are unanchored unless you anchor them: `orders` also matches
`orders-archive`. An empty string matches nothing.

Applications rarely need configure. If deployment tooling declares the
topology, the app gets write on the exchanges it publishes to and read on the
queues it consumes from. A bug, or an attacker with the app's credentials,
then can't declare a queue that quietly copies every order.

## Try it

Your vhost already has the topology: `orders` (topic) bound to `billing`, and
an `audit` fanout exchange. There's a user `$VHOST.app` (password `app`) with
no permissions at all, so it can't even connect.

Give it permissions so that it can publish to `orders` and consume from
`billing`, and nothing else. **Check** tries each action as that user.

> [!NOTE]
> `set_permissions` takes effect for new channels. In production, rotate
> credentials and permissions per application, never share `guest` (which
> can only connect from localhost unless you change `loopback_users`, as this
> lab does).
