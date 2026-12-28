const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:'chrome'});try{const p=await b.newPage({viewport:{width:1280,height:850}});p.setDefaultTimeout(3200);const err=[];p.on('pageerror',e=>err.push(e.message));
for(const [i,slug] of ['nested','ablation','transfer'].entries()){
await p.goto((process.argv[2]||'file://'+__dirname+'/c2-progress.html')+'?study='+slug+'#view-methods');
assert.deepEqual(err,[]);console.log(await p.locator('#tabs [aria-pressed=true]').innerText());
assert.equal(await p.locator('#study article').count(),2);
await p.screenshot({path:__dirname+'/'+slug+'.png'});
if(!i)for(const [j,n] of [226,204,232,247,258].entries()){await p.locator('#rounds button').nth(j).click();assert((await p.innerText('#roundBody')).includes('Test · '+n))}
}
for(let i=0;i<8;i++){await p.locator('#tabs button').nth(i).click();assert.equal(await p.locator('#study article').count(),2)}
await p.setViewportSize({width:390,height:844});for(let i=4;i<=6;i++){await p.locator('#tabs button').nth(i).click();assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390)}
console.log('errors',err);assert.deepEqual(err,[])
}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)})
