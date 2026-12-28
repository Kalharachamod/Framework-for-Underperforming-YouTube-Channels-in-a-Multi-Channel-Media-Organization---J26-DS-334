const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:'chrome'});try{
 const p=await browser.newPage({viewport:{width:1300,height:850}});p.setDefaultTimeout(4000);
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto((process.argv[2]||'file://'+__dirname+'/c2-progress.html')+'#view-dashboard');
 assert.deepEqual(errors,[]);
 const check=async(selector,n)=>{await p.click(selector);assert.equal(await p.locator('#comments article').count(),n);await p.keyboard.press('Escape')};
 await p.selectOption('#day','2023-02-24');await p.selectOption('#episode',{index:1});
 await check('#requestsOnly',2);await check('.req:first-of-type',1);await check('.req:nth-of-type(2)',1);
 await check('[aria-label^="Production · Criticism"]',2);
 await check('[aria-label^="Host · Praise"]',5);
 await p.click('#readAll');await p.selectOption('#sentFilter','+');await p.selectOption('#roleFilter','P');assert.equal(await p.locator('#comments article').count(),3);
 await p.selectOption('#sentFilter','-');// Reader checked through counts below.
 await p.click('#clearRead');assert.equal(await p.locator('#comments article').count(),15);
 await p.click('#closeRead');await p.click('.filters button');
 const total=await p.evaluate(()=>{let clicks=0;for(const s of shows)for(const mode of [true,false]){
 model=mode;$('show').value=s;changeShow();
 for(const btn of document.querySelectorAll('#insights .drill,#insights .req,#requestsOnly,#nonDemandOnly,#unclearOnly,#readAll')){
 const count=Number(btn.querySelector('b')?.textContent||btn.textContent.match(/\d+/)[0]);btn.click();
 if($('comments').querySelectorAll('article').length!==count)throw Error(s+btn.outerHTML);
 $('reader').close();clicks++}
 }return clicks});
 console.log({total,errors});assert.deepEqual(errors,[]);
 await p.setViewportSize({width:390,height:844});await p.click('#readAll');assert.equal(await p.evaluate(()=>$('reader').scrollWidth<=$('reader').clientWidth),true)
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)})
