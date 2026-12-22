import {reconcile} from './reconcile.mjs';
class JournalConflict extends Error {}
import {bodyMap,regionNames} from './body.mjs';
import {DAY, available, coverage, fit, planMinutes, timing, weekPlan, progression, typicalRest, remainingPlan, adaptivePlan, learnedTiming} from './training.mjs';
const rules = await (await fetch('./rules.json')).json();
const main = document.querySelector('main');
const status = document.querySelector('#sync');
// A second tab must not race the first tab's persistent outbox.
if(navigator.locks){
  const owned=await new Promise(resolve=>navigator.locks.request('gym-journal-writer',{ifAvailable:true},lock=>{
    resolve(Boolean(lock));
    if(lock)return new Promise(()=>{});
  }));
  if(!owned){
    status.textContent='Journal already open';
    main.textContent='Continue in the other journal tab, or close it and reload this one.';
    throw new Error('Journal open in another tab');
  }
}
const baseTargets=structuredClone(rules.directTargets),baseIndirect=structuredClone(rules.indirectTargets);
const storage = 'gym-journal-v1';
let book = JSON.parse(localStorage.getItem(storage) || '{"events":[],"revision":0}');
let tab = 'Train', routine = Object.keys(rules.templates)[0], minutes = '45', exercise = '';
let coachReply=null, coachBusy=false, reports=[];
let syncing = false, conflict = false;
let centralGoal = null;
async function refreshProgress(){
  if(location.hostname!=='nova.home.arpa')return;
  try {
    const response=await fetch('../api/v2/gym-progress',{cache:'no-store',redirect:'error'});
    if(!response.ok)return;
    centralGoal=(await response.json()).goal;
    const label=main.querySelector('.attendance strong');
    if(label && centralGoal)label.textContent=attendanceLabel();
  }catch{ /* Journal sync stays available offline. */ }
}
function attendanceLabel(){
  return centralGoal.confirmed+' / '+centralGoal.target+(centralGoal.synced?'':' (last sync)');
}

