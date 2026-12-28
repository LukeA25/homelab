function same(left, right) {
  if (left === right) return true;
  if (!left || !right || typeof left !== 'object' || typeof right !== 'object') return false;
  const keys = Object.keys(left);
  return keys.length === Object.keys(right).length &&
    keys.every(key => Object.hasOwn(right, key) && same(left[key], right[key]));
}

function intervals(events) {
  const finishes = new Map(events.filter(e => e.kind === 'finish').map(e => [e.session, e.at]));
  return events.filter(e => e.kind === 'start').map(e => [e.at, finishes.get(e.session) ?? Infinity]);
}

export function reconcile(book, remote) {
  const known = new Map(remote.map(event => [event.id, event]));
  const pending = [];
  const acknowledged = new Set();
  for (const event of book.events.slice(book.revision)) {
    if (!known.has(event.id)) pending.push(event);
    else if (same(known.get(event.id), event)) acknowledged.add(event.id);
    else return {error: 'Two versions of the same entry need review.'};
  }
  const prefix = book.events.slice(0, book.revision);
  const rewritten = prefix.some((e, i) => !same(e, remote[i]));
  if (rewritten) {
    // A previous server merge may remove session boundaries and reassign sets.
    // Require all acknowledged work to survive, including corrections and undo.
    for (const e of prefix) {
      const saved = known.get(e.id);
      if (!saved && ['start','finish'].includes(e.kind)) continue;
      if (!saved) return {error: 'A previously saved entry is missing from the server.'};
      const normalized = {...e, session:saved.session};
      if (e.kind === 'finish') normalized.at = saved.at;
      if (!same(normalized, saved)) return {error: 'Previously saved entries differ.'};
    }
  }
  const oldIds = new Set(prefix.map(e => e.id));
  const changes = remote.filter(e => !oldIds.has(e.id) && !acknowledged.has(e.id));
  const shared = new Set(['availability','template','goal','variant','increment']);
  if (changes.some(e => pending.some(p => e.session === p.session ||
      (e.kind === p.kind && shared.has(e.kind))))) {
    return {error: 'Both devices changed the same workout or setting.'};
  }
  const localTimes = intervals(pending);
  if (localTimes.length && intervals(remote).some(([a,b]) =>
      localTimes.some(([c,d]) => c <= b && a <= d))) {
    return {error: 'Workout times overlap. Check both journals before merging.'};
  }
  return {pending, rewritten};
}
