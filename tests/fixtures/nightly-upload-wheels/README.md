# Nightly installer wheel fixtures

These seven unmodified universal wheels keep the nightly payload installation test offline.
They include the complete dependency set for the installer’s current boto3 requirement. The
test creates a fresh virtual environment and runs the real installer. Pip uses only this local
directory, with indexes, its cache, user packages, and inherited configuration disabled. Both
CLI help checks then use the installed interpreter outside the repository.

The [manifest](manifest.json) records each filename, version, size, SHA-256, upstream download
URL, and PyPI release metadata URL. The October 10 capture matched every file against the
release metadata before saving it. The test checks complete local bytes before installation and
checks pip’s report against the same manifest. A changed-wheel test must fail before pip runs.
Upstream license files remain inside the unmodified wheels.

| Package         | Version     |
| --------------- | ----------- |
| boto3           | 1.43.74     |
| botocore        | 1.43.74     |
| s3transfer      | 0.19.2      |
| jmespath        | 1.1.0       |
| python-dateutil | 2.9.0.post0 |
| six             | 1.17.0      |
| urllib3         | 2.7.0       |

This fixture occupies 16,281,366 bytes. It qualifies dependency installation and package
closure for this pinned set. Production installation keeps its existing dependency range. The
test must fail if a future requirement cannot be satisfied by these fixtures.

## Refresh requirements

Download replacement universal wheels before changing this fixture. Verify their complete bytes
against SHA-256 values from their PyPI release metadata. Keep all required dependencies in this
directory. Update the manifest and package table together. Run the isolated installer test and
the repository gate. Preserve the real virtual environment, dependency resolution, package
checks, and installed-interpreter CLI checks.

Pip documents this local-source mode in its
[local installation guide](https://pip.pypa.io/en/stable/user_guide/#installing-from-local-packages).
