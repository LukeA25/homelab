# Training journal

Training guidance and source references are in [TRAINING_PRINCIPLES.md](TRAINING_PRINCIPLES.md). The project roadmap remains in [GYM_MASTER_DESIGN.md](../../GYM_MASTER_DESIGN.md).

The phone app saves each workout event to the browser first and syncs it to a SQLite journal on the homelab. Routine edits and session changes have separate histories. Finished sessions retain their original plan. Progress and Body recompute from corrected working sets.

## Running locally

From this directory, run `python3 server.py`. The default address is `127.0.0.1:8015` and the development database is `/tmp/gym-dev.db`. Restart the development Python process after backend edits. From another computer connected over Tailscale, run `ssh -N -L 8015:127.0.0.1:8015 landerson@100.101.135.109`, then open `http://localhost:8015` on that computer. Offline shell support needs localhost or HTTPS and an initial online visit.

## Training features

Select a template and duration on Home. Weekly availability uses actual dates, direct working-set timestamps and projected work at earlier windows. The planner budgets setup and rest using versioned defaults in static/rules.json. It initially proposes up to four exercises with two working sets each. Coach contains the routine editor and mapping editor. Keep distinct equipment variants under separate names. Unknown mappings need review. A machine change or a different load convention should receive a new name.

Train supports pausing, duration changes, paired exercises, editing outstanding work, skips, substitutions and fatigue adjustments. Log RIR if known. Progression requires an available increment and comparable completed exposures. Body shows muscle coverage by date range and voluntary bodyweight history. Progress includes set correction, strength trends, the calculator and a JSON export, including any unsynced entries. Preserve that export if two devices edit the same session concurrently.

## Deployment and recovery

The Compose stack mounts /srv/appdata/gym-app at /data and publishes port 8015 on loopback. Stop the development server before binding that same port. To carry trial data into production, stop writes, back up the trial database with SQLite's .backup command and restore the snapshot to /srv/appdata/gym-app/gym.sqlite before the first production start. Browser data belongs to its origin. Sync the development journal before switching to the HTTPS host.

The Caddy route for gym.home.arpa uses the standard gym gate. Verify DNS and the device's app.gym scope. Nova report and goal reads require gym.read and a matching GYM_NOVA_TOKEN on both services. Gym is outside the routine stack list. Apply each live stack or DNS change under the repository's approval rules. Verify /api/health, a gated page, an unauthorized Nova read and authorized retrieval of the saved report. Roll back the affected service using the previous image/configuration and the database snapshot. See the root AGENTS.md for the SSH and Portainer recovery paths.

From the repository root, create a consistent snapshot during normal use with
`docker compose -f compose/gym-app/docker-compose.yaml exec -T gym-app python backup.py --directory /data/backups`.
The command checks SQLite integrity and the journal and report tables before publishing a private snapshot under /srv/appdata/gym-app/backups. Keep a separate copy off the host for disk failure recovery. Snapshot creation is on demand.

For recovery, stop the Gym service and move its current gym.sqlite and any matching -wal, -shm or -journal sidecars together into a separate recovery directory. Copy the chosen snapshot into /srv/appdata/gym-app/gym.sqlite with the original database ownership and mode, then start Gym. Confirm Docker reports healthy and inspect a known session and archived review. To undo, stop Gym, move the restored database and its sidecars aside, reinstate the original files and start Gym again.

## Coach and review configuration

Set OPENAI_API_KEY on the gym service to enable model responses. GYM_MODEL selects the model. Normal set logging uses the local planner. Coach attendance changes require explicit application. Live workout advice is advisory and discarded if the session changes before it returns.

DISPLAY_TZ defaults to America/Chicago. The scheduler stores a review per Sunday, using a 09:45 local cutoff. With no model key it saves a numerical summary. For Phase 2 set GYM_OUTBOX_TOKEN on Gym and the gateway. Gym queues a review by period through the gateway. A delivered value of 1 records handoff to NOVA. Existing -1 entries require reconciliation. GYM_NOTIFY_FIRST_SUNDAY sets the first eligible report date so activation preserves older reports in the archive without sending them. The recipient needs a Nova push subscription. A report can be retrieved in Progress or through Nova's get_gym_weekly_review capability. No real push is required for tests.

A reviews.delivered value of 0 means pending, 1 means at least one push was accepted and -1 means the outcome is unknown. If a send times out or the process dies during handoff, check the phone and delivery logs before manually requeuing that period. This prevents an automatic duplicate after an ambiguous send.

## Verification

Run `python3 -m unittest -v` and `node test_training.mjs` here. With Playwright and Chromium available, run `node test_phone.cjs` for the mobile workout and editor scenarios. Set CHROMIUM_PATH to select a system Chromium. It starts its own loopback service and temporary database. Use a physical phone to verify background behavior, touch targets and offline recovery through the production hostname.
