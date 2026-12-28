"""Check-in decisions join the event store. Visual revisions join conversation history."""

SQL = {
    "events.db": """
CREATE TABLE pass_decisions(
 event TEXT, ordinal INTEGER, kind TEXT NOT NULL, local_day TEXT NOT NULL, mode TEXT NOT NULL,
 input TEXT NOT NULL, action TEXT NOT NULL, reason TEXT NOT NULL, rationale TEXT, title TEXT,
 body TEXT, sources TEXT NOT NULL, flags TEXT NOT NULL, at REAL, decided REAL NOT NULL,
 PRIMARY KEY(event,ordinal));
CREATE INDEX pass_days ON pass_decisions(local_day,kind)
""",
    "conversations.db": """
CREATE TABLE artifacts(id TEXT PRIMARY KEY, device TEXT NOT NULL, thread TEXT, title TEXT NOT NULL,
 revision INTEGER NOT NULL, scopes TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX artifact_owner ON artifacts(device,updated);
CREATE TABLE artifact_revisions(artifact TEXT REFERENCES artifacts(id), revision INTEGER, parent INTEGER,
 job TEXT UNIQUE NOT NULL, spec TEXT NOT NULL, digest TEXT NOT NULL, request TEXT NOT NULL,
 changes TEXT NOT NULL, sources TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(artifact,revision));
CREATE TABLE artifact_requests(job TEXT PRIMARY KEY, artifact TEXT NOT NULL, device TEXT NOT NULL,
 thread TEXT, base INTEGER, request TEXT NOT NULL, scopes TEXT NOT NULL, preview TEXT,
 fence TEXT, created REAL NOT NULL);
CREATE INDEX artifact_builds ON artifact_requests(artifact)
""",
}
