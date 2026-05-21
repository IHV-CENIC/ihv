# tests/

First-party pytest coverage for shared helpers and operational behavior.

Default pytest discovery is scoped to this directory so vendored or upstream-only test suites
elsewhere in the repo do not run during normal validation.

## Current Coverage

| File                             | Coverage area                                 |
| -------------------------------- | --------------------------------------------- |
| `test_gps_seam_detection.py`     | GPS seam detection and split-range behavior   |
| `test_gps_sidecar.py`            | GPS sidecar parsing and alignment helpers     |
| `test_map_ingestion.py`          | map ingestion contracts, prefixes, CLI flow   |
| `test_sorter_reporting.py`       | sorter report output and set-record behavior  |
| `test_sorter_reporting_paths.py` | report path/date resolution and cache helpers |
| `test_subprocess_helpers.py`     | shared subprocess helper behavior             |

`conftest.py` adds `mcp/src` to `sys.path` so repository tests can import the moved `ihv`
package without requiring an editable install.

## Running Tests

```bash
# Full repo test suite
./.venv/bin/python -m pytest -W error

# With coverage for maintained first-party code
./.venv/bin/python -m pytest tests/ \
  --cov=mcp/src \
  --cov=scripts \
  --cov-report=term-missing
```

Pair test changes with the code or documentation changes they validate. Keep fixtures local to
the tests that use them unless a shared fixture removes meaningful duplication.
