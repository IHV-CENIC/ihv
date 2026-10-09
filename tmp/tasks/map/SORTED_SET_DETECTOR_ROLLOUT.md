# Sorted set scan rollout, September 25, 2026

Commit `b0fa796` built the new Dagster image. The tag is
`20260925-sorted-contamination-b0fa796`. The registry gave this digest:

```text
sha256:fe871f5e9f17e2611d21dca2622bb84bdc1051034bbda19ff43fc358f21cc854
```

The first check Pod pulled the image and printed success. Its node did not mark the Pod done
before the Job timed out. A second Job on another node pulled the same image, ran the new scan
check, and passed. We deleted the first Job.

Its Pod still showed `Running` after that delete. We removed the Pod from the API with a force
delete. The node did not confirm process exit. Check `ren-gp-argo-01.madren.org` in the next
node audit; this did not block the second Job or the live rollout.

The West v2 run launcher, daemon, and webserver now use that image. Both Deployments are 1/1
ready. The live webserver found both expected issues in a nested August 7 test case. It also
found two matching media copies in a cross-set test case. Its root page returned HTTP 200.

The S3 scan found one nested set before cleanup. We removed its extra files and resolved the
five matching source-folder pairs. The live scan now marks new path and copy issues for review.
It does not choose a source path or delete files.
