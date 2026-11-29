export const DAY = 86400000;

export function coverage(sets, rules, now, days = 7) {
  const muscles = new Map();
  for (const names of Object.values(rules.directTargets)) {
    for (const name of names) muscles.set(name, {direct: 0, indirect: 0, last: null});
  }
  for (const set of sets) {
    if (set.warm || set.reps===0 || set.at > now) continue;
    for (const type of ['direct', 'indirect']) {
      for (const name of set[type] || rules[type + 'Targets'][set.exercise] || []) {
        const entry = muscles.get(name) || {direct: 0, indirect: 0, last: null};
        if (set.at > now - days * DAY) entry[type]++;
        if (type === 'direct') entry.last = Math.max(entry.last || 0, set.at);
        muscles.set(name, entry);
      }
    }
  }
  return muscles;
}

export function available(plan, lastDirect, at, rules) {
  return plan.filter(([name]) => (rules.directTargets[name] || []).every(muscle => {
    const last = lastDirect.get(muscle)?.last;
    return last == null || at - last >= rules.directRecoveryHours * 3600000;
  }));
}

function exerciseTiming(name, rules) {
  const heavy = rules.priorityLifts.includes(name);
  const rest = rules.restByExercise?.[name] ?? (heavy ? rules.heavyRestSeconds : rules.accessoryRestSeconds);
  const setup = heavy ? rules.heavySetupSeconds : rules.setupSeconds;
  return {rest, setup};
}

export function planMinutes(plan, rules) {
  let seconds = 0;
  for (const [name, target] of plan) {
    const match = target.match(/^(\d+) × /);
    if (!match || Number(match[1]) < 1) return null;
    const count = Number(match[1]);
    const {rest, setup} = exerciseTiming(name, rules);
    seconds += setup + count * rules.setSeconds + (count - 1) * rest;
  }
  return Math.ceil(seconds / 60);
}

export function fit(plan, minutes, rules) {
  if (!Number.isFinite(minutes)) return plan;
  let seconds = minutes * 60;
  const result = [];
  for (const [name, target] of plan) {
    const match = target.match(/^(\d+) × (.+)$/);
    const {rest, setup} = exerciseTiming(name, rules);
    const wanted = match ? Math.min(Number(match[1]), rules.initialSets) : 1;
    const count = Math.min(wanted, Math.floor((seconds - setup + rest) / (rules.setSeconds + rest)));
    if (count < 1) continue;
    result.push([name, match ? count + ' × ' + match[2] : target]);
    seconds -= setup + rules.setSeconds * count + rest * (count - 1);
    if (result.length >= rules.initialExercises) break;
  }
  return result;
}

export function weekPlan(windows, routines, sets, rules) {
  const sorted = [...windows].sort((a,b)=>a.at-b.at);
  const simulated = [...sets];
  return sorted.map(({at, minutes}, i) => {
    const last = coverage(simulated, rules, at);
    const spaced = sorted.length <= 2 && sorted.every(w => w.at === at || Math.abs(w.at-at) >= rules.directRecoveryHours*3600000);
    const names = Object.keys(routines);
    const preferred = spaced ? 'Full body ' + (i % 2 ? 'B' : 'A') : ['Push','Legs and Abs','Pull','Adaptive'][i%4];
    const candidates = [preferred, ...names].filter(n=>routines[n]);
    const choices = candidates.map(name => ({name, plan:fit(available(name==='Adaptive'?adaptivePlan(simulated,rules,at):routines[name],last,at,rules),minutes,rules)}));
    const choice = choices.find(c=>c.plan.length>=2) || choices.find(c=>c.plan.length) || {name:'Recovery window',plan:[]};
    for (const [exercise] of choice.plan) simulated.push({exercise,at:at+minutes*60000});
    return {at,minutes,...choice};
  });
}

export function timing(events, end) {
  let pausedAt = null, paused = 0;
  for (const e of events) {
    if (e.kind === 'pause' && pausedAt === null) pausedAt = e.at;
    if (e.kind === 'resume' && pausedAt !== null) {
      paused += Math.max(0,e.at-pausedAt);
      pausedAt = null;
    }
  }
  return paused + (pausedAt === null ? 0 : Math.max(0,end-pausedAt));
}

