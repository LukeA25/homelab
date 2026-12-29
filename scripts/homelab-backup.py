"""Nightly encrypted backup of every app's data to the hard drive.

    homelab-backup.py run                      back up, prove it restores, then drop old copies
    homelab-backup.py list                     show the copies on the drive
    homelab-backup.py restore ARCHIVE FOLDER   unpack a copy into a new folder
    homelab-backup.py install                  install this file and start it nightly

Databases are copied with SQLite's backup API while apps run, so no app stops. The
data is read by a container with no network and read-only access. Plain data never
reaches the hard drive. The key is not in this repository and must also be kept
somewhere that survives the SSD.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import fcntl
import fnmatch
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

HOME = Path.home()
DRIVE = Path("/srv/media")
FOLDER = DRIVE / "backups" / "nightly"
KEY = HOME / ".local/share/nova-backup-keys/nova-20261221T042540Z.key"
INSTALLED = HOME / ".local/lib/homelab-backup/homelab-backup.py"
IMAGE = "python:3.12-slim"
# What the container sees. Compose holds the .env files and private routes, which git does not.
SOURCES = {"appdata": Path("/srv/appdata"), "homework": HOME / "homework-test/data", "compose": HOME / "homelab/compose"}
# Rebuilt by the app or only useful for a day.
SKIP = ("appdata/pihole/etc-pihole/pihole-FTL.db", "appdata/pihole/etc-pihole/gravity_old.db",
        "appdata/pihole/etc-pihole/listsCache/*", "appdata/jellyfin/cache/*", "appdata/theology-app/cache/*",
        "appdata/homeassistant/home-assistant.log*", "*/__pycache__/*")
NAME = re.compile(r"homelab-(\d{8}T\d{6}Z)\.tar\.gpg")
KEEP = {"%Y-%m-%d": 14, "%G-%V": 8, "%Y-%m": 12}
SPARE = 5 * 1024 ** 3


# Inside the container

def is_database(path):
    with path.open("rb") as file:
        return file.read(16) == b"SQLite format 3\0"


def counts(path):
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError(f"{path.name} failed its integrity check")
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND sql NOT LIKE 'CREATE VIRTUAL%'")]
        return {t: db.execute('SELECT count(*) FROM "' + t.replace('"', '""') + '"').fetchone()[0] for t in tables}


def copy_database(source, target):
    for _ in range(5):
        try:
            return copy_live(source, target)
        except sqlite3.OperationalError as problem:
            # SQLite cannot open an idle write-ahead database from a read-only folder. Copy the file
            # with any log beside it and make sure nobody touched either one meanwhile.
            reason, ends = problem, ("", "-wal")
            for end in ends:
                target.with_name(target.name + end).unlink(missing_ok=True)
            files = [(source.with_name(source.name + end), target.with_name(target.name + end)) for end in ends]
            before = [touched(live) for live, _ in files]
            for (live, saved), found in zip(files, before):
                if found:
                    shutil.copyfile(live, saved)
            if before == [touched(live) for live, _ in files]:
                with closing(sqlite3.connect(target)) as saved:
                    saved.execute("PRAGMA journal_mode=DELETE")
                return
            time.sleep(1)
    raise RuntimeError(f"{source.name} could not be copied ({reason})")


def touched(path):
    try:
        found = path.stat()
        return found.st_mtime_ns, found.st_size
    except FileNotFoundError:
        return None


def copy_live(source, target):
    # One step holds a single read transaction, so the copy is one moment in time.
    with closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True, timeout=30)) as live, \
            closing(sqlite3.connect(target)) as saved:
        live.backup(saved, pages=-1)
        saved.execute("PRAGMA journal_mode=DELETE")


def snapshot(root, stream):
    """Write a tar of root to stream. The manifest comes last and lists every file."""
    manifest = {}
    with tarfile.open(fileobj=stream, mode="w|") as tar, tempfile.TemporaryDirectory() as work:
        for path in sorted(root.rglob("*")):
            name = path.relative_to(root).as_posix()
            if any(fnmatch.fnmatch(name, pattern) for pattern in SKIP):
                continue
            try:
                kind = path.lstat().st_mode
                info = tar.gettarinfo(path, name)
                if stat.S_ISDIR(kind) or stat.S_ISLNK(kind):
                    tar.addfile(info)
                    continue
                if not stat.S_ISREG(kind):
                    continue
                base = re.sub(r"-(wal|shm|journal)$", "", name)
                if base != name and (root / base).is_file() and is_database(root / base):
                    continue
                if is_database(path):
                    held = Path(work) / "db"
                    copy_database(path, held)
                    entry, data = {"tables": counts(held)}, held.read_bytes()
                    held.unlink()
                else:
                    entry, data = {}, path.read_bytes()
            except FileNotFoundError:
                continue  # An app removed it a moment ago.
            info.size, info.type, info.linkname = len(data), tarfile.REGTYPE, ""
            tar.addfile(info, io.BytesIO(data))
            manifest[name] = entry | {"sha256": hashlib.sha256(data).hexdigest()}
        data = json.dumps(manifest).encode()
        info = tarfile.TarInfo("MANIFEST.json")
        info.size, info.mode = len(data), 0o600
        tar.addfile(info, io.BytesIO(data))
    return manifest


def extract(stream, target):
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        tar.extractall(target, filter="tar")


def verify(target):
    """Check every restored file and open every restored database."""
    manifest = json.loads((target / "MANIFEST.json").read_text())
    for name, entry in manifest.items():
        path = target / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"{name} differs from the original")
        if "tables" in entry and counts(path) != entry["tables"]:
            raise ValueError(f"{name} has different rows")
    apps = {name.split("/")[1] for name in manifest if name.startswith("appdata/") and name.count("/") > 1}
    databases = [name for name, entry in manifest.items() if "tables" in entry]
    if not databases:
        raise ValueError("no databases were saved")
    return {"files": len(manifest), "databases": len(databases), "apps": len(apps),
            "rows": sum(sum(manifest[n]["tables"].values()) for n in databases)}


# On the host

def container(action, *mounts):
    command = ["docker", "run", "--rm", "-i", "--network", "none", "--cpus", "2", "--memory", "1g", "--security-opt", "no-new-privileges",
               "-v", f"{Path(__file__).resolve()}:/backup.py:ro"]
    for mount in mounts:
        command += ["-v", mount]
    return [*command, IMAGE, "python", "-I", "/backup.py", action]


def gpg(*arguments):
    return ["gpg", "--no-options", "--batch", "--yes", "--quiet", "--no-symkey-cache", "--pinentry-mode", "loopback",
            "--passphrase-file", str(KEY), *arguments]


def pipe(first, second):
    """Run first | second. Either one failing is a failure."""
    left = subprocess.Popen(first, stdout=subprocess.PIPE)
    right = subprocess.run(second, stdin=left.stdout, stdout=subprocess.PIPE, text=True)
    left.stdout.close()
    if left.wait() or right.returncode:
        raise RuntimeError(f"{first[0]} or {second[0]} failed")
    return right.stdout


def surplus(names):
    """Keep the newest copy for each recent day, week and month. Return the rest."""
    dated = sorted(((datetime.strptime(NAME.fullmatch(n)[1], "%Y%m%dT%H%M%SZ"), n) for n in names if NAME.fullmatch(n)), reverse=True)
    keep = set()
    for form, limit in KEEP.items():
        seen = {}
        for when, name in dated:
            seen.setdefault(when.strftime(form), name)
        keep.update(list(seen.values())[:limit])
    return [name for _, name in dated if name not in keep]


def ready():
    # Without this, an unplugged drive would quietly put backups on the SSD.
    if not DRIVE.is_mount():
        raise RuntimeError("the hard drive is not mounted")
    if not KEY.is_file():
        raise RuntimeError("the backup key is missing")
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    if shutil.disk_usage(DRIVE).free < SPARE:
        raise RuntimeError("the hard drive is nearly full")


def run():
    ready()
    with (FOLDER / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        partial = FOLDER / ".partial"
        partial.unlink(missing_ok=True)
        mounts = [f"{path}:/source/{name}:ro" for name, path in SOURCES.items()]
        try:
            pipe(container("snapshot", *mounts), gpg("--symmetric", "--cipher-algo", "AES256", "--output", str(partial)))
            with partial.open("rb") as file:
                os.fsync(file.fileno())
            result = json.loads(pipe(gpg("--decrypt", str(partial)), container("verify")))
            name = f"homelab-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.tar.gpg"
            partial.rename(FOLDER / name)
        finally:
            partial.unlink(missing_ok=True)
        for old in surplus(os.listdir(FOLDER)):
            (FOLDER / old).unlink()
    print(f"{name} {(FOLDER / name).stat().st_size / 1e6:.0f} MB, restored and checked {result}")


ALERT = """
import sys, time
from datetime import datetime, timedelta
from app import automations, nova_config
now = datetime.now(nova_config.zone())
due = max(now, now.replace(hour=9, minute=0, second=0, microsecond=0))
key = f"backup-failed-{now:%Y-%m-%d}"
with automations.connection(transaction=True) as db:
    automations.insert(db, key, None, due, "Last night's backup failed", sys.argv[1], "reminder")
    db.execute("UPDATE personal_reminders SET expires=? WHERE id=?", ((due + timedelta(hours=12)).timestamp(), key))
