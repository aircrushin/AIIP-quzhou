// Capture Chrome's actual compositor stream, with wall-clock timing for cursor and edit points.
const fs=require('node:fs'), {chromium}=require('playwright');
(async()=>{
 const out=fs.mkdtempSync('output/li-cut/live/take-'); console.log(out);
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--force-device-scale-factor=2','--mute-audio']});
 const p=await b.newPage({viewport:{width:1360,height:900},deviceScaleFactor:2});p.setDefaultTimeout(4500);
 const c=await p.context().newCDPSession(p), frames=[], mouse=[], marks={};
 const start=Date.now(), time=()=> (Date.now()-start)/1000;
 const mark=name=>{marks[name]=time();console.log(name,time(),frames.length)};
 const wait=n=>p.waitForTimeout(n), nav=t=>p.locator('a').filter({hasText:t}).first(), btn=t=>p.locator('button:visible').filter({hasText:t}).first();
 let x=380,y=365;
 async function move(l,ms=520,fx=.5,fy=.5){
   await l.waitFor({state:'visible'});const r=await l.boundingBox(); const dx=r.x+r.width*fx-x,dy=r.y+r.height*fy-y, ox=x,oy=y, then=Date.now();
   for(;;){let u=Math.min(1,(Date.now()-then)/ms),a=u*u*(3-2*u);x=ox+a*dx;y=oy+a*dy-10*Math.sin(Math.PI*a);await p.mouse.move(x,y);mouse.push([time(),x,y,0]);if(u===1)break; await wait(15)}
 }
 async function hit(l,ms,fx,fy){await move(l,ms,fx,fy);await wait(110);mouse.push([time(),x,y,1]);await p.mouse.click(x,y,{delay:72});await wait(250)}
 c.on('Page.screencastFrame',e=>{c.send('Page.screencastFrameAck',{sessionId:e.sessionId}).catch(()=>{});let ts=e.metadata.timestamp-start/1000;if(frames.length && ts-frames.at(-1)[0]<.025)return;const file=`${frames.length}.jpg`;fs.writeFileSync(`${out}/${file}`,Buffer.from(e.data,'base64'));frames.push([ts,file])});
 try{
 await p.goto('http://127.0.0.1:8771/');await p.getByTitle('切换深色外观').click();await btn('烂柯山观棋').click();await nav('资产管理').click();await wait(600);
 await c.send('Page.startScreencast',{format:'jpeg',quality:97,maxWidth:2720,maxHeight:1800});await wait(300);mark('portrait');await wait(1350);await hit(nav('策划出片'),630);mark('plan');await wait(1480);await hit(btn('水亭门古城'),680,.45,.62);mark('topic');await wait(1440);
 await nav('历史批次').click();await p.getByText('20261213_153258_ancient_city_night',{exact:false}).first().click();const v=p.locator('video:visible').first();await v.waitFor();await wait(850);mark('review');console.log(await v.boundingBox());await wait(420);await hit(btn('复制文案'),610);mark('copy');await wait(220);await hit(v,630,.46,.51);if(await v.evaluate(el=>el.paused)) await v.press('Space');mark('play');await wait(2700);console.log('player',await v.evaluate(el=>[el.currentTime,el.paused,el.duration]));
 const shot=btn('宋韵城楼');await p.mouse.wheel(0,550);await wait(740);mark('tracks');console.log(await shot.boundingBox());await wait(560);await hit(shot,760);mark('seek');await wait(410);console.log('seek',await v.evaluate(el=>[el.currentTime,el.paused]));await p.mouse.wheel(0,-550);await wait(430);mark('gate');await wait(3100);
 await nav('策划出片').click();const engine=p.locator('#mac-engine');await engine.waitFor();await wait(600);await move(engine,430,.89);mark('local');await wait(460);await engine.selectOption({label:'快速预览（不同步口型）'});mark('quick');await wait(800);
 for(const t of ['小红书','视频号','B站']){const label=p.locator('label:visible').filter({hasText:t}).first();if(await label.count())await hit(label,430,.30)}mark('platforms');await move(btn('生成本地预览视频'),500,.72);await wait(1500);
 await nav('分镜工坊').click();await btn('02 ·').click();await wait(500);const scene=p.locator('select:visible').filter({hasText:'水亭门夜色'}).first();const orig=await scene.inputValue();console.log('scene',await scene.evaluate(s=>s.selectedOptions[0].text));await scene.selectOption({label:'水亭门历史文化街区'});await wait(800);mark('day');await wait(950);await move(scene,800,.90);await wait(280);await scene.selectOption({label:'水亭门夜色 · 城楼华灯'});mark('night');await wait(720);await move(p.locator('textarea:visible').first(),640,.67);await wait(2300);mark('back');if(await btn('撤销').count())await btn('撤销').click();if(await scene.inputValue()!==orig)throw Error('revert failed');await nav('作品审阅').click();await v.waitFor();await wait(650);mark('endReview');await hit(v,540);await wait(1000);await move(btn('零额度升级配乐混剪'),800);await wait(2400);mark('done');
 } finally {await c.send('Page.stopScreencast');fs.writeFileSync(`${out}/log.json`,JSON.stringify({mouse,frames,marks}));await b.close()}
})();