const esc = value => String(value ?? '').replace(/[&<>"']/g,c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date = time => new Date(time).toLocaleDateString(undefined,{month:'short',day:'numeric'});
const clock = ms => [Math.floor(Math.max(0,ms)/60000),String(Math.floor(Math.max(0,ms)/1000)%60).padStart(2,'0')].join(':');
const action = (id,label,primary=false) => '<button data-action="'+id+'" class="'+(primary?'primary':'')+'">'+esc(label)+'</button>';
const row = (label,value) => '<div class="row"><strong>'+esc(label)+'</strong><span>'+esc(value)+'</span></div>';
const options = (items,current) => items.map(x=>'<option '+(x===current?'selected':'')+'>'+esc(x)+'</option>').join('');
function downloadJournal(){
 const url=URL.createObjectURL(new Blob([JSON.stringify(book,null,2)],{type:'application/json'}));
 const link=document.createElement('a');link.href=url;link.download='training-journal.json';link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function save(){localStorage.setItem(storage,JSON.stringify(book))}
function append(kind,fields={}) {
  if (conflict) return;
  const id = crypto.randomUUID();
  const event = {id,kind,session:active()?.session || id,at:Date.now(),...fields};
  book.events.push(event);
  try {save()} catch(e){book.events.pop();status.textContent='Storage full. Entry could not be saved.';return}
  render();sync();
}
async function sync(){
  if(syncing || conflict)return;
  syncing=true;
  try {
    const response=await fetch('./api/events',{cache:'no-store'});
    if(!response.ok)throw Error();
    const remote=await response.json();
    const {pending,rewritten,error}=reconcile(book,remote);
    if(error)throw new JournalConflict(error);
    const boundary=book.events.length;
    if(rewritten || (pending.length && remote.length!==book.revision)){
      const backup=storage+'-recovery';
      if(!localStorage.getItem(backup))localStorage.setItem(backup,JSON.stringify(book));
    }
    if(pending.length){
      const batch=pending.length>1;
      const payload=batch?{events:pending}:{event:pending[0]};
      const result=await fetch(batch?'./api/events/recover':'./api/events',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...payload,revision:remote.length})
      });
      if(result.status===409){
        status.textContent='Journal changed. Retrying…';
        setTimeout(sync,1000);
        return;
      }
      if([400,413,422].includes(result.status))throw new JournalConflict('The server could not apply these entries safely.');
      if(!result.ok)throw Error();
      if((await result.json()).revision!==remote.length+pending.length)throw Error();
    }
    // Entries recorded while the request was in flight still belong to the outbox.
    if(rewritten || remote.length!==book.revision || pending.length){
      const next={...book,events:[...remote,...pending,...book.events.slice(boundary)],revision:remote.length+pending.length};
      localStorage.setItem(storage,JSON.stringify(next));
      book=next;
      if(rewritten || remote.length+pending.length!==boundary)render();
    }
    status.textContent='Saved to journal';
    if(!active())void refreshProgress();
  }catch(e){
    if(e instanceof JournalConflict){
      conflict=e.message;
      render();
      status.textContent='Device conflict. Local entries retained.';
    }else{
      status.textContent=e.name==='QuotaExceededError'?'Storage full. Export your local journal.':'Offline · saved on device';
    }
  }finally{syncing=false}
  if(!conflict && status.textContent==='Saved to journal' && book.revision<book.events.length)sync();
}
const eventsOf = s => book.events.filter(e=>e.session===s.session);
const latest = kind => book.events.filter(e=>e.kind===kind).at(-1);
function active(){const s=latest('start');return s && !eventsOf(s).some(e=>e.kind==='finish')?s:null}
function sets(s){
  const events=eventsOf(s), undone=new Set(events.filter(e=>e.kind==='undo').map(e=>e.target));
  const changes = new Map(events.filter(e=>e.kind==='correct').map(e=>[e.target,e]));
  return events.filter(e=>e.kind==='set' && !undone.has(e.id)).map(e=>{
    const change=changes.get(e.id);
    return change ? {...e,load:change.load,reps:change.reps,warm:change.warm,failed:change.failed??e.failed,side:change.side??e.side} : e;
  });
}
function paused(s){return eventsOf(s).filter(e=>['pause','resume'].includes(e.kind)).at(-1)?.kind==='pause'}
const starts = () => book.events.filter(e=>e.kind==='start');
const finished = () => starts().filter(s=>eventsOf(s).some(e=>e.kind==='finish'));
const heavy = name => ['Barbell Bench Press','Back Squat'].includes(name);
function estimate(set){return heavy(set.exercise)&&(!set.side||set.side==='Both')&&!set.warm && set.reps>=2 && set.reps<=8 ? set.load*(1+set.reps/30):null}
function eligiblePlan(name){
 const now=Date.now(), all=starts().flatMap(sets);
 const original=name==='Adaptive'?adaptivePlan(all,rules,now):templates()[name] || [];
 return fit(available(original,coverage(starts().flatMap(sets),rules,Date.now()),Date.now(),rules),Number(minutes)||Infinity,learnedTiming(all,book.events,rules,now));
}
function templates(){
 const entries=new Map(Object.entries(rules.templates));
 for(const event of book.events.filter(e=>e.kind==='template')){
   if(event.archived)entries.delete(event.name);
   else entries.set(event.name,event.plan);
 }
 entries.set('Adaptive',adaptivePlan(starts().flatMap(sets),rules,Date.now()));
 const historical=entries.get('Accessory');
 if(historical)entries.set('Accessory',historical.flatMap(entry=>entry[0]==='Curls/Skull crushers superset'?[['Curls',entry[1]],['Skull crushers',entry[1]]]:[entry]));
 return Object.fromEntries(entries);
}
const revisionsOf=s=>eventsOf(s).filter(e=>['start','plan','duration','resume'].includes(e.kind)&&Array.isArray(e.plan));
const sessionPlan=s=>revisionsOf(s).at(-1)?.plan??s.plan;
function deadlineOf(s){
 const adjustment=eventsOf(s).findLast(e=>e.kind==='duration');
 return adjustment?adjustment.deadline:s.deadline;
}
function fitRemaining(s,deadline){
  return remainingPlan(sessionPlan(s),sets(s),deadline===null?Infinity:Math.max(0,(deadline-Date.now())/60000),rules);
}
const windows=()=>latest('availability')?.windows || [];
function upcomingPlan(){
 return weekPlan(windows().filter(w=>w.at>=Date.now()),templates(),starts().flatMap(sets),rules);
}
function windowForm(slot){
 const local=slot ? new Date(slot.at-new Date(slot.at).getTimezoneOffset()*60000).toISOString().slice(0,16) : '';
 const controls='<label>Available from<input type="datetime-local" name="when" required value="'+local+'"></label>'+
   '<label>Minutes<input type="number" name="length" min="5" max="240" value="'+(slot?.minutes??45)+'" required></label>';
 return '<form data-window="'+(slot?.at??'')+'">'+controls+'<button>'+(slot?'Save changes':'Add window')+'</button></form>';
}
function weeklyAttendance(history){
 const today=new Date();
 const monday=new Date(today);
 monday.setHours(0,0,0,0);
 monday.setDate(monday.getDate()-(monday.getDay()+6)%7);
 const counts=new Map();
 for(const session of history){
   if(session.at<monday.getTime() || !sets(session).some(set=>!set.warm && set.reps!==0))continue;
   const day=new Date(session.at).toDateString();
   counts.set(day,(counts.get(day)||0)+1);
 }
 let completed=0;
 let days='';
 for(let offset=0;offset<7;offset++){
   const day=new Date(monday);
   day.setDate(day.getDate()+offset);
   const count=counts.get(day.toDateString())||0;
   completed+=count;
   const current=day.toDateString()===today.toDateString();
   const description=day.toLocaleDateString(undefined,{weekday:'long',month:'short',day:'numeric'})+', '+count+' completed';
   days+='<li class="'+(count?'trained':'')+'" '+(current?'aria-current="date"':'')+'><span class="visually-hidden">'+esc(description)+'</span><span aria-hidden="true">'+(current?'Today':esc(day.toLocaleDateString(undefined,{weekday:'short'})))+'</span><b aria-hidden="true">'+day.getDate()+'</b></li>';
 }
 return '<section class="attendance"><h1>This week</h1><p><strong>'+(centralGoal?attendanceLabel():completed+' / '+(latest('goal')?.target||rules.weeklyTarget))+'</strong> workouts completed</p><ol aria-label="Weekly attendance">'+days+'</ol></section>';
}

function workoutPreview(){
 const plan=eligiblePlan(routine);
 const observed=learnedTiming(starts().flatMap(sets),book.events,rules,Date.now());
 const duration=planMinutes(plan,observed);
 const summary=plan.length+' exercise'+(plan.length===1?'':'s')+(duration?' · About '+duration+' min':'');
 return '<section class="workout-preview"><div class="session-cover"><div><span>Workout preview</span><h2>'+esc(routine)+'</h2></div><div class="plates" aria-hidden="true"><i></i><i></i><i></i></div></div><div class="plan-selectors"><label>Routine<select id="routine">'+options(Object.keys(templates()),routine)+'</select></label><label>Minutes<select id="minutes">'+options([...new Set(['30','45','60','75',minutes,'Unlimited','Custom'])],minutes)+'</select></label></div>'+
   (plan.length?'<div class="preview-list"><p>'+esc(summary)+'</p>'+plan.map(x=>row(...x)).join('')+'</div>'+action('start','Start workout',true):'<p>No eligible exercises for this routine and time budget.</p>')+
   '<p class="muted">Recent direct work is excluded for 48 hours. Unmapped variants need manual review.</p></section>';
}

