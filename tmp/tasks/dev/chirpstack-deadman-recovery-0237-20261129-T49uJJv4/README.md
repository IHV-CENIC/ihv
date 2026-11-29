# ChirpStack archive watchdog recovery

The scheduled deadman completed at 02:37, 02:38, and 02:39 UTC. The Studio watchdog showed
three pending deliveries. The oldest was about four seconds old, and none were blocked. The age
threshold is 300 seconds.

Both named Prometheus replicas and the public route reported the 02:39:06 UTC success. Neither
the deadman stale alert nor its scheduled failure alert was firing.

- [Studio watchdog check](studio.json)
- [Native CronJob snapshot](cron.json)
- [Three-route alert and completion proof](monitoring.json)
