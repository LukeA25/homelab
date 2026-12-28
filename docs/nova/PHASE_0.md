# Phase 0 audit and recovery notes

Observed 2026-12-21 UTC against main at `7a3ca82`. See [the scorecard](BUILD_STATUS.md) for gate status. The [December 20 review](IMPLEMENTATION_DECISIONS.md) is historical. The V2 preflight companion could not be located in the checkout, local history, home directory or a Drive filename search. Review it if supplied.

## Source and running services

Compared relative paths and SHA-256 contents in running containers against the checkout. For shared assistant images the sample covers `app`, `seed` and `static`. For the others it covers `app`. Excluded bytecode. IDs below are Docker image IDs truncated to 12 characters. They identify the inspected local images. Build commits and installed dependency parity remain unknown.

| Service | Image | Evidence and difference |
|---|---|---|
| assistant | 60fd13603178 | 38 of 50 files match. Missing automation_planner.py and automations.py. Changed bootstrap, calendar_events, calendar_service, capabilities.yaml, engine, event_engine, main, notifications, nova_config and tools. Health 200. |
| nova-engine | e3cfec2ad82d | 50/50 match. Zero rules, personal reminders, dated plans, planner runs and consumed rules. Calendar cache timestamp advanced from 03:42 to 04:12. No CalDAV request made for this audit. |
| nova-auth | 234770a4a95b | 18/50 match. authsvc.py, devices.py and store.py match. 21 missing files, including live, sessions, planning and calendar code. 11 changed, including auth.py, dispatch, config, registry YAML and static client assets. Its entry point is authsvc. |
| ops-runner | b7af8c96d283 | 1/2 match. main.py still allows Notify and protects the engine. No routine or manual environment override observed. Source reverses those classifications. Both keep runner and worker manual. |
| notify | c6fae04d3b45 | 5/5 match. Health 200. Subscription rows by app show 8 Nova, 1 Homework, 1 other. Rows do not establish active phones. |
| dashboard | 0f0ea77e979e | 15/15 backend files match. 42/48 static files byte-identical to a fresh local build. Live bundle includes voice start, Homework and a separate Gym host. Dependency resolution and build environment can affect the remaining six. |
| agent-worker | cfd87ee207ad | 3/3 match. Repo mounted writable, no Docker socket. |

Source registry has 33 automatic and 3 approval entries. Gateway has 29 and 3. The missing four are `list_reminders`, `change_reminder`, `change_automation` and `record_reminder_plan`. Ran the live registry filter for synthetic scopes and the current grant sets, without using device credentials. Three active voice grants each see 32 tools and three other active grants see zero. A Theology-only fixture sees zero. No session was opened to test provider-side tool discovery. Source approvals cover worker changes, operations execution and calendar creation.

Other running images from Docker inspection follow.

| Component | Image ID | Component | Image ID |
|---|---|---|---|
| Caddy | 4851e54a46b2 | Pi-hole | 8ea95136e7c8 |
| Gym | f3530ed46d14 | Homework | b2d10eb0351e |
| Guitar | 94beab6ccd40 | Learning | f2c92534964f |
| Theology | 1709085c64cf | Finance | fb3c75e39250 |
| Uptime Kuma | 70233f4acb51 | Home Assistant | 14931c6b1375 |
| Jellyfin | aefb67e6a7ff | Portainer | d27f76194b71 |
| Local internships app | c0e557da934b | | |

19 running initially, then 20 after Pi-hole recovery. Three exited development/test containers left untouched. All inspected stack containers have `unless-stopped`. No Docker-managed volumes listed. Persistent data uses host binds. Local HTTP health probes returned 200 JSON for Guitar, Theology (`/health`), dashboard, Homework, gateway, Notify, Learning and Gym. Finance returned HTML for `/api/health` via SPA fallback. Treat Finance readiness as unknown.

## Safety manifest and call paths

The [approval inventory](../../AGENTS.md) governs operations. The following dependencies explain the impact.

