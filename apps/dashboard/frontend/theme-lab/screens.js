// Sample content only. This repository is public.
const line = d => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
const ICON = {
  home: line("M3 11 12 3l9 8M5 9.5V21h14V9.5M10 21v-6h4v6"), apps: line("M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"),
  finance: line("M3 7h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 7V6a2 2 0 0 1 2-2h11v3M16.5 13.5h.01"), homework: line("M4 4h11l5 5v11H4zM15 4v5h5M8 13h8M8 17h5"),
  gym: line("M2 12h2M20 12h2M7 12h10M4 9v6M7 6v12M17 6v12M20 9v6"), learning: line("M2 9l10-5 10 5-10 5zM6 11.5V17c3 2.6 9 2.6 12 0v-5.500M22 9v6"),
  guitar: line("M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0"), theology: line("M12 7v14M3 5h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5v13h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3H3z"),
  internships: line("M3 8h18v12H3zM8 8V4h8v4M3 13h18"), jellyfin: line("M4 5h16v12H4zM10 8.500v5l4-2.500zM8 21h8"), rooms: line("M9 18h6M10 21h4M12 3a6 6 0 0 0-3.500 10.900V15h7v-1.100A6 6 0 0 0 12 3"),
  system: line("M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01"), go: line("M9 6l6 6-6 6"), left: line("M15 6l-6 6 6 6"), close: line("M6 6l12 12M18 6 6 18"), cloud: line("M7 18a4.500 4.500 0 0 1-.5-9A6 6 0 0 1 18 8.500 4.800 4.800 0 0 1 17.500 18z"),
  saint: line("M12 3v18M7 8h10"), mail: line("M3 6h18v12H3zM3 7l9 7 9-7"), map: line("M12 21s7-6 7-11a7 7 0 1 0-14 0c0 5 7 11 7 11M12 12.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5"), clock: line("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M12 7v5l3 2"),
};
const APPS = {
  finance: { name: "Finance", hue: 155, hero: ["dial", 68, "$412 left", "of $1,300 this month"], act: "Add a purchase", title: "Budgets", rows: [["Food", "$310 of $400", 78], ["Gas", "$96 of $90", 107], ["Fun", "$82 of $200", 41], ["Giving", "$150 of $200", 75]],
    ask: "Can I afford a $90 concert ticket?", tell: "Yes. Fun has $118 left, so you'd still have $28 for the last two days of the month.", tips: ["What changed this week?", "Move $10 to Gas"] },
  homework: { name: "Homework", hue: 262, hero: ["big", "2 due", "tomorrow night"], act: "Add an assignment", title: "Coming up", rows: [["Essay draft", "English · Wed 11:59 PM", "Tomorrow"], ["Problem set 6", "Calculus · Wed 11:59 PM", "Tomorrow"], ["Lab report", "Physics · Fri 5:00 PM", "Friday"], ["Reading, chapter 9", "History · Mon 9:00 AM", "Monday"]],
    ask: "When can I finish the essay?", tell: "You're free from 7 to 9 tonight. Want me to hold that time for the essay?", tips: ["Yes, hold it", "What's due this week?"] },
  gym: { name: "Gym", hue: 235, hero: ["big", "Push day", "5 exercises, about 45 minutes"], act: "Start workout", title: "Today's lifts", rows: [["Bench press", "4 sets of 6", "155 lb"], ["Overhead press", "3 sets of 8", "95 lb"], ["Incline dumbbell", "3 sets of 10", "50 lb"], ["Lateral raise", "3 sets of 15", "20 lb"]],
    ask: "My shoulder's a little sore.", tell: "Let's drop overhead press today and add a third set of incline. I'll check in on it Thursday.", tips: ["Sounds good", "Show my bench progress"] },
  learning: { name: "Learning", hue: 128, hero: ["dial", 57, "4 of 7 ideas", "Machine learning foundations"], act: "Continue the lesson", title: "Paths", rows: [["Gradient descent", "Next lesson", "8 min"], ["Overfitting", "Then", "12 min"], ["Linear algebra", "Review", "6 min"]],
    ask: "Why does a big step size overshoot?", tell: "Picture walking downhill in fog. Long strides can carry you past the lowest point and up the other side.", tips: ["Draw it", "Quiz me"] },
  guitar: { name: "Guitar", hue: 340, hero: ["big", "Blackbird", "Last played 9 days ago"], act: "Open the sheet", title: "Needs practice", rows: [["Dust in the Wind", "Fingerstyle", "12 days"], ["Tears in Heaven", "Chords", "18 days"], ["Landslide", "Capo 3", "31 days"]],
    ask: "Give me a ten minute warm-up.", tell: "Three minutes of chromatic runs, then slow Travis picking, then the first verse of Blackbird.", tips: ["Start a metronome", "What's rusty?"] },
  theology: { name: "Theology", hue: 85, hero: ["big", "Psalm 23", "Today's reading"], act: "Open the reading", title: "Study", rows: [["Bible in a year", "Day 363", "14 min"], ["Evening prayer", "Tonight", "9:00 PM"], ["Notes on Augustine", "Edited Sunday", "3 pages"]],
    ask: "What does \"still waters\" mean here?", tell: "Literally, waters of rest. Sheep won't drink from fast streams, so a good shepherd finds calm ones.", tips: ["Save that as a note", "Read it aloud"] },
};
const LINKS = { internships: "Internships", jellyfin: "Jellyfin", rooms: "Rooms", system: "Homelab" };
const HOME = { ask: "What do I have left today?", tell: "Push day and the essay. If you lift at 5, you're free from 7 to 9 to write.", tips: ["Hold 7 to 9 for the essay", "Turn on the bedroom lights"] };
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");