function weekView(){
 const slots=upcomingPlan();
 const visits=slots.map(w=>row(new Date(w.at).toLocaleString(),w.name+' / '+w.minutes+' min')+
   '<details><summary>Planned exercises</summary>'+w.plan.map(x=>row(...x)).join('')+
   (!active() && w.plan.length?action('choose-'+w.at,'Use this workout'):'')+'</details>'+
   '<details><summary>Change visit</summary>'+windowForm(w)+action('remove-window-'+w.at,'Remove visit')+'</details>');
 return '<details><summary>Weekly availability</summary>'+visits.join('')+windowForm(null)+'</details>';
}
let side='Front',lookback=7;
function bodyView(){
 const stats=coverage(starts().flatMap(sets),rules,Date.now(),lookback);
 const names=regionNames(side);
 const entries=[...stats].sort(([a],[b])=>(names.includes(a)?names.indexOf(a):100)-(names.includes(b)?names.indexOf(b):100));
 return '<h2>Muscle coverage</h2><div class="controls"><label>View<select id="side">'+options(['Front','Back'],side)+'</select></label><label>Days<select id="lookback">'+options(['7','14','28','90'],String(lookback))+'</select></label></div>'+bodyMap(side,stats)+entries.map(([name,m])=>{
   const next=m.last+rules.directRecoveryHours*3600000;
   return row((names.includes(name)?(names.indexOf(name)+1)+'. ':'')+name,m.direct+' direct / '+m.indirect+' indirect'+(m.last && next>Date.now()?' / Eligible '+new Date(next).toLocaleString():' / Eligible'));
 }).join('');
}
function historySummary(s){
 const records=sets(s);
 const events=eventsOf(s);
 const finish=events.find(e=>e.kind==='finish');
 const wall=finish.at-s.at;
 const movements=new Set(records.filter(e=>!e.warm && e.reps!==0).map(e=>e.exercise));
 const gaps=[];
 for(let i=1;i<records.length;i++){
   const prior=records[i-1],current=records[i];
   const begin=events.find(e=>e.kind==='begin' && e.exercise===current.exercise && e.at>=prior.at && e.at<=current.at);
   const interrupted=events.some(e=>e.kind==='pause' && e.at>=prior.at && e.at<current.at);
   gaps.push(row(begin?'Measured rest':'Between completions',clock((begin?.at??current.at)-prior.at)+(interrupted?' / interrupted':'')));
 }
 return row('Time',clock(wall)+' elapsed / '+clock(wall-timing(events,finish.at))+' unpaused')+
   row('Exercises logged',movements.size+' / originally planned: '+s.plan.length)+
   row('Working sets completed',records.filter(e=>!e.warm && e.reps>0).length)+
   row('Warm-up sets',records.filter(e=>e.warm && e.reps>0).length)+
   row('Missed reps',records.filter(e=>e.failed).length)+
   row('Explicit skips',events.filter(e=>e.skippedExercise).map(e=>e.skippedExercise).join(', ')||'None recorded')+
   row('Original exercises without working sets',s.plan.filter(([name])=>!movements.has(name)).map(([name])=>name).join(', ')||'None')+
   row('Working reps',records.filter(e=>!e.warm && e.reps!==0).reduce((n,e)=>n+e.reps,0))+
   (gaps.length?'<details><summary>Rest intervals</summary>'+gaps.join('')+'</details>':'');
}
function focusView(){
 const all=finished().flatMap(sets).filter(e=>!e.warm && e.reps!==0);
 if(!all.length)return '<p>Log your first working set to start tracking coverage.</p>';
 const oldest=Math.min(...all.map(e=>e.at));
 if(Date.now()-oldest<28*DAY)return '<p>Coverage is provisional while the first four weeks of history accumulate.</p>';
 const stats=coverage(all,rules,Date.now(),28);
 const groups=['Quads','Chest','Lats','Lateral delts','Rear delts'];
 const candidates=groups.filter(n=>!(stats.get(n)?.direct)).slice(0,2);
 return candidates.map(n=>{
   const exercise=Object.keys(rules.directTargets).find(e=>rules.directTargets[e].includes(n));
   return row(n+' / no direct sets in 28 days',(stats.get(n)?.indirect||0)+' indirect sets. Consider '+exercise+'.');
 }).join('');
}
function trendView(label,points){
 const values=points.map(p=>p.value),low=Math.min(...values),high=Math.max(...values);
 const coords=points.map((p,i)=>[5+290*i/Math.max(1,points.length-1),55-50*(p.value-low)/Math.max(1,high-low)]);
 return '<details><summary>'+esc(label)+'</summary><svg viewBox="0 0 300 60" role="img" aria-label="'+esc(label)+'"><polyline fill="none" stroke="currentColor" stroke-width="2" points="'+coords.map(p=>p.join(',')).join(' ')+'"/>'+coords.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="2" fill="currentColor"/>').join('')+'</svg>'+points.map(p=>row(date(p.at),p.value.toFixed(1)+' lb')).join('')+'</details>';
}
function setField(id, label, value, step, minimum){
 const buttons = step ? [-1,1].map(direction => {
   const verb=direction<0?'Decrease':'Increase';
   return '<button type="button" data-adjust="'+id+'" data-delta="'+direction*step+'" aria-label="'+verb+' '+label+'">'+(direction<0?'−':'+')+'</button>';
 }) : [];
 return '<div class="set-field"><label for="'+id+'">'+label+'</label><div>'+buttons.slice(0,1).join('')+
   '<input id="'+id+'" type="number" inputmode="'+(id==='load'?'decimal':'numeric')+'" step="'+(id==='load'?'any':'1')+'" min="'+minimum+'" required value="'+esc(value)+'">'+buttons.slice(1).join('')+'</div></div>';
}

