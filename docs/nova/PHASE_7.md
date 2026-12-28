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
| `main` brought up to date | Pending |
| Scheduled backups off the NOVA disk | Pending Luke's choice of destination |

The repository stays public by Luke's decision. It is view only for everyone else: pull requests are limited to collaborators, and issues, projects and the wiki are off. Anything private belongs outside it.

## After the iPhone app

Automatic paired releases with rollback, testing only what changed, versioned images with recorded digests, migration checks before release, templates and the wider documentation pass. Section "Phase 7" of the [architecture](../../NOVA_V2_ARCHITECTURE_AND_IMPLEMENTATION.md) stays the full list, including its acceptance checks.

## Working on a change

Work on a branch, push it and open a pull request. Run the same checks locally with `scripts/test.sh`. NOVA itself is still released by hand as a gateway and engine pair.
