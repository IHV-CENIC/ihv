#!/usr/bin/env python3
# Write a line to stdout and to stderr, then fail with status 17, so the Python failure
# wrapper keeps the log. The Python Job in jobs.yaml runs this file.
import sys

print("python validation stdout")
print("python validation stderr", file=sys.stderr)
raise SystemExit(17)
