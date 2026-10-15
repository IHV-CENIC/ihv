# Local Kubernetes SDK certificate validation

The local SDK fails because the captured API certificate chain lacks identifiers required by
strict X.509 validation. The served leaf lacks an Authority Key Identifier. Its configured CA
lacks a Subject Key Identifier. The exact SDK Job read and an offline strict check reproduce
the failure. The unchanged SDK passes a compliant local TLS control.

The live local-SDK task remains open. A conforming endpoint chain is required from the cluster
issuer. Tenant privileges do not cover that repair. No certificate, trust, package, or runtime
configuration was changed. No warning was suppressed. No cluster workload or catalog write
occurred.

## Reproduction and captured chain

The actual SDK request reads `odm-job-uid-native-probe-20261015` in `ihv-cenic`. It fails before
an API response with `MaxRetryError`, `CERTIFICATE_VERIFY_FAILED`, and
`Missing Authority Key Identifier`. The intended Job UID is
`57f0bcb4-95e6-4373-9653-8d9675aa7852`. No create request is made.

The environment uses Python 3.14.8, OpenSSL 4.0.3, Kubernetes SDK 36.0.3, and urllib3 2.7.0.
The configured endpoint is `https://67.58.53.148:443`. TLS verification remains enabled.
The standard strict verification flags have value `557088`.

The configured CA PEM SHA-256 is:

```text
fdbc1659d5c2e3386c0dfdd7bd190ea83d7767306363b619f897df356a3a4e0d
```

Its subject and issuer are `CN=kubernetes`. Its validity runs from February 15, 2018 to
February 13, 2028. Neither key identifier is present. The served leaf has subject
`CN=kube-apiserver` and issuer `CN=kubernetes`. Its validity runs from September 30, 2026 to
September 30, 2027. Neither key identifier is present. Its PEM SHA-256 is:

```text
db378b46980050797cf344670a78193dfc5f896d2a360cef7ecedab099add190
```

A normal OpenSSL chain and IP-name check passes with the configured CA. A strict check fails
at leaf depth zero with error 85 and at CA depth one with error 86. Two offline runs produce
identical errors. The captured chain therefore explains the SDK failure without a wrong-CA,
expiry, or IP-name explanation.

The fast, repeatable failure command is:

```sh
openssl verify -x509_strict \
  -CAfile /tmp/ihv-map-local-sdk-tls-20261015/configured-ca.pem \
  -verify_ip 67.58.53.148 \
  /tmp/ihv-map-local-sdk-tls-20261015/server-0.pem
```

It returns status 2 with both missing-identifier errors. The actual SDK reproduction is
`map/.venv/bin/python /tmp/ihv-map-local-sdk-tls-20261015/reproduce_read.py`. It returns status 1.
Both are retained failure evidence, not passing qualification checks.

## Cause and positive control

Python's secure context enables strict verification by default. The installed urllib3 context
uses the same policy on Python 3.13 and later. See the
[Python 3.14 reference](https://docs.python.org/3.14/library/ssl.html) and
[urllib3 2.7 reference](https://urllib3.readthedocs.io/en/2.7.0/reference/urllib3.util.html).
OpenSSL's strict policy checks the missing leaf and CA identifiers. See its
[verification reference](https://docs.openssl.org/4.0/man1/openssl-verification-options/).

The compliant control uses temporary, independent fixture certificates for localhost. Its CA
contains a subject key identifier. Its leaf contains a matching authority key identifier,
server usage, and localhost SANs. A strict OpenSSL check passes.

The same installed Kubernetes SDK reads a synthetic Job through a local HTTPS server. It uses
a fresh configuration with TLS verification enabled and standard strict flags. The fixture
returns `synthetic-control-only` as its UID. No tenant token or cluster request is involved.
The local read passes with warnings treated as errors. The listener closes, and temporary
private keys are deleted. Only public fixture certificates and the result remain.

This control confirms that the installed client stack can read through a conforming chain.
It does not qualify the live endpoint. Earlier successful kubectl and native SDK reads remain
separate transport evidence. They do not make the captured external chain strictly conforming.

## Scope, validation, and required next step

The owned repository changes are this record, the exact local-SDK TODO, and one changelog
bullet. Runtime code, SDK packages, kubeconfig certificate settings, and service images remain
unchanged. No global SSL override, certificate rewrite, or verification fallback was added.

The exact SDK failure, two matching strict checks, and successful local SDK control validate
the diagnosis. The positive control exercises the real SDK and TLS path. No production-code
regression test can repair an external signed certificate. No code fix is claimed.

Markdown, local-link, whitespace, prose, and unrelated-file preservation checks cover these
record edits. The prior full gate passed 5,316 main tests and 148 Dagster tests, with eight
expected main skips. No runtime or test code changed, so no new full gate or coverage run is
needed. Semantic code review is unnecessary for these records and nonmutating diagnostics.

The cluster issuer must provide a conforming endpoint chain. Any required CA trust update must
come from that authority. Then repeat the actual tenant Job read with normal strict defaults
and verify the expected UID. Keep the TODO open until that read passes. No issuer request was
sent, and no cluster-admin action was attempted.

Evidence root: `/tmp/ihv-map-local-sdk-tls-20261015/`. It contains public certificates, sanitized
results, the minimal failure command, the local control, and the original task baseline.
