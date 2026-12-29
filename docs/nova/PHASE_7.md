# NOVA V2 · Phase 7 · Repository, tests and recovery

Luke split this phase on 2026-12-28. The part that protects existing work comes first, then the iPhone app and UI work in Phase 8, then the rest.

## Now

| Item | State |
|---|---|
| Tests on every push, on GitHub's machines | `.github/workflows/ci.yml` runs `scripts/test.sh` |
| Deploys wait for tests and never discard local work | `.github/workflows/deploy.yml` |
| Secret scan of every push | `ci.yml` |
| `main` needs a pull request with every check passing | Branch protection, for the owner too |
| Outside pull requests cannot run anything without approval | Actions settings. Only GitHub's own pinned actions may run |
| `main` brought up to date | Done 2026-12-28 in pull request 4. Finance, homework and theology deployed from it |
| Scheduled backups off the NOVA disk | Nightly to the hard drive since 2026-12-29. See below. No copy outside the house yet |

The repository stays public by Luke's decision. It is view only for everyone else: pull requests are limited to collaborators, and issues, projects and the wiki are off. Anything private belongs outside it.

## Nightly backups

`scripts/homelab-backup.py` runs at 4:30 AM Eastern from a systemd user timer and writes one encrypted archive to `/srv/media/backups/nightly`, on the hard drive. It covers `/srv/appdata`, the homework data and `compose/`, which holds the `.env` files git does not. Apps keep running. Pi-hole's query log, app caches and Home Assistant's logs are left out.

- **Proof.** Each run reads the finished archive back from the hard drive, compares every file, and checks the integrity and row counts of every database. An archive that fails is not kept.
- **Kept.** The newest archive for each of the last 14 days, 8 weeks and 12 months.
- **Failure.** NOVA sends a reminder at 9 AM. Nothing is sent if NOVA or Docker is down too. A drive that is not mounted stops the run, so nothing lands on the SSD.
- **Key.** `~/.local/share/nova-backup-keys/nova-20261221T042540Z.key` is on the SSD. Luke must keep a second copy in a password manager. Without it, losing the SSD makes every archive unreadable.
- **Older backups.** Verified copies of `~/nova-backups` and an encrypted copy of `~/finance-db-backups` are in `/srv/media/backups/older`.

```bash
python3 scripts/homelab-backup.py list
python3 scripts/homelab-backup.py restore /srv/media/backups/nightly/NAME.tar.gpg ~/restored
systemctl --user start homelab-backup.service        # back up now
journalctl --user -u homelab-backup.service -n 20    # last result
python3 scripts/homelab-backup.py install            # after changing the script
```

Restoring unpacks into a new folder and never touches live data. To put an app back, stop it, move its folder in `/srv/appdata` aside, copy the restored one in as root with `cp -a`, and start it.

## After the iPhone app

Automatic paired releases with rollback, testing only what changed, versioned images with recorded digests, migration checks before release, templates and the wider documentation pass. Section "Phase 7" of the [architecture](../../NOVA_V2_ARCHITECTURE_AND_IMPLEMENTATION.md) stays the full list, including its acceptance checks.

## Working on a change

Work on a branch, push it and open a pull request. Run the same checks locally with `scripts/test.sh`. NOVA itself is still released by hand as a gateway and engine pair.
