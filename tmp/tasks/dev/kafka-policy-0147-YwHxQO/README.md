# Kafka memory in the NRP account portal

The refreshed signed-in portal listed one violation. It showed 245% of a 3 GiB request for
`thingsboard-native-kafka-0`.

The published backend adds each matching container series' one-day median RSS. Its selector
uses namespace, Pod name, and container name. Replaying that query reproduced 244.92% on
replica 0. It added six container lifetimes, including five earlier ones. Replica 1 returned
243.78%. The current container's median RSS was 1.23 GiB, or 41.09% of its request.

The current cgroup has a 3 GiB limit. Its lifetime peak was 2.95 GiB, including cache. The
container recorded zero OOM events. Kafka sizing remains based on the active container's
measurements. The current investigation made no rollout.

- [Portal query at the checked commit](https://gitlab.nrp-nautilus.io/prp/k8s_portal/-/blob/6cd0c29a10ccd00cb508c65bcd2462806bee6012/usage.go#L627)
- [Reproduced reading and live cgroup comparison](verified.json)