function dial(pct, label) {
  const A = 135 * turn / 360, span = 270 * turn / 360, p = (r, a) => `${50 + r * Math.cos(a)} ${50 + r * Math.sin(a)}`, sweep = (v, r) => `M${p(r, A)}A${r} ${r} 0 ${v * span > Math.PI ? 1 : 0} 1 ${p(r, A + v * span)}`;
  return `<div class="dial"><svg viewBox="0 0 100 100" aria-hidden="true"><path class="track" d="${sweep(1, 42)}"/><path class="fill" d="${sweep(Math.min(1, pct / 100), 42)}"/><g class="ticks">${each(28, i => `<path d="M${p(48.500, A + i / 27 * span)}L${p(50, A + i / 27 * span)}"/>`)}</g></svg><b>${pct}%</b><small>${label}</small></div>`;
}
const bar = v => `<i class="bar ${v > 100 ? "over" : ""}"><i style="width:${Math.min(100, v)}%"></i></i>`;
const row = ([a, b, c], go = "") => `<${go ? `button data-go="${go}"` : "div"} class="row">${go ? `<span class="chip">${ICON[go]}</span>` : ""}<span class="what"><b>${esc(a)}</b><small class="${typeof c === "number" && c > 100 ? "bad" : ""}">${esc(b)}</small>${typeof c === "number" ? bar(c) : ""}</span>${typeof c === "number" ? `<span class="num ${c > 100 ? "bad" : ""}">${c}%</span>` : c ? `<span class="num">${esc(c)}</span>` : ""}${go ? ICON.go : ""}</${go ? "button" : "div"}>`;

