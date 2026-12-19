# Northwestern monitoring placement review

Two native Jobs ran three rounds at 02:19 and 02:20 UTC on November 28. Both used the same
image and resolver checks. They had no account token or data mounts.

Northwestern passed 117 of 126 checks. It timed out on all three UDP and all three TCP queries
to CoreDNS endpoint `10.244.192.233` on `ps-sdmz.southalabama.edu`. Two lookups for Prometheus
replica 1 and one for the Kubernetes API service also failed. Both Prometheus HTTP routes
answered when queried. The Nebraska control passed all 126 checks, including both transports to
the same CoreDNS endpoint.

The CoreDNS endpoint from the September incident was absent from the current Ready endpoint
list. The new test identifies a failing path to a current endpoint. It leaves the failing
network hop undetermined. Keep the monitoring placement hold and review again on December 5.
See the [native results](proof.json).

The live review registry matches the source. The review changed one record and kept the
scheduled review specification. The renderer reports 48 due node reviews and four due process
reviews. See the [live registry receipt](registry-receipt.json).
