const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const fs=require('node:fs'), path=require('node:path'), os=require('node:os');
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'gym-browser-'));
 const server=require('node:child_process').spawn('python3',[path.join(__dirname,'server.py')],{
   env:{...process.env,OPENAI_API_KEY:'',GYM_NOTIFY_URL:'',GYM_OUTBOX_TOKEN:'',GYM_BIND:'127.0.0.1',GYM_PORT:'18915',GYM_DB:path.join(dir,'test.sqlite')},
   stdio:'ignore'
 });
 let browser;
 try{
 for(let i=0;i<50;i++){
   if(server.exitCode!==null)throw Error('Temporary server failed to start');
   await new Promise(resolve=>setTimeout(resolve,100));
   if(await fetch('http://127.0.0.1:18915/api/events').then(r=>r.ok).catch(()=>false))break;
 }
 browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true});
 const context=await browser.newContext({viewport:{width:390,height:844}});
 const p=await context.newPage();
 await p.goto('http://127.0.0.1:18915');await p.evaluate(()=>navigator.serviceWorker.ready);
 await p.getByText('Saved to journal',{exact:true}).waitFor();
 assert.equal(await p.locator('.attendance li').count(),7);
 assert.equal(await p.locator('.attendance [aria-current=date]').count(),1);
 await p.getByText(/About \d+ min/).waitFor();
 await p.getByRole('button',{name:'Start workout'}).click();
 await p.getByText('Adjust session time').click();await p.getByLabel('Minutes',{exact:true}).fill('35');await p.getByText('Apply time change').click();
 const deadline=()=>p.evaluate(()=>JSON.parse(localStorage.getItem('gym-journal-v1')).events.findLast(e=>e.kind==='duration').deadline);
 const end=await deadline();
 await p.locator('#log').getByLabel('Load (lb)').fill('185');await p.locator('#log').getByLabel('Reps',{exact:true}).fill('4');
 await p.getByRole('button',{name:'Increase Reps'}).click();
 await p.getByText('Set details',{exact:true}).click();
 await p.getByLabel('Set note').fill('Bench setup checked');
 await p.getByText('Log set',{exact:true}).click();
 await p.getByText('Pause',{exact:true}).click();
 await p.reload();await p.getByText('Resume session',{exact:true}).click();
 assert.equal(await deadline(),end);
 await context.setOffline(true);await p.reload();
 await p.locator('#log').getByLabel('Load (lb)').fill('175');await p.locator('#log').getByLabel('Reps',{exact:true}).fill('4');await p.getByText('Log set',{exact:true}).click();
 await p.getByText('Set details',{exact:true}).click();
 await p.locator('#log').getByLabel('Side',{exact:true}).selectOption('Left');
 await p.locator('#log').getByLabel('Missed a rep').check();
 await p.locator('#reps').fill('0');
 await p.getByText('Log set',{exact:true}).click();
 p.on('dialog',d=>d.accept());await p.getByText('Finish workout',{exact:true}).click();
 await context.setOffline(false);await p.evaluate(()=>window.dispatchEvent(new Event('online')));
 await p.waitForFunction(()=>{const b=JSON.parse(localStorage.getItem('gym-journal-v1'));return b.events.length===b.revision});
 await p.locator('summary').first().click();await p.getByText(/est. 1RM 215.8/).waitFor();
 await p.getByText('175 lb × 0 / Left / missed one rep',{exact:true}).waitFor();
 await p.getByText('Correct a logged set',{exact:true}).click();
 const correction=p.locator('form[data-correct]').first();
 await correction.locator('..').locator('summary').click();
 await p.getByText('Bench setup checked',{exact:true}).waitFor();
 await correction.getByLabel('Reps').fill('6');
 await correction.getByText('Save correction').click();
 await p.getByRole('button',{name:'Coach',exact:true}).click();
 await p.getByText('Exercise library',{exact:true}).click();
 await p.getByLabel('Search exercises or muscles').fill('Quads');
 await p.locator('#libraryResults summary').filter({hasText:'Back Squat'}).waitFor();
 assert.equal(await p.locator('#libraryResults summary').filter({hasText:'Barbell Bench Press'}).count(),0);
 await p.getByText('Edit routines',{exact:true}).click();
 await p.getByLabel('Save as').fill('Trial routine');
 await p.getByText('Save routine',{exact:true}).click();
 await p.getByRole('button',{name:'Train',exact:true}).click();
 await p.locator('#routine').selectOption('Trial routine');
 assert.equal(await p.getByText('Barbell Bench Press',{exact:true}).count(),0);
 await p.getByText('Weekly availability',{exact:true}).click();
 const next=new Date(Date.now()+3*86400000).toISOString().slice(0,16);
 await p.getByLabel('Available from').fill(next);
 await p.getByText('Add window',{exact:true}).click();
 await p.getByText('Weekly availability',{exact:true}).click();
 await p.getByText('Full body A / 45 min',{exact:true}).waitFor();
 await p.getByText('Change visit',{exact:true}).click();
 const editVisit=p.locator('form[data-window]').first();
 await editVisit.getByLabel('Minutes').fill('30');
 await editVisit.getByText('Save changes').click();
 await p.getByText('Weekly availability',{exact:true}).click();
 await p.getByText('Full body A / 30 min',{exact:true}).waitFor();
 await p.getByText('Change visit',{exact:true}).click();
 await p.getByText('Remove visit',{exact:true}).click();
 assert.equal(await p.getByText('Full body A / 30 min',{exact:true}).count(),0);
 await p.getByRole('button',{name:'Body',exact:true}).click();
 await p.getByText('Muscle coverage',{exact:true}).waitFor();
 await p.waitForFunction(()=>{const b=JSON.parse(localStorage.getItem('gym-journal-v1'));return b.events.length===b.revision});
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 console.log('Mobile workout, pause deadline, offline reload/log/finish, sync and e1RM passed');
 }finally{server.kill();await browser?.close();fs.rmSync(dir,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