function heroOf(a) {
  const [kind, x, y, z] = a.hero;
  return `<section class="p hero">${kind === "dial" ? `${dial(x, "used")}<div><h2>${y}</h2><p>${z}</p></div>` : `<div><h2>${x}</h2><p>${y}</p></div>`}<button class="key main">${a.act}</button></section>`;
}
const appBody = a => `${heroOf(a)}<section class="p"><h3>${a.title}</h3>${a.rows.map(r => row(r)).join("")}</section>`;
const needs = `<section class="p needs"><h3>Needs you</h3>${row(["Essay draft", "Due tomorrow at 11:59 PM", ""], "homework")}${row(["Gas is $6 over", "Two days left in the month", ""], "finance")}${row(["Push day", "You're free at 5:00", ""], "gym")}</section>`;
const next = `<section class="p hero next"><div><p>Next, in 40 minutes</p><h2>Study group</h2><p>2:30 PM · Library, room 204</p></div><button class="key main">Directions</button></section>`;
const rooms = on => `<section class="p rooms"><h3>Rooms</h3><div class="pair">${[["bedroom", "Bedroom"], ["living", "Living room"]].map(([k, n]) => `<button class="key room" data-room="${k}" aria-pressed="${!!on[k]}">${ICON.rooms}<span><b>${n}</b><small>${on[k] ? "On, 60%" : "Off"}</small></span></button>`).join("")}</div></section>`;
const grid = (all = false) => `<section class="p"><h3>Apps</h3><div class="grid">${Object.entries(APPS).map(([k, a]) => `<button class="app" data-go="${k}" style="--hue:${a.hue}"><span class="chip">${ICON[k]}</span>${a.name}</button>`).join("")}${Object.entries(LINKS).slice(0, all ? 4 : 2).map(([k, n]) => `<button class="app" data-soon="${n}"><span class="chip">${ICON[k]}</span>${n}</button>`).join("")}</div></section>`;
const brand = t => `<span class="brand">${core(t.core, "tiny")}NOVA</span>`;