- Tailscale client → Pi-hole → Caddy on 443 → `edge`. The [Caddyfile](../../compose/caddy/Caddyfile) imports local private routes. A reload can affect every app. The single existing Funnel destination is the guest listener on loopback 8010. No personal public fallback was enabled.
- `auth.home.arpa` issues SSO and single-use 60-second callback codes. Host cookies default to 180 days. Each verification rechecks device revocation and app scope. Six active, four revoked including legacy. Device records have no expiry column. Tailscale reported host key expiry 2027-06-18 UTC. Phone key expiry and certificate renewal were not tested.
- `nova.home.arpa` uses dashboard for Home, icons and manifest. Home requires app.home. Scoped prefixes strip /homework, /learning, /theology, /guitar or /finance before forwarding. Gym remains at gym.home.arpa. There is no /gym mapping. Notify scripts are public on this origin and its other /__notify routes currently check app.homework. Confirm intended scope before changing it. Anonymous loopback HTTPS probes with explicit host resolution returned 401 for Home, each app prefix, Gym host and Notify. TLS trust was checked separately by Luke opening Home.
- Home voice → gateway /api/live/start and conversation status/end → host cookie and origin checks through nova-auth → nova.voice → WebRTC with gateway sideband → registry, dispatch, scoped handler and approval binding. [liveVoice.js](../../apps/dashboard/frontend/src/nova-home/liveVoice.js) obtains media and negotiates a peer. No explicit first-word buffer/replay found. Session duration and cost fields cannot measure tap-to-first-audio. The assistant hostname routes control, TV, rooms, system and kiosk traffic through dashboard and gates last-turn reads at Caddy. Keep the gateway loopback-only because its last-turn handlers rely on that gate.
- Gateway → Home Assistant light/weather services, dashboard finance summary, Homework GET/POST /api/assignments, Gym /api/nova/goals and /api/nova/review, Learning /api/workspace. Calendar uses the engine socket for discovery, search and approved create. Guitar and Theology still have app surfaces. No money movement. Dashboard [system sampler](../../apps/dashboard/app/integrations/system.py) reads /proc and disk every four seconds with a 60-sample history for /api/system.
- Gateway → `nova-internal` → worker /query or approved /jobs → status by ID. Worker uses homelab-ops → runner. Only the gateway can execute a pending protected request through /requests/{id}/execute. Portainer also mounts the host Docker socket. Preserve independent recovery. Never use the live runner's outdated Notify classification.
- Shared assistant source affects three services. The deploy script can update the engine alone. Require a paired compatibility check before shipping a shared schema or contract. Never restart the runner through itself or the worker. Dashboard, gateway, auth, Notify, Caddy, Pi-hole, networks and host changes each need the applicable approval.

## Data owner map

