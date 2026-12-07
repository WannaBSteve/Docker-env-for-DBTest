# Docker environments for DBMS testing

Small, reproducible targets for database testing and for the
[`atomicity-checker`](https://github.com/WannaBSteve/atomicity-checker) project.
The first usable lane is a MariaDB primary/replica pair. MySQL and PostgreSQL
are optional single-node targets. Each lane has a fixed image version, a health
check, a local-only port, a smoke test, and a run manifest.

## Quick start

Install Docker Desktop or a Docker Engine with Compose v2, then:

```sh
cp .env.example .env
python3 scripts/lab.py doctor
python3 scripts/lab.py up mariadb
python3 scripts/lab.py smoke mariadb
python3 scripts/lab.py capture mariadb
python3 scripts/lab.py down
```

Python 3.10+ is required. On macOS, the helper finds Docker Desktop's CLI even
if it has not yet been added to `PATH`. `up` starts only the requested lane and checks it. `down` stops containers but
keeps named data volumes. `capture` writes a JSON manifest under ignored
`runs/`. No command here deletes data volumes.

| Lane | Container(s) | Host endpoints | Purpose |
|---|---|---|---|
| `mariadb` | `mariadb:10.11.20` primary + replica | `127.0.0.1:13306`, `:13307` | Replication smoke, SQL workload development, RQG reporter calibration |
| `mysql` | `mysql:8.4.13` | `127.0.0.1:13308` | SQLancer/DT² target |
| `postgres` | `postgres:17.12` | `127.0.0.1:15432` | SQLancer and SQL observer target |

Edit `.env` to change images or ports. If you change a database image version,
use a fresh Compose project name (`COMPOSE_PROJECT_NAME`) so its data directory
is never reused across versions. The three lanes are opt-in.

On Apple Silicon, these three official images have native arm64 variants.
Some older DBTest artifacts require amd64 and need separate platform and
performance records; see [implementation survey](docs/IMPLEMENTATIONS.md).
Docker Desktop installation for macOS is described by
[Docker](https://docs.docker.com/desktop/setup/install/mac-install/).

## What a successful MariaDB smoke means

The MariaDB official image creates the replication user and connects the
replica when `MARIADB_MASTER_HOST` and the replication credentials are set.
`smoke mariadb` checks both replication threads and writes a marker on the
primary, then waits for that exact marker on the replica. It does not prove
that a particular research oracle or fault injection is correct.

For `atomicity-checker`, its MySQL-family replay adapter starts fresh Docker
containers of its own. The Compose pair is a manual inspection/calibration
lane, while `preflight-rpet` checks the image tags listed in an RPET target
config before a campaign:

```sh
python3 scripts/lab.py preflight-rpet \
  /absolute/path/to/atomicity-checker/configs/rpet_targets_sigmod_mariadb_current.json
```

See [RPET integration](docs/RPET_INTEGRATION.md) before comparing runs. For a
MariaDB server patch or MTR regression test such as PR #6329, use a MariaDB
source build and `mariadb-test-run.pl`; the ordinary database image does not
contain the patched server build or the full MTR harness.

## Local operation

```sh
python3 scripts/lab.py status
python3 scripts/lab.py smoke mysql
python3 scripts/lab.py smoke postgres
python3 scripts/lab.py capture mysql
python3 scripts/lab.py down
```

The `.env` file contains local test passwords and is ignored by Git. All
published ports bind only to loopback. The example credentials are for a
private workstation only; replace them in your local `.env` before exposing
the Docker daemon or sharing a host.

## Verification status

On 2026-12-07, the MariaDB 10.11.20 lane was run on an Apple Silicon Mac with
Docker Desktop 29.10.1. Both containers became healthy, and `smoke mariadb`
confirmed that a fresh marker written on the primary appeared on the replica.
`capture mariadb` produced a local run manifest under ignored `runs/`. The
local `.env` uses the same MariaDB version from GHCR because Docker Hub did not
respond on this host; the published default remains the official Docker Hub
tag. MySQL and PostgreSQL lanes are configured but have not yet passed runtime
smoke tests here. This confirms the lab's MariaDB replication wiring, not the
correctness of an RPET oracle or any MariaDB patch. The
[survey](docs/IMPLEMENTATIONS.md) distinguishes verified upstream entry
points from integrations still to implement.
