import { serviceHref } from "../lib/serviceHref";
import markup from "./home.html?raw";
import "./transition.css";
import { advanceRadialSignals, drawCircuit } from "./circuits.js";

document.body.classList.add("nova-home-page");
const root = document.getElementById("root");
root.innerHTML = markup;
const find = selector => root.querySelector(selector);
const iconPaths = {
  arrow: "M5 19 19 5M8 5h11v11",
  close: "m5 5 14 14M19 5 5 19",
  mic: "M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11v1a7 7 0 0 0 14 0v-1M12 19v3",
  play: "M7 4v16l14-8z",
  home: "m2 11 10-9 10 9v10H2zm7 10v-7h6v7",
  wallet: "M20 15v5H3V5h17v6m0 0h-6v4h6z",
  music: "M9 18V4l12 4v4L9 8m0 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  book: "M12 5c-4-3-7-2-10-1v15c3-1 6-2 10 1 4-3 7-2 10-1V4c-3-1-6-2-10 1Zm0 0v15",
  cap: "m1 9 11-5 11 5-11 5Zm5 2.5v6q6 5 12 0v-6",
  learn: "M4 3h16v18H4zM8 8h8m-8 4h6",
  gym: "M3 8h4v8H3zm14 0h4v8h-4zM7 12h10M1 10v4m22-4v4",
  pulse: "M1 13h5l3-8 4 14 3-7h7",
  cube: "m12 2 10 5v10l-10 5-10-5V7Zm0 10 10-5m-10 5L2 7m10 5v10",
  code: "m8 6-6 6 6 6m8-12 6 6-6 6m-3-15-2 18",
  shield: "M12 2 3 6v6c0 6 5 9 9 10 4-1 9-4 9-10V6Z",
  net: "M9 2h6v5H9zM2 16h6v5H2zm14 0h6v5h-6zM12 7v5m-7 4v-4h14v4",
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${iconPaths[name]}"/></svg>`;

const services = {
  apps: [
    ["Jellyfin", "play", "http://jellyfin.home.arpa"],
    ["Home Assistant", "home", "http://homeassistant.home.arpa"],
    ["Finance", "wallet", "http://finance.home.arpa"],
    ["Guitar", "music", "http://guitar.home.arpa"],
    ["Theology", "book", "http://theology.home.arpa"],
    ["Homework", "cap", "http://homework.home.arpa"],
    ["Learning", "learn", "http://learning.home.arpa"],
    ["Gym", "gym", "https://gym.home.arpa"],
  ],
  systems: [
    ["Uptime Kuma", "pulse", "http://kuma.home.arpa"],
    ["Portainer", "cube", "http://portainer.home.arpa"],
    ["GitHub", "code", "https://github.com/LukeA25/homelab"],
    ["Pi-hole", "shield", "http://pihole.home.arpa/admin"],
    ["Tailscale", "net", "https://login.tailscale.com/admin/machines"],
  ],
};
const monitoredTiles = new Map();
for (const [group, entries] of Object.entries(services)) {
  for (const [name, symbol, href] of entries) {
    const tile = document.createElement("a");
    tile.className = "tile";
    tile.innerHTML = `<i data-icon="${symbol}"></i><span>${name}</span><i data-icon="arrow"></i>`;
    tile.href = serviceHref(name, href);
    monitoredTiles.set(href, { tile, name });
    find("#" + group).append(tile);
  }
}
for (const element of root.querySelectorAll("[data-icon]")) element.innerHTML = icon(element.dataset.icon);
find("#logo").src = "/brand/nova-logo.png";

function updateServiceStatus(tile, name, status) {
  tile.dataset.status = status;
  const symbol = status === "down" ? "close" : "arrow";
  tile.lastElementChild.innerHTML = icon(symbol);
  const label = { up: "Online", down: "Offline", unknown: "Status unavailable" }[status];
  tile.title = label;
  tile.setAttribute("aria-label", `${name} · ${label}`);
}

async function refreshServiceStatus() {
  const statuses = new Map();
  try {
    const response = await fetch("/api/services", {
      cache: "no-store",
      signal: AbortSignal.timeout(6500),
    });
    if (response.ok) {
      const { groups } = await response.json();
      for (const group of groups) {
        for (const { href, status } of group.services) statuses.set(href, status);
      }
    }
  } catch {
    // The preview can run outside the homelab network.
  }
  for (const [href, { tile, name }] of monitoredTiles) {
    const status = statuses.get(href);
    updateServiceStatus(tile, name, status === "up" || status === "down" ? status : "unknown");
  }
}

for (const { tile, name } of monitoredTiles.values()) updateServiceStatus(tile, name, "unknown");
refreshServiceStatus();
setInterval(refreshServiceStatus, 30_000);

const phone = find(".phone");
const home = find("#home");
const voice = find("#voice");
const talk = find("#talk");
const close = find(".close");
const coreToggle = find("#core-toggle");
const voiceStatus = find("#voice-state");
const coreY = 298;
const openingMs = 2500;
const closingMs = 1050;
const canvas = find("#core");
const context = canvas.getContext("2d");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");

let progress = 0;
let screen = "home";
let frameId = 0;
let startedAt = 0;
let muted = false;
let radialTime = 0;
let motion = 1;
const coastSeconds = .65;

let lastRadialFrame;
const signals = { dots: [], next: 0, step: 0, centerTint: 0, amber: { angle: 0, activity: 0 }, mint: { angle: 0, activity: 0 } };

const clamp = value => Math.min(1, Math.max(0, value));
const range = (p, start, end) => clamp((p - start) / (end - start));
const smooth = p => p * p * (3 - 2 * p);
const ease = (p, start, end) => smooth(range(p, start, end));
const lerp = (a, b, p) => a + (b - a) * p;
const cqw = px => `${px / 3.9}cqw`;
const echoLayer = find(".core-echo");
const echoRings = [...echoLayer.children];

function assemblyEase(phase, start, end) {
  const t = range(phase, start, end);
  return 1 - (1 - t) ** 3;
}

// Give each branch its own normalized path so a pulse follows every bend.
const boardPath = find(".board path");
const rails = boardPath.getAttribute("d").match(/M[^M]+/g).map(branch => {
  const rail = boardPath.cloneNode(false);
  rail.setAttribute("d", branch);
  rail.setAttribute("pathLength", "100");
  rail.setAttribute("stroke-dasharray", "15 105");
  rail.classList.add("trace-pulse");
  boardPath.parentNode.append(rail);
  return rail;
});

const homeBoardPath = find(".home-board path");
homeBoardPath.getAttribute("d").match(/M[^M]+/g).forEach((branch, i) => {
  const pulse = homeBoardPath.cloneNode(false);
  pulse.setAttribute("d", branch);
  pulse.setAttribute("pathLength", "100");
  pulse.classList.add("home-pulse");
  pulse.style.animationDelay = `${-i * .83}s`;
  pulse.style.animationDuration = `${4.1 + (i % 4) * .63}s`;
  homeBoardPath.parentNode.append(pulse);
});

function paintCore() {
  const pixels = Math.max(1, Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2)));
  if (canvas.width !== pixels || canvas.height !== pixels) canvas.width = canvas.height = pixels;
  context.setTransform(pixels / 280, 0, 0, pixels / 280, 0, 0);
  context.clearRect(0, 0, 280, 280);
  context.save();
  const opening = screen === "opening" || screen === "home";
  const energy = opening ? .2 + .52 * Math.sin(progress * Math.PI) : motion * (.27 + .22 * Math.abs(Math.sin(radialTime * 7)));
  // Rewind the assembly geometry from the live ring angles at the moment of close.
  const closing = screen === "closing";
  const rewind = ease(progress, 0, .77);
  const phase = closing ? lerp(.86, .23, ease(progress, .22, .81)) : progress;
  const assembly = {
    seed: .065 + .935 * assemblyEase(phase, .28, .65),
    traces: assemblyEase(phase, .39, .75),
    rings: assemblyEase(phase, .45, .86),
    elapsed: (closing ? 1 - rewind : phase) * openingMs / 1000,
    sweep: closing ? lerp(1.35, -1.15, rewind) : undefined,
  };
  drawCircuit(context, "radial", radialTime, energy, muted ? "idle" : "speak", signals, assembly);
  context.restore();
  canvas.style.filter = motion === 1 ? "" : `grayscale(${1 - smooth(motion)})`;
}