export function progression(name, history, increment) {
  const exposures = history.map(({plan,sets})=>({
    target:plan.find(([exercise])=>exercise===name)?.[1],
    work:sets.filter(e=>e.exercise===name && !e.warm && e.reps!==0 && (!e.side||e.side==='Both'))
  })).filter(e=>e.work.length);
  const last = exposures[0]?.work.at(-1);
  if (!last) return null;
  const hold = {load:last.load,reason:'Repeat the previous load while building reps.'};
  if (!(increment>0)) return hold;
  function qualifies(exposure) {
    const target=exposure?.target?.match(/^(\d+) × (\d+)(?:[–-](\d+))?$/);
    if(!target || exposure.work.length<Number(target[1])) return false;
    return exposure.work.every(s=>!s.failed && s.load===last.load && s.reps>=Number(target[3]||target[2]) && (s.rir==null||s.rir>=1));
  }
  const recent=exposures[0];
  const confirmed=recent.work.every(s=>s.rir!=null) || (recent.target===exposures[1]?.target && qualifies(exposures[1]));
  return qualifies(recent)&&confirmed ? {load:last.load+increment,reason:'Completed the target range. Try your next available increment.'} : hold;
}

export function typicalRest(events, name, now) {
  const samples=[];
  let last=null, interrupted=false;
  const undone=new Set(events.filter(e=>e.kind==='undo').map(e=>e.target));
  for(const event of events){
    if(event.kind==='pause')interrupted=true;
    if(event.kind==='set'){
      last=undone.has(event.id)?null:event;
      interrupted=false;
    }
    if(event.kind==='begin'){
      if(last && last.session===event.session && event.exercise===name && last.exercise===name && !last.warm && !interrupted && last.at>=now-56*DAY && event.at>last.at)
        samples.push((event.at-last.at)/1000);
      last=null;
    }
  }
  if(samples.length<5)return null;
  samples.sort((a,b)=>a-b);
  const mid=Math.floor(samples.length/2);
  return {seconds:(samples[mid]+samples[Math.floor((samples.length-1)/2)])/2,count:samples.length};
}

export function remainingPlan(plan, sets, minutes, rules) {
  const counts = new Map();
  for(const set of sets.filter(s=>!s.warm && s.reps!==0)) counts.set(set.exercise,(counts.get(set.exercise)||0)+1);
  const remaining = [];
  for(const [name,target] of plan){
    const match=target.match(/^(\d+) × (.+)$/);
    const done=counts.get(name)||0;
    if(match && done>=Number(match[1]))continue;
    remaining.push([name,match?(Number(match[1])-done)+' × '+match[2]:target]);
  }
  // Session targets include sets already completed. Only fit the outstanding work.
  return fit(remaining,minutes,rules).map(([name,target])=>{
    const match=target.match(/^(\d+) × (.+)$/);
    return [name,match?(Number(match[1])+(counts.get(name)||0))+' × '+match[2]:target];
  });
}

export function adaptivePlan(sets, rules, at) {
  const recent = coverage(sets,rules,at,28);
  const catalog = Object.entries(rules.directTargets).map(([name,muscles])=>{
    const work = muscles.reduce((sum,muscle)=>{
      const group=recent.get(muscle);
      return sum+(group?.direct||0)+(group?.indirect||0)*0.5;
    },0)/Math.max(1,muscles.length);
    const priority = rules.priorityLifts.includes(name) ? 2 : muscles.some(m=>['Rear delts','Lateral delts'].includes(m)) ? 1 : 0;
    return {name,muscles,score:work-priority};
  }).sort((a,b)=>a.score-b.score);
  const eligible = available(catalog.map(item=>[item.name,'']),recent,at,rules).map(x=>x[0]);
  const used = new Set();
  const result = [];
  for(const item of catalog){
    if(!eligible.includes(item.name)||item.muscles.some(m=>used.has(m)))continue;
    const prescription = Object.values(rules.templates).flat().find(([name])=>name===item.name)?.[1];
    if(!prescription)continue;
    result.push([item.name,prescription]);
    for(const muscle of item.muscles)used.add(muscle);
    if(result.length>=rules.initialExercises)break;
  }
  return result;
}

export function learnedTiming(sets, events, rules, now) {
  const rests={};
  for(const name of new Set(sets.map(s=>s.exercise))){
    const typical=typicalRest(events,name,now);
    if(typical)rests[name]=Math.max(typical.seconds,rules.priorityLifts.includes(name)?rules.heavyRestSeconds:0);
  }
  return {...rules,restByExercise:rests};
}
