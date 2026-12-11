---
title: Reading the node logs
summary: Real lines from this lab's nodes. What each one means, and which one should wake you up.
kind: quiz
minutes: 8
concepts: [node-logs, investigation]
assumes: [Mirroring with a policy, Resource alarms]
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_reader.beam"
- "target/plugins/rabbit-3.13.7/ebin/rabbit_mirror_queue_misc.beam"
- "target/plugins/rabbit-3.13.7/ebin/rabbit_alarm.beam"
- "target/plugins/rabbit-3.13.7/ebin/rabbit_channel.beam"
quiz:
  questions:
  - id: unexpected
    prompt: |
      This is the most common warning in this lab's logs:

      ```
      [warning] <0.81253.0> client unexpectedly closed TCP connection
      ```

      What happened?
    options:
    - {id: noclose, label: "The client went away without sending `connection.close`: the process exited, crashed, or a load balancer or firewall cut the socket"}
    - {id: broker, label: The broker closed the connection because of an error}
    - {id: heartbeat, label: The broker missed the client's heartbeats}
    answer: noclose
    explanation: "A short script that exits without closing its connection causes this. One now and then is noise. Hundreds a minute means a client is churning connections, or something on the network is cutting them."
  - id: timeout
    prompt: |
      ```
      [warning] <0.80312.0> Consumer 'ctag1.873d...' on channel 1 and queue 'reports'
      in vhost 'run-b51beef2c6' has timed out waiting for a consumer acknowledgement
      of a delivery with delivery tag = 4. Timeout used: 3000 ms.
      ```

      What does the broker do next?
    options:
    - {id: close, label: "Closes the consumer's channel with `PRECONDITION_FAILED`; its unacknowledged messages go back to the queue and are redelivered, possibly to another consumer"}
    - {id: drop, label: Drops message 4 and carries on}
    - {id: dlx, label: Dead-letters message 4}
    answer: close
    explanation: "The consumer probably finished its work anyway, so the redelivery gets processed twice. The default timeout is 30 minutes. A handler that can run longer needs a higher timeout, or should ack early and track the work itself."
  - id: stopped
    prompt: |
      Twenty of these appeared within a minute, from billing's workers:

      ```
      [error] <0.7701.0> operation basic.consume caused a channel exception not_found:
      queue 'billing' in vhost 'pipeline' process is stopped by supervisor
      ```

      What's going on?
    options:
    - {id: down, label: "The queue still exists in the metadata, but its process isn't running: its node is down or restarting and it has no mirror to take over. Consumers retry and fail until it comes back"}
    - {id: deleted, label: Someone deleted the queue}
    - {id: perm, label: "Billing lacks `read` permission on the queue"}
    answer: down
    explanation: "This is an unmirrored classic queue whose home node went away. Whatever was in it is unavailable until that node is back, and lost if the node's disk is lost. `lost-after-patch` in the incidents pack is this line, in production."
  - id: promote
    prompt: |
      After `rmq1` stopped, `rmq3` logged:

      ```
      [info] <0.4123.0> Mirrored queue 'orders.6' in vhost 'ws-b65297c2':
      Promoting mirror <rabbit@rmq3.1797014980.46581.0> to leader
      ```

      What should you check next?
    options:
    - {id: synced, label: "Whether that mirror was synchronised when it was promoted. If it wasn't, messages that only the old leader held are gone. Then check that a new mirror is added and synchronised, or the queue runs with one copy"}
    - {id: nothing, label: Nothing. Promotion means no data was lost}
    - {id: restart, label: "Restart `rmq3` so the old leader can take over again"}
    answer: synced
    explanation: "`ha-promote-on-failure` and `ha-promote-on-shutdown` decide whether an unsynchronised mirror may be promoted. Look for `Adding mirror on node ...` and `Synchronising:` lines afterwards."
  - id: watermark
    prompt: |
      Every node logs this at boot:

      ```
      [info] <0.248.0> Memory high watermark set to 9652 MiB (10121215180 bytes)
      of 16087 MiB (16868691968 bytes) total
      ```

      The VM it runs on has 2 GiB of RAM, but it shares a host with 16 GiB. What's wrong?
    options:
    - {id: host, label: "The node read the host's RAM, not its own limit, so the watermark is far above what it can actually use. It will be OOM-killed before any memory alarm blocks publishers. Set `total_memory_available_override_value`, or use an absolute watermark"}
    - {id: fine, label: Nothing. The watermark is a relative fraction and adjusts itself}
    - {id: low, label: The watermark is too low and will block publishers early}
    answer: host
    explanation: "This lab's nodes logged exactly this line before `total_memory_available_override_value = 1GB` was added to `rabbitmq.conf`. Containers and some hypervisors give exactly this result. Check the line on every node you look after."
  - id: alarm
    prompt: |
      ```
      [warning] <0.300.0> memory resource limit alarm set on node rabbit@rmq2.
      ...
      [warning] <0.300.0> memory resource limit alarm cleared across the cluster
      ```

      Between those two lines, what did publishers see?
    options:
    - {id: blocked, label: "Every publishing connection, on every node, was blocked (`connection.blocked`) and their publishes stalled. Consumers kept running"}
    - {id: rmq2, label: Only publishers connected to rmq2 were blocked}
    - {id: errors, label: Publishes failed with an error}
    answer: blocked
    explanation: "A resource alarm on any node blocks publishers across the whole cluster. This is the `publishers-hang` incident. The `connection_blocked` metric shows it from the client side."
  - id: worry
    prompt: Which of these lines should page someone at 3 a.m.?
    options:
    - {id: stopped, label: "`queue 'billing' in vhost 'pipeline' process is stopped by supervisor`"}
    - {id: closed, label: "`client unexpectedly closed TCP connection`, once"}
    - {id: sync, label: "`Mirrored queue 'email' in vhost 'pipeline': Synchronising: 0 messages to synchronise`"}
    - {id: deprecated, label: "`Deprecated features: management_metrics_collection`"}
    answer: stopped
    explanation: "A queue that can't run means consumers can't consume and publishes routed to it are lost (or nacked, with confirms). The others are routine or something to plan for. Alert on metrics where you can; the logs tell you why."
---

The metrics tell you **that** something changed. The node logs usually tell
you **why**. Every line in this quiz was copied from this lab's own nodes
while the other lessons ran. Only the timestamps were removed.

Each node writes its log to standard output in this lab (`docker logs
rabbitmq-lab-rmq1-1`). On a VM it goes to `/var/log/rabbitmq/rabbit@<host>.log`
by default. A line looks like this:

```
2026-12-11 19:31:23.097469+00:00 [error] <0.798986.0> Error on AMQP connection ...
```

- the **level**: `debug`, `info`, `warning`, `error`. `info` is the default
  and is useful: node up/down, mirror promotion and sync, alarms.
- the **Erlang process id** (`<0.798986.0>`): the connection, channel or
  queue process that logged it. Lines from one connection share the id.
- for connection lines, both **addresses**, the **vhost**, the **user**,
  and the **connection name** the client set (`pipeline-orders`). Name your
  connections: it's how a log line leads back to a service.

Things to know before you grep:

- **A node logs only what it saw.** A queue's promotion is logged on the
  node that took over. A client's disconnect is logged on the node the
  client was connected to. Search every node.
- **Connection-level errors** close the connection; **channel-level errors**
  (`Channel error on connection ... channel 1`) close only that channel. A
  client that doesn't handle channel closes looks "stuck".
- `rabbitmq-diagnostics log_tail -N 200` and `log_tail_stream` read a
  node's log through the CLI, without SSH to the log file.