function attemptDetails(set){
 return '<label>Side<select name="side" aria-label="Side">'+options(['Both','Left','Right'],set.side||'Both')+'</select></label>'+
   '<label>Missed a rep<input type="checkbox" name="failed" '+(set.failed?'checked':'')+'></label>';
}
function performance(set){
 const side=set.side && set.side!=='Both'?' / '+set.side:'';
 return set.load+' lb × '+set.reps+side+(set.failed?' / missed one rep':'');
}
function editSet(e){
 return '<details><summary>'+esc(e.exercise+' / '+performance(e))+'</summary>'+(e.note?'<p>'+esc(e.note)+'</p>':'')+'<form data-correct="'+esc(e.id)+'"><label>Load (lb)<input name="load" type="number" min="0" step="any" required value="'+esc(e.load)+'"></label><label>Reps<input name="reps" type="number" min="0" required value="'+esc(e.reps)+'"></label><label>Warm-up<input name="warm" type="checkbox" '+(e.warm?'checked':'')+'></label>'+attemptDetails(e)+'<button>Save correction</button></form></details>';
}
function libraryRows(query){
 const catalog=new Set([...Object.values(templates()).flat().map(([name])=>name),...Object.keys(rules.directTargets)]);
 const records=starts().flatMap(sets);
 const results=[];
 for(const name of [...catalog].sort()){
   const direct=rules.directTargets[name]||[],indirect=rules.indirectTargets[name]||[];
   const convention=book.events.findLast(e=>e.kind==='variant'&&e.name===name)?.convention;
   if(![name,...direct,...indirect,convention||''].join(' ').toLowerCase().includes(query.trim().toLowerCase()))continue;
   const previous=records.findLast(e=>e.exercise===name&&!e.warm && e.reps!==0);
   results.push('<details><summary>'+esc(name)+'</summary>'+row('Direct muscles',direct.join(', ')||'Mapping needed')+
     (indirect.length?row('Indirect muscles',indirect.join(', ')):'')+(convention?row('Load convention',convention):'')+
     row('Last working set',previous?performance(previous)+' / '+date(previous.at):'No logged working sets')+'</details>');
 }
 return results.join('')||'<p>No matching exercises.</p>';
}

