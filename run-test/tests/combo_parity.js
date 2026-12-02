/* Headless cross-runtime checks, invoked by test_combo_probability.py. */
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const shared=path.resolve(__dirname,'../../docs/detailed-design');
const read=file=>fs.readFileSync(file,'utf8').replace(/^\uFEFF/,'');
global.window={};
require(path.join(shared,'boxing-core.js'));
const data=JSON.parse(read(path.join(shared,'game-data.json')));
const request=JSON.parse(fs.readFileSync(0,'utf8'));
const core=window.YutoCore.create(data);
const st=core.state;
const add=rank=>{
  const type=data.sticks.find(s=>s.rank===rank&&!s.marked).id;
  const uid=++st.serial;st.collection.push({uid,type,level:0});return uid;
};
if(request.mode==='parity'){
  data.coinRules.matchCountOnly=request.matchCountOnly;
  const items=Array.from({length:4},()=>add(1));
  const results=request.tuples.map(ranks=>{
    ranks.forEach((rank,i)=>core.item(items[i]).type=data.sticks.find(s=>s.rank===rank&&!s.marked).id);
    const result=core.poker(items);
    return result?[result.id,result.jokerRanks]:null;
  });
  process.stdout.write(JSON.stringify(results));
}else{
  // 스트레이트 보너스(+0.12)를 더해도 1을 넘지 않는 값으로 둔다. 1이 되면 빽도 확률이 0이 된다.
  const items=[1,2,3,4].map(add),chances=[.1,.3,.7,.85];
  // Getters prove all prediction and toss paths read the same per-stick source.
  const reads=[];
  items.forEach((uid,i)=>Object.defineProperty(core.stickById[core.item(uid).type],'pFlat',{
    configurable:true,get(){reads.push(uid);return chances[i];}
  }));
  Object.assign(st,{phase:'SELECT',hand:items,selected:[...items],tosses:5,trait:{id:'standard'}});
  const raw=core.outcomes(items),conditional=core.conditionalOutcomes().probabilities,display=core.displayDistribution(items);
  assert.deepEqual(reads,[...items,...items,...items]);
  // 규칙 v2: 숫자 족보는 점수가 아니라 각 윷의 앞면 확률에 보너스를 더한다(Python과 동일).
  const bonusOf=ids=>data.coinRules.poker.find(r=>r.id===core.poker(ids,st,true)?.id)?.probBonus||0;
  const boosted=chances.map(p=>Math.max(0,Math.min(1,p+bonusOf(items))));
  assert(Math.abs(display.yut-boosted.reduce((a,b)=>a*b,1))<1e-12);
  assert(Math.abs(display.mo-boosted.reduce((a,b)=>a*(1-b),1))<1e-12);
  assert(Math.abs(Object.values(display).reduce((a,b)=>a+b,0)-1)<1e-12);
  raw.rows.forEach(row=>assert(Math.abs(row.p-conditional[row.hand.id])<1e-12));
  const combo=core.poker(items);
  assert.equal(combo.id,'straight');
  assert.equal(core.scorePreview().combo.id,combo.id);
  assert.equal(core.calculate({items,faces:[],hand:data.hands[0]}).poker,null);
  const beforeRng=st.rng;
  let next=beforeRng;
  const expectedFaces=boosted.map(p=>{next=(Math.imul(next,1664525)+1013904223)>>>0;return next/4294967296<p?'flat':'back';});
  reads.length=0;
  assert(core.toss());
  assert.deepEqual(reads,items);
  assert.deepEqual(st.rollFaces,expectedFaces);

  const marked=add(1);core.item(marked).type='marked';
  Object.assign(st,{phase:'SELECT',pending:null,rolled:[],rollFaces:[],hand:[marked,...items.slice(1)],selected:[marked,...items.slice(1)]});
  const detail=core.conditionalOutcomes().probabilities,merged=core.displayDistribution();
  assert(detail.backdo>0);
  assert(Math.abs(merged.do-detail.do-detail.backdo)<1e-12);
  assert.deepEqual(Object.keys(merged),['do','gae','geol','yut','mo']);
  // v2 부분 다시 던지기: 고정한 표시 윷(앞면)은 그대로, 나머지만 다시 던진다.
  const rethrown=[marked,...items.slice(1)],rb=bonusOf(rethrown);
  Object.assign(st,{phase:'RETHROW',rolled:rethrown,rollFaces:['flat','back','back','back'],locked:[true,false,false,false],selected:[]});
  assert(Math.abs(core.conditionalOutcomes().probabilities.backdo-chances.slice(1).reduce((a,p)=>a*(1-Math.min(1,p+rb)),1))<1e-12);
  st.phase='SELECT';st.locked=[];
  st.pending={hand:data.hands.find(h=>h.id==='backdo'),items:[marked,...items.slice(1)]};
  assert.deepEqual(core.displayDistribution(),{do:1,gae:0,geol:0,yut:0,mo:0});

  Object.assign(st,{pending:null,rolled:[],rollFaces:[],hand:items,selected:[]});
  assert(core.handSynergy().openingHint);
  core.toggleHints();
  assert.equal(st.hints_off,true);
  assert.equal(core.handSynergy().openingHint,null);
  st.selected=[items[0]];
  assert.equal(core.handSynergy().recommended.size,0);
  core.toggleHints();
  assert(core.handSynergy().recommended.size>0);
  const table=core.comboTable();
  table.forEach((row,i)=>{
    assert.equal(row.condition,data.coinRules.poker[i].condition);
    assert.equal(row.chips,data.coinRules.poker[i].n);
    assert.equal(row.mult,data.coinRules.poker[i].m);
  });

  // Execute the actual browser input/render helpers with a DOM stub; no browser is launched.
  let now=1000,opened=0,dialog;
  const listeners={};
  const root={addEventListener(type,handler){listeners[type]=handler;},querySelector(){return null;},append(){}};
  const sandbox={window:{},document:{getElementById(){return root;},currentScript:{src:'https://example.test/boxing-game.js'},
    createElement(){dialog={setAttribute(){},addEventListener(){},showModal(){}};return dialog;}},
    URL,Intl,performance:{now:()=>now},setTimeout(){},clearTimeout(){},matchMedia:()=>({matches:true})};
  const shell=read(path.join(shared,'boxing-game.js'));
  const tail=shell.lastIndexOf('})();');
  vm.runInNewContext(shell.slice(0,tail)+`
    D=globalThis.testData;core=globalThis.testCore;splash='';
    const actualDetail=showHandDetail;
    render=()=>{};announce=()=>{};showHandDetail=()=>{globalThis.opened++;};
    window.hooks={clickHandCard,compactHandCards,helpPanel,toggleHints,actualDetail,getPane:()=>playPane};
  `+shell.slice(tail),Object.assign(sandbox,{testData:data,testCore:core,opened}));
  const hooks=sandbox.window.hooks;
  Object.assign(st,{phase:'SELECT',selected:[],rolled:[],rollFaces:[],hints_off:false});
  hooks.clickHandCard(items[0],null);
  assert(st.selected.includes(items[0]));
  now+=340;hooks.clickHandCard(items[0],null);
  assert(st.selected.includes(items[0]));assert.equal(sandbox.opened,1);
  now+=400;hooks.clickHandCard(items[0],null);
  assert(!st.selected.includes(items[0]));
  now+=100;hooks.clickHandCard(items[0],null);
  assert(st.selected.includes(items[0]));assert.equal(sandbox.opened,2);
  st.selected=[];
  assert(hooks.compactHandCards(true).includes('is-pair-hint'));
  hooks.toggleHints();
  assert(!hooks.compactHandCards(true).includes('is-pair-hint'));
  st.selected=[items[0]];
  assert(!hooks.compactHandCards(true).includes(' is-rec'));
  assert(hooks.helpPanel().includes('추천 켜기'));
  let prevented=0;
  const keyEvent=key=>({key,preventDefault(){prevented++;},target:{closest(){return null;},matches(){return false;}}});
  listeners.keydown(keyEvent('j'));assert.equal(hooks.getPane(),'hands');
  listeners.keydown(keyEvent('j'));assert.equal(hooks.getPane(),'');
  listeners.keydown(keyEvent('h'));assert.equal(st.hints_off,false);
  listeners.keydown(keyEvent('h'));assert.equal(st.hints_off,true);
  listeners.keydown(keyEvent('g'));assert.equal(st.hints_off,false);
  assert.equal(prevented,5);
  hooks.actualDetail(items[0],null);
  assert(dialog.innerHTML.includes('앞면 10%'));
  assert(dialog.innerHTML.includes('뒷면 90%'));
  assert(dialog.innerHTML.includes('강화 0단계'));
  assert(dialog.innerHTML.includes(core.stickById[core.item(items[0]).type].effect));
  listeners.contextmenu({target:{closest(){return {dataset:{value:String(items[0])}};}},preventDefault(){prevented++;}});
  assert.equal(sandbox.opened,3);
  process.stdout.write(JSON.stringify({checks:'passed',table}));
}
