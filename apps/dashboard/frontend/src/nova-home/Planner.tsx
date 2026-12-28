import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

type RecordRef = { id: string; revision: number; title: string };
type Goal = RecordRef & {
  target: number;
  confirmed: number;
  tentative: number;
  unit: string;
  state: string;
  cadence: string;
  source?: string;
  history?: {
    first: string;
    confirmed: number;
    target: number;
    state: string;
  }[];
};
type Task = RecordRef & {
  day?: string;
  deadline?: string;
  minutes?: number;
  status: string;
};
type Plan = {
  today: string;
  day: string;
  zone: string;
  goals: Goal[];
  tasks: Task[];
  activities: (RecordRef & {
    day: string;
    amount: number;
    unit: string;
    confidence: string;
  })[];
  homework?: {
    unavailable?: boolean;
    assignments?: {
      id: string;
      title: string;
      due: string;
      estimateMinutes?: number;
    }[];
  };
  commitments?: { id: string; title: string; starts: number; ends: number }[];
};
type EventRow = { id: string; title: string; due: number; status: string };
type Rule = {
  id: string;
  state: string;
  record: { instruction: string; schedule?: unknown };
};
type Schedule = { events: EventRow[]; rules: Rule[] };
type Fields = Record<string, unknown>;

async function request(path: string, payload?: Fields, key?: string) {
  const response = await fetch("/api/v2/" + path, {
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(15000),
    method: payload ? "POST" : "GET",
    headers: {
      "Content-Type": "application/json",
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: payload ? JSON.stringify(payload) : undefined,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data)
    throw Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Refresh to verify your plan.",
    );
  return data;
}

function fields(form: HTMLFormElement) {
  const result: Fields = {};
  new FormData(form).forEach((value, name) => {
    if (!value) return;
    result[name] = ["minutes", "target", "amount"].includes(name)
      ? Number(value)
      : String(value);
  });
  return result;
}

function nextDay(day: string) {
  const date = new Date(day + "T12:00Z");
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
}

export function Planner() {
  const [mode, show] = useState<"Goals & Habits" | "Tasks & Reminders" | null>(
    null,
  );
  const [day, setDay] = useState("");
  const [plan, setPlan] = useState<Plan>();
  const [schedule, setSchedule] = useState<Schedule>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [generation, refresh] = useState(0);
  const retry = useRef<{ body: string; key: string }>();
  const goals = mode === "Goals & Habits";
  function close() {
    show(null);
    setDay("");
    setPlan(undefined);
    setSchedule(undefined);
    setError("");
  }
  useEffect(() => {
    if (!mode) return;
    let current = true;
    request("plan" + (day ? "?day=" + day : ""))
      .then((data) => {
        if (current) setPlan(data);
      })
      .catch((e) => {
        if (current) setError(e.message);
      });
    if (!goals)
      request("schedule")
        .then((data) => {
          if (current) setSchedule(data);
        })
        .catch(() => {
          if (current) setSchedule(undefined);
        });
    return () => {
      current = false;
    };
  }, [mode, day, generation]);
  async function save(
    args: Fields,
    tool = "change_plan",
    form?: HTMLFormElement,
  ) {
    if (busy) return;
    setBusy(true);
    setError("");
    const body = JSON.stringify([tool, args]);
    const key =
      retry.current?.body === body ? retry.current.key : crypto.randomUUID();
    retry.current = { body, key };
    try {
      const result = await request("plan/" + tool, args, key);
      retry.current = undefined;
      if (result.status === "approval_required")
        setError("Confirm the request in Home.");
      form?.reset();
      refresh((n) => n + 1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const reminder = (args: Fields) => save(args, "change_schedule");
  return (
    <>
      <button onClick={() => show("Goals & Habits")}>Goals &amp; Habits</button>
      <button onClick={() => show("Tasks & Reminders")}>
        Tasks &amp; Reminders
      </button>
      {mode &&
        createPortal(
          <dialog
            className="conversation planner"
            ref={(el) => {
              if (el && !el.open) el.showModal();
            }}
            onCancel={close}
          >
            <header>
              <strong>{mode}</strong>
              <button aria-label="Close" onClick={close}>
                ×
              </button>
            </header>
            {error && (
              <div role="alert">
                {error}{" "}
                <button
                  onClick={() => {
                    setError("");
                    refresh((n) => n + 1);
                  }}
                >
                  Refresh
                </button>
              </div>
            )}
            {!plan ? (
              <small>Loading…</small>
            ) : (
              <section>
                <fieldset disabled={busy}>
                  <label>
                    View day{" "}
                    <input
                      type="date"
                      value={day || plan.today}
                      onChange={(e) => setDay(e.target.value)}
                    />
                  </label>
                  <small>{plan.zone}</small>
                  {goals ? (
                    <>
                      <details>
                        <summary>Add a goal</summary>
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            const form = e.currentTarget;
                            const data = fields(form);
                            void save(
                              {
                                action: "goal",
                                ...data,
                                ...(data.source
                                  ? { metric: "frequency", cadence: "week" }
                                  : {}),
                              },
                              "change_plan",
                              form,
                            );
                          }}
                        >
                          <input
                            required
                            name="title"
                            placeholder="Goal name"
                            aria-label="Goal name"
                          />
                          <select name="metric" aria-label="Metric">
                            <option value="boolean">Yes / no</option>
                            <option value="frequency">Visits</option>
                            <option value="duration">Minutes</option>
                            <option value="quantity">Quantity</option>
                            <option value="milestone">Milestone</option>
                          </select>
                          <select name="cadence" aria-label="Period">
                            <option value="day">Daily</option>
                            <option value="week">Weekly</option>
                            <option value="lifetime">Overall</option>
                          </select>
                          <input
                            name="target"
                            type="number"
                            min="0.01"
                            step="any"
                            defaultValue="1"
                            aria-label="Target"
                          />
                          <input
                            name="unit"
                            placeholder="Unit for quantity"
                            aria-label="Unit"
                          />
                          <label>
                            <input name="source" type="checkbox" value="gym" />{" "}
                            Track weekly Gym visits
                          </label>
                          <label>
                            Start{" "}
                            <input
                              name="day"
                              type="date"
                              defaultValue={plan.today}
                            />
                          </label>
                          <label>
                            Deadline <input name="deadline" type="date" />
                          </label>
                          <button>Add goal</button>
                        </form>
                      </details>
                      {!plan.goals.length && (
                        <p>Add a goal to start tracking progress.</p>
                      )}
                      {plan.goals.map((g) => {
                        const ref = { id: g.id, revision: g.revision };
                        return (
                          <article key={g.id}>
                            <strong>{g.title}</strong>
                            <small>
                              {g.confirmed} / {g.target ?? "—"} {g.unit} ·{" "}
                              {g.state}
                              {g.tentative
                                ? " · " + g.tentative + " tentative"
                                : ""}
                            </small>
                            <progress max={g.target || 1} value={g.confirmed} />
                            <form
                              onSubmit={(e) => {
                                e.preventDefault();
                                void save({
                                  action: "record",
                                  goals: [g.id],
                                  day: plan.day,
                                  ...fields(e.currentTarget),
                                });
                              }}
                            >
                              <input
                                type="number"
                                required
                                name="amount"
                                min="0.01"
                                step="any"
                                defaultValue="1"
                                aria-label={g.unit}
                              />
                              <button>Log {g.unit}</button>
                            </form>
                            {!!g.history?.length && (
                              <details>
                                <summary>Progress history</summary>
                                {g.history.map((period) => (
                                  <div key={period.first}>
                                    <small>
                                      {period.first} · {period.confirmed} /{" "}
                                      {period.target} · {period.state}
                                    </small>
                                    <progress
                                      value={period.confirmed}
                                      max={period.target}
                                    />
                                  </div>
                                ))}
                              </details>
                            )}
                            <details>
                              <summary>Target and pauses</summary>
                              <form
                                onSubmit={(e) => {
                                  e.preventDefault();
                                  void save({
                                    ...ref,
                                    action: "target",
                                    ...fields(e.currentTarget),
                                  });
                                }}
                              >
                                <input
                                  type="number"
                                  name="target"
                                  required
                                  min="0.01"
                                  step="any"
                                  placeholder="Target"
                                />
                                <label>
                                  Effective{" "}
                                  <input name="day" type="date" required />
                                </label>
                                <button>Change target</button>
                              </form>
                              <form
                                onSubmit={(e) => {
                                  e.preventDefault();
                                  void save({
                                    ...ref,
                                    action: "pause",
                                    ...fields(e.currentTarget),
                                  });
                                }}
                              >
                                <label>
                                  From <input type="date" required name="day" />
                                </label>
                                <label>
                                  Through{" "}
                                  <input type="date" required name="through" />
                                </label>
                                <button>Pause</button>
                              </form>
                              <button
                                onClick={() =>
                                  save({ ...ref, action: "resume" })
                                }
                              >
                                Resume
                              </button>
                              <button onClick={() => save(ref, "archive_goal")}>
                                Archive
                              </button>
                            </details>
                          </article>
                        );
                      })}
                      <h3>Actual activity</h3>
                      {plan.activities.map((a) => (
                        <details key={a.id}>
                          <summary>
                            {a.day} · {a.title} · {a.amount} {a.unit} ·{" "}
                            {a.confidence}
                          </summary>
                          <form
                            onSubmit={(e) => {
                              e.preventDefault();
                              void save({
                                action: "correct",
                                id: a.id,
                                revision: a.revision,
                                ...fields(e.currentTarget),
                              });
                            }}
                          >
                            <input
                              name="day"
                              type="date"
                              defaultValue={a.day}
                            />
                            <input
                              type="number"
                              name="amount"
                              min="0.01"
                              step="any"
                              defaultValue={a.amount}
                            />
                            <button>Correct</button>
                          </form>
                        </details>
                      ))}
                    </>
                  ) : (
                    <>
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          void save(
                            { action: "task", ...fields(e.currentTarget) },
                            "change_plan",
                            e.currentTarget,
                          );
                        }}
                      >
                        <input
                          name="title"
                          required
                          placeholder="New task"
                          aria-label="Task"
                        />
                        <input
                          name="minutes"
                          type="number"
                          min="1"
                          placeholder="Minutes"
                        />
                        <label>
                          Plan for{" "}
                          <input
                            name="day"
                            type="date"
                            defaultValue={plan.day}
                          />
                        </label>
                        <label>
                          Due <input name="deadline" type="date" />
                        </label>
                        <button>Add task</button>
                      </form>
                      {["Today", "Other dates", "Backlog", "Completed"].map(
                        (label, index) => {
                          const items = plan.tasks.filter(
                            (t) =>
                              (t.status === "done"
                                ? 3
                                : !t.day
                                  ? 2
                                  : t.day === plan.day
                                    ? 0
                                    : 1) === index,
                          );
                          if (!items.length) return null;
                          return (
                            <div key={label}>
                              <h3>
                                {index === 0 && plan.day !== plan.today
                                  ? plan.day
                                  : label}{" "}
                                · {items.length}
                              </h3>
                              {items.map((t) => {
                                const ref = { id: t.id, revision: t.revision };
                                return (
                                  <article key={t.id}>
                                    <strong>{t.title}</strong>
                                    <small>
                                      {[
                                        t.day,
                                        t.minutes && t.minutes + " min",
                                        t.deadline && "Due " + t.deadline,
                                      ]
                                        .filter(Boolean)
                                        .join(" · ")}
                                    </small>
                                    <button
                                      onClick={() =>
                                        save({
                                          ...ref,
                                          action:
                                            index === 3 ? "reopen" : "complete",
                                        })
                                      }
                                    >
                                      {index === 3 ? "Reopen" : "Complete"}
                                    </button>
                                    {index !== 3 && (
                                      <>
                                        <button
                                          onClick={() =>
                                            save({
                                              ...ref,
                                              action: "edit",
                                              day: nextDay(plan.today),
                                            })
                                          }
                                        >
                                          Tomorrow
                                        </button>
                                        <button
                                          onClick={() =>
                                            save({ ...ref, action: "backlog" })
                                          }
                                        >
                                          Backlog
                                        </button>
                                        <details>
                                          <summary>Edit task</summary>
                                          <form
                                            onSubmit={(e) => {
                                              e.preventDefault();
                                              const data = fields(
                                                e.currentTarget,
                                              );
                                              if (data.remind_at)
                                                data.remind_at = new Date(
                                                  String(data.remind_at),
                                                ).toISOString();
                                              void save({
                                                ...ref,
                                                action: "edit",
                                                ...data,
                                              });
                                            }}
                                          >
                                            <input
                                              name="title"
                                              defaultValue={t.title}
                                            />
                                            <input
                                              name="minutes"
                                              type="number"
                                              min="1"
                                              placeholder="Minutes"
                                              defaultValue={t.minutes}
                                            />
                                            <input
                                              name="day"
                                              type="date"
                                              defaultValue={t.day}
                                            />
                                            <label>
                                              Remind me{" "}
                                              <input
                                                type="datetime-local"
                                                name="remind_at"
                                              />
                                            </label>
                                            <button>Save</button>
                                          </form>
                                        </details>
                                      </>
                                    )}
                                  </article>
                                );
                              })}
                            </div>
                          );
                        },
                      )}
                      {plan.homework && (
                        <>
                          <h3>
                            <a href="/homework/">Homework</a>
                          </h3>
                          {plan.homework.unavailable
                            ? "Assignments unavailable"
                            : plan.homework.assignments?.map((a) => (
                                <article key={a.id}>
                                  {a.title}
                                  <small>
                                    {a.due}{" "}
                                    {a.estimateMinutes &&
                                      " · " + a.estimateMinutes + " min"}
                                  </small>
                                </article>
                              ))}
                        </>
                      )}
                      <h3>Planned events</h3>
                      {plan.commitments?.map((c) => (
                        <article key={c.id}>
                          {new Date(c.starts * 1000).toLocaleTimeString()} ·{" "}
                          {c.title}
                        </article>
                      ))}
                      {schedule && (
                        <>
                          <h3>Reminders</h3>
                          <form
                            onSubmit={(e) => {
                              e.preventDefault();
                              const data = fields(e.currentTarget);
                              const at = new Date(String(data.at));
                              const repeat = data.unit;
                              const parts = Object.fromEntries(
                                new Intl.DateTimeFormat("en-CA", {
                                  timeZone: plan.zone,
                                  year: "numeric",
                                  month: "2-digit",
                                  day: "2-digit",
                                  hour: "2-digit",
                                  minute: "2-digit",
                                  hourCycle: "h23",
                                })
                                  .formatToParts(at)
                                  .map((p) => [p.type, p.value]),
                              );
                              void save(
                                {
                                  title: data.title,
                                  body: data.title,
                                  ...(repeat
                                    ? {
                                        action: "repeat",
                                        unit: repeat,
                                        instruction: data.title,
                                        start: [
                                          parts.year,
                                          parts.month,
                                          parts.day,
                                        ].join("-"),
                                        times: parts.hour + ":" + parts.minute,
                                      }
                                    : {
                                        action: "event",
                                        at: at.toISOString(),
                                      }),
                                },
                                "change_schedule",
                                e.currentTarget,
                              );
                            }}
                          >
                            <input
                              name="title"
                              required
                              maxLength={100}
                              placeholder="Reminder"
                            />
                            <input type="datetime-local" required name="at" />
                            <select name="unit">
                              <option value="">Once</option>
                              <option value="day">Daily</option>
                              <option value="week">Weekly</option>
                              <option value="month">Monthly</option>
                            </select>
                            <button>Schedule</button>
                          </form>
                          {schedule.events
                            .filter((r) =>
                              ["queued", "scheduled"].includes(r.status),
                            )
                            .map((r) => (
                              <article key={r.id}>
                                {r.title}
                                <small>
                                  {new Date(r.due * 1000).toLocaleString()}
                                </small>
                                <button
                                  onClick={() =>
                                    reminder({
                                      id: r.id,
                                      action: "move",
                                      delay_minutes: 15,
                                    })
                                  }
                                >
                                  Snooze 15 min
                                </button>
                                <button
                                  onClick={() =>
                                    reminder({ id: r.id, action: "done" })
                                  }
                                >
                                  Done
                                </button>
                                <button
                                  onClick={() =>
                                    reminder({ id: r.id, action: "cancel" })
                                  }
                                >
                                  Cancel once
                                </button>
                                <form
                                  onSubmit={(e) => {
                                    e.preventDefault();
                                    const data = fields(e.currentTarget);
                                    void reminder({
                                      id: r.id,
                                      action: "update",
                                      title: data.title,
                                      body: data.title,
                                      at: new Date(
                                        String(data.at),
                                      ).toISOString(),
                                    });
                                  }}
                                >
                                  <input
                                    name="title"
                                    required
                                    defaultValue={r.title}
                                  />
                                  <input
                                    name="at"
                                    type="datetime-local"
                                    required
                                  />
                                  <button>Move</button>
                                </form>
                              </article>
                            ))}
                          {schedule.rules
                            .filter((r) => r.record.schedule)
                            .map((r) => (
                              <article key={r.id}>
                                {r.record.instruction}
                                <button
                                  onClick={() =>
                                    reminder({
                                      id: r.id,
                                      action:
                                        r.state === "active"
                                          ? "pause"
                                          : "resume",
                                    })
                                  }
                                >
                                  {r.state === "active" ? "Pause" : "Resume"}
                                </button>
                                <button
                                  onClick={() => {
                                    if (confirm("Remove this series?"))
                                      void reminder({
                                        id: r.id,
                                        action: "delete",
                                      });
                                  }}
                                >
                                  Remove series
                                </button>
                              </article>
                            ))}
                        </>
                      )}
                    </>
                  )}
                </fieldset>
              </section>
            )}
          </dialog>,
          document.body,
        )}
    </>
  );
}
