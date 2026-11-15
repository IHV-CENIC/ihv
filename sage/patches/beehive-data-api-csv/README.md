# CSV string preservation candidate

This candidate preserves string values across the Flux CSV writer and the Influx Go client. The
Flux query adds an internal JSON-encoded string column after selection and aggregation. The
backend restores string values from that column. Other values keep their native types. The
existing metadata filter excludes the internal column.

The candidate also preserves empty strings that the CSV client otherwise returns as null.
Invalid JSON and non-string encoded values produce fixed errors without source text. Numeric
nulls remain null. Timestamps and public metadata retain their existing behavior.

## Qualification scope

`manifest.json` pins public backend source commit `87d460251579802795ee746d48d6a8d105cd5076`
and the unchanged module inputs. That source uses Influx Go client v2.13.0. Qualification uses
Go 1.22.10. The central metrics endpoint reports that runtime version, but its backend image,
database version and parser remain unverified.

The regression controls use the real Go query client with a synthetic CSV producer. They cover
CRLF, bare CR, LF, empty strings, Unicode, quotes, signed and unsigned integer precision,
booleans, numeric nulls, timestamps, metadata and malformed encoded strings. A separate fixture
comes from executing the candidate Flux expression on the IHV standby. It contains synthetic
values only and preserves the original CSV bytes through base64 and a hash.

The fixture proves local native Flux production and client conversion. It does not qualify the
central deployment or prove central stored-value loss. Source-only preparation does not repair
the production API.

## Apply the candidate

Use a clean source tree at the pinned commit. Verify the archive and input hashes first. Apply
`adapter.patch` with zero fuzz. Copy `ihv_csv_transport_test.go` into the backend root. Copy
the manifest's fixture source into its fixture target. Preserve `go.mod` and `go.sum`.

Run the complete upstream test suite and race checks with the matching Go toolchain:

```bash
go test -json ./... -count=1 -timeout=90s
go test -race -json ./... -count=1 -timeout=90s
```

Keep task-local Go caches and temporary files under the project `tmp/` directory. Go 1.22.10
needs the external linker on the current macOS host to provide `LC_UUID`. The qualified host
commands add `-ldflags=-linkmode=external`. This host setting does not change the Go library or
the central deployment. The retained receipts identify the actual platform and command.

## Central activation gate

Identify the actual backend image, source commit, database image and parser version. Verify
escaped stored values inside the query before CSV serialization for the original seven records.
Match every timestamp, tag and value. Run the central backend's full tests before activation.
Require deployed exact readback after activation. Keep original source values and local
records.

The [task qualification](../../../tmp/tasks/dev/central-csv-adapter-2026-11-15/README.md)
retains the native producer, failure receipts, source hashes and test results. The older
[transport diagnosis](../../../tmp/tasks/dev/four-blockers-2026-11-15/central-report.md)
remains dated evidence.
