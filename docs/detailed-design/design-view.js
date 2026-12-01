(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  let mounted=false;
  const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num=v=>Math.floor(v).toLocaleString('ko-KR'),pct=v=>(v*100).toFixed(1)+'%';
  function table(id,head,rows){const el=$(id);if(el)el.innerHTML='<tr>'+head.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');}
  $('themeBtn').addEventListener('click',()=>{const root=document.documentElement,dark=root.dataset.theme?root.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;root.dataset.theme=dark?'light':'dark';});
  function render(D){
    window.YutoEditor.validate(D);
    const icon=window.YutoBoxing.icons;
    $('iconLegend').innerHTML=[...D.presentation.pieceIcons.map((key,i)=>({name:'말 '+'ABCD'[i],icons:[key]})),...D.sticks,...D.deckTraits,...D.pieceTraits].map(entry=>'<span>'+icon(entry)+esc(entry.name)+'</span>').join('');
    const C=D.boxing,R=D.rules,engine=window.YutoCore.create(D),all=engine.rounds;
    table('tblRules',['자원','값','설명'],[
      ['말',R.piecesPerPlayer,'원형의 시작 weight·기본 HP·공격으로 매 라운드 출전'],['시작 출전 상한',R.startingDeckMax,'보유함과 출전 덱 분리. 상점 확장 가능'],['최소 출전 윷',R.minDeckSize,'상점에서 편집'],['손패',R.handSize,'일부씩 선택해 던지고 결과를 보면서 네 칸 완성'],['턴당 코인 슬롯',R.sticksPerToss,'1~4개씩 던져 누적'],['투척',R.tossesPerRound,'윷·모·보스 처치로 추가'],['교체',R.swapsPerRound,'선택 윷 반환·셔플→드로우→공개→재선택'],['덱/말 특성 슬롯',R.deckTraitSlots+' / '+R.pieceTraitSlots,'상점 편집'],['수문장',2,'보스는 고정. 몬스터는 시야 3칸 내 가장 가까운 말을 향해 한 칸 이동'],['일반 칸',D.normalTiles.gain+' / '+D.normalTiles.loss,'도착 보유점수. 출처별 +/- 즉시 피드백']]);
    const sample=[{uid:1,type:'marked',level:0},...Array.from({length:3},(_,i)=>({uid:i+2,type:'wood',level:0}))];
    engine.state.collection=sample;engine.state.trait=D.riskChoices.find(t=>t.id==='standard');
    const baseline=engine.outcomes(sample.map(i=>i.uid));
    table('tblHands',['결과','이동','N','M','윷 공격 배율','윷 HP 배율','기본 확률(나무3+표시1)'],D.hands.map(h=>[h.name,h.move,h.chips,h.mult,'×'+h.attackX,'×'+h.healthX,pct(baseline.rows.find(v=>v.hand.id===h.id).p)]));
    const xy=id=>{const source=D.board.nodes.find(n=>n.id===id),n=source.aliasOf?D.board.nodes.find(n=>n.id===source.aliasOf):source;return [36+n.x*64,36+n.y*64];};
    const boardWidth=72+Math.max(...D.board.nodes.map(n=>n.x))*64;
    let svg='<svg viewBox="0 0 '+boardWidth+' 535" role="img" aria-label="빠른길, 우회길, 완주 관문이 있는 윷판">';
    for(const [id,route] of Object.entries(D.board.drawPaths))svg+='<polyline points="'+route.map(id=>xy(id).join(',')).join(' ')+'" fill="none" stroke="'+(id==='east'?'var(--red)':id==='west'?'var(--blue)':'var(--line)')+'" stroke-width="2"/>';
    for(const n of D.board.nodes.filter(n=>!n.aliasOf)){const [x,y]=xy(n.id);svg+='<circle cx="'+x+'" cy="'+y+'" r="'+(n.tag?12:8)+'" fill="var(--surface)" stroke="'+(['C','G'].includes(n.id)?'var(--red)':'var(--ink-2)')+'"/><text x="'+x+'" y="'+(y+23)+'" font-size="10" text-anchor="middle" fill="var(--ink)">'+esc(n.id==='G'?'관문 G':n.id==='0'?'출발·귀환':n.id==='END'?'완주':n.id)+'</text>';}
    $('boardSvg').innerHTML=svg+'</svg>';
    table('tblPathCases',['시작','결과','도착과 전투'],[['5','도','외곽 6 / 지름길 a1 중 실제 갈림길 선택'],['5','걸 · 지름길 선택','C · 지름길 보스 교전'],['a1','걸','C에서 강제 교전 · 승리하면 a3까지 이동'],['C · 생존 보스','도/개 등','현재 칸에서 먼저 결판을 내고 이동'],['19','도','J · 출발 모서리와 같은 귀환 합류'],['J','도','G · 관문 보스 교전 → 처치 시 아래 END'],['C · 처치 후','윷 · 중앙 지름길','G · 관문 정지·전투'],['출발 0','도','1번. G로 바로 가지 않고 코스를 돌아 J로 귀환'],['1','빽도','출발 대기. 관문으로 역진입 불가']]);
    table('tblEvents',['사건','효과'],[['윷 효과','N·M·×M과 HP/공격 배율 귀속'],['업기','최고 weight 주말 증폭, 이후 투척 지원 배율'],['보스 처치','생존 말의 weight 복구, 대표 말에 처치 배율·추가 투척'],['HP 0','말 사망, 미정산 weight 0'],['완주','완주 보너스 적용 후 weight 합계 1회 정산']]);
    $('scoreExample').innerHTML='<p>시작 weight 100에 <b>N 100 × M 3 × X 2 = 600</b>을 더하면 weight 700이다. 기본 HP 40·HP 계수 0.25·윷 HP ×1.25이면 최대 HP는 <b>268</b>이다. 기본 공격 8·공격 계수 0.18·윷 공격 ×1.4이면 공격은 <b>187</b>이다.</p><p>이후 weight 100인 말이 합류하고 지원 계수가 0.5면 주말에 350 weight를 더한다. 묶음 weight는 1,150이 되고 HP·공격은 각 식으로 다시 계산한다. 미완주 상태의 정산 점수는 여전히 변하지 않는다. 실제 초깃값 변경과 구분한 수식 설명용 예시다.</p>';
    const init=['marked','wood','wood','wood'];
    $('calcSlots').innerHTML=init.map((id,i)=>'<div class="slot"><span>'+(i+1)+'</span><select data-stick="'+i+'">'+D.sticks.map(s=>'<option value="'+s.id+'"'+(s.id===id?' selected':'')+'>'+esc(s.name)+'</option>').join('')+'</select><input data-level="'+i+'" type="number" min="0" max="10" value="0" aria-label="윷 '+(i+1)+' 강화 단계"></div>').join('');
    function recalc(){const picks=[...$('calcSlots').querySelectorAll('[data-stick]')].map((el,i)=>({uid:i+1,type:el.value,level:Math.max(0,Math.min(10,Math.floor(+$('calcSlots').querySelector('[data-level="'+i+'"]').value||0)))}));engine.state.collection=picks;const e=engine.outcomes(picks.map(i=>i.uid));$('calcEv').textContent=num(e.ev);$('calcRound').textContent=num(e.min)+'~'+num(e.max);$('calcExtra').textContent=pct(e.rows.filter(v=>['yut','mo'].includes(v.hand.id)).reduce((n,v)=>n+v.p,0));$('calcSynergy').textContent='윷 족보·숫자 족보·재질 보너스가 적용된 기본 성장량입니다.';table('calcTable',['결과','확률','기대 증가(해당 결과 조건)'],e.rows.map(v=>[v.hand.name,pct(v.p),v.p?num(v.gain/v.p):'—']));}
    $('calcSlots').oninput=recalc;recalc();
    table('tblSticks',['코인','숫자','재질','가격','앞면 확률','N','+M','×M','효과'],D.sticks.map(s=>[s.name,s.rank??'조커',s.family,s.price,pct(s.pFlat??0.5),s.chips,s.addMult,s.xMult,s.effect]));
    table('tblFamilies',['재질','시너지'],D.families.map(f=>[f.name,f.summary]));
    table('tblCharms',['부적','가격','효과','박싱 제공'],D.charms.map(c=>[c.name,c.price,c.effect,D.shopPool.charms.includes(c.id)?'제공':'후속']));
    table('tblBuildTraits',['구분','카드','가격','효과'],[...D.deckTraits.map(t=>['덱',t.name,t.price,t.effect]),...D.pieceTraits.map(t=>['말',t.name,t.price,t.effect])]);
    table('tblTraits',['선택지','위험도','목표 배수','보상 배수','효과'],D.riskChoices.map(t=>[t.name,t.risk,t.targetX,t.rewardX,t.effect+' / 보스 기믹 '+t.bossGimmick]));
    table('tblMasterTraits',['부류','이름','효과'],[...D.roundTraits.map(t=>['판 전체',t.name,t.effect]),...D.specialTiles.map(t=>['특수칸',t.name,t.effect])]);
    table('tblGuardians',['보스','기본 weight','HP 배율','공격 배율','효과'],D.guardians.map(b=>[b.name,b.weight,b.healthX,b.attackX,b.effect]));
    table('tblDecks',['덱','출전 구성','엽전','효과 카드'],D.starterDecks.map(d=>[d.name,Object.entries(d.sticks).map(([id,n])=>engine.stickById[id].name+' '+n).join(' / '),d.coins,engine.traitById[d.trait].name]));
    table('tblRounds',['라운드','유형','기본 목표','보드 / 기믹','보스 배치','보스 성장 계수','기본 보상'],all.map(r=>[r.id,{normal:'일반',elite:'엘리트',boss:'빅 라운드'}[r.type],num(r.target),(r.obstacles?'7×7 격자 · 장애물 '+r.obstacles.length:'외곽 '+(D[r.type==='boss'?'bigBoard':'board'].routes.outer.length-3)+'칸')+(r.type==='boss'?' / 충격 HP -'+r.pulseDamage:'')+' / 특수칸 '+r.tileCount,r.bosses.map(b=>D.guardians.find(g=>g.id===b.id).name+' / '+b.post).join(', ')+' + 일반 '+r.extraBosses+(r===all[0]?' (첫 판 추가 없음)':' + 픽 추가'),r.bossScale,r.baseReward]));
    const max=Math.max(...all.map(r=>r.target)),w=850,h=230,bottom=195,bw=75;
    $('targetChart').innerHTML='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="9라운드 기본 목표">'+all.map((r,i)=>{const bh=Math.sqrt(r.target/max)*150,x=45+i*85;return '<rect x="'+x+'" y="'+(bottom-bh)+'" width="'+bw+'" height="'+bh+'" fill="'+(r.type==='boss'?'var(--red)':'var(--blue)')+'"/><text x="'+(x+bw/2)+'" y="'+(bottom-bh-6)+'" text-anchor="middle" font-size="12" fill="var(--ink)">'+num(r.target)+'</text><text x="'+(x+bw/2)+'" y="215" text-anchor="middle" font-size="12" fill="var(--ink)">'+r.id+'</text>';}).join('')+'</svg>';
    table('tblEconomy',['항목','규칙'],[['시작 출전 상한',R.startingDeckMax+'개'],['이자',D.economy.interestPer+'냥당 1냥, 상한 '+D.economy.interestCap+' + 특성'],['상점 건너뛰기','보상 수령 후 잔액 기준 추가 이자 1회. 다음 라운드 직행'],['기본 재진열',D.economy.rerollBase+'냥, 누를 때마다 +'+D.economy.rerollStep],['출전 상한 +1',C.deckCapacityCost+'냥'],['말 강화',C.pieceUpgradeCost+' × (현재 레벨+1)냥'],['덱 특성 강화',C.traitUpgradeCost+' × 현재 레벨 냥'],['초과 보너스',C.overflowStep+'점당 '+C.overflowCoins+'냥']]);
    table('tblShopOdds',['칸','추첨 방식'],[['윷 1칸','허용 윷 '+D.shopPool.sticks.length+'종 중 균등'],['덱 특성 1칸','특성 '+D.deckTraits.length+'종 중 균등'],['말 특성/부적 1칸','종류 각각 50%, 해당 풀 내 균등']]);
    table('tblUpgrade',['도전','비용','성공','박싱 실패'],D.stickUpgrade.levels.map(l=>['+'+l.level,l.cost,pct(l.success),l.onFail==='keep'?'유지':'1단계 하락']));
    window.YutoBoxing.mount(D);
    mounted=true;
  }
  function fail(error){
    $('loader').querySelector('details').open=true;
    const message=error?.message||'데이터를 읽지 못했습니다.';
    $('jsonLoadError').textContent=message;
    if(mounted)return;
    const notice=document.createElement('p'),link=document.createElement('a');
    notice.className='note';notice.setAttribute('role','alert');
    notice.append('게임 데이터를 읽지 못했습니다. '+message+' ');
    link.href='#loader';link.textContent='1.8 공통 JSON 불러오기';
    link.addEventListener('click',()=>$('jsonFile').focus());
    notice.append(link);$('boxingGame').replaceChildren(notice);
  }
  $('jsonFile').addEventListener('change',async e=>{const file=e.target.files[0];if(!file)return;try{render(JSON.parse((await file.text()).replace(/^\uFEFF/,'')));$('loader').classList.remove('show');$('jsonLoadError').textContent='';}catch(error){fail(error);}finally{e.target.value='';}});
  function renderEmbedded() {
    try { render(JSON.parse($('embeddedGameData').textContent)); }
    catch(error) { fail(error); }
  }
  if(location.protocol==='file:')renderEmbedded();
  else fetch('game-data.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw new Error('game-data.json 읽기 실패');return r.json();}).then(render).catch(fail);
})();