const homeTiles = [...home.querySelectorAll(".talk, .tiles .tile")];
const [appsHeading, systemsHeading] = home.querySelectorAll("h2");
const tileStagger = .011;
const homeFlicker = [
  ...homeTiles.map((node, i) => [node, i * tileStagger]),
  [home.querySelector(".brand"), 0],
  [appsHeading, .5 * tileStagger],
  [systemsHeading, (find("#apps").childElementCount + .5) * tileStagger],
];
const voiceTiles = [...voice.querySelectorAll(".close, .caption")];

const voiceLabels = [voice.querySelector("h2"), voiceStatus];

function flicker(t) {
  return .84 * ease(t, .12, .27) - .61 * ease(t, .36, .50) + .77 * ease(t, .57, .77);
}

function closeGlitch(node, t, appearing) {
  const visibility = flicker(t);
  node.style.opacity = appearing ? visibility : 1 - visibility;
  const kick = 3 * ease(t, .12, .27) * (1 - ease(t, .30, .40))
    - 2 * ease(t, .36, .47) * (1 - ease(t, .52, .64));
  node.style.translate = kick ? `${cqw(kick)} 0` : "";
}

function render() {
  const p = progress;
  const closing = screen === "closing";
  phone.toggleAttribute("data-home", closing ? p > .55 : p < .6);
  find("#nova-notifications").style.opacity = closing ? ease(p, .7, .98) : 1 - ease(p, 0, .3);
  home.style.opacity = closing ? 1 : 1 - ease(p, .27, .41);
  voice.style.opacity = closing ? 1 : ease(p, .65, .80);
  homeFlicker.forEach(([node, start]) => {
    if (closing) closeGlitch(node, range(p, .57 + start, .81 + start), true);
    else {
      node.style.translate = "";
      node.style.opacity = 1 - flicker(range(p, start, start + .15));
    }
  });
  [...voiceTiles, ...voiceLabels].forEach((node, i) => {
    if (closing) {
      const delay = (i % voiceTiles.length) * .035;
      closeGlitch(node, range(p, delay, .31 + delay), false);
    } else {
      node.style.translate = "";
      const start = .66 + i * .04;
      node.style.opacity = i < voiceTiles.length ? flicker(range(p, start, start + .16)) : 1;
    }
  });
  rails.forEach((rail, i) => {
    const start = .06 + i * .048;
    const travel = range(p, start, start + .38);
    rail.style.opacity = closing ? 0 : Math.sin(Math.PI * travel) ** 2;
    rail.setAttribute("stroke-dashoffset", String(15 - 115 * travel));
  });
  echoLayer.toggleAttribute("hidden", screen !== "opening");
  if (screen === "opening") {
    echoRings.forEach((ring, i) => {
      const delay = i * .026;
      const t = range(p, .39 + delay, .82 + delay);
      ring.setAttribute("cx", "195");
      ring.setAttribute("cy", coreY);
      ring.setAttribute("r", lerp(11, 620, t));
      ring.style.opacity = (.64 - i * .12) * Math.sin(Math.PI * t) ** 1.3;
    });
  }
  canvas.style.transform = `translate(${cqw(195 - 163)}, ${cqw(coreY - 163)})`;
  canvas.style.opacity = closing ? 1 - ease(p, .66, .84) : ease(p, .23, .33);
  paintCore();
}