function talk(t, s) {
  const a = APPS[s.app] || HOME, said = s.nova !== "listen";
  return `<div class="talk"><button class="corebtn" data-nova data-state="${s.nova}" aria-label="Talk to NOVA">${core(t.core, "big")}</button><p class="state" role="status">${s.nova === "listen" ? "Listening" : s.nova === "speak" ? "Speaking" : "Tap to talk"}</p>
    <div class="said"><p class="you">${esc(a.ask)}</p>${said ? `<p class="it">${esc(a.tell)}</p>` : ""}</div><div class="tips">${a.tips.map(x => `<button class="key" data-tip>${esc(x)}</button>`).join("")}</div></div>`;
}
const SCREEN = {
  phone(t, s) {
    const a = APPS[s.app];
    const body = s.app === "apps" ? `<header class="top"><h1>Apps</h1></header>${grid(true)}` : a ? `<header class="top"><h1>${a.name}</h1></header>${appBody(a)}` : `<header class="top">${brand(t)}<span class="now">${ICON.cloud}43° <b>1:50 PM</b></span></header><button class="p ask" data-sheet>${core(t.core, "tiny")}<span>Ask NOVA anything</span></button>${next}${needs}${rooms(s.rooms)}${grid()}`;
    return `${back(t.back, 390, 844)}<main class="body" ${a ? `data-app style="--hue:${a.hue}"` : ""} ${s.sheet ? "inert" : ""}>${body}</main>
      <nav class="dock" ${s.sheet ? "inert" : ""}><button data-go="home" aria-current="${!s.app}">${ICON.home}Home</button><button class="nova" data-sheet aria-label="Talk to NOVA">${core(t.core, "small")}</button><button data-go="apps" aria-current="${s.app === "apps"}">${ICON.apps}Apps</button></nav>
      <div class="veil" data-close ${s.sheet ? "" : "hidden"}></div>${s.sheet ? `<section class="sheet" role="dialog" aria-label="NOVA"><header><span>${a ? `NOVA, with you in ${a.name}` : "NOVA"}</span><button class="x" data-close aria-label="Close">${ICON.close}</button></header>${talk(t, s)}</section>` : ""}`;
  },
  desktop(t, s) {
    const a = APPS[s.app], item = (k, n, extra = `data-go="${k}"`) => `<button ${extra} aria-current="${(s.app || "home") === k}">${ICON[k]}${n}</button>`;
    return `${back(t.back, 1280, 800)}<div class="desk"><nav class="side">${brand(t)}${item("home", "Home")}<hr>${Object.entries(APPS).map(([k, v]) => item(k, v.name)).join("")}${Object.entries(LINKS).map(([k, n]) => item(k, n, `data-soon="${n}"`)).join("")}</nav>
      <main class="body" ${a ? `data-app style="--hue:${a.hue}"` : ""}><header class="top"><h1>${a ? a.name : "Tuesday, December 29"}</h1><span class="now">${ICON.cloud}43° <b>1:50 PM</b></span></header><div class="cols">${a ? appBody(a) : `<div>${next}${needs}</div><div>${rooms(s.rooms)}<section class="p"><h3>Budget</h3><div class="mini">${dial(68, "used")}<div><h2>$412 left</h2><p>of $1,300 this month</p></div></div></section></div><section class="p later"><h3>Rest of today</h3><div>${[["2:30", "Study group", "Library, room 204"], ["5:00", "Push day", "About 45 minutes"], ["7:00", "Write the essay", "Two free hours"]].map(([h, x, y]) => `<div><span class="num">${h}</span><b>${x}</b><small>${y}</small></div>`).join("")}</div></section>`}</div></main>
      <aside class="p dockside">${talk(t, s)}</aside></div>`;
  },
  tv(t) {
    const f = APPS.finance, stat = (n, v) => `<div><small>${n}</small><b class="num">${v}%</b>${bar(v)}</div>`;
    return `${back(t.back, 1920, 1080)}<div class="wall"><header><span class="brand">${core(t.core, "tiny")}NOVA</span><span class="clock"><b>1:50</b><small>Tuesday, December 29</small></span><span class="sky">${ICON.cloud}<b>43°</b><small>Cloudy, high 46°</small></span></header>
      <section class="p money"><h3>Finances</h3><div class="split">${`<div class="total">${dial(68, "used")}<b class="left">$412 left</b></div>`}<div>${f.rows.slice(0, 3).map(r => row(r)).join("")}</div></div></section>
      <section class="p work"><h3>Homework</h3>${APPS.homework.rows.map(r => row(r)).join("")}</section>
      <section class="p"><h3>Saint of the day</h3><div class="saint">${ICON.saint}<div><h2>Thomas Becket</h2><p>Bishop and martyr</p></div></div></section>
      <section class="p"><h3>Lights</h3><div class="plan"><div class="on"><b>Bedroom</b><small>On, 60%</small></div><div><b>Living room</b><small>Off</small></div></div></section>
      <section class="p"><h3>Homelab</h3><div class="stats">${stat("CPU", 30)}${stat("Memory", 39)}${stat("Disk", 75)}</div></section></div>`;
  },
  icon(t) {
    const others = [["mail", "Mail", "#2f7de0"], ["map", "Maps", "#5da65a"], ["clock", "Clock", "#1d1d1f"], ["rooms", "Home", "#e59a2f"], ["theology", "Books", "#d9743a"], ["guitar", "Music", "#d8425f"], ["finance", "Wallet", "#2b2b30"]];
    const app = (inner, name) => `<div class="tileapp">${inner}<span>${name}</span></div>`;
    return `<div class="springs"><div class="spring">${others.slice(0, 5).map(([k, n, c]) => app(`<i class="fake" style="background:${c}">${ICON[k]}</i>`, n)).join("")}${app(appIcon(t), "NOVA")}${others.slice(5).map(([k, n, c]) => app(`<i class="fake" style="background:${c}">${ICON[k]}</i>`, n)).join("")}</div>
      <div class="note">${appIcon(t)}<div><b>Study group in 40 minutes</b><p>You'll need to leave by 2:15.</p></div><small>now</small></div><div class="sizes">${appIcon(t, 150)}${appIcon(t, 60)}${appIcon(t, 29)}</div></div>`;
  },
};
const appIcon = (t, px) => `<i class="appicon icon-${t.core}" ${px ? `style="--px:${px}px"` : ""}>${t.core === "circuit" ? `<img alt="" src="%%ICON%%">` : core(t.core, "mark")}</i>`;
const SIZE = { phone: [390, 844], desktop: [1280, 800], tv: [1920, 1080], icon: [390, 500] };
const render = (t, screen, s) => `<div class="ui ${screen}" data-shape="${t.shape}" data-mode="${t.mode}" data-core="${t.core}" data-face="${t.type}" ${t.tint ? "data-tint" : ""} style="${styleOf(t)}">${SCREEN[screen](t, s)}</div>`;
