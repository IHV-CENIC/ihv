# MCP search latency closeout, October 9

The September 15 search investigation is closed under the bounded-work request. Fresh direct,
public, and connected-proxy requests pass. The original cancellation after 130 seconds has no
proven cause. This result does not prove a cause or a fix for that attempt.

The original task requested direct and proxy comparison, retrieval-log inspection, and a
bounded search response. The October 9 checks cover those three requirements. They use the
existing West MCP Pod and source Qdrant Service. No source, credential, routing, or timeout
setting changed.

## Fresh evidence

All requests use the query `IHV`. HTTP calls request three results. Native MCP and the
connected proxy return seven results. Their first three IDs match the HTTP results in the same
order.

| Request path                     |   Search time | Result                                 |
| -------------------------------- | ------------: | -------------------------------------- |
| Direct HTTP inside the MCP Pod   | 0.380 seconds | HTTP 200, three results                |
| Public HTTPS HTTP route          | 1.383 seconds | HTTP 200, three matching results       |
| Direct native MCP over SSE       | 0.404 seconds | Seven results, search/fetch tools only |
| Public HTTPS native MCP over SSE | 0.491 seconds | Seven matching results                 |
| Connected IHV proxy tool         | 2.140 seconds | Seven matching results                 |

Authenticated HTTP fetch calls return HTTP 200 with the same response hash. Native direct,
public, and connected fetch calls return the same envelope hash. The connected fetch takes
0.776 seconds and returns 4,997 text bytes. Parent-aware fetch promotes the requested child to
its stored parent. This expected behavior explains their different IDs.

The captured MCP log window includes successful HTTP search/fetch and SSE requests. It has no
current search timeout. The checks use 20-second HTTP/native request limits and a 25-second
connected-tool observation limit. No failed service request was retried without inspection.

Two reader assumptions failed before the final checks. The first reader used HTTP parameters
`q` and `k` instead of `query` and `top_k`. The first native reader omitted the outer text
wrapper. Both reader errors are preserved. A later assertion wrongly equated the requested
child ID with the returned parent ID. The corrected check compares the complete native response
hash. None of these reader errors explains the September cancellation.

## Scope and reopening

These are warm requests for one query, from one running MCP Pod. They do not establish cold
startup, concurrent-load, all-query, or whole-region outage latency. Production East routing
and exclusive-writer recovery remain in the Qdrant recovery task.

Reopen the search investigation for a fresh bounded timeout or mismatched retrieval result.
Retain the request path, query, time, Pod UID, transport result, and relevant server logs.
Compare the direct and connected paths once before choosing a diagnosis task.

Evidence is retained outside the repository at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-qdrant-east-durable-and-mcp`. The
record includes response hashes, reader failures, Pod identity, and the log window.
