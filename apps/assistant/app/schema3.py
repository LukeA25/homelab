"""Append-only conversation schema. Older release SQL stays byte-identical."""

SQL = """
CREATE TABLE threads(id TEXT PRIMARY KEY, device TEXT NOT NULL, updated REAL NOT NULL, checkin TEXT);
CREATE INDEX thread_recent ON threads(device,updated);
CREATE TABLE thread_sessions(session TEXT PRIMARY KEY REFERENCES sessions(id),thread TEXT NOT NULL REFERENCES threads(id));
CREATE INDEX thread_children ON thread_sessions(thread);
INSERT INTO threads SELECT 'th_' || id,device_id,last_activity,NULL FROM sessions;
INSERT INTO thread_sessions SELECT id,'th_' || id FROM sessions;
CREATE TABLE session_summaries(session TEXT, revision INTEGER, first_turn INTEGER,last_turn INTEGER, summary TEXT, PRIMARY KEY(session,revision));
INSERT INTO session_summaries SELECT s.id,1,min(t.id),max(t.id),s.summary FROM sessions s LEFT JOIN turns t ON t.session_id=s.id WHERE s.summary IS NOT NULL GROUP BY s.id;
CREATE TABLE thread_updates(thread TEXT,job TEXT,revision INTEGER,PRIMARY KEY(thread,job,revision));
CREATE TABLE chat_requests(thread TEXT, token TEXT, digest TEXT, session TEXT, state TEXT, PRIMARY KEY(thread,token));
CREATE UNIQUE INDEX one_generation ON chat_requests(thread) WHERE state='running';
CREATE TABLE chat_events(seq INTEGER PRIMARY KEY AUTOINCREMENT, thread TEXT, token TEXT, payload TEXT);
CREATE INDEX chat_cursor ON chat_events(thread,seq);
CREATE TABLE memory_links(memory TEXT, related TEXT, relation TEXT, PRIMARY KEY(memory,related,relation));
CREATE TABLE category_history(seq INTEGER PRIMARY KEY, ts REAL, operation TEXT);
CREATE TABLE memory_sources(memory TEXT, source TEXT, PRIMARY KEY(memory,source));
INSERT INTO memory_sources SELECT memory_id,source FROM memory_evidence;
CREATE TABLE forgotten(digest TEXT PRIMARY KEY);
CREATE TABLE imported_turns(turn INTEGER PRIMARY KEY, conversation TEXT, node TEXT);
CREATE TABLE import_progress(source TEXT PRIMARY KEY, digest TEXT, state TEXT, session TEXT, updated REAL);
CREATE TABLE embeddings(memory TEXT, revision INTEGER, model TEXT, vector BLOB, PRIMARY KEY(memory,model));
CREATE TABLE model_usage(id TEXT PRIMARY KEY, ts REAL, purpose TEXT, model TEXT, input INTEGER, output INTEGER, cost REAL, escalated INTEGER, state TEXT, elapsed REAL);
"""
