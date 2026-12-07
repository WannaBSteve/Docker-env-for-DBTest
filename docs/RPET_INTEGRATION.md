# Using this lab with atomicity-checker

`atomicity-checker` currently has two different execution patterns:

- `MySQLFamilyReplayAdapter` creates and destroys its own MariaDB/MySQL
  containers and Docker network per path. Its target JSON chooses
  `source_image` and optional `replica_image`.
- Local report/manual SQL inspection can use this repository's persistent
  Compose pair. That pair is not automatically used by the RPET adapter.

Do not count a passing Compose smoke as an RPET result. It checks only whether
an image can start, connect replication threads and deliver a marker.

## Before a measured RPET run

1. Read the active target config in `atomicity-checker/configs/` and its
   associated RQ experiment table. Keep the chosen image tags fixed.
2. Run `python3 scripts/lab.py doctor` and `preflight-rpet <target-json>`.
   The preflight is read-only and reports missing local image tags; it never
   downloads or changes the target config.
3. Record the exact target JSON hash, code commit, image digests, platform,
   scenario seed, oracle contract, budget and run output path in the relevant
   RQ table. `capture` records Compose-lane versions; RPET's disposable images
   must also be recorded by the campaign's own artifact metadata.
4. Start only the required route. On Apple Silicon, note any `linux/amd64`
   emulation separately from native arm64 results; timing comparisons across
   those platforms are not matched.

For the MariaDB PR #6329 regression, use the separate source-built MTR lab
recorded in `atomicity-checker/research/rpet/experiments/MARIADB-PR6329-LAB.md`.
The Compose image is an unpatched published release, so it cannot serve as the
PR's green build.

## RQ-004 baseline order

The most decision-changing initial comparison is enhanced MariaDB RQG
replication checking versus RPET joint effect/context/observation generation
under matched target versions and observations. The RQG reporter, grammar,
random seed, run duration and server build need explicit pins. SQLancer and
DT² are useful adjacent controls, but their documented oracles address query
logic or cross-system transaction behavior rather than exactly the same
source-to-log-to-replica obligation.
