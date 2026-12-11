---
title: Benchmarking with PerfTest
summary: Measure what your cluster can do with RabbitMQ's own load generator, with the parameters that matter.
kind: task
minutes: 10
concepts: [perf-test]
assumes: []
sources:
- "cmd:docker run pivotalrabbitmq/perf-test"
workspace:
  type: vhost
console:
  examples:
  - perf-test -x 1 -y 1 -z 15
  - perf-test --help
checks:
- id: ran
  type: console
  title: You ran PerfTest to the end
  regex: "^perf-test\\b"
  output_regex: "receiving rate avg"
  hint: "A run prints `sending rate avg` and `receiving rate avg` at the end. Keep it under 60 s with `-z`."
- id: shape
  type: console
  title: "Two producers and two consumers (`-x 2 -y 2`)"
  regex: "^perf-test\\b(?=.*(-x|--producers)\\s+2\\b)(?=.*(-y|--consumers)\\s+2\\b)"
  output_regex: "receiving rate avg"
- id: size
  type: console
  title: "1 KB persistent messages (`-s 1000 -f persistent`)"
  regex: "^perf-test\\b(?=.*(-s|--size)\\s+1000\\b)(?=.*(-f|--flag)\\s+persistent\\b)"
  output_regex: "receiving rate avg"
  hint: "Real traffic is persistent. A benchmark of 12-byte transient messages measures something your production cluster never does."
- id: confirms
  type: console
  title: "Publisher confirms with a window (`-c 100` or similar)"
  regex: "^perf-test\\b(?=.*(-c|--confirm)\\s+[0-9]+)"
  output_regex: "receiving rate avg"
  hint: "`-c N` publishes with confirms, at most N unconfirmed at a time: the way a safe publisher works."
- id: queue
  type: console
  title: Into a named, durable queue
  regex: "^perf-test\\b(?=.*(-u|--queue)\\s+\\S+)(?=.*(-ad|--auto-delete)\\s+false)"
  output_regex: "receiving rate avg"
  hint: "`-u bench -ad false` uses a durable queue named `bench` instead of a throwaway server-named one."
hints:
- "Start small: `perf-test -x 1 -y 1 -z 15`, then add flags one at a time and compare."
- "`-x` producers, `-y` consumers, `-s` size in bytes, `-f persistent`, `-c` confirm window, `-u` queue name, `-ad false` durable, `-z` seconds."
- "`perf-test -x 2 -y 2 -s 1000 -f persistent -c 100 -u bench -ad false -z 30`"
---

Before you tune anything, measure. **PerfTest** is RabbitMQ's own load
generator (`pivotalrabbitmq/perf-test` on Docker Hub, or a JAR). It runs
producers and consumers with the settings you choose and prints rates and
latencies every second.

The flags that decide what you're measuring:

| Flag | Meaning | Production-like value |
|---|---|---|
| `-x`, `-y` | producers, consumers | as many as your apps run |
| `-s` | body size in bytes | your real median (often 1-4 KB) |
| `-f persistent` | delivery mode 2 | yes, if your publishers set it |
| `-c N` | publisher confirms, N outstanding | yes, if you care about loss |
| `-q N` | consumer prefetch | your consumers' prefetch |
| `-u name`, `-ad false` | a named durable queue | your queue type and arguments |
| `-r N` | cap the publish rate | to test a target, not a maximum |
| `-z N` | stop after N seconds | |

A number from PerfTest is only as good as how closely its flags match your
traffic. "RabbitMQ does a million messages a second" is true for empty
transient messages with no confirms on a big machine; it says nothing about
your 50,000 msg/s of 2 KB persistent orders with confirms and mirroring.

## Try it

The console's `perf-test` command runs PerfTest against **your vhost** (the
lab adds `--uri` for you). Build up to a production-like run: two producers,
two consumers, 1 KB persistent messages, confirms, a named durable queue.
Compare the rates as you add each flag.

> [!NOTE]
> This lab's three nodes share one machine with everything else, so absolute
> numbers are low and noisy. Run each configuration twice before you
> believe a difference.