function changeScreen(next) {
  screen = next;
  home.inert = next !== "home";
  voice.inert = next !== "voice";
  home.setAttribute("aria-hidden", String(home.inert));
  voice.setAttribute("aria-hidden", String(voice.inert));
}

function requestFrame() {
  if (!frameId) frameId = requestAnimationFrame(tick);
}

function finish() {
  const opened = screen === "opening";
  changeScreen(opened ? "voice" : "home");
  progress = opened ? 1 : 0;
  render();
  (opened ? coreToggle : talk).focus({ preventScroll: true });
}

function tick(now) {
  frameId = 0;
  if (screen === "opening" || screen === "closing") {
    const duration = screen === "opening" ? openingMs : closingMs;
    progress = clamp((now - startedAt) / duration);
    if (progress === 1) finish();
    else render();
  } else if (screen === "voice") {
    const dt = Math.min(.05, (now - (lastRadialFrame ?? now)) / 1000);
    lastRadialFrame = now;
    const nextMotion = clamp(motion + (muted ? -1 : 1) * dt / coastSeconds);
    const travel = dt * (smooth(motion) + smooth(nextMotion)) / 2;
    motion = nextMotion;
    radialTime += travel;
    advanceRadialSignals(signals, radialTime, travel, muted ? "idle" : "speak", muted ? 0 : .48);
    paintCore();
  }
  if (screen === "opening" || screen === "closing" ||
      (screen === "voice" && !reduced.matches && (!muted || motion > 0))) requestFrame();
}

function transition(next) {
  changeScreen(next);
  progress = 0;
  startedAt = performance.now();
  lastRadialFrame = undefined;
  signals.dots = [];
  if (next === "opening") {
    radialTime = 0;
    signals.next = signals.step = signals.centerTint = 0;
    for (const ring of [signals.amber, signals.mint]) ring.angle = ring.activity = 0;
    setPaused(false);
  }
  if (reduced.matches) finish();
  else {
    render();
    requestFrame();
  }
}

function setPaused(paused) {
  muted = paused;
  if (paused) {
    signals.dots = [];
  }
  if (progress < 1 || reduced.matches) motion = paused ? 0 : 1;
  voice.toggleAttribute("data-paused", paused);
  coreToggle.setAttribute("aria-pressed", String(paused));
  voiceStatus.textContent = paused ? "PREVIEW PAUSED" : "VOICE PREVIEW";
}

talk.onclick = () => transition("opening");
close.onclick = () => transition("closing");
coreToggle.onclick = () => {
  setPaused(!muted);
  lastRadialFrame = undefined;
  paintCore();
  if (!reduced.matches) requestFrame();
};
reduced.addEventListener("change", () => {
  if (reduced.matches && (screen === "opening" || screen === "closing")) finish();
  if (screen === "voice") {
    if (reduced.matches) {
      motion = muted ? 0 : 1;
      paintCore();
    } else requestFrame();
  }
});
new ResizeObserver(paintCore).observe(phone);
render();
