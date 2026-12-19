# Current GitLab CI release inputs

The maintained image planner prepared five contexts from clean local commit `4a532714`. The
alert-audit backup and failure runtime plans match the earlier release plans. The shared-media
mirror input hash changed after the East reader and writer improvements. The CASPAR source
archive matches its prior archive byte for byte after context normalization. Its build plan
includes the updated node placement registry. The operations plan includes the pending Dagster
health fix.

The refreshed receipt verifier checks all five image plans against a GitLab pipeline on main.
Fixture receipts with all five current input hashes passed. The previous mirror and CASPAR
hashes both failed the check. Recompute the plans if any build inputs change before
publication.

GitLab did not have the local release commit on main at 04:18 UTC. The write dry run failed
during macOS Keychain retrieval with `-25308`. Publication still requires GitLab write access
and verified CI receipts.

- [Input hash comparison](context-comparison.json) and
  [CASPAR archive comparison](caspar-context-comparison.json)
- [Updated receipt verifier](verify-current-release.py) and
  [remote result](combined-release-status.json)
- [GitLab write dry run](gitlab-write-preflight.log)
