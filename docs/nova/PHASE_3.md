# Phase 3 · Conversation continuity and memory

Local candidate. Keep the running Phase 2 pair until a coordinated release.
Check [the evidence ledger](BUILD_STATUS.md) and [independent recovery](PHASE_0.md)
before a release. The original preflight companion remains unavailable.

## Contracts and ownership

- Home uses the existing origin-checked cookie. Thread and Memory routes require an enrolled device with both nova.voice and nova.memory. Jobs and approvals retain device ownership. Personal observations can be shared with other authorized devices. Full transcript search, quoted evidence and thread resume are device-specific.
- POST /api/v2/threads accepts fresh and optional checkin. It returns the current device's thread within 15 minutes or creates one. GET lists recent threads. GET /api/v2/threads/{id} returns a snapshot, event cursor, current request state and 40 turns. Use before with a turn ID to page backward.
- POST turns under a thread accepts text, a stable client token and optional strong selection. Reuse a token only for an identical transport retry. GET stream replays SSE using cursor or Last-Event-ID. On completion reload the authoritative snapshot. Stop ends generation. Close ends the text session and schedules memory processing. It allows an already submitted response to finish. An interrupted request remains interrupted across restart. Check actions before resubmitting.
- POST /api/live/start retains SDP and optional checkin, accepts thread_id on Home and returns thread_id separately from conversation_id. X tears down the peer and microphone. Talk resumes with a new provider session. Text and voice share thread-bound approvals and the existing dispatcher. Classic push-to-talk and /api/turn/text remain available.
- GET /api/v2/memory supports q. GET an individual ID for revisions and evidence. POST correct with text and revision. DELETE requires the expected revision and an X-Confirm-Deletion header matching the ID after user confirmation. Conversational correction and deletion require approval. The gateway defers approved deletion while voice or text generation is active and checks the binding, current scope and revision again.
- Correction preserves earlier versions. Forget removes that record, its indexes and links, replaces affected recaps with a neutral note and rebuilds the working projection. Conversation transcripts are never edited and stay searchable (Luke, December 28). Exact matching cannot identify every paraphrase, unrelated source copy or fact repeated in an independent profile. Check search and edit the explicit profile separately if necessary. Retained encrypted archives, external exports and historical operational records have separate retention. Reapply subsequent deletions before returning a restored backup to service.
- GET /api/v2/usage exposes voice spend, routing and text and memory estimates. Confirm [model availability](https://developers.openai.com/api/docs/models/) and [prices](https://developers.openai.com/api/docs/pricing/) against the actual project before activation. Estimates use standard short-context rates. Missing billing metadata is marked unknown. The configured voice gate remains separate from the stronger-model reservation. Deterministic reminders require no paid reasoning call.

## Local importer and retrieval

Run from the assistant environment with NOVA_DATA_DIR pointing at an isolated migrated copy. Keep exports outside the repository in private storage.

```sh
python -m app.history_import /private/path/conversations.json
```

Preview reports counts and estimated cost. Review and redact the source locally before any hosted use. Repeat --exclude with conversation IDs. The basic credential filter cannot detect all sensitive material. Only the active branch of each supported mapping is included. Assistant messages stay in the local history and are excluded from the extraction request. System and tool roles are omitted. The importer retains conversation and node IDs, role, source dates and content digests. It rejects malformed rows and stops on invalid JSON or oversized conversations.

After Luke authorizes processing the reviewed data, add --authorize-hosted-extraction DEVICE_ID and --batch 10. Repeating the command resumes by source digest. Changed sources are flagged for manual review. The existing engine claims the queued sessions, processes them in chunks and records progress. Check processed and rejected counts, sample the evidence, compare past and current facts, and exercise correction and deletion on a copy. The real export is pending.

Run python3 scripts/benchmark-nova-recall.py against synthetic fixtures. The sparse prototype learns word and topic associations from this small corpus. It runs offline at low priority. Keep automatic injection disabled until quality improves and combined voice and worker load is measured.

## Release and rollback

1. Check pending Phase 2 device evidence and active conversations. Verify independent SSH access. Retain the current gateway, engine, dashboard images, Caddy config, release marker, environment and exact revision. Inform Luke of the interruption to active sessions and delayed memory, planning and deliveries.
2. Build the gateway and engine together at the same immutable revision. Both must advertise protocol 3. Build Home and run Caddy adaptation. Test the staged provider account with synthetic input before switching models.
3. Quiesce writers, including auth enrollment. Take and encrypt a fresh full checkpoint following [Phase 1 recovery](PHASE_1.md), retain the separate key and verify a decrypted isolated restore. Run scripts/rehearse-nova.py against the offline snapshot in the assistant environment. Require successful repeated migration, integrity, history and rollback checks before changing production.
4. Run python -m app.migrations apply --target 3 --data-dir /data and the verify command in the new image with writers stopped. A version 3 upgrading marker supports interrupted resume. Never hand-edit migration checksums or the release marker.
5. Start the gateway and held engine, confirm matching revisions, schema and heartbeat through authenticated readiness. Check old voice and push-to-talk. Activate Home and narrow Caddy routes. Release the engine hold and verify readiness, jobs, delivery, device isolation and Focus. Keep legacy Gym access until sync is verified.
6. For a capture issue set nova-direct-audio to 1 in the affected browser's local storage, then reopen voice. For stronger-route issues set NOVA_ESCALATION_USD to zero in both services. For a failed release pause writers, preserve new data separately for reconciliation, restore the verified pre-migration checkpoint and matching previous images and routes. Verify voice, auth, reminders and independent access before releasing queues. Never run the schema 2 pair against schema 3.

## Physical acceptance

On iPhone and laptop record cold-start first words, mic cleanup, animation, first result and speech p50/p95. Use the nova-tap, nova-microphone, nova-connected and nova-speaking performance marks. Test closing X and resuming at two seconds with both pending and completed summaries. Ask “Do you have access to what we were just talking about?” without prompting a tool call. Compare New chat with explicit resume and test switching in both directions.

Use seeded project evidence for résumé and weekend questions and include an unrelated topic. Check date-sensitive correction, approved deletion, one background completion, no duplicate actions after reconnect, other-device isolation, quiet check-in responses, DND and model estimates. Record unsupported cases and unresolved gaps before closing Phase 3.