Paths below are relative to `/srv/appdata/nova` unless specified. See [V2 §2.1](../../NOVA_V2_ARCHITECTURE_AND_IMPLEMENTATION.md#21-authority-and-storage) for intended ownership.

| Authority today | Evidence and write path | V2 disposition |
|---|---|---|
| Gateway devices and decisions | auth/devices.db devices, nova.db approvals. Auth mounts only auth read-only. | Keep scoped registry in code, revocation and approval binding. Protect credentials separately. |
| Gateway and engine | conversations.db sessions, turns and memory_fts. Gateway appends turns, engine closes idle sessions and claims memory work. | Keep transcript and evidence. Model-independent memory records and projections later. |
| Gateway explicit edits, engine observations | context/*.md, history/context-versions, history/observations.jsonl, nova-config.yaml, logs/operations.jsonl and state-changes.jsonl | Preserve audit and raw history. Separate trusted settings from editable knowledge. Migrate with one writer per record. |
| Rules and scheduling | automations.md, events.db events, personal_reminders, automation_plans, planner_runs, consumed_automations, focus, notifications, monitors and monitor_events. place_reports is created on demand and absent at inspection. | Extend claims, expiry, retries and deduplication. Replace one occurrence per rule/day with durable occurrence IDs later. |
| Engine outbox and Notify transport | 104 homework slots, 17 submitted, 3 superseded, 1 expired. Homework targets homework. Focus freshness gates the outbox. Notify owns subscriptions and VAPID data under /srv/appdata/notify. | Centralize delivery. Gym reviews.py is configured to POST directly with app nova and URL /, bypassing Focus. Audit external callers before cutover. Submission alone cannot establish display. |
| Domain apps | Homework owns /home/landerson/homework-test/data shared with Shortcuts and mounted read-only by dashboard. Finance, Guitar, Learning, Theology, Gym, dashboard and local internships use their own appdata trees. iCloud owns events, calendar/upcoming.json is a cache. | Keep detailed records with each owner. Link tasks and centralize shared goal/activity semantics later. |
| Operations and infrastructure | Worker jobs and runner requests use separate appdata. Caddy data/config, Pi-hole state, HA config, Kuma, Portainer, Jellyfin config/cache and /srv/media have independent lifecycles. | Back up separately. Exclude sockets, ephemeral caches and generated credentials from source control. |

All 19 skipped sessions lacked a user turn, matching [sessions.end](../../apps/assistant/app/sessions.py). All 25 completed sessions had one or more. No failed jobs at inspection. Six retained engine completion lines could be classified, four with no observation or model update and two with an observation or model proposal. The session table cannot separate confirmed writes from no-change for all 25. Keep this gap for Phase 3. No inference about recall quality.

## DNS and independent recovery

Luke confirmed independent access by IP or console. SSH port 22 was listening, ssh.socket enabled, Portainer HTTPS on 9443 returned 200. Docker and tailscaled were active and enabled. The host used systemd-resolved and LAN DNS with Tailscale DNS acceptance off. MagicDNS was enabled tailnet-wide. The advertised resolver was 100.101.135.109 with no home.arpa-only restriction observed. During the outage the host resolved example.com while private resolution failed. Luke restored phone browsing by disabling client DNS. After recovery he re-enabled it and confirmed both example.com and NOVA Home loaded.

1. From LAN or Tailscale use SSH by IP, or use the console. Check `ip -4 addr`, `tailscale dns status`, `docker ps -a --filter name=pihole`, `docker port pihole` and `docker inspect --format '{{.HostConfig.NetworkMode}} {{json .NetworkSettings.Ports}}' pihole`. Never print full container configuration.
2. Initial exit 128 reported that 100.101.135.109 was unavailable for TCP 53 at startup. Luke approved one `docker start pihole`. Internal DNS answered, yet Docker showed zero attached networks and no published ports. Both host IPs refused requests. Luke separately approved `docker network connect pihole_default pihole`. This restored existing LAN and Tailscale TCP/UDP 53 plus admin 8080 on all interfaces. No Compose recreation, DNS record edits, reboot or Tailscale change by the agent.
3. Verify `dig @100.101.135.109 nova.home.arpa`, repeat with +tcp and with @192.168.1.156, and query example.com through each resolver. All passed. Auth, assistant, Gym and Home resolved to the tailnet IP. Anonymous Home returned 401. Verify again from a phone off the LAN after future changes.
4. If the attachment causes harm, use independent access and request approval for disconnecting just that bridge. Stopping Pi-hole is a separate approval. Either can break resolution. Client DNS off temporarily restores ordinary browsing when its normal resolver works. [Tailscale split DNS](https://tailscale.com/docs/reference/dns-in-tailscale) for home.arpa is an option if Luke wants public queries independent of Pi-hole. It changes filtering behavior and requires a decision.

**Do not recreate Pi-hole from this checkout.** Compose omits the LAN binding, references an absent .env and differs in dnsmasq mounts. Its list lacks several live names including auth and assistant. Preserve the 17 live names and both addresses. Reconcile those differences before any approved maintenance. The unavailable-address failure is consistent with startup ordering. Verify both IPs are ready before starting DNS.

**Boot fix · 2026-12-28** — The same failure followed a restart. Docker started at 21:11 and Tailscale connected at 21:12. `docker start pihole` and `docker network connect pihole_default pihole` restored DNS. Luke then added `/etc/sysctl.d/90-pihole-boot.conf` with `net.ipv4.ip_nonlocal_bind = 1`, which lets Pi-hole reserve an address before it exists. An isolated bind test failed without the setting and passed with it. A reboot test is pending. To undo it, remove the file and reboot.

In a local maintenance window with Luke present, confirm firmware AC recovery at the physical console, record the existing setting and agree on the desired power-on behavior. After approval test power return, LAN and tailnet IP assignment, SSH, Docker, DNS over both protocols, Caddy, app login, voice and monitoring. Use console recovery if routing fails. No firmware or boot setting changed. Kuma had eight active monitors with latest heartbeat status 1. Three Nova monitor records and four transitions do not prove coverage of external DNS or power loss.

## Host baseline

Ubuntu 26.04 LTS, AMD A10-7800, four logical CPUs, AVX present, AVX2 absent. 6,361 MiB visible, 2,940 MiB available, 4,095 MiB swap unused. Uptime 26h, load averages 2.45 / 1.60 / 1.22. Root and appdata share a 98 GiB filesystem with 28 GiB available on a 238.5 GiB SSD. Media had 1.7 TiB available on a separate rotational disk. One Docker sample showed gateway 61 MiB, engine 102 MiB, HA 469 MiB and each running service under 1% CPU. These are spot readings. No embedding benchmark, CPU saturation test or voice p50/p95 measurement was performed.

## Backup and restore procedure

The initial full-state rehearsal used `docker exec -i nova-engine python -B - --source /data < scripts/nova-backup.py`. It ran on the engine's private temporary filesystem using read-only SQLite input connections. It produced standalone snapshots via the SQLite backup API, copied the snapshot tree to a separate restore directory, compared all 25 files byte for byte, and checked integrity, foreign keys and every table count in both copies. No online service used the restored data. Temporary copies were removed.

| Restored store | Snapshot and restore counts |
|---|---|
| auth/devices.db | 10 devices |
| nova.db | 8 approvals |
| conversations.db | 44 sessions, 357 turns, 342 FTS entries |
| events.db | 104 events, 21 notifications, zero personal reminders and planner runs |

### Retained database backup

On 2026-12-21 at 04:25:40 UTC the backup began with Luke’s approval to create a separate local key. The engine ran `scripts/nova-backup.py` via standard input with `--source /data --databases-only --output` targeting a new private directory in its temporary filesystem. The script opened the four databases read-only and used the SQLite backup API. No service stopped. The database snapshots and SHA256SUMS were streamed to GnuPG for AES-256 symmetric encryption on the host.

The retained archive is `~/nova-backups/nova-20261221T042540Z.tar.gpg`. Its key lives separately under `~/.local/share/nova-backup-keys/` with the same identifier and a .key extension. Both directories are mode 0700 and both files are 0600. The archive SHA-256 is `2474eb9e9ca201480c0272e7286255f1d124b37cbce0dd4b1a8256057ccb6781`. Decrypting the retained file into a second fresh temporary directory verified all four checksums, integrity, foreign keys and the counts above. Temporary plaintext was removed. The retained archive contains only the four databases and their checksums. Both archive and key depend on this host. Protect the key separately before retiring the host.

To verify this archive from the repository root, run the following in a fresh Bash process on the host. Use a private temporary filesystem. This command never starts a service or restores over live data.

```bash
id=nova-20261221T042540Z
set -euo pipefail
umask 077
: "${id:?Set id to the checkpoint name without .tar.gpg}"
archive="$HOME/nova-backups/$id.tar.gpg"
key="$HOME/.local/share/nova-backup-keys/$id.key"
work=$(mktemp -d /tmp/nova-verify.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
export GNUPGHOME="$work/gpg"
mkdir "$GNUPGHOME" "$work/restore"
gpg --no-options --batch --no-symkey-cache --pinentry-mode loopback \
    --passphrase-file "$key" --decrypt "$archive" > "$work/snapshot.tar"
tar --no-same-owner -xf "$work/snapshot.tar" -C "$work/restore"
(cd "$work/restore" && sha256sum -c SHA256SUMS)
python3 -B - "$work/restore" <<'PY'
from pathlib import Path
import runpy, sys
backup = runpy.run_path("scripts/nova-backup.py")
root = Path(sys.argv[1])
for name, required in backup["DATABASES"].items():
    rows = backup["validate"](root / name, required)
    print(name, {t: rows[t] for t in required})
PY
```

### Before migrating production

Per-database consistency does not guarantee one instant across stores. Before a real migration, obtain the relevant approvals, record image IDs and revisions, pause all affected writers and delivery, and run as the data owner on the host. Use a new destination on approved protected storage outside the repo and live tree.

```sh
python3 scripts/nova-backup.py --source /srv/appdata/nova --output "$NEW_PRIVATE_CHECKPOINT"
```

This requires access to WAL sidecars and private files. Keep the checkpoint encrypted and verify a second recovery copy. Record the checkpoint identity and counts privately. The script includes settings, context, history, logs and rules. It excludes calendar cache/socket, separate service volumes, deployment secrets and host configuration. The retained database-only backup predates any migration. A full recovery schedule and independent off-host copy remain open. Finance has dated backups and Gym has a backup directory and tested snapshot code. No general homelab backup timer was identified. Those observations cannot establish retention or full coverage.

For rollback, keep writers stopped under approval, preserve the failed tree, restore the complete checkpoint to a new empty owner-restricted location, verify counts and file ownership, and reconcile outstanding approvals and ambiguous deliveries before enabling dispatch. Switch the entire consistent tree and compatible prior images together under approval. Never overlay old WAL files. Recheck scopes, calendar refresh, health and the phone flow. Back up app databases with their own consistent snapshot tools, include the Homework shared path and versioned files. Protect Notify VAPID and subscription state, Caddy CA, device hashes, deployment environment, private routes, HA and host credentials separately. A full host or secret restore remains untested.

## Repeatable baseline

Run from repository root with Bash, Python 3.12 via uv, Node 22 and npm. No separate project lint scripts were found in the six web frontends. The production builds include TypeScript checks.

```bash
bash scripts/nova-smoke.sh
git diff --check
export UV_CACHE_DIR=/tmp/nova-uv
for app in assistant ops-runner agent-worker gym-app learning-app theology-app; do
  (
    cd "apps/$app" || exit 1
    deps=(--with pytest --with httpx)
    if test -f requirements.txt; then deps+=(--with-requirements requirements.txt); fi
    if test -f connector/requirements.txt; then deps+=(--with-requirements connector/requirements.txt); fi
    if test "$app" = assistant; then deps+=(--with pytest-asyncio); fi
    export DATABASE_PATH="$(mktemp -d)/test.db"
    uv run --no-project --python 3.12 "${deps[@]}" python -m pytest -q -p no:cacheprovider
  ) || exit 1
done
node --test apps/learning-app/voice-ui/*.test.mjs apps/gym-app/test_training.mjs
# Requires Playwright, Chromium and its shared libraries
node apps/gym-app/test_phone.cjs
```

For each of dashboard, finance-app, guitar-app, homework-app, learning-app and theology-app, build in scratch space so tracked dependencies and dist remain unchanged.

```bash
set -eo pipefail
for app in dashboard finance-app guitar-app homework-app learning-app theology-app; do
  work=$(mktemp -d)
  tar -C "apps/$app/frontend" --exclude=node_modules --exclude=dist --exclude='.env*' -cf - . | tar -C "$work" -xf -
  (
    cd "$work"
    action=install
    if test -f package-lock.json; then action=ci; fi
    npm "$action" --ignore-scripts --no-audit --no-fund
    npm run build
  )
done
```

| Check | Baseline result |
|---|---|
| pytest | Assistant 102, runner 9, worker 6, Gym 10, Learning 22, Theology 4. All 153 passed. Deprecation warnings include FastAPI lifecycle and test cookies. |
| Extra tests | Theology reference parser passed. Standalone NABRE and CCC parser checks returned 0 with their EPUB paths mapped read-only to the host library. Five Node files passed. Existing Gym Playwright test passed on loopback with disposable SQLite including offline completion and sync. |
| TypeScript and Vite | All six builds passed. Finance emitted a large-chunk warning. Dashboard and Finance lack lockfiles. 7,113 tracked node_modules paths are deferred to Phase 7. |
| New checks | Deploy simulation first reproduced worker, HA and Portainer automatic selection. After the allowlist fix protected, mixed, shared, initial-push and missing-base cases passed. Backup fixture passed committed-WAL, restore, missing-table, database-only, file permission and unsafe destination checks. Smoke reran 48 assistant tests successfully. |

Environment failures resolved during the run included sandbox npm DNS denial and a stalled in-process FastAPI request (isolated reruns with host networking), Theology defaulting to /data (temporary DATABASE_PATH), and missing Chromium libraries (downloaded and unpacked into /tmp only). No product test failures remained. No paid model call, production test push, real calendar write, CI rerun or production build/deployment was issued.

For a repeat comparison, use `git status --short`, `git rev-parse HEAD`, `docker ps -a`, and `docker inspect --format '{{.Name}} {{.Image}} {{.HostConfig.RestartPolicy.Name}}' CONTAINER`. Compare file hashes from `docker exec assistant sh -c 'find app static seed -type f ! -path "*/__pycache__/*" -exec sha256sum {} +'` against the same find command under apps/assistant. Repeat for engine and auth, and limit paths to app for the other images. Inspect only allowlisted operational fields. Do not dump environment or logs.

GitHub returned zero open issues and nine successful push runs across the ten latest first-parent commits queried. [HEAD run 48778417743](https://github.com/LukeA25/homelab/actions/runs/48778417743) succeeded. All 25 retained local worker job summaries said Succeeded. The self-hosted runner was active. No failing job was identified. Obtain the specific run URL if a failure recurs. The sole [workflow](../../.github/workflows/deploy.yml) hard-resets this checkout and deploys by path without tests. Before this patch a failed git diff could also report success. Neither issue is evidence of the cause of an unspecified failed run.
