# Kubernetes SDK TLS qualification

Date: 2026-10-10

## Decision

The unmodified SDK is unqualified for this cluster. The existing CA-scoped adapter qualifies
one authenticated Job read with certificate and hostname verification enabled. Native `kubectl`
remains the guarded mutation transport. No source, cluster certificate, workload, credential,
or CVAT application changes occur.

Installed versions: Python 3.14.8, OpenSSL 4.0.3, Kubernetes client 36.0.3, urllib3 2.7.0, and
cryptography 50.0.0. Configuration loads the trusted kubeconfig without persisting changes. The
SDK requires certificates and uses the configured CA. Both SDK probes disable retries and use
ten-second connection and twenty-second request limits.

## Native evidence

Two unchanged default SDK reads reject the certificate chain in under one second. The first
reports `Missing Authority Key Identifier`. The second reports
`Missing Subject Key Identifier`. Native `kubectl` reads the same Job successfully. The
existing adapter then reads Job UID `fda75739-d620-4048-9378-d2e8dafc3633` in 0.119 seconds.
The probe performs only GETs. It prints no token, client key, authorization header, or raw
kubeconfig.

The verified TLS 1.3 chain contains an API leaf and self-issued Kubernetes CA. Both lack AKI
and SKI. The leaf is valid through September 30, 2027. The CA is valid through February
13, 2028. Saved certificate fingerprints and public PEM files identify this exact chain.

The installed urllib3 enables strict X.509 validation for Python 3.13 and later. The adapter's
verification flags differ from the default only by `VERIFY_X509_STRICT`. It still requires
certificates, checks the trusted chain, and checks the hostname. A different CA path receives
no replacement context. Negative controls reject a wrong hostname with code 62 and an untrusted
issuer with code 20. These results support the strict-chain compatibility cause, rather than a
missing trust file, wrong hostname, or expired certificate.

The original reproduction remains red without the adapter. This is qualification of an existing
compatibility path, not a certificate repair. The result does not qualify SDK mutation guards,
proxy transport, unrelated endpoints, or future package versions.

## Parser warning and validation

Chain inspection emits `CryptographyDeprecationWarning` for a nonpositive certificate serial.
Independent OpenSSL inspection identifies serial zero on the CA. This warning remains an
explicit compatibility failure for future parser adoption. It is not suppressed or counted as a
clean parser check. A separate deferred task retains the certificate fingerprints and requires
a verified path before such adoption. Current native recovery has no CA-replacement
prerequisite.

All six existing service-account tests pass. They cover request behavior, context flags,
CA-path scope, and adapter idempotence. No new runtime or mirrored implementation test is
needed. The maintained source hash remains unchanged. Repository lint passes with exit 0. Both
source review axes have no blocker. Standards review narrows the context-equivalence wording to
verification flags, which matches the proof. The strict procedure score is 0.00.

An initial acceptance control incorrectly required the second rejection to name AKI again. It
stopped before publishing acceptance. The corrected control records the actual missing-SKI
result and both absent extensions. Its first dependent prose check found no candidate because
preparation had stopped. That empty result is not proof. The actual extracted procedure then
passes with a nonempty result. Another control initially used the wrong SDK token-storage key.
The corrected check confirms the configured authorization header without saving its value.

## Evidence

The owned files are the Kubernetes guide, TODO, changelog, and this dated record. Their
immutable baselines exclude all prior changes. Scratch evidence: `/tmp/ihv-sdk-tls-20261010/`.
Retained evidence: `/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-sdk-tls/`.

Primary references:
[Python TLS defaults](https://docs.python.org/3.14/library/ssl.html#ssl.create_default_context)
and [urllib3 strict flags](https://urllib3.readthedocs.io/en/stable/changelog.html#id116).
Installed client source and the captured chain provide the local evidence.