"""


def alert(reason):
    """Tell Luke through NOVA, which waits for morning and for Focus to end."""
    subprocess.run(["docker", "exec", "assistant", "python", "-c", ALERT, f"Your data is not backed up for last night. Reason: {reason}."[:300]],
                   check=False, timeout=60)


def restore(archive, folder):
    folder = folder.absolute()
    folder.mkdir(mode=0o700)  # Refuses a folder that already exists.
    print(pipe(gpg("--decrypt", str(archive)), container("extract", f"{folder}:/target")).strip())


SERVICE = f"""[Unit]
Description=Nightly encrypted homelab backup

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I {INSTALLED} run --alert
Nice=10
IOSchedulingClass=idle
TimeoutStartSec=1h
"""
TIMER = """[Unit]
Description=Nightly encrypted homelab backup

[Timer]
OnCalendar=*-*-* 04:30:00 America/New_York
Persistent=true

[Install]
WantedBy=timers.target
"""


def install():
    # An installed copy keeps working whatever branch the checkout is on.
    INSTALLED.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copyfile(__file__, INSTALLED)
    units = HOME / ".config/systemd/user"
    units.mkdir(parents=True, exist_ok=True)
    (units / "homelab-backup.service").write_text(SERVICE)
    (units / "homelab-backup.timer").write_text(TIMER)
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "homelab-backup.timer"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["run", "list", "restore", "install", "snapshot", "verify", "extract"])
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--alert", action="store_true", help="tell NOVA if the backup fails")
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "snapshot":
        snapshot(Path("/source"), sys.stdout.buffer)
    elif args.action == "verify":
        with tempfile.TemporaryDirectory() as work:
            extract(sys.stdin.buffer, work)
            print(json.dumps(verify(Path(work))))
    elif args.action == "extract":
        extract(sys.stdin.buffer, "/target")
        print("Restored and checked", verify(Path("/target")))
    elif args.action == "restore":
        if len(args.paths) != 2:
            parser.error("restore needs an archive and a new folder")
        restore(*args.paths)
    elif args.action == "list":
        for name in sorted(n for n in os.listdir(FOLDER) if NAME.fullmatch(n)):
            print(f"{name}  {(FOLDER / name).stat().st_size / 1e6:.0f} MB")
    elif args.action == "install":
        install()
    else:
        try:
            run()
        except Exception as problem:
            if args.alert:
                alert(problem if isinstance(problem, RuntimeError) else type(problem).__name__)
            raise


if __name__ == "__main__":
    main()
