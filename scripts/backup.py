"""Make a daily PostgreSQL backup and prove the replicated archive can restore."""

import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

from restore import checksum, command, validate, verify

ROOT = Path(__file__).resolve().parents[1]
TODAY = re.compile(r"abc-(\d{4}-\d\d-\d\d)$")


def now():
    return datetime.now(timezone.utc).isoformat()


def history(root):
    result = {}
    for entry in root.iterdir():
        match = TODAY.fullmatch(entry.name)
        if match and not entry.is_symlink() and entry.is_dir():
            result[date.fromisoformat(match[1])] = entry
    return result


def retained(days, daily, weekly, monthly):
    ordered = sorted(days, reverse=True)
    keep = set(ordered[:daily])
    for key, limit in ((lambda d: d.isocalendar()[:2], weekly),
                       (lambda d: (d.year, d.month), monthly)):
        # Prefer the newest completed archive for each calendar period.
        seen = set()
        for day in ordered:
            period = key(day)
            if period not in seen and len(seen) < limit:
                seen.add(period)
                keep.add(day)
    return keep


def prune(root, limits):
    entries = history(root)
    for day in entries.keys() - retained(entries, *limits):
        archive = entries[day]
        files = {item.name for item in archive.iterdir()}
        if files != {"sha256", "database.dump"}:
            raise ValueError("Unexpected contents in archive directory")
        with tempfile.TemporaryDirectory(prefix=".expired-", dir=root) as pending:
            archive.rename(Path(pending) / archive.name)


def publish(root, name, source=None):
    target = root / name
    if target.exists():
        validate(target)
        if source and (source / "sha256").read_bytes() != (target / "sha256").read_bytes():
            raise ValueError("Replica differs from primary")
        return target
    with tempfile.TemporaryDirectory(prefix=".pending-", dir=root) as pending:
        bundle = Path(pending) / "bundle"
        bundle.mkdir(mode=0o700)
        archive = bundle / "database.dump"
        if source:
            shutil.copyfile(source / "database.dump", archive)
            shutil.copyfile(source / "sha256", bundle / "sha256")
            validate(bundle)
        else:
            with archive.open("wb") as stream:
                command(["docker", "compose", "exec", "-T", "db", "sh", "-ec",
                         'exec pg_dump -Fc --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
                        stdout=stream)
            (bundle / "sha256").write_text(checksum(archive) + "\n")
        bundle.rename(target)
    return target


def write_status(path, state):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(state, stream)
        stream.flush()
        os.fsync(stream.fileno())
        os.fchmod(stream.fileno(), 0o644)
    os.replace(stream.name, path)


def alert():
    with (ROOT / "infra/backup/alert.py").open("rb") as stream:
        try:
            command(["docker", "compose", "exec", "-T", "worker", "python", "-"],
                    stdin=stream, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except (OSError, subprocess.SubprocessError):
            return False


def run(state_dir):
    path = state_dir / "backup.json"
    try:
        old = json.loads(path.read_text())
        if not isinstance(old, dict):
            old = {}
    except (FileNotFoundError, UnicodeError, ValueError):
        old = {}
    state = dict(status="RUNNING", started_at=now(), finished_at=None, error_code=None,
                 last_success_at=old.get("last_success_at"), last_failure_at=old.get("last_failure_at"),
                 replica_verified=False, restore_verified=False)
    write_status(path, state)
    stage = "BACKUP_CONFIG"
    try:
        primary = Path(os.getenv("ABC_BACKUP_PRIMARY_DIR", "/var/backups/abc")).resolve()
        replica = Path(os.environ["ABC_BACKUP_REPLICA_DIR"]).resolve()
        if primary.is_relative_to(replica) or replica.is_relative_to(primary):
            raise ValueError("Backup destinations overlap")
        for directory in (primary, replica):
            if directory.is_relative_to(ROOT) or ROOT.is_relative_to(directory):
                raise ValueError("Keep backup archives outside the repository")
            if directory.is_relative_to(state_dir.resolve()) or state_dir.resolve().is_relative_to(directory):
                raise ValueError("Keep backup archives separate from operations status")
        primary.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not replica.is_dir() or (primary.stat().st_dev == replica.stat().st_dev and
                                    os.getenv("ABC_BACKUP_ALLOW_SAME_DEVICE") != "true"):
            raise ValueError("Independent replica storage required")
        limits = [int(os.getenv("ABC_BACKUP_KEEP_" + key, default))
                  for key, default in (("DAILY", "7"), ("WEEKLY", "4"), ("MONTHLY", "6"))]
        if min(limits) < 1:
            raise ValueError("Retention counts must be positive")
        name = "abc-" + state["started_at"][:10]
        stage = "BACKUP_DUMP"
        original = publish(primary, name)
        stage = "BACKUP_REPLICA"
        copied = publish(replica, name, original)
        state["replica_verified"] = True
        stage = "BACKUP_VERIFY"
        verify(copied)
        state["restore_verified"] = True
        stage = "BACKUP_RETENTION"
        prune(primary, limits)
        prune(replica, limits)
    except Exception:
        state.update(status="FAILED", error_code=stage, finished_at=now())
        state["last_failure_at"] = state["finished_at"]
        write_status(path, state)
        sent = alert()
        print(f"{stage}; Telegram alert delivered={sent}", file=sys.stderr)
        return 1
    state.update(status="SUCCESS", finished_at=now())
    state["last_success_at"] = state["finished_at"]
    write_status(path, state)
    print("Primary, replica, restore and retention verified")
    return 0


def main():
    os.chdir(ROOT)
    os.umask(0o077)
    directory = Path(os.getenv("ABC_BACKUP_STATE_DIR", "/var/lib/abc-ops"))
    if not directory.exists():
        directory.mkdir(parents=True)
        directory.chmod(0o755)
    with (directory / "backup.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Backup already running")
            return 0
        return run(directory)


if __name__ == "__main__":
    sys.exit(main())
