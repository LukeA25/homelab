import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { Box, Point } from "./layout";

export type Camera = { x: number; y: number; k: number };
const READ = .5, MOST = 3, SLIP = 6;
const clamp = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high);

/**
 * Drag, pinch, wheel and keyboard movement over a drawing. x and y are the drawing point at the top left.
 * Until the reader moves it, the camera frames the drawing by itself.
 */
export function useCamera(stage: RefObject<HTMLDivElement>, frame: Box, follow?: Point) {
  const [size, setSize] = useState({ w: 0, room: 0 });
  const [own, setOwn] = useState<Camera & { now: boolean }>();
  useLayoutEffect(() => {
    const box = stage.current!, holder = box.closest(".visual-body");
    const look = () => setSize(old => {
      const w = box.clientWidth, room = holder?.clientHeight || innerHeight * .75;
      return old.w === w && old.room === room ? old : { w, room };
    });
    look();
    const watch = new ResizeObserver(look);
    watch.observe(box);
    if (holder) watch.observe(holder);
    return () => watch.disconnect();
  }, []);

  const wide = size.w / frame.w || 1;
  // Leave a strip of page below, so the page can always be scrolled.
  const height = Math.round(clamp(frame.h * clamp(wide, READ, 1.25), 150, Math.max(230, size.room - 80)));
  const fit = Math.min(wide, height / frame.h, 1.25), least = Math.min(fit, READ);
  const settle = (c: Camera): Camera => {
    const k = clamp(c.k, least * .8, MOST), w = size.w / k, h = height / k;
    const hold = (at: number, from: number, full: number, seen: number) => full <= seen
      ? clamp(at, from + full - seen, from) : clamp(at, from - seen * .4, from + full - seen * .6);
    return { x: hold(c.x, frame.x, frame.w, w), y: hold(c.y, frame.y, frame.h, h), k };
  };
  const whole = (k: number): Camera => {
    const w = size.w / k, h = height / k;
    const place = (from: number, full: number, seen: number, at: number | undefined, rest: number) => full <= seen + 1
      ? from - (seen - full) / 2 : clamp(at === undefined ? rest : at - seen / 2, from, from + full - seen);
    return { x: place(frame.x, frame.w, w, follow?.x, frame.x + (frame.w - w) / 2), y: place(frame.y, frame.h, h, follow?.y, frame.y), k };
  };
  const auto = whole(Math.max(fit, READ)), camera = own ? { ...settle(own), now: own.now } : { ...auto, now: false };
  const inside = frame.w * camera.k <= size.w + 2 && frame.h * camera.k <= height + 2;

  const zoomAt = (c: Camera, by: number, px: number, py: number): Camera => {
    const k = clamp(c.k * by, least * .8, MOST);
    return { x: c.x + px / c.k - px / k, y: c.y + py / c.k - py / k, k };
  };
  const state = { camera, height, inside, setOwn, settle, zoomAt };
  const latest = useRef(state);
  latest.current = state;

  useEffect(() => {
    const box = stage.current!, touches = new Map<number, Point>();
    let moved = false, held = false, grip: { x: number; y: number; gap: number } | undefined;
    const move = (c: Camera) => {
      const next = { ...latest.current.settle(c), now: true };
      // Two fingers can report before the next paint, so each builds on the other.
      latest.current = { ...latest.current, camera: next };
      latest.current.setOwn(next);
    };
    const local = (e: { clientX: number; clientY: number }) => { const r = box.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    const grasp = () => {
      const all = [...touches.values()], [a, b = a] = all;
      return a && { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, gap: Math.hypot(a.x - b.x, a.y - b.y) };
    };
    const down = (e: PointerEvent) => {
      if (e.pointerType === "mouse" && e.button || (e.target as Element).closest("button")) return;
      if (!touches.size) moved = false;
      touches.set(e.pointerId, local(e));
      grip = grasp();
    };
    const drag = (e: PointerEvent) => {
      const old = touches.get(e.pointerId);
      if (!old || !grip) return;
      const point = local(e);
      // A tap may wobble. Only a real drag moves the drawing and cancels the tap.
      if (!moved && touches.size === 1 && Math.hypot(point.x - grip.x, point.y - grip.y) < SLIP) return;
      if (!moved) for (const id of touches.keys()) try { box.setPointerCapture(id); } catch { /* already gone */ }
      moved = true;
      touches.set(e.pointerId, point);
      const next = grasp()!, c = latest.current.camera;
      const zoomed = next.gap && grip.gap ? latest.current.zoomAt(c, next.gap / grip.gap, grip.x, grip.y) : c;
      move({ ...zoomed, x: zoomed.x - (next.x - grip.x) / zoomed.k, y: zoomed.y - (next.y - grip.y) / zoomed.k });
      grip = next;
    };
    const up = (e: PointerEvent) => { if (touches.delete(e.pointerId)) grip = grasp(); };
    const click = (e: MouseEvent) => { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } };
    const wheel = (e: WheelEvent) => {
      const { camera: c, inside: all, zoomAt: zoom } = latest.current, p = local(e), unit = e.deltaMode ? 16 : 1;
      if (e.ctrlKey || e.metaKey) { e.preventDefault(); move(zoom(c, Math.exp(-clamp(e.deltaY * unit, -60, 60) * .01), p.x, p.y)); }
      else if (!all) { e.preventDefault(); move({ ...c, x: c.x + e.deltaX * unit / c.k, y: c.y + e.deltaY * unit / c.k }); }
    };
    // Safari on a Mac reports trackpad pinches only as gesture events.
    const pinch = (e: Event) => {
      e.preventDefault();
      if (touches.size) return;
      const g = e as Event & { scale: number; clientX: number; clientY: number };
      if (e.type === "gesturechange" && held) { const p = local(g), by = g.scale / last; move(latest.current.zoomAt(latest.current.camera, by, p.x, p.y)); }
      held = e.type !== "gestureend"; last = g.scale;
    };
    let last = 1;
    const tie: [string, EventListener, AddEventListenerOptions?][] = [["pointerdown", down as EventListener], ["pointermove", drag as EventListener],
      ["pointerup", up as EventListener], ["pointercancel", up as EventListener], ["click", click as EventListener, { capture: true }],
      ["wheel", wheel as EventListener, { passive: false }], ["gesturestart", pinch, { passive: false }], ["gesturechange", pinch, { passive: false }], ["gestureend", pinch, { passive: false }]];
    for (const [name, run, how] of tie) box.addEventListener(name, run, how);
    return () => { for (const [name, run, how] of tie) box.removeEventListener(name, run, how); };
  }, []);

  const step = (by: number) => setOwn({ ...settle(zoomAt(camera, by, size.w / 2, height / 2)), now: false });
  return { camera, height, ready: size.w > 0, inside, moved: !!own, step,
    all: () => setOwn({ ...whole(fit), now: false }), reset: () => setOwn(undefined),
    pan: (dx: number, dy: number) => setOwn({ ...settle({ ...camera, x: camera.x + dx / camera.k, y: camera.y + dy / camera.k }), now: false }),
    show: (p: Point) => setOwn({ ...settle({ k: camera.k, x: p.x - size.w / camera.k / 2, y: p.y - height / camera.k / 2 }), now: false }) };
}
