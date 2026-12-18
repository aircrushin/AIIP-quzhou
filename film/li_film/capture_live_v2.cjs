// Capture Chrome's actual compositor stream, with wall-clock timing for cursor and edit points.
// v2: two takes. A = 与小礼创作 (type a prompt, never send: topic cards and 起稿 submit). B = AI 直播切片.
const fs=require('node:fs'), {chromium}=require('playwright');
(async()=>{
 const root=fs.mkdtempSync('output/li-cut/live/take-v2-'); console.log(root);
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--force-device-scale-factor=2','--mute-audio']});
 const p=await b.newPage({viewport:{width:1360,height:900},deviceScaleFactor:2});p.setDefaultTimeout(9000);
 const c=await p.context().newCDPSession(p);p.on('dialog',d=>{console.error('DIALOG',d.message());d.dismiss().catch(()=>{})});
 const nav=t=>p.locator('a').filter({hasText:t}).first(), btn=t=>p.locator('button:visible').filter({hasText:t}).first(), wait=n=>p.waitForTimeout(n);
 let take=null;
 function begin(name){take={dir:`${root}/${name}`,frames:[],mouse:[],marks:{},start:Date.now()};fs.mkdirSync(take.dir);return take}
 const time=()=> (Date.now()-take.start)/1000;
 const mark=n=>{take.marks[n]=time();console.log(n,time().toFixed(2),take.frames.length)};
 let x=380,y=365;
 async function move(l,ms=520,fx=.5,fy=.5){
   await l.waitFor({state:'visible'});const r=await l.boundingBox(); const dx=r.x+r.width*fx-x,dy=r.y+r.height*fy-y, ox=x,oy=y, then=Date.now();
   for(;;){let u=Math.min(1,(Date.now()-then)/ms),a=u*u*(3-2*u);x=ox+a*dx;y=oy+a*dy-10*Math.sin(Math.PI*a);await p.mouse.move(x,y);take.mouse.push([time(),x,y,0]);if(u===1)break; await wait(15)}
 }
 async function hit(l,ms,fx,fy){await move(l,ms,fx,fy);await wait(110);take.mouse.push([time(),x,y,1]);await p.mouse.click(x,y,{delay:72});await wait(250)}
 c.on('Page.screencastFrame',e=>{c.send('Page.screencastFrameAck',{sessionId:e.sessionId}).catch(()=>{});if(!take)return;let ts=e.metadata.timestamp-take.start/1000;if(take.frames.length && ts-take.frames.at(-1)[0]<.025)return;const file=`${take.frames.length}.jpg`;fs.writeFileSync(`${take.dir}/${file}`,Buffer.from(e.data,'base64'));take.frames.push([ts,file])});
 async function start(){await c.send('Page.startScreencast',{format:'jpeg',quality:97,maxWidth:2720,maxHeight:1800});await wait(250)}
 async function stop(){await c.send('Page.stopScreencast');fs.writeFileSync(`${take.dir}/log.json`,JSON.stringify({mouse:take.mouse,frames:take.frames,marks:take.marks}));take=null}
 try{
 await p.goto('http://127.0.0.1:8766/');await p.getByTitle('切换深色外观').click();await nav('与小礼创作').click();await wait(900);
 begin('A');await start();mark('create');await wait(700);
 const ta=p.locator('textarea:visible').first();await hit(ta,900,.30,.50);mark('focus');await p.keyboard.type('水亭门夜游',{delay:95});await wait(650);mark('typed');
 await move(btn('和小礼起稿'),1000,.50);mark('draft');await wait(800);
 await move(btn('水亭门夜游'),1050,.50,.30);mark('topic');await wait(1100);
 await nav('AI 直播切片').click();await wait(400);mark('leave');await stop();
 await wait(600);begin('B');await start();mark('live');await wait(900);
 const stale=await p.getByText('分析完成',{exact:false}).count();
 await hit(p.getByText('一键体验：小礼水亭门夜游直播回放',{exact:false}).first(),850,.5);mark('analyze');
 if(stale)await p.getByText('分析完成',{exact:false}).first().waitFor({state:'hidden',timeout:25000}).catch(()=>{});
 await p.getByText('分析完成',{exact:false}).first().waitFor({timeout:60000});mark('result');await wait(1600);
 const v=p.locator('video:visible').first();await v.waitFor();await wait(500);console.log('player',await v.boundingBox());
 await hit(btn('夜游机位'),750,.45,.5);await wait(1900);console.log('p1',await v.evaluate(e=>[e.currentTime,e.paused]));
 await hit(btn('鲜辣种草'),700,.45,.5);await wait(1900);mark('p2');console.log('p2',await v.evaluate(e=>[e.currentTime,e.paused]));
 await hit(btn('南孔围棋'),700,.45,.5);await wait(1400);mark('p3');console.log('p3',await v.evaluate(e=>[e.currentTime,e.paused]));
 await p.mouse.wheel(0,900);await wait(1100);mark('export');await wait(1000);
 await hit(btn('试看此段'),750,.5,.5);await wait(1700);mark('preview');console.log('p4',await v.evaluate(e=>[e.currentTime,e.paused]));
 await move(btn('批量导出已选切片'),900,.55);mark('done');await wait(1200);await stop();
 } finally {await b.close()}
})();
