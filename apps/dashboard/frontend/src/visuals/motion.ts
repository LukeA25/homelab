import { useEffect, useRef, useState } from "react";

/** to is where the numbers should be. A new item starts at from. step items appear one after another. now skips easing. */
export type Goal = { to: number[]; from?: number[]; step?: boolean; slow?: boolean; now?: boolean; with?: string };
type Entry = { at: number[]; start: number };

// Milliseconds between parts, so a burst still reads as a sequence. A long queue speeds up.
const GAP = 240, HURRY = 90, LONG = 2500;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Ease every number toward its goal. Goals may change at any moment, which is what happens while a visual
 * is still arriving. Without play, whatever is there at first simply shows.
 */
export function useMotion(goals: Map<string, Goal>, play: boolean) {
  const entries = useRef(new Map<string, Entry>()), next = useRef(0), first = useRef(true), frame = useRef(0);
  const target = useRef(goals), [, paint] = useState(0);
  target.current = goals;
  const known = entries.current, now = performance.now(), skip = calm();
  for (const key of [...known.keys()]) if (!goals.has(key)) known.delete(key);
  for (const [key, goal] of goals) {
    const old = known.get(key);
    if (skip || goal.now || !old && first.current && !play) known.set(key, { at: [...goal.to], start: 0 });
    else if (!old) {
      let start = goal.with ? known.get(goal.with)?.start ?? now : now;
      if (goal.step) { start = Math.max(now, next.current); next.current = start + (start - now > LONG ? HURRY : GAP); }
      known.set(key, { at: [...(goal.from ?? goal.to)], start });
    }
  }
  useEffect(() => {
    first.current = false;
    if (frame.current) return;
    let last = performance.now();
    const tick = (time: number) => {
      const passed = Math.min(64, Math.max(0, time - last));
      let waiting = false, moved = false;
      last = time;
      for (const [key, goal] of target.current) {
        const entry = entries.current.get(key);
        if (!entry) continue;
        const rate = 1 - Math.exp(-passed / (goal.slow ? 800 : 140));
        entry.at.forEach((value, i) => {
          const gap = goal.to[i] - value;
          if (!gap) return;
          if (time < entry.start) { waiting = true; return; }
          entry.at[i] = Math.abs(gap) < Math.max(1, Math.abs(goal.to[i])) * .002 ? goal.to[i] : value + gap * rate;
          moved = true;
        });
      }
      // The paint after the last move finds nothing left to do, which ends the loop.
      frame.current = waiting || moved ? requestAnimationFrame(tick) : 0;
      if (moved) paint(n => n + 1);
    };
    frame.current = requestAnimationFrame(tick);
  });
  useEffect(() => () => { cancelAnimationFrame(frame.current); frame.current = 0; }, []);
  return (key: string) => known.get(key)?.at ?? target.current.get(key)?.to ?? [];
}
