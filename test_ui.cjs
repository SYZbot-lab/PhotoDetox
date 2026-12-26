'use strict';
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const src=fs.readFileSync(__dirname+'/review.html','utf8');
const preview=fs.readFileSync(__dirname+'/demo/start.html','utf8');
assert(preview.includes("connect-src 'none'")&&preview.includes("form-action 'none'"));
assert(!/<(?:input|form|textarea|iframe)\b|contenteditable|fetch\(|XMLHttpRequest|WebSocket|\.sendBeacon\(/i.test(preview));
for(const [,link] of preview.matchAll(/(?:href|src)="([^"]+)"/g)){
  assert(/^(?:#[\w-]+|index\.html|previews\/[PS]\d{5}\.jpg)$/.test(link));
  if(!link.startsWith('#'))assert(fs.existsSync(__dirname+'/demo/'+link));
}
console.log('PASS: offline launch preview, local links and no credential fields.');
assert.equal(src.split('__CATALOG__').length,2);
function styleSheet(html){return html.split('<style>')[1].split('</style>')[0]}
const css=styleSheet(src);
for(const file of ['demo/index.html','demo/240.html']){
 const example=fs.readFileSync(__dirname+'/'+file,'utf8');
 assert(styleSheet(example)===css,file+' does not match the shared offline stylesheet');
 assert.equal(example.split('<body>')[1].split('<script type="application/json"')[0],src.split('<body>')[1].split('<script type="application/json"')[0]);
}
assert.match(src,/id="resumeReview">返回整理<\/button>/);
assert.match(src,/id="previewClean"[^>]*>开始清理 →<\/button>/);
assert.match(src,/id="resultBtn"[^>]*aria-controls="resultBox"[^>]*>查看结果/);
assert(!src.includes('保存与继续')&&!src.includes('模拟清理'));
const tokens=new Set([...css.matchAll(/(--[a-z-]+)\s*:/g)].map(m=>m[1]));
for(const [,token] of css.matchAll(/var\((--[a-z-]+)\)/g))assert(tokens.has(token),token);
assert.equal(css.split('{').length,css.split('}').length);
assert(!/url\s*\(|@import/i.test(css));
console.log('PASS: shared offline stylesheet, token references and no external styles.');
assert.equal(src.match(/<script /g).length,2);
assert(!/XMLHttpRequest|WebSocket/i.test(src));
assert(src.includes('const liveKey=null;'));
assert(src.includes("connect-src 'none'"));
const code=src.split(/<script nonce="[^"]+">/)[1].split('</script>')[0];
function item(n,photo=false){
 const id=(photo?'P':'S')+String(n).padStart(5,'0');
 return {id,date:'2024-10-11 09:23:11',w:photo?3000:1170,h:photo?2024:2532,thumb:'./previews/'+id+'.jpg',url:'https://www.icloud.com.cn/photos/#/i,pz,00000000-0000-4000-8000-000000000000,'+n+'/',bytes:3000000,tag:photo?(n%5===1?'优先保留':'对比核对'):(n%2?'建议保留':'核对用途'),reason:'测试文字 <b>避免插入</b>',category:photo?'':(n%2?'购物凭证':'取件码'),protect:n%5===1?['收藏']:[],locked:photo&&n%101===1};
}
const catalog=(n=5000,m=5000)=>({asof:'2026-01-01 09:45',batch:'test_001',stats:{total:n*3+m+100,photos:n*3+m,prior:75,unreadable:4},groups:Array.from({length:n},(_,i)=>({id:'G'+String(i+1).padStart(4,'0'),kind:['相似','连拍','相同','连拍候选'][i%4],reason:'同一场景，注意比较细节。',items:Array.from({length:3},(_,k)=>item(i*3+k+1,true))})),screens:Array.from({length:m},(_,i)=>item(i+1))});
class Mock{
 constructor(id){this.id=id;this.hidden=false;this.children=[];this.value='';this.scrollLeft=0;this.open=false;this.dataset={};this.style={};this.textContent='';this.offsetWidth=40;this.offsetLeft=0;this.offsetHeight=220;this.clientWidth=400;this.classes=new Set();this.classList={toggle:(k,v)=>v?this.classes.add(k):this.classes.delete(k)}}
 set innerHTML(t){
   this.html=t;
   if(this.id==='mini')this.children=[...t.matchAll(/data-thumb="(\d+)"/g)].map(([_,i])=>{let c=new Mock('btn');c.dataset.thumb=i;return c});
   if(this.id==='pages')this.options=[...t.matchAll(/<option[^>]*>([^<]*)<\/option>/g)].map(([_,textContent])=>({textContent}))
 }
 get innerHTML(){return this.html}
 getAttribute(k){return this[k]??null}
 setAttribute(k,v){this[k]=v}
 showModal(){this.open=true}close(){this.open=false;this.onclose?.()}focus(){}blur(){this.onblur?.()}select(){}replaceChildren(){this.innerHTML=''}remove(){}click(){}
 addEventListener(k,fn){this['on'+k]=fn}
}
function make(data,store={},broken=false,source=src){
 const dom=Object.fromEntries([...source.split('<script nonce')[0].matchAll(/ id="([^"]+)"/g)].map(([_,id])=>[id,new Mock(id)]));
 dom.data.textContent=JSON.stringify(data);dom.problem.hidden=true;
 const list=()=>[...dom.feed.innerHTML.matchAll(/data-img="([^"]+)"/g)].map(([_,id])=>({complete:true,naturalWidth:300,dataset:{img:id}}));
 const c={assert,localStorage:{getItem:k=>{if(broken)throw new Error('blocked');return store[k]||null},setItem:(k,v)=>{if(broken)throw new Error('blocked');store[k]=v}},window:{scrollTo:()=>{},scrollY:0,addEventListener:()=>{}},document:{getElementById:id=>dom[id],querySelector:()=>new Mock('mast'),querySelectorAll:k=>k==='#feed .frame img'?list():[],addEventListener:(a,fn)=>{c['on'+a]=fn},createElement:tag=>new Mock(tag),body:{appendChild:()=>{}}},navigator:{clipboard:{writeText:t=>c.copiedValue=t}},URL,Blob,console,setTimeout:()=>1,clearTimeout:()=>{}};
 vm.createContext(c);vm.runInContext(source===src?code:source.split(/<script nonce="[^"]+">/)[1].split('</script>')[0],c);const run=cmd=>vm.runInContext(cmd,c);
 return {dom,c,run,state:()=>JSON.parse(run('JSON.stringify(snapshot())')),store,cards:()=>dom.feed.innerHTML.split('<article ').length-1};
}
function autoUpdates(){
 const a=catalog(1,0),b=catalog(2,0),view=make(a);
 view.run("markSelections(['P00002'],true);done.add('A001')");
 view.c.incoming=b;
 view.run("const draft={picks:[...selected],auto:[],units:completedUnits()};loadCatalog(incoming);reconcile(draft)");
 assert.deepEqual(view.state().draftKeep,['P00002']);
 assert.equal(view.state().pages.length,0);
 assert.equal(view.run('sourcePage.size'),6);
 view.run("done.add('A001');const same={picks:[...selected],auto:[],units:completedUnits()};loadCatalog(incoming);reconcile(same)");
 assert.equal(view.state().pages.length,1);
 assert.deepEqual(view.state().pages[0].keep,['P00002']);
}
function fallbackPicks(){
 const data=catalog(3,0);
 for(const g of data.groups)g.items.forEach((x,i)=>{x.tag=i===1?'参考推荐':'需要你挑'});
 const {dom:d,state,run}=make(data);
 assert.equal(d.feed.innerHTML.split('推荐 · 请复核</span>').length-1,3);
 assert.deepEqual(state().draftKeep,[]);
 d.suggest.onclick();
 assert.deepEqual(state().draftKeep,['P00002','P00005','P00008']);
 run('openAt(0,1)');assert(d.stage.innerHTML.includes('推荐 · 请复核'));
 d.close.onclick();d.undoSuggest.onclick();assert.deepEqual(state().draftKeep,[]);
}
function suggestions(){
 const sample=catalog(10,26);
 sample.stats.shotsNote='示例截图说明';sample.stats.coverage='示例范围';
 const tags=['建议保留','建议保留','优先保留','需要你挑','各有差异','待辨认','建议保留','对比核对','建议保留','建议保留'];
 for(const [i,x] of sample.groups.flatMap(g=>g.items).entries())x.tag=tags[i]||'对比核对';
 const view=make(sample),{dom:d,c,run,state}=view;
 const toggle=(code,checked)=>d.feed.onchange({target:{dataset:{code},checked}});
 const drafts=()=>state().draftKeep;
 const clickSuggest=()=>d.suggest.onclick(),undo=()=>d.undoSuggest.onclick();
 assert(d.where.textContent.includes('示例截图说明')&&d.where.textContent.includes('示例范围'));
 assert.equal(d.feed.innerHTML.split('data-badge="prior"').length-1,1);
 assert.equal(d.feed.innerHTML.split('data-badge="keep"').length-1,5);
 assert.equal(d.feed.innerHTML.split('data-badge="ask"').length-1,3);
 assert.equal(d.feed.innerHTML.split('data-badge="compare"').length-1,15);
 assert(d.feed.innerHTML.includes('上次已留')&&d.feed.innerHTML.includes('智能推荐')&&d.feed.innerHTML.includes('需要你挑'));
 assert(!d.suggest.disabled&&d.suggest.title.includes('5 张')&&d.undoSuggest.hidden);
 assert.deepEqual(drafts(),[]);
 run('openAt(0,0)');assert(d.stage.innerHTML.includes('上次已留'));
 d.pair.onclick();assert(d.stage.innerHTML.includes('智能推荐')&&d.stage.innerHTML.includes('上次已留'));
 assert(!d.stage.innerHTML.includes('<b>避免插入'));
 assert.match(d.stage.innerHTML,/保留左侧照片 P00001" disabled checked/);
 assert.match(d.stage.innerHTML,/保留右侧照片 P00002"/);
 assert(!d.drawer.innerHTML.includes('data-code='));
 const pickSide=(code,checked)=>d.stage.onchange({target:{dataset:{code},checked}});
 pickSide('P00001',false);assert.deepEqual(drafts(),[]);
 pickSide('P00002',true);assert.deepEqual(drafts(),['P00002']);
 pickSide('P00002',false);assert.deepEqual(drafts(),[]);
 d.pair.onclick();assert(d.drawer.innerHTML.includes('data-code="P00002"'));
 d.close.onclick();
 run('openAt(1,0)');assert(d.stage.innerHTML.includes('需要你挑'));d.close.onclick();
 toggle('P00002',true);toggle('P00004',true);
 assert(d.suggest.title.includes('4 张'));
 clickSuggest();assert.deepEqual(drafts(),['P00002','P00003','P00004','P00007','P00009','P00010']);
 assert.equal(state().autoPicks.length,4);
 assert(run("!automatic('P00002') && automatic('P00003')"));
 assert(run("check(byId.get('P00003')).includes('autoPick') && !check(byId.get('P00002')).includes('autoPick')"));
 run('adopt(parseState(JSON.stringify(snapshot())))');
 assert(run("!automatic('P00002') && automatic('P00003')"));
 assert.equal(state().pages.length,0);assert.equal(run('copyText()'),'');
 assert(d.suggest.disabled&&!d.undoSuggest.hidden&&d.undoSuggest.title.includes('4 张'));
 run('openAt(0,2)');
 assert(d.mini.children[1].classes.has('kept')&&!d.mini.children[1].classes.has('autoPick'));
 assert(d.mini.children[2].classes.has('kept')&&d.mini.children[2].classes.has('autoPick'));
 d.light.onkeydown({key:'k',preventDefault(){}});
 assert(!d.mini.children[2].classes.has('kept')&&!d.mini.children[2].classes.has('autoPick'));
 d.light.onkeydown({key:'k',preventDefault(){}});
 assert(d.mini.children[2].classes.has('kept')&&!d.mini.children[2].classes.has('autoPick'));
 d.close.onclick();
 toggle('P00007',false);
 assert(d.undoSuggest.title.includes('2 张'));
 clickSuggest();assert(!drafts().includes('P00007'));
 d.nextPage.onclick();assert.equal(run('active.p.id'),'A002');assert(d.suggest.disabled&&d.undoSuggest.hidden);assert(d.guideHint.textContent.includes('没有智能推荐'));
 toggle('P00025',true);undo();assert(drafts().includes('P00009'));d.prevPage.onclick();
 d.search.value='P00002';d.search.oninput();assert(d.suggestTools.hidden&&d.suggest.disabled&&d.undoSuggest.disabled);
 undo();clickSuggest();assert(drafts().includes('P00009'));
 d.quick.onclick();undo();
 assert.deepEqual(drafts(),['P00002','P00003','P00004','P00025']);assert(d.undoSuggest.hidden);
 assert(d.suggest.title.includes('3 张'));
 d.categories.value='相似';d.categories.onchange();clickSuggest();assert(!drafts().includes('P00009'));
 d.quick.onclick();clickSuggest();assert(drafts().includes('P00009')&&drafts().includes('P00007'));
 d.feed.onclick({target:{closest:k=>k==='[data-keepgroup]'?{dataset:{keepgroup:'2'}}:null}});
 undo();assert(drafts().includes('P00009')&&!drafts().includes('P00010'));
 clickSuggest();assert.equal(state().pages.length,0);
 d.quick.onclick();d.markPage.onclick();assert.equal(state().pages.length,1);d.prevPage.onclick();
 assert(d.suggestTools.hidden&&d.suggest.disabled&&d.undoSuggest.disabled);
 const earlier=state().pages;clickSuggest();undo();assert.deepEqual(state().pages,earlier);
 d.screenTab.onclick();assert(!d.suggestTools.hidden);assert(!d.suggest.disabled);
 clickSuggest();assert.deepEqual(state().pages,earlier);assert(drafts().some(x=>x.startsWith('S')));
 assert(!JSON.stringify(state()).includes('suggestionUndo'));assert(!JSON.stringify(state()).includes('manualSkips'));
 d.pickedTab.onclick();assert(d.suggestTools.hidden);undo();assert(drafts().some(x=>x.startsWith('S')));
 d.screenTab.onclick();undo();assert(!drafts().some(x=>x.startsWith('S')));
 c.onerror({target:{dataset:{img:'S00001'},isConnected:true,replaceWith:()=>{}}});
 assert(d.suggest.disabled);clickSuggest();assert(!drafts().some(x=>x.startsWith('S')));
 assert.deepEqual(state().pages,earlier);
 console.log('PASS: recommendation badges on cards and side-by-side previews, draft-only bulk picking, lock and prior choices, manual overrides, one-click undo, page isolation, blocked filters, missing previews, complete-page safety.');
}
function testPager(){
 const {dom:d,run,state}=make(catalog(10,26));
 function jump(value,key='Enter'){
   d.jumpPage.value=value;
   d.jumpPage.onkeydown({key,preventDefault(){}});
 }
 assert.equal(d.jumpPage.value,'1');assert.equal(d.pageTotal.textContent,'4');
 assert(d.pagerPrev.disabled&&!d.pagerNext.disabled);
 run("markSelections(['P00002'],true)");
 d.pagerNext.onclick();assert.equal(d.jumpPage.value,'2');
 d.pagerNext.onclick();assert.equal(run('active.p.id'),'S001');assert.equal(d.jumpPage.value,'3');
 d.pagerPrev.onclick();assert.equal(run('active.p.id'),'A002');
 jump('４');assert.equal(run('active.p.id'),'S002');assert(d.pagerNext.disabled);
 for(const raw of ['0','-1','1.2','5','x','']){jump(raw);assert.equal(run('active.p.id'),'S002')}
 jump('2','Escape');assert.equal(d.jumpPage.value,'4');
 jump('1');assert(d.pagerPrev.disabled);assert.equal(run('active.p.id'),'A001');
 assert.deepEqual(state().draftKeep,['P00002']);assert.deepEqual(state().pages,[]);
 assert.equal(d.reviewedCount.textContent,'0');
 d.pickedTab.onclick();assert.equal(d.pageTotal.textContent,'1');assert(d.pagerNext.disabled&&d.pagerPrev.disabled);
 console.log('PASS: page input, draft retention, boundaries, cross-tab navigation, filtered pages.');
}
function testOverview(){
 const example=fs.readFileSync(__dirname+'/demo/240.html','utf8');
 const input=JSON.parse(example.match(/id="data">([\s\S]*?)<\/script>/)[1]);
 const store={};
 const {dom:d,run,state}=make(input,store,false,example);
 const cells=()=>d.mapGrid.innerHTML.match(/data-page=/g)?.length||0;
 const visit=n=>d.mapGrid.onclick({target:{dataset:{page:String(n-1)}}});
 assert.equal(d.jumpPage.value,'213');
 assert.equal(d.pageTotal.textContent,'240');
 assert.equal(state().pages.length,206);
 assert.equal(run('unlocked.length'),5520);
 assert.equal(d.reviewedCount.textContent,'4,738');
 assert.equal(d.remainingCount.textContent,'782');
 d.meter.onclick();assert(d.overview.open);assert.equal(cells(),240);
 assert(d.mapGrid.innerHTML.includes('data-page="212" class="pending" aria-current="page"'));
 d.onlyOpen.onclick();assert.equal(cells(),34);
 assert(!d.mapGrid.innerHTML.includes('class="finished"'));
 assert(d.mapGrid.innerHTML.includes('data-page="16"'));
 d.mapResume.onclick();assert(!d.overview.open);assert.equal(d.jumpPage.value,'17');
 d.suggest.onclick();d.quick.onclick();assert.equal(state().pages.length,207);
 d.meter.onclick();d.onlyOpen.onclick();assert.equal(cells(),33);
 assert(!d.mapGrid.innerHTML.includes('data-page="16"'));
 visit(240);assert.equal(d.jumpPage.value,'240');assert(d.pagerNext.disabled);
 assert.equal(run('current'),'screen');
 assert.equal(d.quick.textContent,'完成本页 →');
 d.quick.onclick();d.markPage.onclick();
 assert(!d.resultBox.open);assert.equal(d.jumpPage.value,'46');
 d.resultBtn.onclick();assert(d.resultBox.open);d.resumeReview.onclick();
 assert(!d.resultBox.open);assert.equal(d.jumpPage.value,'46');
 d.meter.onclick();visit(120);assert.equal(d.jumpPage.value,'120');
 assert.equal(run('current'),'burst');
 const back=make(input,store,false,example);
 assert.equal(back.dom.jumpPage.value,'120');assert.equal(back.state().pages.length,208);
 back.dom.meter.onclick();back.dom.mapClose.onclick();assert(!back.dom.overview.open);
 assert.equal(back.dom.jumpPage.value,'120');
 console.log('PASS: 240-page demo, overview, gaps, jump and restore.');
}
function testSaveAndCleanup(){
 const example=fs.readFileSync(__dirname+'/demo/240.html','utf8');
 const input=JSON.parse(example.match(/id="data">([\s\S]*?)<\/script>/)[1]);
 const {dom:d,run,state}=make(input,{},false,example);
 d.suggest.onclick();
 const before=state();
 assert(before.draftKeep.length>0);
 d.saveBtn.onclick();
 assert(d.saveBox.open&&!d.resultBox.open);
 d.saveClose.onclick();
 assert(!d.resultBtn.disabled);
 d.resultBtn.onclick();
 assert(!d.saveBox.open&&d.resultBox.open);
 assert(d.resultScope.textContent.includes('206 页')&&d.resultScope.textContent.includes('34 页'));
 assert(d.totals.innerHTML.includes('1,648')&&d.totals.innerHTML.includes('3,090'));
 assert(!d.previewClean.hidden&&d.previewClean.classes.has('solid'));
 assert(!d.resumeReview.classes.has('solid'));
 d.resumeReview.onclick();assert(!d.resultBox.open);assert.deepEqual(state(),before);
 d.resultBtn.onclick();
 d.previewClean.onclick();
 assert(d.cleanBox.open&&!d.resultBox.open&&!d.saveBox.open);
 assert(!d.toTrash.checked&&!d.permanent.checked&&d.cleanNext.disabled);
 assert.equal(d.keepRule.textContent,'已勾选的 1,648 张照片会保留');
 assert.equal(d.deleteRule.textContent,'未勾选的 3,090 张照片会被删除');
 assert(d.cleanScope.textContent.includes('206 页')&&d.cleanScope.textContent.includes('34 页'));
 assert(!d.cleanImpact.hidden);
 d.cleanNext.onclick();assert(!d.cleanPick.hidden);
 d.toTrash.checked=true;d.toTrash.onchange();d.cleanNext.onclick();
 assert(!d.cleanCheck.hidden&&d.cleanTitle.textContent.includes('最近删除'));
 d.cleanBack.onclick();assert(!d.cleanPick.hidden);
 d.toTrash.checked=false;d.permanent.checked=true;d.permanent.onchange();d.cleanNext.onclick();
 assert(d.cleanTitle.textContent.includes('永久删除')&&d.cleanWarning.textContent.includes('无法恢复'));
 assert.equal(d.deleteRule.textContent,'未勾选的 3,090 张照片将被永久删除');
 d.cleanBack.onclick();assert(!d.deleteRule.textContent.includes('永久'));d.cleanNext.onclick();
 d.cleanNext.onclick();assert(d.cleanScope.textContent.includes('没有删除')&&d.cleanImpact.hidden);
 d.cleanNext.onclick();assert(d.resultBox.open&&!d.cleanBox.open);
 d.previewClean.onclick();assert(!d.permanent.checked&&d.cleanNext.disabled);
 d.toTrash.checked=true;d.toTrash.onchange();d.cleanNext.onclick();d.cleanNext.onclick();
 assert(d.cleanScope.textContent.includes('没有删除'));
 assert.deepEqual(state(),before);
 const real=make(catalog(1,0));
 assert(real.dom.resultBtn.disabled);real.dom.resultBtn.onclick();assert(!real.dom.resultBox.open);
 real.dom.quick.onclick();real.dom.markPage.onclick();
 assert(real.dom.resultBox.open&&!real.dom.saveBox.open&&real.dom.previewClean.hidden);
 real.dom.previewClean.onclick();assert(!real.dom.cleanBox.open);
 const short=fs.readFileSync(__dirname+'/demo/index.html','utf8');
 const mini=make(input,{},false,short);
 assert(mini.dom.resultBtn.disabled);
 for(let i=0;i<3;i++){
   assert.equal(mini.dom.quick.textContent,i===2?'完成并查看结果 →':'完成本页 →');
   mini.dom.quick.onclick();mini.dom.markPage.onclick();
   assert(!mini.dom.resultBtn.disabled);
 }
 assert(mini.dom.resultBox.open&&!mini.dom.previewClean.hidden);
 assert.equal(mini.dom.resultTitle.textContent,'选片完成');assert(!mini.dom.saveLater.hidden);assert(!mini.dom.estimate.hidden);
 mini.dom.resumeReview.onclick();assert(!mini.dom.resultBox.open);
 assert.equal(mini.dom.quick.textContent,'查看结果 →');
 mini.dom.quick.onclick();assert(mini.dom.resultBox.open);
 mini.dom.previewClean.onclick();
 assert.equal(mini.dom.keepRule.textContent,'你没有勾选任何照片');
 assert.equal(mini.dom.deleteRule.textContent,'这 11 张照片都会被删除');
 assert.equal(mini.dom.cleanScope.textContent,'已完成全部 3 页。');
 const allKept=make(catalog(0,1),{},false,short);
 allKept.run("markSelections(['S00001'],true)");
 allKept.dom.quick.onclick();allKept.dom.markPage.onclick();
 assert(allKept.dom.resultBox.open&&allKept.dom.previewClean.hidden);
 assert(!allKept.dom.copyHere.hidden&&allKept.dom.copyHere.classes.has('solid'));
 allKept.dom.resultClose.onclick();allKept.run("markSelections(['S00001'],false)");
 assert(allKept.dom.resultBtn.disabled);
 assert.equal(allKept.dom.quick.textContent,'完成并查看结果 →');
 console.log('PASS: separate progress and results, return in place, page gaps, last page, edits and all kept.');
 console.log('PASS: blank defaults, finished pages only, both simulation paths, unchanged selections, no cleanup on legacy reports.');
}
async function test(){
 testSaveAndCleanup();
 testOverview();
 testPager();
 suggestions();fallbackPicks();autoUpdates();
 const sample=catalog(),init=Date.now(),{dom:d,c,run,state,store,cards}=make(sample);
 if(d.skipped.hidden || !d.skipped.textContent.includes('4 张未能读取'))throw Error('missing preview warning');
 assert(!d.problem.textContent,d.problem.textContent);
 assert.equal(run('all.length'),20000);
 assert.equal(cards(),24);
 assert.equal(run('pages.size'),835);
 assert.equal(run('byId.size'),20000);
 assert.equal(d.feed.innerHTML.match(/class="link"/g).length,24);
 assert.equal(d.feed.innerHTML.match(/loading="lazy"/g).length,24);
 assert.equal(d.feed.innerHTML.match(/disabled checked/g).length,1);
 assert.equal(d.feed.innerHTML.match(/ checked/g).length,1);
 assert(!d.feed.innerHTML.includes('<b>避免插入'));
 assert(!d.rail.hidden);
 assert.equal(d.np.textContent,'0');assert(d.copy.disabled);
 assert.equal(state().pages.length,0);assert.equal(state().draftKeep.length,0);
 console.log('20,000 items, 835 pages. Initial render',Date.now()-init,'ms');
 const toggle=(code,checked=true)=>d.feed.onchange({target:{dataset:{code},checked}});
 toggle('P00001',false);assert.equal(run('selected.size'),0);
 toggle('P00002');assert.equal(run('selected.size'),1);assert.deepEqual(state().draftKeep,['P00002']);
 assert.equal(run('copyText()'),'');
 run('openAt(0,0)');assert(d.light.open);assert.equal(d.position.textContent,'1 / 3');
 d.next.onclick();d.pair.onclick();assert.equal(d.stage.innerHTML.match(/<figure>/g).length,2);assert.equal(d.position.textContent,'3 / 3');
 d.light.onkeydown({key:'k',preventDefault(){}});d.close.onclick();assert.equal(run('selected.size'),2);
 d.search.value='G0001';d.search.oninput();assert.equal(cards(),3);assert(d.finish.hidden);
 d.finish.onclick();d.markPage.onclick();assert.equal(state().pages.length,0);d.quick.onclick();assert.equal(cards(),24);assert(!d.finish.hidden);
 d.categories.value='连拍';d.categories.onchange();assert(d.finish.hidden);d.finish.onclick();assert(!d.confirmBox.open);d.quick.onclick();
 d.finish.onclick();assert(d.confirmBox.open);d.backPage.onclick();assert(!d.confirmBox.open);assert.equal(state().pages.length,0);
 d.quick.onclick();d.markPage.onclick();assert.equal(state().pages.length,1);assert.equal(run('active.p.id'),'A002');
 assert.equal(state().pages[0].reviewed.length,23);
 assert(!state().pages[0].reviewed.includes('P00001'));assert.deepEqual(state().pages[0].keep,['P00002','P00003']);
 toggle('P00025');await d.copy.onclick();assert(c.copiedValue.includes('P00002、P00003'));assert(!c.copiedValue.includes('P00025'));
 assert(!JSON.stringify(state()).includes('icloud.com'));assert(!JSON.stringify(state()).includes('.jpg'));
 const restored=make(sample,store);
 assert.deepEqual(restored.state(),state());assert.equal(restored.run('active.p.id'),'A002');
 d.prevPage.onclick();assert.equal(run('active.p.id'),'A001');
 d.finish.onclick();assert.deepEqual(state().pages,[]);assert.deepEqual(state().draftKeep,['P00002','P00003','P00025']);
 d.finish.onclick();d.markPage.onclick();d.search.value='P00003';d.search.oninput();assert.equal(cards(),3);
 toggle('P00003',false);assert.deepEqual(state().pages,[]);assert.deepEqual(state().draftKeep,['P00002','P00025']);
 d.screenTab.onclick();assert.equal(cards(),24);assert.equal(run('active.p.id'),'S001');
 d.categories.value='取件码';d.categories.onchange();assert(d.finish.hidden);assert(!d.feed.innerHTML.includes('购物凭证'));
 d.search.value='S05000';d.search.oninput();assert.equal(cards(),1);d.quick.onclick();
 assert.equal(run('active.p.id'),'S210');toggle('S05000');
 d.finish.onclick();d.markPage.onclick();
 const snap=state();assert.equal(snap.pages[0].page,'S210');assert.deepEqual(snap.pages[0].keep,['S05000']);assert.equal(snap.pages.length,1);
 assert.equal(snap.pages[0].reviewed.length,4);
 assert.equal(run('active.p.id'),'A001');
 d.export.onclick();assert(d.toast.textContent.includes('进度已生成'));
 const readProgress=async content=>{
   d.openProgress.onclick();
   d.upload.files=[{size:content.length,text:async()=>content}];
   await d.upload.onchange();
 };
 d.saveBtn.onclick();assert(!d.resultBox.open);d.exportHere.onclick();
 assert(d.saveNotice.textContent.includes('进度已生成'));d.saveClose.onclick();
 d.quick.onclick();d.markPage.onclick();assert.equal(state().pages.length,2);
 d.saveBtn.onclick();await readProgress(JSON.stringify(snap));assert(!d.apply.hidden);
 assert(d.fileActions.hidden);d.cancelRestore.onclick();assert.equal(state().pages.length,2);
 assert(!d.fileActions.hidden);await readProgress(JSON.stringify(snap));d.apply.onclick();assert.deepEqual(state(),snap);
 for(const bad of [s=>s.batch='other',s=>s.pages[0].reviewed.pop(),s=>s.pages[0].reviewed.reverse(),s=>s.draftKeep.push('S05000'),s=>s.draftKeep.push('P00001'),s=>s.pages[0].keep.push('P00002'),s=>s.pages.push(s.pages[0]),s=>s.locked=[],s=>s.pages[0].keep.push('S05000'),s=>s.pages[0].reviewed[0]='P00001',s=>s.cursor.burst=4000]){
   const changed=structuredClone(snap);bad(changed);d.saveBtn.onclick();await readProgress(JSON.stringify(changed));assert(d.apply.hidden);d.apply.onclick();assert.deepEqual(state(),snap);d.saveClose.onclick();
 }
 d.pickedTab.onclick();assert.equal(cards(),3);assert(d.finish.hidden);
 toggle('S05000',false);assert.equal(cards(),2);assert.equal(state().pages.length,0);
 d.burstTab.onclick();d.pages.value='624';d.pages.onchange();assert.equal(run('active.p.id'),'A625');assert(d.feed.innerHTML.includes('P15000'));
 d.quick.onclick();d.markPage.onclick();assert.equal(run('active.p.id'),'S001');assert.deepEqual(state().pages[0].keep,[]);
 assert(run('copyText()').includes('保留 0 张'));
 c.navigator.clipboard=undefined;await d.copy.onclick();assert(d.manual.open);assert(d.codes.value.includes('保留 0 张'));d.done.onclick();
 c.onerror({target:{dataset:{img:'S00001'},isConnected:true,replaceWith:node=>assert.equal(node.textContent,'预览无法加载')}});
 d.quick.onclick();assert(!d.confirmBox.open);assert.equal(state().pages.length,1);
 c.onerror({target:{dataset:{img:'P15000'},isConnected:true,replaceWith:()=>{}}});assert.equal(state().pages.length,0);
 assert(!run('image({thumb:"https://example.com/a.jpg"})').includes('<img'));assert(!run('image({thumb:"./previews/../a.jpg"})').includes('<img'));
 assert(!run('link({url:"javascript:alert(0)"})').includes('<a '));
 const failed=make(catalog(3,25),{},true);
 assert.equal(failed.dom.saved.textContent,'请导出备份');assert(!failed.dom.problem.hidden);
 const singles=make(catalog(0,1));assert.equal(singles.run('active.p.id'),'S001');singles.dom.quick.onclick();singles.dom.markPage.onclick();assert(singles.dom.resultBox.open);
 const empties=make(catalog(0,0));assert(empties.dom.rail.hidden);
 const altered=catalog(1,0);altered.groups[0].items[2].id='P00001';assert(!make(altered).dom.problem.hidden);
 const collision=make(catalog(8,4));collision.run('save()');Object.keys(collision.store).forEach(k=>collision.store[k]='other');collision.run('save()');assert(collision.run('blocked'));
 console.log('PASS: bound pages, notes, source links, lock, zoom, comparison, navigation, drafts, per-page review and undo, filtered edits, CSV-free JSON validation, cross-tab, interrupted image handling, disabled storage, empty/single and malformed records.');
}
module.exports={make,src,code,catalog};
if(require.main===module)test().catch(e=>{console.error(e);process.exitCode=1});
{
 const sample=catalog(1,32);
 sample.cleanup='PhotoDetox-20250101-123456';sample.stats.source='icloud';sample.batch='PD'+'b'.repeat(32);
 const {dom:d,run,state,c}=make(sample,{},false,src.replace('const liveKey=null;', 'const liveKey="test";').replace('setInterval(','(()=>{})('));
 d.quick.onclick();d.markPage.onclick();d.resultBtn.onclick();
 assert(!d.previewClean.hidden);
 for(const mode of ['trash','permanent']){
   const plan=JSON.parse(run('cleanupPlan('+(mode==='permanent')+')'));
   assert.equal(plan.mode,mode);assert.equal(plan.pages.length,1);
   assert.deepEqual(plan.remove,state().pages[0].reviewed.filter(id=>!state().pages[0].keep.includes(id)));
   assert(plan.remove.length&&plan.remove.every(id=>id.startsWith('P')));
 }
 d.previewClean.onclick();assert(d.cleanNext.disabled);
 d.permanent.checked=true;d.permanent.onchange();d.cleanNext.onclick();
 assert(d.cleanNext.textContent.startsWith('永久删除 '));
 assert.equal(JSON.parse(d.cleanNext.plan).mode,'permanent');
 let posts=0;
 c.fetch=async (path,opts)=>{
  if(path==='./confirm'){posts++;assert.equal(JSON.parse(opts.body).mode,'permanent')}
  return {ok:true,json:async()=>({state:posts?'done':'ready',mode:'permanent',total:1})}
 };
 d.cleanNext.onclick();d.cleanNext.onclick();
 setImmediate(()=>{assert.equal(posts,1);assert(d.cleanTitle.textContent.includes('已永久删除'));console.log('PASS: in-page confirmation, no duplicate requests.')});
}
