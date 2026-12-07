#!/usr/bin/env python3
"""Start and verify opt-in DBMS test lanes with Docker Compose v2."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANES = {
    "mariadb": ("mariadb-primary", "mariadb-replica"),
    "mysql": ("mysql",),
    "postgres": ("postgres",),
}
IMAGE_KEYS = {
    "mariadb": "DBTEST_MARIADB_IMAGE",
    "mysql": "DBTEST_MYSQL_IMAGE",
    "postgres": "DBTEST_POSTGRES_IMAGE",
}


class LabError(RuntimeError):
    """A prerequisite or lab assertion failed."""


def run(argv: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(argv, cwd=ROOT, text=True, capture_output=True, check=False)
    if check and result.returncode:
        message = result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}"
        raise LabError(f"{argv[0]} failed: {message}")
    return result


def read_env() -> dict[str, str]:
    path = ROOT / ".env"
    if not path.is_file():
        raise LabError("Missing .env. Run: cp .env.example .env")
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise LabError(f"Invalid .env line: {line[:60]}")
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    for key in ("DBTEST_ROOT_PASSWORD", "DBTEST_REPLICATION_PASSWORD", "DBTEST_POSTGRES_PASSWORD"):
        if not values.get(key):
            raise LabError(f"Set {key} in .env")
    return values


def docker_ready() -> None:
    if not docker_cli():
        raise LabError("Docker CLI is missing. Install Docker Desktop/Engine with Compose v2, then rerun doctor.")
    run([docker_cli(), "info", "--format", "{{.ServerVersion}}"])
    run([docker_cli(), "compose", "version"])


def docker_cli() -> str | None:
    """Find Docker Desktop on macOS even before its CLI is added to PATH."""
    return shutil.which("docker") or next(
        (str(path) for path in (Path("/Applications/Docker.app/Contents/Resources/bin/docker"),)
         if path.is_file()), None
    )


def compose(*args: str) -> subprocess.CompletedProcess[str]:
    return run([docker_cli() or "docker", "compose", *args])


def doctor() -> None:
    values = read_env()
    print(f"host: {platform.system()} / {platform.machine()}")
    print(f"compose project: {values.get('COMPOSE_PROJECT_NAME', 'dbtestlab')}")
    docker_ready()
    compose("config", "--quiet")
    print("Docker daemon, Compose v2, and compose.yaml: ready")


def sql(service: str, statement: str, *, headers: bool = False) -> str:
    if service in LANES["mariadb"]:
        options = "-B" if headers else "-N -B"
        command = f'exec mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" {options} -e "$1"'
        argv = ["sh", "-c", command, "sh", statement]
    elif service == "mysql":
        command = 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -N -B -e "$1"'
        argv = ["sh", "-c", command, "sh", statement]
    elif service == "postgres":
        argv = ["psql", "-U", "postgres", "-d", "dbtest", "-Atqc", statement]
    else:
        raise LabError(f"Unknown service: {service}")
    # SHOW SLAVE STATUS has empty trailing columns; strip() would erase their tabs.
    return compose("exec", "-T", service, *argv).stdout.rstrip("\r\n")


def parse_slave_status(output: str) -> dict[str, str]:
    lines = output.splitlines()
    if len(lines) != 2:
        raise LabError("Expected exactly one SHOW SLAVE STATUS row")
    columns = lines[0].split("\t")
    values = lines[1].split("\t")
    if len(columns) != len(values):
        raise LabError("Malformed SHOW SLAVE STATUS output")
    return dict(zip(columns, values))


def smoke_mariadb() -> None:
    status = parse_slave_status(sql("mariadb-replica", "SHOW SLAVE STATUS", headers=True))
    for key in ("Slave_IO_Running", "Slave_SQL_Running"):
        if status.get(key) != "Yes":
            raise LabError(f"MariaDB replication unhealthy: {key}={status.get(key, '<missing>')}; {status.get('Last_SQL_Error', '')}")
    marker = uuid.uuid4().hex
    sql(
        "mariadb-primary",
        "CREATE TABLE IF NOT EXISTS dbtest._dbtest_infra_smoke "
        "(id INT PRIMARY KEY, marker CHAR(32) NOT NULL) ENGINE=InnoDB; "
        f"REPLACE INTO dbtest._dbtest_infra_smoke VALUES (1, '{marker}')",
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        result = sql("mariadb-replica", "SELECT marker FROM dbtest._dbtest_infra_smoke WHERE id=1")
        if result == marker:
            print(f"MariaDB replication: OK (marker {marker})")
            return
        time.sleep(1)
    raise LabError("MariaDB replica did not receive the primary's marker within 30 seconds")


def smoke(lane: str) -> None:
    if lane == "mariadb":
        smoke_mariadb()
    elif lane == "mysql":
        result = sql("mysql", "SELECT VERSION()")
        print(f"MySQL SQL connection: OK ({result})")
    else:
        result = sql("postgres", "SELECT version()")
        print(f"PostgreSQL SQL connection: OK ({result})")


def rpet_images(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("targets"), list):
        raise LabError("RPET target config must have schema_version=1 and a targets list")
    images: set[str] = set()
    for target in data["targets"]:
        options = target.get("options", {})
        source = options.get("source_image")
        if target.get("adapter") == "mysql-family" and not source:
            raise LabError(f"Missing source_image for {target.get('id', '<unnamed>')}")
        if source:
            images.add(source)
            images.add(options.get("replica_image") or source)
    return sorted(images)


def preflight_rpet(path: Path) -> None:
    docker_ready()
    images = rpet_images(path)
    if not images:
        raise LabError("No container images found in RPET target config")
    missing = []
    for image in images:
        result = run([docker_cli() or "docker", "image", "inspect", "--format", "{{.Id}} {{.Architecture}}", image], check=False)
        if result.returncode:
            missing.append(image)
            print(f"MISSING {image}")
        else:
            print(f"READY   {image}: {result.stdout.strip()}")
    if missing:
        raise LabError("Images missing locally; pull the exact tags after checking the target matrix: " + ", ".join(missing))


def capture(lane: str, research_repo: Path | None) -> Path:
    values = read_env()
    docker_ready()
    image = values.get(IMAGE_KEYS[lane])
    if not image:
        raise LabError(f"Missing {IMAGE_KEYS[lane]} in .env")
    image_result = run([docker_cli() or "docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image])
    versions = {}
    for service in LANES[lane]:
        query = "SELECT VERSION()" if lane != "postgres" else "SELECT version()"
        versions[service] = sql(service, query)
    now = dt.datetime.now(dt.timezone.utc)
    record: dict[str, object] = {
        "schema_version": 1,
        "captured_at_utc": now.isoformat(),
        "lane": lane,
        "host": {"system": platform.system(), "machine": platform.machine()},
        "compose_project": values.get("COMPOSE_PROJECT_NAME", "dbtestlab"),
        "image": image,
        "repo_digests": json.loads(image_result.stdout),
        "server_versions": versions,
        "ports": {key: value for key, value in values.items() if key.endswith("_PORT")},
    }
    if research_repo is not None:
        repo = research_repo.resolve()
        head = run(["git", "-C", str(repo), "rev-parse", "HEAD"]).stdout.strip()
        dirty = bool(run(["git", "-C", str(repo), "status", "--porcelain"]).stdout.strip())
        record["research_repo"] = {"path": str(repo), "head": head, "dirty": dirty}
    target_dir = ROOT / "runs"
    target_dir.mkdir(exist_ok=True)
    target = target_dir / f"{now.strftime('%Y%m%dT%H%M%SZ')}-{lane}-{uuid.uuid4().hex[:8]}.json"
    target.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("doctor")
    sub.add_parser("status")
    sub.add_parser("down")
    for action in ("up", "smoke", "capture"):
        item = sub.add_parser(action)
        item.add_argument("lane", choices=LANES)
        if action == "capture":
            item.add_argument("--research-repo", type=Path)
    preflight = sub.add_parser("preflight-rpet")
    preflight.add_argument("target_config", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "doctor":
            doctor()
        elif args.action == "up":
            doctor()
            compose("--profile", args.lane, "up", "-d", "--wait")
            smoke(args.lane)
        elif args.action == "smoke":
            docker_ready()
            smoke(args.lane)
        elif args.action == "status":
            docker_ready()
            print(compose("ps").stdout, end="")
        elif args.action == "down":
            docker_ready()
            print(compose("down").stdout, end="")
        elif args.action == "capture":
            print(capture(args.lane, args.research_repo))
        elif args.action == "preflight-rpet":
            preflight_rpet(args.target_config.resolve())
    except (LabError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"lab: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