function editor(){
 const plans=templates();
 const name=routine!=='Adaptive' && Object.hasOwn(plans,routine)?routine:Object.keys(plans)[0];
 return '<details><summary>Edit routines</summary><form id="template"><label>Load routine<select id="editorName">'+options(Object.keys(plans).filter(n=>n!=='Adaptive'),name)+'</select></label><label>Save as<input id="templateName" maxlength="100" required value="'+esc(name)+'"></label><label>Exercise and target, one per line<textarea id="lines" rows="8" required>'+esc((plans[name]||[]).map(x=>x.join(' | ')).join('\n'))+'</textarea></label><button>Save routine</button></form>'+action('archive','Archive selected routine')+'</details>';
}
function tick(){
  const el=document.querySelector('#timer'),s=active();if(!el||!s)return;
  const now=Date.now(),last=sets(s).at(-1);
  const begin=eventsOf(s).filter(e=>e.kind==='begin').at(-1);
  const adjustments=eventsOf(s).filter(e=>e.kind==='duration');
  const deadline=adjustments.length?adjustments.at(-1).deadline:s.deadline;
  const budget=deadline===null?'Unlimited':deadline<=now?'Time budget reached':clock(deadline-now)+' left';
  el.innerHTML='<strong>'+budget+'</strong><small>'+clock(now-s.at)+' elapsed · '+clock(now-s.at-timing(eventsOf(s),now))+' active</small>';
  if(last && (!begin || begin.at<last.at))el.insertAdjacentHTML('beforeend','<span>Rest '+clock(now-last.at)+' of '+clock((heavy(last.exercise)?rules.heavyRestSeconds:rules.accessoryRestSeconds)*1000)+'</span>');
}
const navPaths = {'Home': 'M3 10 12 3l9 7v10h-6v-7H9v7H3z', 'Train': 'M2 10v4m4-8v12m12-12v12m4-8v4M6 12h12', 'Body': 'M8 4q4 4 8 0l3 5-4 3 1 8H8l1-8-4-3z', 'Progress': 'M3 4v16h18M6 15l5-5 4 3 6-8', 'Coach': 'M3 4h18v13H9l-6 4zM7 9h10M7 12h6'};
function render(){
 rules.directTargets=Object.assign(Object.create(null),baseTargets);
 rules.indirectTargets=Object.assign(Object.create(null),baseIndirect);
 for(const entry of book.events.filter(e=>e.kind==='variant')){
   rules.directTargets[entry.name]=entry.direct;
   rules.indirectTargets[entry.name]=entry.indirect;
 }
 const s=active();
 const home = '<a href="https://nova.home.arpa/"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+navPaths.Home+'"></path></svg>Home</a>';
 document.querySelector('nav').innerHTML=home+['Train','Body','Progress','Coach'].map(name=>'<button data-tab="'+name+'" '+(name===tab?'aria-current="page"':'')+'><svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+navPaths[name]+'"></path></svg>'+name+'</button>').join('');
 let html=s && tab!=='Train'?action('train','Return to workout',true):'';
 const history=finished().reverse();
 if(!Object.hasOwn(templates(),routine))routine=Object.keys(templates())[0];
 if(tab==='Train'&&!s){
   if(!s)html+=workoutPreview();
   html+=weeklyAttendance(history);
   if(history.length)html+=row('Last session',history[0].routine+' / '+date(history[0].at));
   html+=weekView()+focusView();
 }else if(tab==='Train'){
   const all=sets(s),plan=sessionPlan(s);
   if(!plan.some(([name])=>name===exercise))exercise=plan[0]?.[0]||'';
   const draft=JSON.parse(localStorage.getItem('draft:'+s.id+exercise)||'{}');
   const sameSide=e=>(e.side||'Both')===(draft.side||'Both');
   const logs=all.filter(e=>e.exercise===exercise);
   const previous=rules.directTargets[exercise] && history.flatMap(item=>sets(item).reverse()).find(e=>sameSide(e) && e.exercise===exercise && !e.warm && e.reps!==0);
   const increment=book.events.findLast(e=>e.kind==='increment' && e.exercise===exercise)?.load;
   const next=previous && (draft.side||'Both')==='Both' && progression(exercise,history.map(item=>({plan:item.plan,sets:sets(item)})),increment);
   const observed=typicalRest(book.events,exercise,Date.now());
   html+='<h1>'+esc(s.routine)+'</h1><p id="timer"></p><label>Exercise<select id="exercise">'+options(plan.map(x=>x[0]),exercise)+'</select></label>'+row('Template target',plan.find(x=>x[0]===exercise)?.[1]||'No remaining exercises');
   const revision=eventsOf(s).findLast(e=>e.reason && Array.isArray(e.plan));
   if(revision)html+=row('Plan change',revision.reason)+action('undo-plan','Undo plan change');
   html+=row('Last working set',previous?performance(previous):'No previous entry');
   const variant=book.events.findLast(e=>e.kind==='variant' && e.name===exercise);
   if(variant)html+=row('Load convention',variant.convention);
   if(next && variant?.convention!=='Assistance')html+=row('Suggested load',next.load+' lb. '+next.reason);
   if(observed)html+=row('Usual measured rest',clock(observed.seconds*1000)+' across '+observed.count+' sets');
   const workCount=logs.filter(e=>sameSide(e) && !e.warm && e.reps!==0).length;
   const priorSession=previous && history.find(item=>item.session===previous.session);
   const comparable=priorSession && sets(priorSession).filter(e=>sameSide(e) && e.exercise===exercise&&!e.warm && e.reps!==0)[workCount];
   const targetCount=parseInt(plan.find(x=>x[0]===exercise)?.[1],10);
   if(exercise)html+='<h2>Working set '+(workCount+1)+(targetCount && workCount<targetCount?' of '+targetCount:'')+'</h2>';
   if(comparable)html+=row('Set '+(workCount+1)+' last session',performance(comparable));
   if(!paused(s)&&exercise){
     const load=draft.load??(variant?.convention==='Assistance'?previous?.load:next?.load)??previous?.load??'';
     html+='<form id="log">'+setField('load','Load (lb)',load,increment,0)+setField('reps','Reps',draft.reps??'',1,0)+
       '<button class="primary">Log set</button><details><summary>Set details</summary><label><span>Warm-up</span><input id="warm" type="checkbox" '+(draft.warm?'checked':'')+'></label>'+
       '<label>RIR (optional)<input id="rir" type="number" min="0" max="4" step="1" value="'+esc(draft.rir??'')+'"></label>'+
       attemptDetails(draft)+'<label>Set note<input id="setNote" maxlength="240" value="'+esc(draft.note??'')+'"></label></details></form>';
   }
   html+='<div class="controls">'+(paused(s)?action('resume','Resume session',true):action('begin','Begin next set')+action('pause','Pause'))+(all.length?action('undo','Undo last set'):'')+action('finish','Finish workout')+'</div>';
   if(logs.length)html+='<details><summary>Logged sets ('+logs.length+')</summary>'+logs.map(e=>editSet(e)).join('')+'</details>';
   html+='<details><summary>Edit remaining workout</summary><form id="edit-session"><label>Exercise and target, in workout order<textarea rows="6" name="lines" required>'+esc(plan.map(x=>x.join(' | ')).join('\n'))+'</textarea></label><button>Save session plan</button></form></details>';
   html+='<details><summary>Equipment and load</summary><form id="increment"><label>Smallest available increment (lb)<input name="increment" type="number" step="any" min=".01" required value="'+esc(increment??'')+'"></label><button>Save increment</button></form><form id="replace"><label>Replace current exercise with<select name="replacement">'+options(available(Object.keys(rules.directTargets).map(n=>[n,'']),coverage(finished().flatMap(sets),rules,s.at),s.at,rules).map(x=>x[0]).filter(n=>!plan.some(x=>x[0]===n)),'')+'</select></label><button>Replace exercise</button></form></details>';
   const pairing=eventsOf(s).findLast(e=>e.kind==='pair');
   if(pairing?.names?.length)html+=row('Superset',pairing.names.join(' + '))+action('unpair','Use straight sets');
   else if(!rules.priorityLifts.includes(exercise))html+='<form id="pair"><label>Alternate with<select name="partner">'+options(plan.map(x=>x[0]).filter(n=>n!==exercise && !rules.priorityLifts.includes(n)),'')+'</select></label><button>Pair exercises</button></form>';
   html+=action('fatigue','Reduce work for fatigue')+action('help','Ask about this workout');
   const advice=eventsOf(s).findLast(e=>e.kind==='advice');
   if(advice)html+=row('Session advice',advice.text);
   html+=action('skip','Skip this exercise')+action('restore','Restore original plan');
   html+='<details><summary>Adjust session time</summary><form id="duration"><label>Change<select id="mode"><option>Minutes remaining</option><option>Total minutes</option><option>Unlimited</option></select></label><label>Minutes<input type="number" id="amount" value="10" min="1" max="1440" required></label><button>Apply time change</button></form></details>';
 }else if(tab==='Body'){
   html+='<h1>Body</h1>'+bodyView()+'<h2>Bodyweight</h2><form id="weigh"><label>Weight (lb)<input id="weight" type="number" min=".1" step="any" required></label><button class="primary">Save weight</button></form>';
   const weights=book.events.filter(e=>e.kind==='weight').reverse();
   html+=weights.map(e=>row(date(e.at),e.load+' lb')).join('')||'<p>No measurements yet.</p>';
   if(weights.length)html+=trendView('Bodyweight history',weights.slice().reverse().map(w=>({at:w.at,value:w.load})));
   const week=weights.filter(w=>w.at>Date.now()-7*DAY);
   if(week.length>=2)html+=row('Seven-day mean',(week.reduce((n,w)=>n+w.load,0)/week.length).toFixed(1)+' lb');
 }else if(tab==='Progress'){
   html+='<h1>Session history</h1>';
   html+=history.map(item=>'<details><summary>'+esc(date(item.at)+' / '+item.routine+' / '+sets(item).length+' sets')+'</summary>'+historySummary(item)+sets(item).map(e=>row(e.exercise,performance(e)+(estimate(e)?' / est. 1RM '+estimate(e).toFixed(1)+' lb':''))).join('')+'</details>').join('')||'<p>Your finished sessions will appear here.</p>';
   const records=history.flatMap(sets);
   html+='<h2>Strength records</h2>'+['Barbell Bench Press','Back Squat'].map(name=>{
     const entries=records.filter(e=>(!e.side||e.side==='Both')&&e.exercise===name&&!e.warm && e.reps!==0);
     return row(name,entries.length?Math.max(...entries.map(e=>e.load))+' lb heaviest':'No working sets yet');
   }).join('')+'<details><summary>Estimated 1RM calculator</summary><form id="calculator"><label>Load (lb)<input name="load" type="number" min=".1" step="any" required></label><label>Reps<input name="reps" type="number" min="1" max="10" required></label><button>Calculate</button><output></output></form></details>';
   for(const lift of ['Barbell Bench Press','Back Squat']){
     const trend=history.slice().reverse().map(item=>({at:item.at,value:Math.max(0,...sets(item).filter(e=>e.exercise===lift).map(e=>estimate(e)||0))})).filter(p=>p.value);
     if(trend.length)html+=trendView(lift+' estimated 1RM',trend);
   }
   if(records.length)html+='<details><summary>Correct a logged set</summary>'+records.map(editSet).join('')+'</details>';
 }else{
   html+='<h1>Training coach</h1><form id="coach"><label>Training question<textarea name="question" maxlength="2000" required></textarea></label><button class="primary" '+(coachBusy?'disabled':'')+'>'+(coachBusy?'Thinking…':'Ask coach')+'</button></form>';
 }
 if(tab==='Progress')html+=action('export','Export journal');
 if(tab==='Progress')html+='<h2>Weekly reviews</h2>'+(reports.map(r=>'<details><summary>Week ending '+esc(r.through.slice(0,10))+'</summary><p>'+esc(r.summary)+'</p>'+row('Workouts completed',r.workouts+' / '+r.weekly_target)+row('Working sets',r.working_sets)+Object.entries(r.best_estimated_1rm_lb||{}).map(([name,lb])=>row(name+' estimated 1RM',Number(lb).toFixed(1)+' lb')).join('')+'</details>').join('')||'<p>No saved reviews yet.</p>');
 if(tab==='Coach'){
   html+='<details><summary>Exercise library</summary><label>Search exercises or muscles<input type="search" id="libraryQuery"></label><div id="libraryResults">'+libraryRows('')+'</div></details>';
   html+=editor()+'<details><summary>Exercise variants</summary><p>Use a separate name for each machine or load convention. Future sets use the new mapping.</p><form id="variant"><label>Variant name<input name="name" maxlength="100" required></label><label>Direct muscles, comma separated<input name="direct" required></label><label>Indirect muscles, comma separated<input name="indirect"></label><label>Load convention<select name="unit">'+options(['Barbell total','Per hand','Machine display','Added load','Assistance','Bodyweight only'],'')+'</select></label><button>Save variant</button></form></details>';
   if(coachReply)html+='<p role="status">'+esc(coachReply.answer)+'</p>'+(coachReply.weekly_target?action('approve-goal','Apply weekly target of '+coachReply.weekly_target)+action('dismiss','Dismiss'):'');
 }
 if(conflict)html='<p role="alert">'+esc(conflict)+' Local entries are saved on this device.</p>'+action('export','Export local copy')+action('retry-sync','Retry sync')+html;
 if(tab==='Coach' && coachReply){
   const proposal=coachReply.routine_proposal;
   if(proposal)html+='<h2>'+esc(proposal.name)+'</h2>'+proposal.plan.map(x=>row(...x)).join('')+action('apply-template','Apply proposed routine')+action('dismiss','Dismiss proposal');
   if(coachReply.citations?.length)html+='<details><summary>Training references</summary>'+coachReply.citations.map(id=>rules.references[id]).filter(Boolean).map(ref=>'<p><a href="'+esc(ref.url)+'" target="_blank" rel="noopener">'+esc(ref.title)+'</a></p>').join('')+'</details>';
 }
 if(tab==='Coach'){
   html+='<h2>Training notes</h2><p>Strength comes first. Keep the main lift early and leave room for rest. A shorter session still counts when you log a working set.</p><h2>Original routines</h2>'+Object.entries(rules.templates).map(([name,plan])=>'<details><summary>'+esc(name)+'</summary>'+plan.map(x=>row(...x)).join('')+'</details>').join('');
 }
 main.dataset.page=tab; main.innerHTML=html;tick();
}
document.addEventListener('click',event=>{
 const button=event.target.closest('button');if(!button)return;
 if(button.dataset.tab){
   tab=button.dataset.tab;render();
   if(tab==='Progress')fetch('./api/reviews').then(r=>r.ok?r.json():[]).then(items=>{reports=items;if(tab==='Progress' && !main.querySelector('details[open]'))render()}).catch(()=>{});
   return;
 }
 if(button.dataset.adjust){
   const input=field(button.dataset.adjust);
   const value=Math.max(Number(input.min),Number(input.value)+Number(button.dataset.delta));
   input.value=String(Number(value.toFixed(4)));
   input.dispatchEvent(new Event('input',{bubbles:true}));
   return;
 }
 const id=button.dataset.action,s=active();
 if(id==='retry-sync'){conflict=false;render();sync();return}
 if(id==='export'){downloadJournal();return}
 if(id?.startsWith('choose-')&&!s){
   const slot=upcomingPlan().find(w=>w.at===Number(id.slice(7)));
   if(slot){routine=slot.name;minutes=String(slot.minutes);tab='Train';render()}
 }
 if(id==='train'){tab='Train';render()}
 if(id==='start'&&!s&&eligiblePlan(routine).length){tab='Train';exercise='';append('start',{routine,plan:eligiblePlan(routine),rulesVersion:rules.version,deadline:minutes==='Unlimited'?null:Date.now()+Number(minutes)*60000})}
 if(id==='apply-template' && coachReply?.routine_proposal){
   const proposal=coachReply.routine_proposal, original=templates()[proposal.name]||[];
   if(!proposal.plan.every(row=>original.some(x=>x[0]===row[0] && x[1]===row[1]))){alert('Routine changed. Ask for a fresh proposal.');return}
   coachReply=null;append('template',{...proposal,archived:false});
 }
 if(id==='approve-goal' && coachReply?.weekly_target){
   const target=coachReply.weekly_target;
   if(location.hostname==='nova.home.arpa'){
     if(!centralGoal){status.textContent='Check your goal in NOVA Home first.';return}
     const monday=new Date(centralGoal.last+'T12:00:00Z');
     monday.setUTCDate(monday.getUTCDate()+1);
     fetch('../api/v2/plan/change_plan',{method:'POST',redirect:'error',
       headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},
       body:JSON.stringify({action:'target',id:centralGoal.id,revision:centralGoal.revision,
         target,day:monday.toISOString().slice(0,10)})}).then(response=>{
       if(!response.ok)throw Error();
       coachReply=null;render();status.textContent='Target updated for next week';
       void refreshProgress();
     }).catch(()=>{status.textContent='Check the latest target in NOVA Home.'});
   }else{coachReply=null;append('goal',{target})}
 }
 if(id==='dismiss'){coachReply=null;render()}
 if(id?.startsWith('remove-window-') && confirm('Remove this training window?')){
   append('availability',{windows:windows().filter(w=>w.at!==Number(id.slice('remove-window-'.length)))});
 }
 if(id==='archive'&&Object.keys(templates()).length>2&&confirm('Archive this routine?'))append('template',{name:field('editorName').value,archived:true});
 if(!s)return;
 if(id==='unpair')append('pair',{names:[]});
 if(id==='skip')append('plan',{plan:sessionPlan(s).filter(([name])=>name!==exercise),reason:'Skipped exercise',skippedExercise:exercise});
 if(id==='undo-plan'){
   const revisions=revisionsOf(s);
   if(revisions.length>1)append('plan',{plan:revisions.at(-2).plan,reason:'Undid plan change'});
 }
 if(id==='restore')append('plan',{plan:s.plan,reason:'Restored original workout'});
 if(id==='pause'&&!paused(s))append('pause');
 if(id==='resume'&&paused(s)){
   const pause=eventsOf(s).findLast(e=>e.kind==='pause');
   const adjusted=eventsOf(s).findLast(e=>e.kind==='duration');
   const deadline=adjusted?adjusted.deadline:s.deadline;
   append('resume',Date.now()-pause.at>=600000 ? {plan:fitRemaining(s,deadline),reason:'Time available after interruption'} : {});
 }
 if(id==='help')liveAdvice(s,true);
 if(id==='fatigue'){
   const current=sessionPlan(s);
   const reduced=fitRemaining(s,deadlineOf(s)).slice(0,1);
   append('plan',{plan:reduced,reason:'Reported fatigue. Reduced remaining exercises.'});
   if(current.filter(([name])=>rules.priorityLifts.includes(name)).length>1)liveAdvice(s,false);
 }
 if(id==='begin'&&!paused(s))append('begin',{exercise});
 if(id==='undo'&&sets(s).length && confirm('Undo the last logged set?'))append('undo',{target:sets(s).at(-1).id});
 if(id==='finish'&&confirm('Finish this workout and save the logged sets?')){tab='Progress';append('finish')}
});
document.addEventListener('change',event=>{
 if(event.target.name==='side' && event.target.form?.id==='log'){
   render();
   const details=document.querySelector('#log details');
   if(details){details.open=true;details.querySelector('[name=side]').focus()}
   return;
 }
 if(event.target.id==='editorName'){
   const name=event.target.value;
   field('templateName').value=name;
   field('lines').value=templates()[name].map(x=>x.join(' | ')).join('\n');
   return;
 }
 if(event.target.id==='side')side=event.target.value;
 else if(event.target.id==='lookback')lookback=Number(event.target.value);
 else if(event.target.id==='routine')routine=event.target.value;
 else if(event.target.id==='exercise')exercise=event.target.value;
 else if(event.target.id==='minutes'){
   const selection=event.target.value;
   if(selection==='Custom'){
     const custom=Number(prompt('Total workout minutes',minutes));
     if(Number.isInteger(custom)&&custom>0&&custom<=1440)minutes=String(custom);
   }else minutes=selection;
 }
 else return;
 render();
});
const field=id=>document.getElementById(id);
document.addEventListener('input',event=>{
 if(event.target.id==='libraryQuery')field('libraryResults').innerHTML=libraryRows(event.target.value);
 if(event.target.form?.id==='log')localStorage.setItem('draft:'+active().id+exercise,JSON.stringify({load:field('load').value,reps:field('reps').value,warm:field('warm').checked,rir:field('rir').value,note:field('setNote').value,failed:event.target.form.elements.failed.checked,side:event.target.form.elements.side.value}));
});
document.addEventListener('submit',async event=>{
 event.preventDefault();if(conflict)return;
 const form=event.target, data=new FormData(form);
 if(form.id==='coach'){
   if(coachBusy)return;
   coachBusy=true;render();
   try{
     const response=await fetch('./api/coach',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:data.get('question')})});
     if(!response.ok)throw Error();
     coachReply=await response.json();
   }catch{coachReply={answer:'Coach unavailable. Check the connection and coach configuration.'}}
   finally{coachBusy=false;render()}
   return;
 }
 if(form.hasAttribute('data-window')){
   const at=new Date(data.get('when')).getTime();
   if(at<Date.now()){alert('Choose a future time.');return}
   const original=Number(form.dataset.window);
   const next=windows().filter(w=>w.at>Date.now() && w.at!==original);
   if(next.some(w=>w.at===at)){alert('Another visit already starts at that time.');return}
   append('availability',{windows:[...next,{at,minutes:Number(data.get('length'))}]});return;
 }
 if((form.dataset.correct || form.id==='log') && !data.has('failed') && Number(form.dataset.correct?data.get('reps'):field('reps').value)===0){
   alert('Enter the number of completed reps, or mark a missed rep in Set details.');return;
 }
 if(form.dataset.correct){
   const prior=starts().flatMap(sets).find(e=>e.id===form.dataset.correct);
   if(prior)append('correct',{session:prior.session,target:prior.id,load:Number(data.get('load')),reps:Number(data.get('reps')),warm:data.has('warm'),side:data.get('side'),failed:data.has('failed')});
   return;
 }
 if(form.id==='variant'){
   const name=String(data.get('name')).trim();
   const groups=key=>Array.from(new Set(String(data.get(key)).split(',').map(x=>x.trim()).filter(Boolean)));
   const direct=groups('direct'),indirect=groups('indirect');
   if(!name||!direct.length||direct.some(m=>indirect.includes(m))||[...direct,...indirect].some(m=>m.length>80)||direct.length+indirect.length>40){alert('Use distinct direct and indirect targets.');return}
   const convention=String(data.get('unit'));
   const prior=book.events.findLast(e=>e.kind==='variant'&&e.name===name);
   if((prior && prior.convention!==convention)||(!prior && starts().flatMap(sets).some(e=>e.exercise===name))){alert('Use a new variant name to keep prior load history comparable.');return}
   append('variant',{name,direct,indirect,convention});return;
 }
 if(form.id==='template'){
   const name=field('templateName').value.trim();
   const plan=field('lines').value.trim().split('\n').map(line=>line.split('|').map(x=>x.trim()));
   if(name==='Adaptive'){alert('Choose another name for a saved routine.');return}
   if(!name||plan.length>100||plan.some(pair=>pair.length!==2||pair.some(x=>!x||x.length>200))){alert('Use exercise | target on each line.');return}
   append('template',{name,plan,archived:false});return;
 }
 if(form.id==='pair'){
   const partner=data.get('partner');
   if(partner)append('pair',{names:[exercise,partner]});
   return;
 }
 if(form.id==='edit-session'){
   const s=active();
   const plan=String(data.get('lines')).trim().split('\n').map(line=>line.split('|').map(v=>v.trim()));
   if(!s||plan.length>100||plan.some(x=>x.length!==2||x.some(v=>!v||v.length>200))){alert('Enter exercise | target on each line.');return}
   const valid=available(plan,coverage(finished().flatMap(sets),rules,s.at),s.at,rules);
   if(valid.length!==plan.length){alert('A direct target is still inside its 48-hour window.');return}
   append('plan',{plan,reason:'Edited this workout'});return;
 }
 if(form.id==='increment'){append('increment',{exercise,load:Number(data.get('increment'))});return}
 if(form.id==='replace'){
   const replacement=data.get('replacement'), s=active();
   if(replacement && s)append('plan',{plan:sessionPlan(s).map(x=>x[0]===exercise?[replacement,'2 × 8–10']:x),reason:'Equipment substitution'});
   return;
 }
 if(form.id==='calculator'){
   const load=Number(data.get('load')),reps=Number(data.get('reps'));
   form.querySelector('output').textContent=reps===1?load+' lb performed single':(load*(1+reps/30)).toFixed(1)+' lb estimated'+(reps>8?' (lower confidence)':'');
   return;
 }
 if(event.target.id==='weigh'){append('weight',{load:Number(field('weight').value)});return}
 const s=active();
 if(event.target.id==='duration' && s){
   const mode=field('mode').value, amount=Number(field('amount').value);
   const deadline=mode==='Unlimited'?null:(mode==='Total minutes'?s.at:Date.now())+amount*60000;
   append('duration',{mode,deadline,plan:fitRemaining(s,deadline),reason:'Adjusted for the new time budget'});
   return;
 }
 if(!s||paused(s))return;
 const load=Number(field('load').value),reps=Number(field('reps').value),warm=field('warm').checked;
 localStorage.setItem('draft:'+s.id+exercise,JSON.stringify({load}));
 const current=exercise;
 const pairing=eventsOf(s).findLast(e=>e.kind==='pair');
 const partners=pairing?.names||[];
 const isPaired=reps>0 && !warm && partners.includes(current) && partners.every(name=>sessionPlan(s).some(([n])=>n===name));
 if(isPaired)exercise=partners.find(name=>name!==current);
 append('set',{exercise:current,load,reps,warm,side:data.get('side'),failed:data.has('failed'),note:field('setNote').value.trim(),pair:isPaired?pairing.id:null,direct:rules.directTargets[current]||[],indirect:rules.indirectTargets[current]||[],rir:field('rir').value===''?null:Number(field('rir').value)});
});
async function liveAdvice(s,explicit){
 const stamp=eventsOf(s).at(-1)?.id;
 const key='gym-advice:'+s.id;
 const prior=JSON.parse(localStorage.getItem(key)||'{}');
 if(!explicit && (prior.stamp===stamp || Date.now()-prior.at<300000))return;
 localStorage.setItem(key,JSON.stringify({stamp,at:Date.now()}));
 const session={routine:s.routine, remaining:sessionPlan(s),deadline:deadlineOf(s), sets:sets(s).map(({exercise,load,reps,warm})=>({exercise,load,reps,warm}))};
 try{
   const response=await fetch('./api/coach',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:'Explain the current training tradeoff and suggest a session-only option using the supplied plan.',session})});
   if(!response.ok)throw Error();
   const answer=await response.json();
   if(active()?.id===s.id && eventsOf(s).at(-1)?.id===stamp)append('advice',{text:answer.answer});
 }catch{status.textContent='Coach unavailable. Workout logging is available.'}
}
window.addEventListener('online',sync);
window.addEventListener('storage',event=>{if(event.key===storage){book=JSON.parse(event.newValue);render()}});
render();sync();setInterval(tick,1000);setInterval(sync,30000);
if('serviceWorker' in navigator)navigator.serviceWorker.register('./sw.js').catch(()=>{});
