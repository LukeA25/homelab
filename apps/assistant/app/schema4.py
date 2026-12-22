"""Planning data is committed together with events and outbox changes."""

SQL = """
CREATE TABLE planning_imports(source TEXT PRIMARY KEY, target TEXT NOT NULL);
CREATE TABLE goals(id TEXT PRIMARY KEY, title TEXT NOT NULL, metric TEXT NOT NULL, unit TEXT NOT NULL,
 cadence TEXT NOT NULL, zone TEXT NOT NULL, start TEXT NOT NULL, deadline TEXT, source TEXT UNIQUE,
 revision INTEGER NOT NULL, archived INTEGER DEFAULT 0, intention TEXT);
CREATE TABLE goal_versions(goal TEXT REFERENCES goals(id), effective TEXT, target REAL CHECK(target>0),
 origin TEXT NOT NULL, PRIMARY KEY(goal,effective));
CREATE TABLE goal_pauses(goal TEXT REFERENCES goals(id), first TEXT, last TEXT,
 CHECK(last>=first), PRIMARY KEY(goal,first));
CREATE TABLE activities(id TEXT PRIMARY KEY, title TEXT NOT NULL, day TEXT NOT NULL, amount REAL NOT NULL,
 unit TEXT NOT NULL, confidence TEXT NOT NULL, revision INTEGER NOT NULL, source TEXT UNIQUE,
 recorded REAL NOT NULL, withdrawn INTEGER DEFAULT 0);
CREATE INDEX activity_dates ON activities(day,id);
CREATE TABLE activity_goals(activity TEXT REFERENCES activities(id), goal TEXT REFERENCES goals(id),
 PRIMARY KEY(activity,goal));
CREATE INDEX activities_by_goal ON activity_goals(goal,activity);
CREATE TABLE activity_corrections(activity TEXT REFERENCES activities(id), revision INTEGER,
 prior TEXT NOT NULL, changed REAL NOT NULL, PRIMARY KEY(activity,revision));
CREATE TABLE tasks(id TEXT PRIMARY KEY,title TEXT NOT NULL,detail TEXT,day TEXT,deadline TEXT,
 minutes INTEGER,priority TEXT,status TEXT NOT NULL,revision INTEGER NOT NULL,completed REAL);
CREATE INDEX tasks_by_day ON tasks(status,day);
CREATE TABLE reminder_links(event TEXT PRIMARY KEY, task TEXT REFERENCES tasks(id), goal TEXT REFERENCES goals(id),
 commitment TEXT, CHECK(task IS NOT NULL OR goal IS NOT NULL OR commitment IS NOT NULL));
CREATE INDEX task_reminders ON reminder_links(task);
CREATE TABLE planning_receipts(device TEXT, token TEXT, digest TEXT NOT NULL, result TEXT NOT NULL,
 PRIMARY KEY(device,token));
CREATE TABLE commitments(id TEXT PRIMARY KEY, calendar TEXT, uid TEXT, instance TEXT, starts REAL, ends REAL,
 title TEXT, location TEXT, revision INTEGER, status TEXT, etag TEXT, UNIQUE(calendar,uid,instance));
CREATE INDEX commitment_times ON commitments(starts,ends);
CREATE TABLE calendar_sync(calendar TEXT PRIMARY KEY, cursor TEXT, refreshed REAL);
CREATE TABLE calendar_operations(id TEXT PRIMARY KEY, uid TEXT, state TEXT, updated REAL);
CREATE TABLE wake_rules(id TEXT PRIMARY KEY, revision INTEGER, record TEXT);
CREATE TABLE wake_overrides(day TEXT PRIMARY KEY, at_time TEXT, revision INTEGER, source TEXT, claimed REAL)
"""
