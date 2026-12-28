"""Drafts are gateway-owned. Reversible changes share the events transaction."""

SQL = {
    "nova.db": """
CREATE TABLE action_drafts(id TEXT PRIMARY KEY REFERENCES jobs(id), device TEXT, thread TEXT,
 revision INTEGER, expires REAL, payload TEXT, UNIQUE(device,thread))
""",
    "events.db": """
CREATE TABLE action_history(id TEXT PRIMARY KEY, device TEXT, scopes TEXT, title TEXT, created REAL,
 state TEXT, payload TEXT);
CREATE INDEX history_owner ON action_history(device,created);
CREATE TABLE calendar_parts(calendar TEXT, parent TEXT, uid TEXT, role TEXT, start TEXT, end TEXT,
 etag TEXT, PRIMARY KEY(calendar,uid));
CREATE INDEX calendar_parent ON calendar_parts(calendar,parent);
CREATE TABLE calendar_batches(id TEXT PRIMARY KEY,device TEXT,created REAL,state TEXT,request TEXT,result TEXT)
""",
}
