# One live reference for node exclusions, December 21

On December 21 we asked for one live reference for all consumers. Then a registry change would
need no restart of each consumer. That day, 19 live objects lacked the
`service-01.nrp.mghpcc.org` exclusion, and `ihv-cluster-node-review` failed for them.

## Routes that namespace access closes

| Route                                        | Result on NRP                                                  |
| -------------------------------------------- | -------------------------------------------------------------- |
| A label or taint on each excluded node       | `patch nodes` is forbidden                                     |
| Our own mutating webhook                     | `MutatingWebhookConfiguration` is cluster-scoped and forbidden |
| A Kyverno namespace `Policy`                 | Kyverno is not installed                                       |
| A Gatekeeper mutator (`Assign`, `ModifySet`) | NRP runs Gatekeeper, but its mutators are cluster-scoped       |

## Route that works: scheduling gates

A Pod created with a scheduling gate waits as `SchedulingGated`. While it waits, the API lets a
client add node affinity terms, but not change the terms that exist. When the gate goes, the
scheduler places the Pod, and its affinity is then fixed. Our namespace can watch, patch, and
update Pods in `ihv-cenic` and `nrp-thingsboard`, and the server runs v1.35.12.

The [probe](gate-probe.log) at 00:23 UTC on December 22 used one `pause` Pod,
[gate-probe.yaml](gate-probe.yaml):

| Step                                         | Result                                                    |
| -------------------------------------------- | --------------------------------------------------------- |
| Create the Pod with the gate and a West term | `Pending`, reason `SchedulingGated`                       |
| Add a `kubernetes.io/hostname NotIn` term    | Accepted                                                  |
| Change the West term to `us-east`            | Refused: only additions are allowed                       |
| Remove the gate                              | Scheduled on `fiona-dtn-1.calit2.uci.edu` with both terms |
| Add a term after the gate is gone            | Refused: the spec is fixed                                |

Gatekeeper did not block the gate. We deleted the Pod at 00:24 UTC.
[Final spec](gate-probe-final.yaml)

## Design

- One ConfigMap holds the host list of each profile. `make cluster-nodes-sync` writes it from
  `k8s/config/cluster-node-exclusions.json`. Today it writes each marked list the same way.
- Each consumer that can carry it gets, one time, a gate and a label that names its profiles,
  and loses its static hostname list. This is one rollout per consumer, and it can ride on each
  consumer's next normal apply.
- A small controller in our namespace watches gated Pods. For each one, it adds one `NotIn`
  term with the union of the named profiles to every node selector term, then removes the gate.
  Its code ships in an image, and the ConfigMap holds parameters only.
- After that, a registry change is one ConfigMap apply. No consumer template changes, so no
  rollout starts and no drift appears. Each new Pod gets the current list.
- The node review then checks the ConfigMap against the registry, and lists running Pods on an
  excluded host as information.

## Limits

- A running Pod on a newly excluded host stays there until it restarts. Today's static lists
  have the same limit.
- Operator-built Pods cannot carry a gate: CloudNativePG, the Zalando TimescaleDB, and Helm
  charts without a Pod-spec hook. They keep static lists and today's drift check. Three of the
  19 objects in the December 21 drift are database clusters.
- The gate fails closed. While the controller is down, a new Pod of a gated consumer waits, and
  so does a Pod that a node failure moves. We would run two controller replicas with a `Lease`.
  Their own Pods would have no gate and a static list. An alert would fire on a Pod gated for
  more than 2 minutes.
- Each manifest no longer shows its effective host list. The ConfigMap and the registry do.
