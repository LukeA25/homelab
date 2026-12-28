"""Gateway execution state. The scheduler and calendar retain domain ownership."""

SQL = """
CREATE TABLE voice_work(
 id TEXT PRIMARY KEY REFERENCES jobs(id), call TEXT NOT NULL, delegation TEXT NOT NULL,
 span INTEGER NOT NULL, instruction TEXT NOT NULL, scopes TEXT NOT NULL,
 fence TEXT, effect INTEGER NOT NULL DEFAULT 0, result TEXT, delivery TEXT,
 delivered_at REAL, UNIQUE(call,delegation), UNIQUE(call,span));
CREATE INDEX voice_delivery ON voice_work(delivery,id);
CREATE TABLE voice_steps(
 job TEXT REFERENCES voice_work(id), ordinal INTEGER, tool TEXT, digest TEXT, state TEXT,
 PRIMARY KEY(job,ordinal));
ALTER TABLE action_drafts RENAME TO single_drafts;
CREATE TABLE action_drafts(id TEXT PRIMARY KEY REFERENCES jobs(id), device TEXT, thread TEXT,
 revision INTEGER, expires REAL, payload TEXT);
INSERT INTO action_drafts SELECT * FROM single_drafts;
DROP TABLE single_drafts;
CREATE INDEX drafts_owner ON action_drafts(device,thread,expires)
"""
