import {test,expect} from '@playwright/test';
import {mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn,execFileSync} from 'node:child_process';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'../../..');
const archive=join(root,'skills/mold/scripts/mold.pyz');
async function server(){return serverAt(root);}
async function serverAt(cwd){const state=await mkdtemp(join(tmpdir(),'mold-review-'));const input=join(state,'revision.json');await writeFile(input,JSON.stringify({questions:[{id:'q-layout',prompt:'Pick a layout',selection_mode:'single',recommended_option_id:'frontend',options:[{id:'frontend',label:'Frontend'},{id:'backend',label:'Backend'},{id:'hostile',label:'<script>window.__moldXss=1</script>'}]}]}));execFileSync('python3',[archive,'review','publish','--state-dir',state,'--input',input],{cwd});return start(state,cwd);}
async function start(state,cwd=root){const child=spawn('python3',[archive,'review','serve','--state-dir',state,'--port','0'],{cwd,env:globalThis.process.env,stdio:['ignore','pipe','inherit']});const line=await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('server did not start')),10000);child.stdout.once('data',d=>{clearTimeout(timer);resolve(JSON.parse(d.toString()))});});return {state,child,...line};}
const question=page=>page.locator('fieldset.question');
// Durable writes fsync while they hold the server lock, so wait for the response that commits the state, not a fixed time budget.
const autosaved=(page,match=()=>true,timeout)=>page.waitForResponse(res=>res.url().endsWith('/api/autosave')&&res.request().method()==='POST'&&res.ok()&&match(JSON.parse(res.request().postData()||'{}').feedback||{}),{timeout});
const submitResponse=page=>page.waitForResponse(res=>res.url().endsWith('/api/submit')&&res.request().method()==='POST');
const sawRevision=(page,number)=>page.waitForResponse(async res=>res.url().endsWith('/api/review')&&res.ok()&&(await res.json()).revision?.number===number);
async function publishRevision2AndWait(state,pages){
  const input=join(state,'revision-2.json');
  await writeFile(input,JSON.stringify({questions:[{id:'q-new',prompt:'New question',selection_mode:'single',options:[{id:'new',label:'New'}]}]}));
  const observed=Promise.all(pages.map(page=>sawRevision(page,2)));
  execFileSync('python3',[archive,'review','publish','--state-dir',state,'--input',input,'--base-revision','1'],{cwd:root});
  await observed;
}
async function drawRectangle(page,x,y,endX,endY){
  const canvas=page.locator('.excalidraw canvas.interactive');
  const rectangle=page.getByTestId('toolbar-rectangle');
  await rectangle.locator('..').click();
  await expect(rectangle).toBeChecked();
  await canvas.scrollIntoViewIfNeeded({timeout:5000});
  await expect(canvas).toBeVisible();
  const box=await canvas.boundingBox();
  expect(box).not.toBeNull();
  await page.mouse.move(box.x+x,box.y+y);
  await page.mouse.down();
  await page.mouse.move(box.x+endX,box.y+endY,{steps:5});
  await page.mouse.up();
}
test('renders offline review and switches shape views',async({page})=>{const s=await server();try{await page.goto(`${s.url}`);await expect(question(page).getByText('Pick a layout')).toBeVisible();await expect(question(page).getByText('q-layout',{exact:true})).toBeVisible();await expect(question(page).getByText('frontend',{exact:true})).toBeVisible();await expect(question(page).getByText('backend',{exact:true})).toBeVisible();await expect(question(page).getByText('recommended',{exact:true})).toBeVisible();await expect(page.getByRole('button',{name:'ledger',exact:true})).toBeDisabled();await expect(page.getByRole('button',{name:'placement',exact:true})).toBeDisabled();await expect(page.getByRole('button',{name:'gates',exact:true})).toBeDisabled();await page.getByRole('button',{name:'diagram',exact:true}).click();await expect(page.getByRole('button',{name:'diagram',exact:true})).toHaveAttribute('aria-pressed','true');await expect(page.getByLabel('Mermaid source')).toBeVisible();await question(page).getByRole('radio').first().check();}finally{s.child.kill();}});
test('autosaves without submission then sends explicitly',async({page})=>{const s=await server();try{await page.goto(`${s.url}`);const saved=autosaved(page);await question(page).getByRole('radio').first().check();await saved;await expect(page.getByText('Saved')).toBeVisible();expect(execFileSync('python3',[archive,'review','poll','--state-dir',s.state,'--after','0','--timeout','0'],{cwd:root}).toString().trim()).toBe('null');const sent=submitResponse(page);await page.getByRole('button',{name:'Send to agent'}).click();expect((await sent).ok()).toBeTruthy();await expect(page.getByText(/Submitted/)).toBeVisible();}finally{s.child.kill();}});
test('Send keeps the Sending status while it drains an in-flight autosave',async({page})=>{const s=await server();let releaseAutosave,releaseSubmit,autosaveArrived,submitArrived;const autosaveGate=new Promise(r=>{releaseAutosave=r;}),submitGate=new Promise(r=>{releaseSubmit=r;});const autosaveHeld=new Promise(r=>{autosaveArrived=r;}),submitHeld=new Promise(r=>{submitArrived=r;});try{await page.route('**/api/autosave',async route=>{autosaveArrived();await autosaveGate;await route.continue();});await page.route('**/api/submit',async route=>{submitArrived();await submitGate;await route.continue();});await page.goto(`${s.url}`);const status=page.getByRole('status');await expect(status).toContainText('Saved');await question(page).getByRole('radio').first().check();await autosaveHeld;await page.getByRole('button',{name:'Send to agent'}).click();await expect(status).toContainText('Sending');releaseAutosave();await submitHeld;await expect(status).toContainText('Sending');const sent=submitResponse(page);releaseSubmit();expect((await sent).ok()).toBeTruthy();await expect(status).toContainText(/Submitted/);}finally{releaseAutosave();releaseSubmit();s.child.kill();}});
test('rejects hostile origin',async({request})=>{const s=await server();try{const r=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{Origin:'https://evil.example',Host:new URL(s.url).host,'X-Mold-Token':s.token}});expect(r.status()).toBe(403);}finally{s.child.kill();}});
test('AC-1 archive starts without Node or outbound assets',async({page})=>{const isolated=await mkdtemp(join(tmpdir(),'mold-review-cwd-'));const s=await serverAt(isolated);const origins=[];page.on('request',request=>origins.push(new URL(request.url()).origin));try{await page.goto(`${s.url}`);await expect(page.locator('main')).toBeVisible();expect(new Set(origins)).toEqual(new Set([new URL(s.url).origin]));}finally{s.child.kill();}});
test('AC-2 view switch preserves selected option and pinned notes after reload',async({page,request})=>{const s=await server();try{await page.goto(`${s.url}`);await question(page).getByRole('radio').first().check();await page.getByRole('button',{name:'Add note on diagram › mermaid'}).click();await page.getByLabel('Note text').fill('keep this');await page.getByRole('button',{name:'queue note'}).click();const saved=autosaved(page,feedback=>feedback.view==='diagram');await page.getByRole('button',{name:'diagram',exact:true}).click();await saved;await expect.poll(async()=>{const review=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(response=>response.json());const working=review.working?.[review.revision.number]||{};return {annotations:working.annotations,view:working.view,pins:(working.pins||[]).map(pin=>[pin.anchor,pin.text]),selected:working.answers?.['q-layout']?.selected};}).toEqual({annotations:'1. keep this (diagram › mermaid)',view:'diagram',pins:[['diagram › mermaid','keep this']],selected:['frontend']});await page.reload();await expect(page.locator('.mc-queue')).toContainText('keep this');await expect(page.getByRole('button',{name:'diagram',exact:true})).toHaveAttribute('aria-pressed','true');}finally{s.child.kill();}});
test('AC-3 Excalidraw mouse edit and Mermaid source render errors retain source',async({page,request})=>{const s=await server();try{await page.goto(`${s.url}`);const canvas=page.locator('.excalidraw canvas.interactive');await expect(canvas).toBeVisible();const drawn=autosaved(page,feedback=>(feedback.scene?.elements?.length||0)>0);await drawRectangle(page,120,220,260,330);await drawn;await expect.poll(async()=>{const response=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(r=>r.json());return response.working?.[response.revision.number]?.scene?.elements?.length||0;},{timeout:10000}).toBeGreaterThan(0);const mermaid=page.getByLabel('Mermaid source');const mermaidSource='sequenceDiagram\nparticipant User\nparticipant Agent\nUser->>Agent: Review';const mermaidSaved=autosaved(page,feedback=>feedback.mermaid_source===mermaidSource);await mermaid.fill(mermaidSource);await expect(page.locator('.diagram svg')).toBeVisible();await mermaidSaved;await expect.poll(async()=>{const response=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(r=>r.json());return response.working?.[response.revision.number]?.mermaid_source;}).toContain('User->>Agent: Review');await mermaid.fill('this is not valid Mermaid syntax @@@');await expect(page.getByRole('alert')).toBeVisible();await expect(mermaid).toHaveValue('this is not valid Mermaid syntax @@@');}finally{s.child.kill();}});
test('AC-4 submission carries exact question and option identifiers plus Other text',async({page})=>{const s=await server();try{await page.goto(`${s.url}`);await question(page).getByRole('radio').first().check();await question(page).getByRole('button',{name:'other…'}).click();await page.getByPlaceholder('Add your own response').fill('custom');const sent=submitResponse(page);await page.getByRole('button',{name:'Send to agent'}).click();expect((await sent).ok()).toBeTruthy();await expect(page.getByText(/Submitted/)).toBeVisible();const submitted=JSON.parse(execFileSync('python3',[archive,'review','poll','--state-dir',s.state,'--after','0','--timeout','0'],{cwd:root}).toString());expect(submitted.revision).toBe(1);expect(submitted.feedback.answers).toEqual({'q-layout':{selected:['frontend'],other:'custom',selection_mode:'single'}});expect(submitted.feedback.view).toBe('all');expect(submitted.feedback).not.toHaveProperty('end_session');expect(submitted.feedback).not.toHaveProperty('layout');expect(submitted.operation_id).toMatch(/^browser-1$/);}finally{s.child.kill();}});
test('AC-5 autosave does not submit before explicit Send to agent',async({page,request})=>{const s=await server();try{await page.goto(`${s.url}`);const saved=page.waitForResponse(res=>res.url().endsWith('/api/autosave')&&res.request().method()==='POST'&&res.status()===200);await question(page).getByRole('radio').first().check();await saved;const review=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(r=>r.json());expect(review.generation['1']).toBe(1);await page.waitForTimeout(300);expect(execFileSync('python3',[archive,'review','poll','--state-dir',s.state,'--after','0','--timeout','0'],{cwd:root}).toString().trim()).toBe('null');}finally{s.child.kill();}});
test('AC-6 stale tab keeps dirty work when a new revision arrives',async({browser,request})=>{
  const s=await server();
  const allowSave=Promise.withResolvers();
  try{
    const {origin}=new URL(s.url);
    const headers={'X-Mold-Token':s.token,'Content-Type':'application/json',Origin:origin};
    const review=()=>request.get(`${origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(r=>r.json());
    const a=await browser.newPage(),b=await browser.newPage();
    await a.goto(s.url);
    await b.goto(s.url);
    await expect(a.getByText(/r1 ·/)).toBeVisible();
    await expect(b.getByText(/r1 ·/)).toBeVisible();
    await expect.poll(async()=>(await review()).generation?.['1']||0).toBe(0);
    const first=await request.post(`${origin}/api/submit`,{headers,data:{revision:1,operation_id:'first-revision',feedback:{answers:{},notes:'first'}}});
    expect(first.ok()).toBeTruthy();

    // Keep A's edit unsaved until B has switched, even on a fast server.
    await a.route('**/api/autosave',async route=>{
      await allowSave.promise;
      await route.fallback();
    });
    await a.getByLabel('Message the agent').fill('dirty');
    await expect(a.getByLabel('Message the agent')).toHaveValue('dirty');
    await publishRevision2AndWait(s.state,[a,b]);
    await expect(b.getByRole('button',{name:/new revision available/i})).toBeVisible({timeout:5000});
    await b.getByRole('button',{name:/new revision available/i}).click();
    await expect(b.getByText(/r2 ·/)).toBeVisible();
    await expect(b.getByRole('button',{name:'Send to agent'})).toBeEnabled();
    await expect(a.getByLabel('Message the agent')).toHaveValue('dirty');
    await expect(a.getByText(/r1 ·/)).toBeVisible();

    // Only A's committed save makes generation 0 stale for r1. Publishing r2 does not.
    const saved=autosaved(a,feedback=>feedback.notes==='dirty');
    allowSave.resolve();
    const response=await saved;
    expect(await response.json()).toMatchObject({generation:1});
    const stale=await request.post(`${origin}/api/autosave`,{headers,data:{revision:1,generation:0,feedback:{notes:'stale'}}});
    expect(stale.status()).toBe(409);
    expect((await review()).working['1'].notes).toBe('dirty');
  }finally{
    allowSave.resolve();
    s.child.kill();
  }
});
test('failed autosave blocks revision switch until discarded',async({page,request})=>{const s=await server();let failAutosave=false;try{await page.route('**/api/autosave',async route=>{if(failAutosave){await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'unavailable'})});}else{await route.continue();}});await page.goto(`${s.url}`);await expect(page.getByText('Saved')).toBeVisible();await expect.poll(async()=>{const review=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(r=>r.json());return review.generation?.['1']||0;}).toBe(0);failAutosave=true;await page.getByLabel('Message the agent').fill('dirty');await expect(page.getByText(/Save failed: unavailable/)).toBeVisible({timeout:5000});await publishRevision2AndWait(s.state,[page]);await expect(page.getByRole('button',{name:'Discard unsaved changes'})).toBeVisible();await expect(page.getByRole('button',{name:/new revision available/i})).toHaveCount(0);await page.getByRole('button',{name:'Discard unsaved changes'}).click();await expect(page.getByRole('button',{name:/new revision available/i})).toBeVisible({timeout:5000});await page.getByRole('button',{name:/new revision available/i}).click();await expect(page.getByText(/r2 ·/)).toBeVisible();}finally{s.child.kill();}});
test('AC-7 restart restores acknowledged submission and idempotent retry',async({request})=>{const s=await server();try{const review=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(r=>r.json());const feedback={answers:{'q-layout':{selected:['frontend'],other:''}},notes:'ack',annotations:'',view:'all',pins:[]};const headers={'X-Mold-Token':s.token,'Content-Type':'application/json','Origin':new URL(s.url).origin};const first=await request.post(`${new URL(s.url).origin}/api/submit`,{headers,data:JSON.stringify({revision:review.revision.number,operation_id:'retry-op',feedback})});expect(first.ok()).toBeTruthy();const original=await first.json();s.child.kill();const restarted=await start(s.state);try{const second=await request.post(`${new URL(restarted.url).origin}/api/submit`,{headers:{'X-Mold-Token':restarted.token,'Content-Type':'application/json','Origin':new URL(restarted.url).origin},data:JSON.stringify({revision:review.revision.number,operation_id:'retry-op',feedback})});expect(second.ok()).toBeTruthy();expect((await second.json()).submission_id).toBe(original.submission_id);}finally{restarted.child.kill();}}finally{s.child.kill();}});
test('AC-8 rejects hostile origin traversal and external sentinel access',async({request})=>{const s=await server();try{const noToken=await request.get(`${new URL(s.url).origin}/api/review`);expect([401,403]).toContain(noToken.status());const hostile=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{Origin:'https://evil.example',Host:new URL(s.url).host,'X-Mold-Token':s.token}});expect(hostile.status()).toBe(403);const unauthorizedMutation=await request.post(`${new URL(s.url).origin}/api/autosave`,{data:{revision:1,generation:0,feedback:{notes:'intruder'}}});expect(unauthorizedMutation.status()).toBe(403);const oversized=await request.post(`${new URL(s.url).origin}/api/autosave`,{headers:{'X-Mold-Token':s.token,'Content-Type':'application/json','Origin':new URL(s.url).origin},data:JSON.stringify({revision:1,generation:0,feedback:{notes:'x'.repeat(1100000)}})});expect(oversized.status()).toBe(413);await writeFile(join(s.state,'sentinel.txt'),'unchanged');const traversal=await request.get(`${new URL(s.url).origin}/assets/../review.json`,{headers:{Host:new URL(s.url).host,'X-Mold-Token':s.token}});expect(traversal.status()).toBeGreaterThanOrEqual(400);const external=await request.get(`${new URL(s.url).origin}/../../etc/passwd`,{headers:{Host:new URL(s.url).host,'X-Mold-Token':s.token}});expect(external.status()).toBeGreaterThanOrEqual(400);expect(await readFile(join(s.state,'sentinel.txt'),'utf8')).toBe('unchanged');}finally{s.child.kill();}});
test('AC-9 ordinary feedback does not grant Mold approval',async({page,request})=>{const s=await server();try{await page.goto(`${s.url}`);await expect(page.getByRole('button',{name:'Send to agent'})).toBeVisible();await expect(page.getByText(/approve|approval/i)).toHaveCount(0);const review=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}}).then(r=>r.json());const response=await request.post(`${new URL(s.url).origin}/api/submit`,{headers:{'X-Mold-Token':s.token,'Content-Type':'application/json','Origin':new URL(s.url).origin},data:{revision:review.revision.number,operation_id:'boundary-op',feedback:{answers:{},notes:'ordinary'}}});expect(response.ok()).toBeTruthy();const submitted=JSON.parse(execFileSync('python3',[archive,'review','poll','--state-dir',s.state,'--after','0','--timeout','0'],{cwd:root}).toString());expect(submitted.feedback).toEqual({answers:{},notes:'ordinary'});for(const authority of ['approved','approval','curdle','taste_gate','typed_plan'])expect(submitted.feedback).not.toHaveProperty(authority);}finally{s.child.kill();}});
test('AC-10 script-bearing artifacts display inertly without execution',async({page})=>{const s=await server();try{await page.goto(`${s.url}`);await expect(page.getByText('<script>window.__moldXss=1</script>',{exact:true})).toBeVisible();expect(await page.evaluate(()=>window.__moldXss)).toBeUndefined();expect(await page.locator('script').evaluateAll(nodes=>nodes.some(node=>node.textContent.includes('window.__moldXss')))).toBeFalsy();}finally{s.child.kill();}});
test('legacy annotations without pins hydrate into notes',async({page,request})=>{const s=await server();try{await page.goto(`${s.url}`);await expect(page.getByText('Saved')).toBeVisible();const autosave=await request.post(`${new URL(s.url).origin}/api/autosave`,{headers:{'X-Mold-Token':s.token,'Content-Type':'application/json','Origin':new URL(s.url).origin},data:{revision:1,generation:0,feedback:{notes:'',annotations:'1. legacy note (ledger › F-1)'}}});expect(autosave.ok()).toBeTruthy();await page.reload();await expect(page.getByLabel('Message the agent')).toHaveValue('1. legacy note (ledger › F-1)');}finally{s.child.kill();}});


const seededImageData='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const declaredSceneFixture={
  elements:[{
    id:'seed-image',
    type:'image',
    x:100,
    y:100,
    width:120,
    height:80,
    angle:0,
    strokeColor:'#000000',
    backgroundColor:'transparent',
    fillStyle:'solid',
    strokeWidth:1,
    strokeStyle:'solid',
    roughness:1,
    opacity:100,
    groupIds:[],
    frameId:null,
    roundness:null,
    seed:1,
    version:1,
    versionNonce:1,
    isDeleted:false,
    boundElements:null,
    updated:1,
    link:null,
    locked:false,
    status:'saved',
    fileId:'seed-image',
    scale:[1,1],
  }],
  appState:{
    collaborators:{},
    viewBackgroundColor:'#fef3c7',
    gridSize:24,
    gridStep:6,
    scrollX:18,
    scrollY:-12,
  },
  files:{
    'seed-image':{
      id:'seed-image',
      dataURL:seededImageData,
      mimeType:'image/png',
      created:1,
      lastRetrieved:1,
    },
  },
};

test('declared artifacts render and reload as editable scenes',async({page,request})=>{
  // Two draws, a reload, and their durable saves do not fit the 30s default under load.
  test.slow();
  const state=await mkdtemp(join(tmpdir(),'mold-review-artifacts-'));
  const input=join(state,'revision.json');
  await writeFile(input,JSON.stringify({questions:[],artifacts:[
    {id:'image',type:'image',title:'Supplied image',src:'data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs='},
    {id:'diagram',type:'mermaid',title:'Supplied diagram',source:'graph TD; A-->B'},
    {id:'contract',type:'contract_table',title:'Contract table',columns:['Name','Value'],rows:[['mode','local']]},
    {id:'scene',type:'excalidraw',title:'Supplied scene',scene:declaredSceneFixture},
  ]}));
  execFileSync('python3',[archive,'review','publish','--state-dir',state,'--input',input],{cwd:root});
  const s=await start(state,root);
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  try{
    await page.goto(`${s.url}`);
    await expect(page.getByRole('heading',{name:'Supplied image'})).toBeVisible();
    await expect(page.locator('img[alt="Supplied image"]')).toBeVisible();
    await expect(page.getByRole('heading',{name:'Supplied diagram'})).toBeVisible();
    await expect(page.locator('.diagram svg')).toBeVisible();
    await expect(page.getByRole('heading',{name:'Contract table'})).toBeVisible();
    await expect(page.getByRole('cell',{name:'local'})).toBeVisible();
    await expect(page.getByRole('heading',{name:'Supplied scene'})).toBeVisible();
    const canvas=page.locator('.excalidraw canvas.interactive');
    await expect(canvas).toBeVisible();
    const sceneSnapshot=async()=>{
      const response=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}});
      const review=await response.json();
      return review.working?.[review.revision.number]?.artifacts?.scene?.scene||{};
    };
    const sceneCount=async()=>(await sceneSnapshot()).elements?.length||0;
    // Excalidraw drops pointer input while it (re)initializes under load. Retry only the gesture, and stop at the
    // first autosave request that carries the new element. The save itself is awaited once, outside the retry, so a
    // slow save cannot cause a second draw and a lost save still fails the test.
    const drawSaved=async(minimum,x,y)=>{
      const sent=[];
      const onRequest=req=>{
        if(req.url().endsWith('/api/autosave')&&req.method()==='POST'&&(JSON.parse(req.postData()||'{}').feedback?.artifacts?.scene?.scene?.elements?.length||0)>minimum)sent.push(req);
      };
      page.on('request',onRequest);
      try{
        await expect(async()=>{
          if(sent.length)return;
          await drawRectangle(page,x,y,x+140,y+110);
          // A good gesture can queue behind an earlier fsync-bound save, so wait well past the 400ms debounce before redrawing.
          await expect.poll(()=>sent.length,{timeout:8000}).toBeGreaterThan(0);
        }).toPass({timeout:30000});
      }finally{page.off('request',onRequest);}
      expect((await sent[0].response())?.ok()).toBeTruthy();
    };
    await drawSaved(1,120,220);
    await expect.poll(sceneCount,{timeout:10000}).toBeGreaterThan(1);
    const saved=await sceneSnapshot();
    expect(saved.elements.some(element=>element.id==='seed-image')).toBeTruthy();
    expect(saved.files['seed-image']).toMatchObject({dataURL:seededImageData,mimeType:'image/png'});
    expect(saved.appState).toMatchObject({viewBackgroundColor:'#fef3c7',gridSize:24,gridStep:6});
    const savedCount=saved.elements.length;
    await page.reload();
    await expect(canvas).toBeVisible();
    const restored=await sceneSnapshot();
    expect(restored.elements.length).toBe(savedCount);
    expect(restored.files['seed-image']).toMatchObject({dataURL:seededImageData,mimeType:'image/png'});
    expect(restored.appState).toMatchObject({viewBackgroundColor:'#fef3c7',gridSize:24,gridStep:6});
    await drawSaved(savedCount,300,220);
    await expect.poll(sceneCount,{timeout:10000}).toBeGreaterThan(savedCount);
    const edited=await sceneSnapshot();
    expect(edited.files['seed-image']).toMatchObject({dataURL:seededImageData,mimeType:'image/png'});
    expect(edited.appState).toMatchObject({viewBackgroundColor:'#fef3c7',gridSize:24,gridStep:6});
    expect(errors).toEqual([]);
  }finally{s.child.kill();}
});
const rectangleIds=feedback=>(feedback?.scene?.elements||[])
  .filter(element=>element.type==='rectangle'&&!element.isDeleted)
  .map(element=>element.id);
async function storedRectangles(request,s,revision){
  const response=await request.get(`${new URL(s.url).origin}/api/review`,{headers:{'X-Mold-Token':s.token}});
  expect(response.ok()).toBeTruthy();
  return rectangleIds((await response.json()).working?.[revision]);
}
async function drawAndSave(page,revision,x,endX,endY,previous=[]){
  // Catch the first edit even if it loses the original or the server rejects it.
  const [post]=await Promise.all([
    page.waitForRequest(req=>req.url().endsWith('/api/autosave')&&req.method()==='POST'&&
      rectangleIds(req.postDataJSON().feedback).some(id=>!previous.includes(id))),
    drawRectangle(page,x,220,endX,endY),
  ]);
  expect(post.postDataJSON().revision).toBe(revision);
  expect((await post.response())?.status()).toBe(200);
  return rectangleIds(post.postDataJSON().feedback);
}
test('reload restores editable Excalidraw scene after autosave',async({page,request})=>{
  const s=await server();
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const canvas=page.locator('.excalidraw canvas.interactive');
  const savedIds=()=>storedRectangles(request,s,1);
  try{
    await page.goto(s.url);
    await expect(canvas).toBeVisible();
    const first=await drawAndSave(page,1,120,260,330);
    expect(first).toEqual([expect.any(String)]);
    await expect.poll(savedIds,{timeout:10000}).toEqual(first);

    // Hold the new document's review, not a final poll from the old document.
    const pending=Promise.withResolvers();
    let hold=false;
    await page.route('**/api/review',route=>{
      if(!hold)return route.continue();
      hold=false;
      pending.resolve(route);
    });
    page.once('framenavigated',()=>{hold=true;});
    await page.reload();
    const route=await pending.promise;
    const response=await route.fetch();
    expect(response.ok()).toBeTruthy();
    await expect(page.getByRole('status')).toContainText('Loading');
    await expect(page.locator('.ec-embed')).toHaveCount(0);
    await route.fulfill({response});

    await expect(canvas).toBeVisible();
    expect(await savedIds()).toEqual(first);
    const edited=await drawAndSave(page,1,300,400,320,first);
    expect(edited).toHaveLength(2);
    expect(edited).toContain(first[0]);
    expect(edited.find(id=>id!==first[0])).toBeTruthy();
    await expect.poll(savedIds,{timeout:10000}).toEqual(edited);
    await page.reload();
    await expect(canvas).toBeVisible();
    expect(await savedIds()).toEqual(edited);
    expect(errors).toEqual([]);
  }finally{s.child.kill();}
});

test('switching revisions after reload edits the destination sketch',async({page,context,request})=>{
  const s=await server();
  try{
    await page.goto(s.url);
    const first=await drawAndSave(page,1,120,260,330);
    expect(first).toEqual([expect.any(String)]);
    await page.reload();
    await expect(page.locator('.excalidraw canvas.interactive')).toBeVisible();

    await publishRevision2AndWait(s.state,[page]);
    const other=await context.newPage();
    await other.goto(s.url);
    const second=await drawAndSave(other,2,180,300,330);
    expect(second).toEqual([expect.any(String)]);
    expect(second).not.toContain(first[0]);
    expect(await storedRectangles(request,s,2)).toEqual(second);

    // A duplicate switch response could reset the sketch after the next save.
    const switchButton=page.getByRole('button',{name:/new revision available/i});
    const release=Promise.withResolvers();
    await page.route('**/api/review',async route=>{
      await release.promise;
      await route.continue({headers:{...route.request().headers(),'x-mold-token':'invalid'}});
    });
    try{
      await switchButton.dblclick();
      await expect(switchButton).toBeDisabled();
    }finally{release.resolve();}
    await expect(page.getByRole('status')).toContainText('Switch failed: forbidden');
    await page.unroute('**/api/review');
    await expect(switchButton).toBeEnabled();
    await switchButton.click();
    await expect(page.getByRole('status')).toContainText('r2 ·');
    const edited=await drawAndSave(page,2,320,420,320,second);
    expect(edited).toHaveLength(2);
    expect(edited).toContain(second[0]);
    expect(edited).not.toContain(first[0]);
    expect(edited.find(id=>id!==second[0])).toBeTruthy();
    expect(await storedRectangles(request,s,2)).toEqual(edited);
    expect(await storedRectangles(request,s,1)).toEqual(first);
  }finally{s.child.kill();}
});
test('a failed review load does not open or autosave a blank sketch',async({page})=>{
  const s=await server();
  let saves=0;
  page.on('request',req=>{if(req.url().endsWith('/api/autosave'))saves++;});
  try{
    await page.clock.install();
    await page.route('**/api/review',route=>route.continue({headers:{...route.request().headers(),'x-mold-token':'invalid'}}));
    await page.goto(s.url);
    await expect(page.getByRole('status')).toContainText('forbidden');
    // Let the 400 ms autosave delay expire before checking for requests.
    await page.clock.runFor(500);
    await expect(page.getByRole('status')).toContainText('forbidden');
    await expect(page.locator('.ec-embed')).toHaveCount(0);
    expect(saves).toBe(0);
  }finally{s.child.kill();}
});
