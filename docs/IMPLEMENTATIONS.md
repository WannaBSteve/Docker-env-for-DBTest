# DBMS testing implementation survey

Verified 2026-12-07 against upstream code, README, or paper artifacts. This
catalog records *how to execute* a work and what it actually tests. Presence
in the list is not a claim that the tool is a direct RPET baseline. Recheck
upstream commits and versions before a measured comparison.

| Tool / upstream source | Real entry point and dependencies | Oracle / target | Integration decision |
|---|---|---|---|
| [MariaDB MTR](https://mariadb.com/docs/server/clients-and-utilities/testing-tools/mariadb-test/mariadb-test-overview), [source build guide](https://mariadb.com/docs/server/server-management/install-and-upgrade-mariadb/compiling-mariadb-from-source/compiling-mariadb-from-source-the-master-guide) | `mariadb-test-run.pl` starts dedicated servers from a MariaDB *build* and compares `.test` output with `.result`. | Regression tests, including replication suites. | Keep a source-build lane separate from stock Compose images. Use it for PR #6329. |
| [MariaDB RQG](https://github.com/MariaDB/randgen/blob/master/README), [replication reporter](https://github.com/MariaDB/randgen/blob/86f5bfebf7dafe7cf1cff7c99b03d44b754f8134/lib/GenTest/Reporter/ReplicationConsistency.pm) | Perl `runall-new.pl --basedir=<MariaDB build> --grammar=... --gendata=...`; RQG drives its own server. | Replication consistency reporter waits for source log position and compares dumps. | Closest baseline for RPET RQ-004. Package a pinned source build and exact grammar/reporter options before comparing; Compose MariaDB is for preliminary SQL calibration. |
| [SQLancer](https://github.com/sqlancer/sqlancer/blob/main/README.md), [auto-sqlancer](https://github.com/sqlancer/auto-sqlancer/blob/main/README.md) | Java 11+, Maven build; `java -jar sqlancer-*.jar ...`. Auto-sqlancer adds Python/Docker automation. | PQS, NoREC, TLP and other query oracles; external DBMS or embedded engines. | Use optional MySQL/PostgreSQL targets for query generation controls. It does not directly test SQL-to-binlog-to-replica preservation. |
| [DT²](https://github.com/tcse-iscas/DT2/blob/main/README.md) | Java 11+, Maven; flags select MySQL/MariaDB/TiDB and ports, with TiDB `--oracle DIFF` in the documented example. | Differential transaction behavior across systems. | Separate transaction baseline; it needs a TiDB lane before the documented three-way command can run. Do not label our two-DBMS Compose setup as a complete DT² reproduction. |
| [SQLRight](https://github.com/PSU-Security-Universe/sqlright/blob/main/README.md) | Its own environment setup, Docker images, and coverage instrumentation for SQLite/PostgreSQL/MySQL. | Coverage-guided query mutation plus logic-bug oracles. | Keep its upstream artifact deployment isolated; pointing it at a stock server loses its coverage mechanism. |
| [Fucci](https://github.com/Reverie4u/Fucci), [paper](https://www.vldb.org/pvldb/vol18/p1879-li.pdf) | Public artifact with conflict construction, multilevel constraint solving and simplification. | Transaction anomalies on MySQL/MariaDB/TiDB. | Relevant transaction generator/oracle comparison; inspect and pin its artifact before execution. |
| [WriteCheck](https://github.com/tcse-iscas/WriteCheck), [paper](https://www.vldb.org/pvldb/vol18/p2547-cui.pdf) | Public artifact; write-specific serializability analysis. | Concurrent transaction write correctness. | Useful semantic baseline for transaction claims, not a direct replication oracle. |
| [DepState](https://github.com/FangCundi/DepState), [paper](https://leopard-lab.github.io/paper/ISSTA2025-CundiFang.pdf) | Public prototype constructs cross-shard dependencies and varies cluster state at synchronization windows. | Distributed synchronization failures, evaluated on four DBMSs. | Direct challenge to any claim that dependency and boundary guidance is novel; deployment needs its own cluster/artifact lane. |
| [Troubadour](https://lmpick.github.io/oopsla25-1.pdf) | Paper specifies symbolic observational checking over a supported SQL fragment and workload logs. | Semantic/isolation observational correctness. | Include in related-work and oracle comparison; do not promise an executable container without a verified artifact. |

## Why the repository has separate lanes

1. **Stock DBMS targets:** pinned Compose services, useful for SQLancer,
   workload calibration, and inspecting replication behavior.
2. **Source-build test harnesses:** MariaDB MTR and RQG require a selected
   server build and must record the source commit, compiler and MTR/RQG options.
3. **Instrumented or clustered artifacts:** SQLRight and DepState change the
   target implementation or topology. Each needs an audited deployment and
   its own resource budget before an experimental comparison.

The versioned images in `compose.yaml` are convenience targets. They are not
substitutes for the exact historical version of a reported bug. The
`atomicity-checker` replay adapter itself creates disposable Docker containers
from its target JSON; see [RPET integration](RPET_INTEGRATION.md).

## Primary deployment references

- [MariaDB official image replication variables and healthcheck example](https://mariadb.com/docs/server/server-management/automated-mariadb-deployment-and-administration/docker-and-mariadb/docker-official-image-frequently-asked-questions)
- [Docker Compose waits for healthy dependencies](https://docs.docker.com/compose/how-tos/startup-order/)
- [MariaDB official image version pinning guidance](https://mariadb.com/docs/server/server-management/automated-mariadb-deployment-and-administration/docker-and-mariadb/creating-a-custom-container-image)
- [Docker Desktop Apple Silicon platform notes](https://docs.docker.com/desktop/settings-and-maintenance/settings/)
