const {chromium}=require("playwright");
(async()=>{const b=await chromium.launch({channel:"chrome",headless:true});try{
let p=await b.newPage({viewport:{width:1350,height:850}});let errors=[];p.on('pageerror',e=>errors.push(e.message));await p.goto(process.argv[2]||'file://'+__dirname+'/c2-progress.html');console.log(errors);await p.screenshot({path:__dirname+'/overview.png'});
await p.locator('.go').first().click({timeout:3500});for(let i=0;i<6;i++){await p.locator('#tabs button').nth(i).click();if(await p.locator('#study article').count()!=2)throw Error("tabs")}
await p.locator('nav button').last().click();await p.screenshot({path:__dirname+'/dashboard.png'});
console.log(await p.locator('#insights .stats').innerText());
console.log(await p.evaluate(()=>{let n=0,v=0,dem=0,flag=0;for(const s of shows){$('show').value=s;changeShow();n+=+$('insights').querySelector('.stats article:nth-child(2) .big').textContent;dem+=+$('insights').querySelector('.stats article:nth-child(3) .big').textContent;model=true;render();flag+=+$('insights').querySelector('.stats article:nth-child(3) .big').textContent;model=false;for(const opt of Array.from($('day').options).slice(1)){$('day').value=opt.value;changeDate();for(const e of Array.from($('episode').options).slice(1)){$('episode').value=e.value;render();v++}}}return {n,v,dem,flag}}));
await p.click('.filters button');await p.click('#mode button:last-child');await p.click('.episode');await p.setViewportSize({width:390,height:840}); console.log('mobile',await p.evaluate(()=>document.documentElement.scrollWidth),errors);
}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)})
