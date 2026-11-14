"""Restore an ABC backup bundle into a new database, or an isolated verifier."""

import argparse
import hashlib
import os
import re
import subprocess
import time
import uuid
from pathlib import Path


def command(args, **kwargs):
    return subprocess.run(args, check=True, timeout=3600, **kwargs)


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(bundle):
    digest = (bundle / "sha256").read_text().strip()
    archive = bundle / "database.dump"
    if not re.fullmatch("[0-9a-f]{64}", digest) or checksum(archive) != digest:
        raise ValueError("Backup checksum mismatch")
    return archive


def load(executor, archive, db):
    with archive.open("rb") as stream:
        command([*executor, "pg_restore", "--exit-on-error", "--single-transaction",
                 "--no-owner", "--no-privileges", "--dbname", db], stdin=stream)


def verify(bundle):
    archive = validate(bundle)
    image = command(["docker", "compose", "images", "-q", "db"],
                    capture_output=True, text=True).stdout.strip()
    if not image:
        raise ValueError("Could not identify source PostgreSQL image")
    name = "abc-restore-verify-" + uuid.uuid4().hex
    command(["docker", "run", "--rm", "--detach", "--name", name,
             "--network", "none", "--env", "POSTGRES_HOST_AUTH_METHOD=trust", image],
            stdout=subprocess.DEVNULL)
    try:
        executor = ["docker", "exec", "-i", "--env", "PGUSER=postgres", name]
        for _ in range(120):
            # TCP only becomes available after the image finishes initdb.
            if subprocess.run([*executor, "pg_isready", "-h", "127.0.0.1"],
                              capture_output=True, timeout=10).returncode == 0:
                break
            time.sleep(1)
        else:
            raise TimeoutError("Verification database startup timed out")
        load(executor, archive, "postgres")
    finally:
        command(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL)


def restore_new(bundle, target):
    if not re.fullmatch(r"abc_restore_[a-z0-9_]{1,48}", target):
        raise ValueError("Use a new database name starting with abc_restore_")
    archive = validate(bundle)
    # createdb fails if the name already exists. The restore transaction rolls
    # back on failure and leaves the newly created empty DB for inspection.
    executor = ["docker", "compose", "exec", "-T", "db", "sh", "-ec",
                'export PGUSER="$POSTGRES_USER"; exec "$@"', "sh"]
    command([*executor, "createdb", "--template", "template0", target])
    load(executor, archive, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--new-db")
    options = parser.parse_args()
    bundle = options.bundle.resolve()
    os.chdir(Path(__file__).resolve().parents[1])
    if options.verify:
        verify(bundle)
    else:
        restore_new(bundle, options.new_db)
