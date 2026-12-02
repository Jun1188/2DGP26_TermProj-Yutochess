/* Shared rules for play and forecast. Preview never consumes random numbers. */
(() => {
  'use strict';
  window.YutoCore = { create(D) {
    const C=D.boxing, R=D.rules, allRounds=D.run.acts.flatMap(a=>a.rounds.map(r=>({...r,act:a.act})));
    const rulesV2=R.scoring?.normalPerStep!=null, mapCacheV2=new Map();
    const stickById=Object.fromEntries(D.sticks.map(x=>[x.id,x]));
    const traitById=Object.fromEntries(D.deckTraits.map(x=>[x.id,x]));
    const pieceTraitById=Object.fromEntries(D.pieceTraits.map(x=>[x.id,x]));
    const roundSelection=D.run.roundSelection;
    let s;
    const copy=value=>structuredClone(value);
    const difficulty=()=>{
      const base={enemyHpScale:1,enemyAttackScale:1,targetScale:1,rewardScale:1,...(D.difficulty||{})};
      const cycle=s?.demoCycle||0,inf=D.demo?.infinite||{};
      if(cycle){base.targetScale*=(inf.targetX??1.5)**cycle;base.rewardScale*=(inf.rewardX??1.2)**cycle;
        base.enemyHpScale*=(inf.enemyX??1.25)**cycle;base.enemyAttackScale*=(inf.enemyX??1.25)**cycle;}
      return base;
    };
    const roundCondition=(index,st=s)=>roundSelection?.conditions[st.roundConditions?.[index]??0];
    function row(st=s){
      const base=allRounds[st.round];if(!base)return base;
      const condition=roundCondition(st.round,st),diff=difficulty();
      const targetX=(condition?.targetX??1)*diff.targetScale,rewardX=(condition?.rewardX??1)*diff.rewardScale;
      return targetX===1&&rewardX===1?base:{...base,
        target:Math.max(100,Math.round(base.target*targetX)),baseReward:Math.max(1,Math.round(base.baseReward*rewardX))};
    }
    const isGrid=(st=s)=>!rulesV2&&!!(D.gridBoard&&row(st)?.boardType==='grid');
    const board=(st=s)=>{
      const r=row(st);
      if(rulesV2&&D.mapsV2?.[r?.id])return boardV2(r.id);
      if(isGrid(st))return D.gridBoard;
      if(r?.boardVariant&&D.boardVariants?.[r.boardVariant])return D.boardVariants[r.boardVariant];
      return r?.type==='boss'?D.bigBoard:D.board;
    };
    const obstacles=(st=s)=>new Set(rulesV2?board(st).obstacles||[]:row(st)?.obstacles||[]);
    const lossNodes=(st=s)=>row(st)?.lossNodes||D.normalTiles.lossNodes;
    const moveRange=C.moveRange||{default:5,max:8};
    const moveLimit=piece=>piece?.moveLimit??moveRange.default;
    const item=(uid,st=s)=>st.collection.find(i=>i.uid===uid);
    const weight=(g,st=s)=>g.ids.reduce((n,id)=>n+st.pieces[id].weight,0);
    const boardPos=id=>board()?.nodes.find(n=>n.id===id)?.aliasOf||id;
    const samePos=(a,b)=>a!=null&&b!=null&&boardPos(a)===boardPos(b);
    const living=(st=s)=>st.groups.filter(g=>g.pos!=='END'&&g.ids.length);
    const name=g=>g.ids.map(id=>'ABCD'[id]).join('+');
    const carrier=(g,st=s)=>[...g.ids].sort((a,b)=>st.pieces[b].weight-st.pieces[a].weight||a-b)[0];
    const activeGroup=(st=s)=>living(st).find(g=>g.id===st.activeGroupId)||[...living(st)].sort((a,b)=>weight(b,st)-weight(a,st)||a.id-b.id)[0]||null;
    function setActive(gid){if(!s.rolled?.length&&['DRAW','REVEAL','SELECT'].includes(s.phase)&&living().some(g=>g.id===gid)){s.activeGroupId=gid;touched();}}
    const sumTrait=(key,st=s)=>st.deckTraits.reduce((n,t)=>n+(traitById[t.id][key]||0)*t.level,0);
    function frontProbability(uid,st=s) {
      if(uid==null)return 0.5;
      const stick=item(uid,st);
      const base=stickById[stick.type].pFlat??0.5;
      const upgradeDelta=D.stickUpgrade.levels.reduce((total,level)=>total+(level.level<=stick.level?(level.bonus.pFlatDelta??0):0),0);
      return Math.max(0,Math.min(1,base+upgradeDelta+sumTrait('pFlatDelta',st)));
    }
    const pieceFactor=(p,key)=>p.traits.reduce((n,id)=>n*(pieceTraitById[id]?.[key]||1),1);
    const currentPlan=(st=s)=>st.master?.plans[st.master.index]||null;
    const field=(st=s)=>D.roundTraits.find(t=>t.id===currentPlan(st)?.roundTraitId)||D.roundTraits[0];
    function stats(p,st=s) {
      return {maxHp:Math.max(1,Math.floor((p.baseHealth+p.weight*p.healthCoeff)*(p.healthScale??1)*p.healthFactor*pieceFactor(p,'healthX'))),
        attack:Math.max(1,Math.floor((p.baseAttack+p.weight*p.attackCoeff)*(p.attackScale??1)*p.attackFactor*pieceFactor(p,'attackX')*field(st).attackX))};
    }
    function sync(p,oldMax,st=s) {const max=stats(p,st).maxHp;p.hp=p.hp<=0?0:Math.min(max,Math.max(0,p.hp+max-oldMax));}
    function grow(p,amount,st=s,oldMax=stats(p,st).maxHp) {p.weight=Math.min(C.maxWeight,Math.max(0,p.weight+Math.floor(amount)));sync(p,oldMax,st);}
    function retune(p,changes,st=s) {const next={...p,...changes};sync(next,stats(p,st).maxHp,st);if(next.weight<=0&&next.role!=='monster')next.hp=0;if(Object.hasOwn(next,'dead')){next.dead=next.hp===0;if(next.dead)next.weight=0;}return next;}
    function rng(st) {st.rng=(Math.imul(st.rng,1664525)+1013904223)>>>0;return st.rng/4294967296;}
    function random() {return rng(s);}
    function shuffle(values) {const a=[...values];for(let i=a.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[a[i],a[j]]=[a[j],a[i]];}return a;}
    function log(message,st=s) {st.log.push({round:row(st)?.id||'menu',turn:st.turn,message});}
    function touched() {s.revision++;}
    function addItem(type) {const i={uid:++s.serial,type,level:0};s.collection.push(i);return i.uid;}
    const handSize=()=>Math.min(s.deck.length,s.trait?.id==='tightHand'?4:R.handSize);
    function drawTurn() {
      if(s.phase!=='DRAW')return;
      const before=s.hand.length;s.lastDraw=[];s.selected=[];
      while(s.hand.length<handSize()&&s.draw.length){const uid=s.draw.pop();s.hand.push(uid);s.lastDraw.push(uid);}
      s.phase='REVEAL';touched();log('드로우 '+s.lastDraw.length+'개 · 유지 손패 '+before+'개 · 손패 공개 대기.');
    }
    function revealHand() {if(s.phase!=='REVEAL')return;s.phase='SELECT';s.selected=[];touched();log('손패 '+s.hand.length+'개 공개 · 던질 윷 4개를 직접 고르세요.');}
    function interest(st=s) {return Math.min(D.economy.interestCap+sumTrait('interestCapPerLevel',st),Math.floor(st.coins/D.economy.interestPer));}
    function price(value) {return Math.max(1,value-sumTrait('discountPerLevel'));}
    function offerRisks() {
      const ids=s.round===0?['standard','safe','rush']:['standard','safe','shortcut','rush','fall','hunt','piggyback','feast','tightHand','allOrNothing'];
      const pool=D.riskChoices.filter(t=>ids.includes(t.id));
      let offers=shuffle(pool).slice(0,3);
      if(!offers.some(t=>t.risk===0))offers[0]=pool.find(t=>t.id==='standard');
      s.riskOffers=offers.map(t=>t.id);
    }
    const makeTemplate=id=>({id,level:0,baseWeight:C.pieceBaseWeight,baseHealth:C.pieceBaseHealth,baseAttack:C.pieceBaseAttack,
      healthCoeff:C.pieceHealthWeightCoeff,attackCoeff:C.pieceAttackWeightCoeff,moveSpeed:C.pieceMoveSpeed,moveLimit:moveRange.default,healthScale:1,attackScale:1,traits:[]});
    function reset(seed) {
      const startPieces=Math.max(1,Math.min(R.maxPieces??R.piecesPerPlayer??4,R.startingPieces??1));
      s={version:3,lastFeedback:[],lastEnemyTurns:[],seed:seed>>>0,rng:seed>>>0,serial:0,revision:0,round:0,phase:'MENU',handFlow:1,lastDraw:[],practice:false,activeGroupId:null,lastRoll:null,lastTurn:null,turn:0,startedAt:Date.now(),
        collection:[],deck:[],rolled:[],rollFaces:[],used:[],capacity:R.startingDeckMax,deckTraits:[],charms:[],hints_off:false,coins:D.economy.startCoins,
        templates:Array.from({length:startPieces},(_,id)=>makeTemplate(id)),
        master:null,pieces:[],groups:[],guards:[],hand:[],draw:[],selected:[],pending:null,riskOffers:[],trait:null,target:0,score:0,total:0,tosses:0,swaps:0,
        shop:[],removeOffers:[],rerolls:0,completedRounds:[],roundConditions:{},roundRerolls:roundSelection?.initialRerolls??0,roundRefillBought:false,reward:null,log:[],record:{maxGain:0,maxWeight:0,maxAttack:0,maxHp:0,maxHit:0,maxN:0,maxM:0,maxX:1,bosses:0}};
      log('윷토체스 · 업고, 곱하고, 돌파한다. 시작 덱을 선택하세요.');
    }
    function chooseDeck(id,selectRounds=false) {
      if(s.phase!=='MENU')return;
      const d=D.starterDecks.find(d=>d.id===id);if(!d)return;
      s.starter=id;s.coins=d.coins;s.collection=[];s.deck=[];
      for(const [type,count] of Object.entries(d.sticks))for(let i=0;i<count;i++)s.deck.push(addItem(type));
      s.deckTraits=[{id:d.trait,level:1}];s.selectRounds=selectRounds&&!!roundSelection;
      s.target=row().target;s.phase=s.selectRounds?'ROUND':'TRAIT';if(!s.selectRounds)offerRisks();touched();log(d.name+' · '+traitById[d.trait].name+' 카드로 시작.');
    }
    function roundCards(roundIndex=s.round){
      const current=allRounds[roundIndex];
      if(!current||!roundSelection)return [];
      const act=current.act,completed=s.completedRounds??[];
      const contenders=allRounds.map((base,index)=>({base,index})).filter(({base})=>base.act===act);
      const openBoss=contenders.filter(({base})=>base.type!=='boss').every(({index})=>completed.includes(index));
      const diff=difficulty();
      return contenders.map(({base,index})=>{
        const condition=roundCondition(index);
        const done=completed.includes(index);
        const unlock=base.id!=='1-1'&&!completed.includes(0)?'1-1 완료 후 열림':
          base.type==='boss'&&!openBoss?'일반·정예 완료 후 열림':'';
        return {index,id:base.id,type:base.type,condition:condition.name,target:Math.max(100,Math.round(base.target*condition.targetX*diff.targetScale)),
          reward:Math.max(1,Math.round(base.baseReward*condition.rewardX*diff.rewardScale)),done,unlock,available:!done&&!unlock};
      });
    }
    function resetRoundSelection(){
      if(s.phase!=='ROUND'||!s.selectRounds||!roundSelection||!allRounds.length)return false;
      if(roundCards().some(card=>card.available))return false;
      const completed=s.completedRounds??[];
      if(allRounds.every((_,index)=>completed.includes(index))){
        if(!allRounds[s.round]){
          s.round=allRounds.length-1;
          s.target=row().target;
        }
        s.phase='WIN';touched();return true;
      }
      for(let index=0;index<allRounds.length;index++){
        if(completed.includes(index))continue;
        const card=roundCards(index).find(card=>card.index===index&&card.available);
        if(!card)continue;
        s.round=index;s.target=card.target;touched();return true;
      }
      return false;
    }
    function chooseRound(index){
      if(s.phase!=='ROUND'||!roundCards().some(card=>card.index===index&&card.available))return false;
      s.round=index;s.target=row().target;s.phase='TRAIT';offerRisks();touched();return true;
    }
    function rerollRound(index){
      if(s.phase!=='ROUND'||s.roundRerolls<=0||!roundCards().some(card=>card.index===index&&!card.done))return false;
      const current=s.roundConditions[index]??0,count=roundSelection.conditions.length;
      s.roundConditions[index]=(current+1+Math.floor(random()*(count-1)))%count;
      s.roundRerolls--;touched();return true;
    }
    const roundRefillCost=()=>roundSelection?price(roundSelection.refillCost):null;
    function buyRoundRefill(){
      const cost=roundRefillCost();
      if(s.phase!=='SHOP'||!s.selectRounds||s.roundRefillBought||s.coins<cost)return false;
      s.coins-=cost;s.roundRerolls++;s.roundRefillBought=true;log('라운드 초기화권 +1 · '+cost+'냥');touched();return true;
    }
    function chooseRisk(id) {
      if(s.phase!=='TRAIT'||!s.riskOffers.includes(id))return;
      s.trait=D.riskChoices.find(t=>t.id===id);s.target=Math.round(row().target*s.trait.targetX);s.phase='PREP';touched();
      log(s.trait.name+' 선택 · 목표 '+s.target+' · 보스 HP/공격 위험도 '+risk(s));
    }
    const risk=st=>row(st).baseRisk+(rulesV2?0:st.trait?.risk||0);
    function bossPlacements(st=s) {
      if(rulesV2&&D.mapsV2?.[row(st).id])return board(st).units;
      const placements=[
        ...row(st).bosses.map((boss,index)=>({...boss,source:'bosses',sourceIndex:index})),
        ...(row(st).monsters||[]).map((monster,index)=>({...monster,role:'monster',source:'monsters',sourceIndex:index}))
      ],count=st.round===0?0:Math.min(row(st).extraBossPosts.length,(row(st).extraBosses||0)+(st.trait?.extraBosses||0));
      for(let i=0;i<count;i++){
        const post=row(st).extraBossPosts[i];
        if(!placements.some(u=>u.post===post))placements.push({role:'extra',id:row(st).extraBossKinds[i%row(st).extraBossKinds.length],post,source:'extraBossPosts',sourceIndex:i});
      }
      return placements;
    }
    function bossUnits(st=s) {
      const diff=difficulty();
      return bossPlacements(st).map((placement,index)=>{
        const b=D.guardians.find(b=>b.id===placement.id),r=risk(st),healthScale=(1+r*C.riskHealthStep)*(st.trait?.bossGimmick==='calm'?0.9:1),attackScale=(1+r*C.riskAttackStep)*(st.trait?.bossGimmick==='calm'?0.9:1);
        const g={id:'boss-'+index,kind:b.id,role:placement.role,unitClass:b.kind,gimmick:b.gimmick,pickGimmick:st.trait?.bossGimmick||'none',name:b.name,pos:placement.post,
          weight:Math.round(b.weight*row(st).bossScale),baseHealth:C.bossBaseHealth,baseAttack:C.bossBaseAttack,
          healthCoeff:C.bossHealthWeightCoeff,attackCoeff:C.bossAttackWeightCoeff,healthScale:1,attackScale:1,
          baseHealthFactor:b.healthX*healthScale,baseAttackFactor:b.attackX*attackScale,healthFactor:1,attackFactor:1,traits:[],hp:1,
          visionRange:R.guardianCombat.visionRange,targetPieceId:null,history:[],lastRoll:null};
        if(b.kind==='monster'){
          const mScale=Math.max(0,(row(st).bossScale||1)-1);
          Object.assign(g,{baseHealth:b.baseHealth,baseAttack:b.baseAttack,healthCoeff:0,attackCoeff:0,
            baseHealthFactor:1+mScale*0.55,baseAttackFactor:1+mScale*0.45,visionRange:b.visionRange});
        }
        g.healthFactor=g.baseHealthFactor*diff.enemyHpScale;
        g.attackFactor=g.baseAttackFactor*diff.enemyAttackScale;
        g.hp=stats(g).maxHp;return g;
      });
    }
    function setDifficulty(patch={}) {
      D.difficulty=difficulty();
      for(const key of ['enemyHpScale','enemyAttackScale','targetScale','rewardScale']){
        if(patch[key]!=null&&Number.isFinite(Number(patch[key]))){
          D.difficulty[key]=Math.round(Math.min(3,Math.max(0.5,Number(patch[key])))*100)/100;
        }
      }
      const diff=D.difficulty;
      for(const g of s.guards||[]){
        const oldMax=stats(g).maxHp;
        g.baseHealthFactor??=g.healthFactor;
        g.baseAttackFactor??=g.attackFactor;
        g.healthFactor=g.baseHealthFactor*diff.enemyHpScale;
        g.attackFactor=g.baseAttackFactor*diff.enemyAttackScale;
        sync(g,oldMax);
      }
      if(row())s.target=Math.max(100,Math.round(row().target*(s.trait?.targetX??1)));
      touched();
      return {...D.difficulty};
    }
    function startRound() {
      if(s.phase!=='PREP')return;
      if(s.deck.length<R.minDeckSize||s.deck.length>s.capacity){log('출전 윷은 '+R.minDeckSize+'~'+s.capacity+'개여야 합니다.');return;}
      s.phase='DRAW';s.lowScoreWarned=false;s.lastDraw=[];s.rolled=[];s.rollFaces=[];s.used=[];s.rollBatch=null;s.activeGroupId=0;s.lastRoll=null;s.lastTurn=null;s.lastEnemyTurns=[];s.lastFeedback=[];s.turn=0;s.score=0;s.reward=null;s.pending=null;s.selected=[];
      const delta=s.deckTraits.reduce((n,t)=>n+(traitById[t.id].tossDelta||0),0);
      s.tosses=Math.max(1,(row().turnLimit??R.tossesPerRound)+delta+(s.charms.includes('lucky')?1:0)-(s.trait.id==='lastStand'?3:0));
      s.swaps=s.trait.id==='lastStand'?0:R.swapsPerRound;s.hand=[];s.draw=shuffle(s.deck);
      const opening=D.onboarding.opening;
      if(opening&&s.round===0&&!s.practice){
        const joker=[...s.draw].reverse().find(uid=>item(uid).type==='joker');
        if(opening.markedAfterOpening)s.draw.sort((a,b)=>Number(!!stickById[item(b).type].marked)-Number(!!stickById[item(a).type].marked));
        if(opening.firstHandJoker&&joker!=null){
          s.draw.splice(s.draw.indexOf(joker),1);
          s.draw.push(joker);
        }
      }
      s.pieces=s.templates.map(t=>{const p={...copy(t),weight:t.baseWeight+sumTrait('initialWeight'),healthFactor:1,attackFactor:1,hp:1,dead:false,settled:false,effects:[],moveBonus:0};p.hp=stats(p).maxHp;return p;});
      // Reserve groups are drawn at start 0; null prevents a returning piece from carrying untravelled reserves into the finish.
      s.groups=s.pieces.map(p=>({id:p.id,ids:[p.id],pos:null,route:'outer',history:[]}));s.guards=bossUnits();s.master=makeMaster();
      if(rulesV2){s.locked=[];s.rethrowsLeft=0;s.rethrowsUsed=0;s.lastHand=null;s.masterNext=null;
        s.master={index:0,cycle:D.gameMaster.cycleTurns,plans:[{tiles:copy(board().specials||[]),roundTraitId:'calm'}]};}
      touched();log(row().id+' 출전 · 수문장 2체 + 일반 보스 '+(s.guards.length-2)+'체 · 사용한 윷은 매 턴 덱으로 돌아가 셔플.');updateRecord(s);
    }
    function upgradeBonus(i) {return D.stickUpgrade.levels.filter(l=>l.level<=i.level).reduce((v,l)=>({n:v.n+(l.bonus.chips||0),m:v.m+(l.bonus.addMult||0),x:v.x*(l.bonus.xMult||1)}),{n:0,m:0,x:1});}
    function comboTable() {
      return D.coinRules.poker.filter(row=>!D.coinRules.matchCountOnly||['four','three','pair'].includes(row.id))
        .map(row=>({...row,chips:row.n,mult:row.m}));
    }
    function toggleHints() {s.hints_off=!s.hints_off;touched();}
    function poker(items,st=s,partial=false) {
      if(!items.length||items.length>4||(!partial&&items.length!==4))return null;
      const rules=D.coinRules,ranks=items.map(uid=>stickById[item(uid,st).type].rank);
      let best=rules.poker.length,jokerRanks=[];
      function rankHand(index,chosen) {
        if(index<ranks.length){
          const rank=ranks[index];
          if(rank!==null)rankHand(index+1,[...chosen,rank]);
          else for(let r=rules.rankMin;r<=rules.rankMax;r++)rankHand(index+1,[...chosen,r]);
          return;
        }
        const sorted=[...chosen].sort((a,b)=>a-b);
        const counts=[...new Set(sorted)].map(rank=>sorted.filter(v=>v===rank).length).sort((a,b)=>b-a);
        const id=counts[0]===4?'four':counts[0]===3?'three':counts[1]===2&&!rules.matchCountOnly?'twoPair':
          counts[0]===2?'pair':sorted.length===4&&!rules.matchCountOnly&&sorted[3]-sorted[0]===3?'straight':null;
        const priority=rules.poker.findIndex(row=>row.id===id);
        if(priority>=0&&priority<best){
          best=priority;
          jokerRanks=chosen.filter((_,slot)=>ranks[slot]===null);
        }
      }
      rankHand(0,[]);
      return rules.poker[best]?{...rules.poker[best],jokerRanks}:null;
    }
    function handSynergy(st=s) {
      const chosen=[...(st.rolled||[]),...(st.selected||[])],unselected=st.hand.filter(uid=>!st.selected.includes(uid));
      const rankOf=uid=>stickById[item(uid,st).type].rank;
      const counts=new Map();let jokers=0;
      for(const uid of chosen){const r=rankOf(uid);if(r===null)jokers++;else counts.set(r,(counts.get(r)||0)+1);}
      const bestCount=counts.size?Math.max(...counts.values()):0;
      const matchCount=chosen.length?Math.min(4,bestCount+jokers):0;
      const combo=poker(chosen,st,true);
      const comboTier={four:4,straight:3,three:3,twoPair:2,pair:2};
      const tier=combo?comboTier[combo.id]:chosen.length?1:0;
      let leadRanks=[];
      if(bestCount>0)leadRanks=[...counts.entries()].filter(([,c])=>c===bestCount).map(([r])=>r);
      else if(jokers>0){
        const handCounts=new Map();
        for(const uid of unselected){const r=rankOf(uid);if(r!==null)handCounts.set(r,(handCounts.get(r)||0)+1);}
        const top=handCounts.size?Math.max(...handCounts.values()):0;
        leadRanks=[...handCounts.entries()].filter(([,c])=>c===top).map(([r])=>r);
      }
      const matchedUids=new Set();
      if(['straight','twoPair'].includes(combo?.id)){
        for(const uid of st.selected)matchedUids.add(uid);
      }else if(matchCount>=2){
        for(const uid of st.selected){const r=rankOf(uid);if(r===null||leadRanks.includes(r))matchedUids.add(uid);}
      }
      const recommended=new Map();
      if(chosen.length>=1&&chosen.length<R.sticksPerToss){
        for(const uid of unselected){
          const r=rankOf(uid);
          const immediate=poker([...chosen,uid],st,true),next=comboTier[immediate?.id]||1;
          if(r===null){
            recommended.set(uid,{kind:'joker',next,label:'조커·'+immediate.name+'!'});
          }else if(leadRanks.includes(r)){
            recommended.set(uid,{kind:'match',rank:r,next,label:r+' '+immediate.name});
          }
        }
      }
      let openingHint=null;
      if(!chosen.length&&st.hand.length){
        const hCounts=new Map();let hJokers=0;
        for(const uid of st.hand){const r=rankOf(uid);if(r===null)hJokers++;else hCounts.set(r,(hCounts.get(r)||0)+1);}
        let topRank=null,topC=0;
        for(const [r,c] of hCounts.entries())if(c>topC||(c===topC&&r>topRank)){topRank=r;topC=c;}
        if(topRank!==null&&topC+hJokers>=2){
          const uids=new Set(st.hand.filter(uid=>rankOf(uid)===topRank||(topC<2&&rankOf(uid)===null)));
          const candidate=poker([...uids].slice(0,R.sticksPerToss),st,true);
          openingHint={rank:topRank,count:Math.min(4,topC+hJokers),uids,name:candidate.name};
        }
      }
      // Rank each reachable four-stick loadout with the same Joker substitutions as scoring.
      const capacity=R.sticksPerToss,priority=id=>D.coinRules.poker.findIndex(row=>row.id===id);
      const bestByUid=new Map();
      let bestOpen=null;
      function consider(extra,start) {
        if(chosen.length+extra.length===capacity){
          const candidate=poker([...chosen,...extra],st);
          if(!candidate)return;
          const index=priority(candidate.id);
          if(!bestOpen||index<bestOpen.index)bestOpen={candidate,index,extra};
          for(const uid of extra){
            if(!bestByUid.has(uid)||index<bestByUid.get(uid).index)bestByUid.set(uid,{candidate,index});
          }
          return;
        }
        for(let i=start;i<=unselected.length-(capacity-chosen.length-extra.length);i++)
          consider([...extra,unselected[i]],i+1);
      }
      if(!D.coinRules.matchCountOnly&&chosen.length<capacity)consider([],0);
      if(chosen.length){
        for(const [uid,{candidate,index}] of bestByUid){
          if(['straight','twoPair'].includes(candidate.id)&&(!combo||index<priority(combo.id)))
            recommended.set(uid,{kind:'reach',next:comboTier[candidate.id],label:'→ '+candidate.name});
        }
      }else if(bestOpen&&['straight','twoPair'].includes(bestOpen.candidate.id)){
        openingHint={name:bestOpen.candidate.name,count:capacity,uids:new Set(bestOpen.extra)};
      }
      const hasMarked=chosen.some(uid=>stickById[item(uid,st).type].marked);
      if(st.hints_off){recommended.clear();openingHint=null;}
      return {chosen,total:chosen.length,matchCount,tier,leadRanks,matchedUids,recommended,openingHint,combo,hasMarked};
    }
    function calculate(pending,st=s,p=null,size=1,finishCount=0) {
      if(rulesV2)return scoreV2(pending,st,size,finishCount?'END':null,Math.abs(pending.hand.move),null,null);
      let n=pending.hand.chips+finishCount*(R.finishChipsPerPiece+(st.charms.includes('tortoise')?100:0))*(st.trait?.id==='rush'?2:1);
      let m=pending.hand.mult+sumTrait('addMultPerLevel',st),x=1;
      const lines=[pending.hand.name+' · 시작 '+n+'칩 / '+m+'배수'], bonus=poker(pending.items,st);
      if(bonus){n+=bonus.n;m+=bonus.m;x*=bonus.x;lines.push((bonus.label||bonus.name)+' · +'+bonus.n+'칩 / +'+bonus.m+'배수 / ×'+bonus.x);}
      pending.items.forEach(uid=>{
        const i=item(uid,st),b=stickById[i.type],up=upgradeBonus(i);
        n+=up.n;m+=up.m;x*=up.x;
        if(up.n||up.m||up.x!==1)lines.push(b.name+' 강화 · +'+up.n+'칩 / +'+up.m+'배수 / ×'+up.x);
      });
      if(pending.hand.id==='backdo')m+=4;
      if(st.charms.includes('magpie')&&pending.hand.id==='gae')m+=3;
      if(st.trait?.id==='feast')m+=2;
      if(st.trait?.id==='backdoFest'&&pending.hand.id==='backdo')n*=5;
      if(st.trait?.id==='allOrNothing'){if(['gae','geol'].includes(pending.hand.id))n=0;else if(pending.hand.id!=='backdo')x*=2;}
      x*=1+sumTrait('growthPerLevel',st);
      if(R.extraTossOn.includes(pending.hand.id))x*=1+sumTrait('bigHandXPerLevel',st);
      const support=R.scoring.stackSupportBonus+sumTrait('supportPerLevel',st)+(st.trait?.id==='piggyback'?0.25:0);
      const stackX=1+support*(size-1);x*=stackX*(p?pieceFactor(p,'growthX'):1);
      return {n,m,x,stackX,poker:bonus,gain:Math.min(C.maxWeight,Math.floor(n*m*x)),lines};
    }
    function handFor(items,faces,st=s) {
      const flats=faces.filter(f=>f==='flat').length,uid=items[faces.indexOf('flat')];
      const back=flats===1&&uid!=null&&stickById[item(uid,st).type].marked;
      return D.hands.find(h=>back?h.id==='backdo':h.flats===flats&&!h.markedOnly);
    }
    function* faceBranches(items,fixedFaces,st,bonus=0) {
      // v2 숫자 족보 보너스는 Python과 같이 각 윷의 앞면 확률에 더한다.
      const chances=items.slice(fixedFaces.length).map(uid=>uid==null?0.5:Math.max(0,Math.min(1,frontProbability(uid,st)+bonus)));
      for(let mask=0;mask<(1<<chances.length);mask++){
        const faces=[...fixedFaces];
        let p=1;
        chances.forEach((chance,i)=>{
          const flat=!!(mask&(1<<i));
          faces.push(flat?'flat':'back');
          p*=flat?chance:1-chance;
        });
        if(p>0)yield {faces,p};
      }
    }
    function conditionalOutcomes(st=s) {
      if(rulesV2)return probabilitiesV2(st);
      const probabilities=Object.fromEntries(D.hands.map(h=>[h.id,0]));
      if(st.pending?.hand){
        probabilities[st.pending.hand.id]=1;
        return {probabilities,assumed:0};
      }
      const slots=[...st.rolled,...st.selected],assumed=R.sticksPerToss-slots.length;
      slots.push(...Array(assumed).fill(null));
      for(const {faces,p} of faceBranches(slots,st.rollFaces,st))probabilities[handFor(slots,faces,st).id]+=p;
      return {probabilities,assumed};
    }
    function displayDistribution(items=null,st=s) {
      if(rulesV2&&items!==null){const p=probabilitiesV2({...st,phase:'SELECT',pending:null,rolled:[],selected:items}).probabilities;
        return Object.fromEntries(['do','gae','geol','yut','mo'].map(id=>[id,p[id]+(id==='do'?p.backdo||0:0)]));}
      const probabilities=items===null?conditionalOutcomes(st).probabilities:Object.fromEntries(D.hands.map(h=>[h.id,0]));
      if(items!==null)for(const {faces,p} of faceBranches(items,[],st))probabilities[handFor(items,faces,st).id]+=p;
      return Object.fromEntries(['do','gae','geol','yut','mo'].map(id=>[id,probabilities[id]+(id==='do'?probabilities.backdo||0:0)]));
    }
    function outcomes(items,st=s) {
      const rows=Object.fromEntries(D.hands.map(h=>[h.id,{hand:h,p:0,gain:0,min:Infinity,max:0}]));
      let min=Infinity,max=0,ev=0;
      const bonus=rulesV2?(poker(items.filter(uid=>uid!=null),st,true)?.probBonus||0):0;
      for(const {faces,p:prob} of faceBranches(items,[],st,bonus)){
        const hand=handFor(items,faces,st),value=calculate({items,faces,hand},st).gain,v=rows[hand.id];
        v.p+=prob;v.gain+=prob*value;v.min=Math.min(v.min,value);v.max=Math.max(v.max,value);min=Math.min(min,value);max=Math.max(max,value);ev+=prob*value;
      }
      return {rows:Object.values(rows),min,max,ev};
    }
    function scorePreview(handId=null,st=s) {
      if(rulesV2){
        const items=st.pending?.items||(st.phase==='RETHROW'?st.rolled:st.selected),combo=poker(items,st,true);
        const hand=st.pending?.hand||(st.phase==='RETHROW'?handFor(items,st.rollFaces,st):D.hands.find(h=>h.id===(handId||'geol')));
        const pending=st.pending||{items,hand,oneShot:!(st.rethrowsUsed>0),streak:st.lastHand===hand.id};
        const value=st.phase==='DRAW'?{...scoreV2(pending,st),n:0,gain:0,cell_value:0,yut_mult:1,hands:[]}:scoreV2(pending,st,activeGroup(st)?.ids.length||1,null,Math.abs(hand.move));
        return {...value,hand,items,combo,prob_bonus:combo?.probBonus||0,totalN:value.cell_value,totalM:value.yut_mult,totalX:1,effectiveMult:value.yut_mult,
          baseChips:value.cell_value,comboChips:0,upChips:0,baseMult:value.yut_mult,comboMult:0,extraMult:0,comboX:1,fireLevel:0,tier:1,targetRatio:value.gain/Math.max(1,st.target-st.score)};
      }
      const hand=D.hands.find(h=>h.id===(handId||st.pending?.hand?.id||'geol'))||D.hands.find(h=>h.id==='geol')||D.hands[0];
      const syn=handSynergy(st);
      const items=st.pending?st.pending.items:syn.chosen;
      const combo=items.length===4?poker(items,st):syn.combo;
      const g=activeGroup(st),p=g?st.pieces[carrier(g,st)]:null,size=g?g.ids.length:1;
      const baseChips=hand.chips,comboChips=combo?.n||0;
      let upChips=0,upMult=0,upX=1;
      for(const uid of items){const up=upgradeBonus(item(uid,st));upChips+=up.n;upMult+=up.m;upX*=up.x;}
      let totalN=baseChips+comboChips+upChips;
      if(st.trait?.id==='backdoFest'&&hand.id==='backdo')totalN*=5;
      if(st.trait?.id==='allOrNothing'&&['gae','geol'].includes(hand.id))totalN=0;
      const baseMult=hand.mult,comboMult=combo?.m||0;
      let extraMult=sumTrait('addMultPerLevel',st)+upMult;
      if(hand.id==='backdo')extraMult+=4;
      if(st.charms.includes('magpie')&&hand.id==='gae')extraMult+=3;
      if(st.trait?.id==='feast')extraMult+=2;
      const totalM=baseMult+comboMult+extraMult;
      const comboX=combo?.x||1;
      let totalX=comboX*upX*(1+sumTrait('growthPerLevel',st));
      if(st.trait?.id==='allOrNothing'&&!['gae','geol','backdo'].includes(hand.id))totalX*=2;
      if(R.extraTossOn.includes(hand.id))totalX*=1+sumTrait('bigHandXPerLevel',st);
      const support=R.scoring.stackSupportBonus+sumTrait('supportPerLevel',st)+(st.trait?.id==='piggyback'?0.25:0);
      totalX*=(1+support*(size-1))*(p?pieceFactor(p,'growthX'):1);
      const gain=Math.min(C.maxWeight,Math.floor(totalN*totalM*totalX));
      const remain=Math.max(1,(st.target||1)-(st.score||0));
      const targetRatio=st.target>0?gain/remain:0;
      const tier=items.length===4?(combo?.id==='four'?4:combo?.id==='three'?3:combo?2:1):syn.tier;
      let fireLevel=0;
      if(tier>=4||targetRatio>=1||gain>=800)fireLevel=3;
      else if(tier>=3||targetRatio>=0.55||totalX>=1.25)fireLevel=2;
      else if(tier>=2||targetRatio>=0.25||gain>=180)fireLevel=1;
      return {hand,combo,items,baseChips,comboChips,upChips,totalN,baseMult,comboMult,extraMult,totalM,comboX,totalX,
        effectiveMult:Math.round(totalM*totalX*100)/100,gain,targetRatio,fireLevel,tier};
    }
    function select(uid) {if(s.phase!=='SELECT')return;if(s.selected.includes(uid))s.selected=s.selected.filter(v=>v!==uid);else if(s.hand.includes(uid)&&s.selected.length+s.rolled.length<R.sticksPerToss)s.selected.push(uid);touched();}
    function swap() {
      if(s.phase!=='SELECT'||s.swaps<=0||!s.selected.length||s.rolled.length)return;
      const out=[...s.selected];s.hand=s.hand.filter(uid=>!out.includes(uid));s.draw=shuffle([...s.draw,...out]);s.selected=[];s.swaps--;s.lastDraw=[];s.phase='DRAW';touched();log(out.length+'개 교체 반환·셔플 · 교체 드로우 대기.');
    }
    function toss(forced='') {
      if(rulesV2)return tossV2(forced);
      if(s.phase!=='SELECT'||!s.selected.length||s.tosses<=0)return false;
      const items=s.hand.filter(uid=>s.selected.includes(uid));
      if(items.length+s.rolled.length>R.sticksPerToss)return false;
      if(forced&&(s.rolled.length||items.length!==R.sticksPerToss)){log('고정 투척은 네 코인을 함께 선택하세요.');return false;}
      const order=items.map((_,i)=>i).sort((a,b)=>Number(!!stickById[item(items[a]).type].marked)-Number(!!stickById[item(items[b]).type].marked));
      if(forced==='backdo'&&!items.some(uid=>stickById[item(uid).type].marked)){log('빽도 고정에는 표시 코인이 필요합니다.');return false;}
      const faces=items.map(uid=>random()<frontProbability(uid)?'flat':'back');
      if(forced){
        faces.fill('back');
        if(forced==='backdo')faces[order.at(-1)]='flat';
        else order.slice(0,D.hands.find(h=>h.id===forced).flats).forEach(i=>faces[i]='flat');
      }
      s.hand=s.hand.filter(uid=>!items.includes(uid));
      s.rolled.push(...items);s.rollFaces.push(...faces);s.used.push(...items);
      s.selected=[];s.lastDraw=[];s.rollBatch={items,faces};touched();
      if(s.rolled.length<R.sticksPerToss)return true;
      const allItems=[...s.rolled],allFaces=[...s.rollFaces],hand=handFor(allItems,allFaces);
      s.turn++;s.tosses--;s.lastFeedback=[];s.lastEnemyTurns=[];
      s.pending={items:allItems,faces:allFaces,hand,route:null};
      s.lastRoll={turn:s.turn,hand:hand.id,items:allItems,faces:allFaces};
      const fall=s.trait.id==='fall'&&random()<0.1;
      if(!fall&&R.extraTossOn.includes(hand.id))s.tosses++;
      const active=activeGroup(),canBack=g=>g?.pos!=null&&g.history.length>0;
      const fallback=hand.move<0&&!canBack(active)?[...living()].filter(canBack).sort((a,b)=>weight(b)-weight(a)||a.id-b.id)[0]:null;
      s.activeGroupId=(fallback||active)?.id??null;
      if(fall||hand.move<0&&!canBack(activeGroup()))s.lastRoll.skipped=fall?'낙 · 투척 무효':'돌아갈 말 없음';
      s.phase='MOVE';
      return true;
    }
    function routeOptions(g,st=s) {
      if(!g||!st.pending)return [];
      const hand=st.pending.hand;
      if(hand.move<0)return [{id:'back',name:'빽도',path:g.history.length?[g.history.at(-1)]:[]}];
      const piece=st.pieces[carrier(g,st)];
      const limit=Math.min(moveLimit(piece),Math.max(1,hand.move+piece.moveSpeed-1+(piece.moveBonus||0)+field(st).speedBonus));
      const paths=mapPaths(g.pos??'0',st,new Set(),limit,true);
      return paths.slice(1).map(path=>({
        id:path.at(-1),name:path.at(-1)==='G'?'완주 관문':'도착 '+path.at(-1),
        path:path.slice(1).map(pos=>({pos,route:g.route}))
      }));
    }
    function plan(g,st=s) {
      const options=routeOptions(g,st);
      const chosen=options.find(o=>o.id===st.pending.route);
      return (chosen||options.at(-1))?.path||[];
    }
    function movementForecast(g=activeGroup()) {
      if(!g||!['SELECT','MOVE'].includes(s.phase))return [];
      const hands=s.pending?[s.pending.hand]:D.hands;
      return hands.flatMap(hand=>{
        const canBack=unit=>unit.pos!=null&&unit.history.length>0;
        const mover=hand.move<0&&!canBack(g)?[...living()].filter(canBack).sort((a,b)=>weight(b)-weight(a)||a.id-b.id)[0]:g;
        if(!mover)return [{hand,route:g.route,path:[],arrival:g.pos,origin:g.pos,groupId:g.id,groupName:name(g),skipped:true}];
        const mock={...s,pending:{hand,route:null}};
        return routeOptions(mover,mock).map(option=>{
          const path=option.path;
          return {hand,route:option.id,routeName:option.name,path,arrival:path.length?path.at(-1).pos:mover.pos,origin:mover.pos,groupId:mover.id,groupName:name(mover),skipped:false};
        });
      });
    }
    function updateRecord(st) {for(const p of st.pieces){const a=stats(p,st);st.record.maxWeight=Math.max(st.record.maxWeight,p.weight);st.record.maxHp=Math.max(st.record.maxHp,a.maxHp);st.record.maxAttack=Math.max(st.record.maxAttack,a.attack);}}
    function applyDamage(g,damage,st) {
      let remaining=damage;
      // Support bodies share the hit; only actual HP reaches zero, not score weight.
      const ids=[...g.ids].sort((a,b)=>st.pieces[a].weight-st.pieces[b].weight||a-b);
      for(const id of ids){const p=st.pieces[id],hit=Math.min(p.hp,remaining);p.hp-=hit;remaining-=hit;if(p.hp===0){p.dead=true;p.weight=0;log('말 '+'ABCD'[id]+' 사망 · 이번 라운드 미정산 weight 소멸.',st);}if(remaining<=0)break;}
      g.ids=g.ids.filter(id=>!st.pieces[id].dead);st.groups=st.groups.filter(g=>g.ids.length);return g.ids.length>0;
    }
    function makeMaster() {
      const blocked=obstacles();
      const candidates=board().nodes.filter(n=>!n.aliasOf&&!blocked.has(n.id)&&!['0','J','C','G','END','e1'].includes(n.id)).map(n=>n.id);
      const plans=[];
      for(let i=0;i<D.gameMaster.planCount;i++){
        const tiles=copy(row().tilePlacements||[]),count=row().tileCount-tiles.length;
        if(count>0){
          const positions=shuffle(candidates.filter(pos=>!tiles.some(tile=>tile.pos===pos))).slice(0,count);
          for(const pos of positions)tiles.push({pos,type:row().tileKinds[Math.floor(random()*row().tileKinds.length)]});
        }
        const pool=D.roundTraits.filter(t=>row().fieldTraits.includes(t.id));
        const roundTraitId=s.round===0?'calm':pool[Math.floor(random()*pool.length)].id;
        plans.push({tiles,roundTraitId});
      }
      const config=D.gameMaster.director,enabled=!!(config&&window.YutoSearch&&s.selectRounds&&!s.practice);
      return {index:0,cycle:D.gameMaster.cycleTurns,plans,
        ...(enabled?{director:{budget:config.budget,beat:0}}:{})};
    }
    function removeDepleted(st) {
      for(const p of st.pieces)if(!p.dead&&!p.settled&&(p.hp<=0||p.weight<=0)){p.hp=0;p.weight=0;p.dead=true;log('말 '+'ABCD'[p.id]+' 사망 · 미정산 weight 소멸.',st);}
      for(const g of st.groups)g.ids=g.ids.filter(id=>!st.pieces[id].dead);
      st.groups=st.groups.filter(g=>g.ids.length);
    }
    function feedback(st,source,delta,label,metric='live') {st.lastFeedback??=[];st.lastFeedback.push({source,delta,label,metric});}
    function normalTile(pos,st=s) {
      if(pos==null||['0','J','C','G','END'].includes(pos)||currentPlan(st)?.tiles.some(t=>samePos(t.pos,pos))||st.guards.some(b=>b.hp>0&&samePos(b.pos,pos)))return null;
      return {weight:lossNodes(st).includes(pos)?D.normalTiles.loss:D.normalTiles.gain};
    }
    function applyTile(g,st,events) {
      const tile=currentPlan(st)?.tiles.find(t=>samePos(t.pos,g.pos));if(!g.ids.length)return;
      if(!tile){
        const effect=normalTile(g.pos,st);if(!effect)return;
        const p=st.pieces[carrier(g,st)],before=p.weight;grow(p,effect.weight,st);removeDepleted(st);
        feedback(st,'일반 칸',p.weight-before,'말 '+'ABCD'[p.id]+' · '+g.pos+'번');
        events.push({type:'score',title:'일반 칸 '+(effect.weight>=0?'+':'')+effect.weight,message:'말 '+'ABCD'[p.id]+' 보유점수 '+before+' → '+p.weight});return;
      }
      const effect=D.specialTiles.find(t=>t.id===tile.type),p=st.pieces[carrier(g,st)];
      const before=p.weight,hpBefore=p.hp,speedBefore=p.moveBonus||0;
      if(effect.weight)grow(p,effect.weight,st);
      if(effect.heal)p.hp=Math.min(stats(p,st).maxHp,p.hp+effect.heal);
      if(effect.damage)p.hp=Math.max(0,p.hp-effect.damage);
      if(effect.speed)p.moveBonus=Math.min(3,(p.moveBonus||0)+effect.speed);
      events.push({type:'master',title:'특수칸 · '+effect.name,message:effect.effect});log('마스터 특수칸 '+effect.name+' → 말 '+'ABCD'[p.id]+' · '+effect.effect,st);removeDepleted(st);feedback(st,'특수칸',p.weight-before,effect.name);st.lastFeedback.at(-1).detail=effect.effect;
      Object.assign(st.lastFeedback.at(-1),{positive:p.weight>before||p.hp>hpBefore||(p.moveBonus||0)>speedBefore,
        hpBefore,hpAfter:p.hp,maxHp:stats(p,st).maxHp});
    }
    function directRound(st, config) {
      const master=st.master,director=master.director,beat=config.beats[director.beat],groups=living(st);
      const deployed=groups.filter(group=>group.pos!=null&&group.pos!=='0');
      if(!beat||!deployed.length)return null;
      const units=deployed.flatMap(group=>group.ids.map(id=>st.pieces[id]));
      const maxHp=units.reduce((n,p)=>n+stats(p,st).maxHp,0);
      const health=units.reduce((n,p)=>n+p.hp,0)/maxHp;
      const expected=Math.min(1,(st.turn+1)/Math.max(1,st.turn+st.tosses));
      const pace=Math.min(1.35,(st.score+.32*groups.reduce((n,g)=>n+weight(g,st),0))/Math.max(1,st.target));
      const monsters=st.guards.filter(guard=>guard.role==='monster'&&guard.hp>0);
      const pressure=Math.min(1,monsters.length*.12);
      // The first matching branch of the behavior tree controls the kinds of moves the search may consider.
      const branches=[
        {when:health<.48||pace+.17<expected,tone:'support'},
        {when:health>=.68&&pace>expected+.20,tone:'pressure'},
        {when:true,tone:beat.tone},
      ];
      const tone=branches.find(branch=>branch.when).tone;
      const maxSpend=Math.min(beat.maxSpend,director.budget);
      const actions=[{kind:'hold',cost:0,bias:maxSpend===0?.12:0}];
      if(maxSpend>=1){
        const injured=units.filter(p=>p.hp<stats(p,st).maxHp).sort((a,b)=>a.hp/stats(a,st).maxHp-b.hp/stats(b,st).maxHp||a.id-b.id)[0];
        if(injured&&tone!=='pressure'){
          const heal=Math.min(config.heal,stats(injured,st).maxHp-injured.hp);
          actions.push({kind:'event',cost:1,target:injured.id,heal,health:heal/maxHp,pressure:-.06,bias:tone==='support'?.18:.04});
        }
        for(let offset=1;offset<Math.min(3,master.plans.length);offset++){
          const planIndex=(master.index+offset)%master.plans.length;
          const trait=D.roundTraits.find(row=>row.id===master.plans[planIndex].roundTraitId);
          const harsh=trait.weightDrain>0||trait.attackX<1;
          if(tone==='support'&&harsh)continue;
          actions.push({kind:'rule',cost:1,planIndex,pace:harsh?-.06:.06,pressure:harsh?.10:-.05,
            bias:tone==='tempo'?.14:harsh?.11:.09});
        }
      }
      if(maxSpend>=1&&tone!=='support'){
        const nodes=board(st).nodes,blocked=obstacles(st),edges=neighbors(st,false);
        const occupied=new Set([...deployed.map(g=>g.pos),...st.guards.filter(g=>g.hp>0).map(g=>g.pos)]);
        const focus=deployed.find(g=>g.id===st.activeGroupId)||deployed[0];
        const origin=nodes.find(n=>n.id===focus.pos);
        const spots=nodes.filter(n=>!n.aliasOf&&!['0','J','C','G','END'].includes(n.id)&&!blocked.has(n.id)&&!occupied.has(n.id)&&edges.get(n.id).size)
          .map(n=>({pos:n.id,distance:Math.abs(n.x-origin.x)+Math.abs(n.y-origin.y)}))
          .filter(n=>n.distance>=2&&n.distance<=5).sort((a,b)=>a.distance-b.distance).map(n=>n.pos);
        const movable=st.guards.filter(guard=>guard.hp>0&&['monster','extra'].includes(guard.role));
        const shift=movable.flatMap(guard=>spots.filter(pos=>edges.get(guard.pos).has(pos)).map(pos=>({guard,pos})))[0];
        if(shift)actions.push({kind:'move',cost:1,guard:shift.guard,pos:shift.pos,pressure:.12,pace:-.03,bias:tone==='pressure'?.16:.06});
        const template=st.guards.find(guard=>guard.role==='monster');
        if(maxSpend>=2&&template&&spots.length&&monsters.length<3)
          actions.push({kind:'spawn',cost:2,template,pos:spots[0],pressure:.22,pace:-.04,bias:tone==='pressure'?.25:.10});
      }
      const seed=(st.seed^(st.round+1)*2654435761^st.turn*73244475)>>>0;
      const action=window.YutoSearch.choose(actions,{health,pressure,pace,expected,budget:director.budget,bias:0},config,seed);
      director.beat++;director.budget-=action.cost;
      let detail=beat.line, movement=null;
      if(action.kind==='rule'){
        master.index=action.planIndex;
        detail='판의 조건을 바꾸겠소. '+field(st).name+' · '+field(st).effect;
      }else if(action.kind==='event'){
        st.pieces[action.target].hp+=action.heal;
        detail='이 길에서는 숨을 고르시오. 말 '+'ABCD'[action.target]+' HP +'+action.heal;
      }else if(action.kind==='move'){
        const guard=action.guard;
        movement={type:'step',id:guard.id,origin:guard.pos,pos:action.pos,enemy:true};
        guard.pos=action.pos;guard.targetPieceId=null;
        detail=guard.name+'의 길을 바꾸겠소. '+action.pos+'번 칸으로 이동';
      }else if(action.kind==='spawn'){
        const guard=copy(action.template),serial=Math.max(0,...st.guards.map(g=>Number(g.id.split('-').at(-1))||0))+1;
        Object.assign(guard,{id:'boss-'+serial,pos:action.pos,history:[],targetPieceId:null,lastRoll:null});
        guard.hp=stats(guard,st).maxHp;st.guards.push(guard);
        detail='다른 길도 살펴보시오. '+action.pos+'번 칸에 '+guard.name+' 등장';
      }
      log('게임마스터 · '+detail+' · 남은 개입 '+director.budget,st);
      return {popup:{type:'master',title:'게임마스터',detail,budget:director.budget},movement};
    }
    function masterPhase(st,events) {
      if(!st.master)return;
      const trait=field(st);
      if(trait.weightDrain){
        const before=st.pieces.filter(p=>!p.settled).reduce((n,p)=>n+p.weight,0);
        for(const p of st.pieces)if(!p.dead&&!p.settled)grow(p,-trait.weightDrain,st);
        for(const b of st.guards)if(b.hp>0){grow(b,-trait.weightDrain,st);if(b.weight===0&&b.role!=='monster')b.hp=0;}
        removeDepleted(st);feedback(st,'판 전체',st.pieces.filter(p=>!p.settled).reduce((n,p)=>n+p.weight,0)-before,trait.name);events.push({type:'master',title:'판 전체 · '+trait.name,message:'생존 말·보스 weight -'+trait.weightDrain+' · 정산한 말 제외'});log(trait.name+' 턴말 weight -'+trait.weightDrain,st);
      }
      if(st.turn>0&&st.turn%st.master.cycle===0){
        const config=D.gameMaster.director,director=st.master.director;
        const useDirector=!!director&&!!config&&!!window.YutoSearch&&st.turn>=(st.round===0?config.tutorialFirstTurn:config.firstTurn);
        if(!useDirector)st.master.index=(st.master.index+1)%st.master.plans.length;
        if(row(st).pulseDamage){
          const before=st.pieces.reduce((n,p)=>n+p.weight,0);
          for(const g of living(st).filter(g=>g.pos!=null))for(const id of g.ids)st.pieces[id].hp=Math.max(0,st.pieces[id].hp-row(st).pulseDamage);
          removeDepleted(st);feedback(st,'빅 기믹',st.pieces.reduce((n,p)=>n+p.weight,0)-before,'갱신 충격 · HP -'+row(st).pulseDamage);
          events.push({type:'master',title:'빅 라운드 · 갱신 충격',message:'출전 말마다 HP -'+row(st).pulseDamage});log('빅 라운드 갱신 충격 · 출전 말마다 HP -'+row(st).pulseDamage,st);
        }
        if(useDirector)return directRound(st,config);
        const next=currentPlan(st),active=field(st);events.push({type:'master',title:'게임 마스터 갱신',message:'특수칸 '+next.tiles.length+'개 재배치 · '+active.effect});log('게임 마스터: 특수칸 '+next.tiles.length+'개 / '+active.name+' → '+active.effect,st);
      }
    }

    function* fight(g,boss,st,bossFirst=false) {
      const hp=()=>g.ids.reduce((n,id)=>n+st.pieces[id].hp,0), groupName=name(g), rules=D.coinRules.battle;
      const playerHpBefore=hp(),bossHpBefore=boss.hp,beforeWeight=weight(g,st);
      const playerMaxHp=g.ids.reduce((n,id)=>n+stats(st.pieces[id],st).maxHp,0),bossMaxHp=stats(boss,st).maxHp;
      function playerAttack(){
        let attack=g.ids.reduce((n,id)=>{
          const p=st.pieces[id];return n+stats({...p,weight:Math.floor(p.weight*rules.pressure)},st).attack;
        },0);
        if(boss.gimmick==='supportResonance')attack=Math.floor(attack*(g.ids.length>=2?1.25:C.shortcutSoloDamageX));
        if(boss.gimmick==='gateArmor')attack=Math.floor(attack*C.gateDamageX);
        if(boss.gimmick==='chipShield')attack-=10;
        return Math.max(1,attack);
      }
      function enemyAttack(){
        let damage=stats(boss,st).attack;
        if((['lastStand','gateArmor'].includes(boss.gimmick)||boss.pickGimmick==='lastStand')&&boss.hp<=bossMaxHp/2)damage=Math.floor(damage*1.5);
        if(boss.pickGimmick==='loneHunter'&&g.ids.length===1)damage=Math.floor(damage*1.25);
        return Math.max(1,damage);
      }
      yield {type:'telegraph',title:boss.name,detail:bossFirst?'적 선공':'이동 중 강제 전투',pos:boss.pos};
      let playerTurn=!bossFirst,attack=0,hit=0,counter=0;
      while(g.ids.length&&boss.hp>0){
        if(playerTurn){
          const before=boss.hp;attack=Math.max(1,Math.floor(playerAttack()));
          hit=Math.min(boss.hp,attack);boss.hp-=hit;st.record.maxHit=Math.max(st.record.maxHit,hit);
          yield {type:'strike',side:'player',title:groupName+' 타격',damage:hit,before,after:boss.hp,maxHp:bossMaxHp,pos:boss.pos,id:boss.id};
        }else{
          const before=hp(),ids=[...g.ids];counter=Math.min(before,enemyAttack());applyDamage(g,counter,st);
          yield {type:'strike',side:'enemy',title:boss.name+' 타격',damage:counter,before,after:hp(),maxHp:playerMaxHp,pos:boss.pos,id:g.id,defeated:ids.filter(id=>!g.ids.includes(id))};
        }
        playerTurn=!playerTurn;
      }
      let multiplier=null;
      const restored=weight(g,st);
      if(boss.hp===0&&g.ids.length){
        st.tosses+=R.captureExtraToss;st.record.bosses++;
        const main=st.pieces[carrier(g,st)];
        multiplier=boss.role==='monster'?rules.monsterVictory:C.bossVictoryX+risk(st)*C.bossVictoryRiskStep+(st.trait.id==='hunt'?0.5:0);
        grow(main,Math.floor(main.weight*(multiplier-1)),st);
      }
      const delta=weight(g,st)-beforeWeight;
      if(delta)feedback(st,'전투',delta,boss.name);
      yield {type:'battleEnd',title:boss.name,pos:boss.pos,delta,multiplier,restored,win:boss.hp===0};
      return {bossId:boss.id,bossName:boss.name,groupName,gimmick:boss.gimmick,pickGimmick:boss.pickGimmick,attack,hit,counter,
        playerMaxHp,bossMaxHp,playerHpBefore,playerHpAfter:hp(),bossHpBefore,bossHpAfter:boss.hp,win:boss.hp===0,dead:!g.ids.length,bossFirst};
    }
    function neighbors(st,player) {
      const map=board(st),edges=new Map(map.nodes.map(n=>[n.id,new Set()])),walls=obstacles(st);
      const join=(a,b)=>{edges.get(a).add(b);edges.get(b).add(a);};
      if(isGrid(st)){
        const cells=new Map(map.nodes.filter(n=>!walls.has(n.id)&&!['G','END'].includes(n.id))
          .map(n=>[n.x+','+n.y,n.id]));
        for(const {id,x,y} of map.nodes){
          if(!cells.has(x+','+y))continue;
          for(const [dx,dy] of [[1,0],[0,1],[1,1],[-1,1]]){
            const next=cells.get((x+dx)+','+(y+dy));
            if(next&&(!dx||!dy||cells.has((x+dx)+','+y)&&cells.has(x+','+(y+dy))))join(id,next);
          }
        }
        join('J','G');
      }else{
        for(const route of Object.values(map.routes))for(let i=1;i<route.length;i++){
          const a=route[i-1],b=route[i];if(a!=='END'&&b!=='END'&&a!==b&&!walls.has(a)&&!walls.has(b))join(a,b);
        }
      }
      if(player){
        for(const next of edges.get('0'))edges.get(next).delete('0');
        if(!isGrid(st))edges.set('J',new Set(['G']));
      }
      return edges;
    }
    function mapPaths(from,st,blocked,limit,player=false,target=null) {
      const edges=neighbors(st,player),queue=[[from]],seen=new Set([from]);
      for(let i=0;i<queue.length;i++){
        const path=queue[i],last=path.at(-1);
        if(last===target)return path;
        if(path.length-1>=limit||player&&last==='G')continue;
        for(const next of edges.get(last)||[])if(!seen.has(next)&&!blocked.has(next)){
          seen.add(next);queue.push([...path,next]);
        }
      }
      return target===null?queue:null;
    }
    function boardPath(from,to,st=s,blocked=new Set()) {
      return mapPaths(from,st,blocked,Infinity,false,to);
    }
    function* enemyPhase(st) {
      const reports=[];
      for(const enemy of st.guards.filter(b=>b.role==='monster'&&b.hp>0)){
        const targets=living(st).filter(g=>g.pos!=null&&g.pos!=='0');
        const blocked=new Set(['0',...st.guards.filter(b=>b!==enemy&&b.hp>0).map(b=>b.pos)]);
        const visible=targets.map(g=>({g,path:boardPath(enemy.pos,g.pos,st,blocked)}))
          .filter(t=>t.path&&t.path.length-1<=enemy.visionRange)
          .sort((a,b)=>a.path.length-b.path.length||a.g.id-b.g.id);
        const report={bossId:enemy.id,name:enemy.name,origin:enemy.pos,arrival:enemy.pos,path:[],hand:null,battle:null,message:'시야 밖 · 대기'};
        enemy.targetPieceId=null;
        if(visible.length){
          const {g,path}=visible[0];enemy.targetPieceId=g.ids[0];report.message='시야 안 · 말 '+name(g);
          if(path.length>1){
            const origin=enemy.pos;enemy.pos=path[1];report.arrival=enemy.pos;report.path.push(enemy.pos);
            yield {type:'step',id:enemy.id,origin,pos:enemy.pos,enemy:true,title:enemy.name+' · 말 '+name(g)+' 추적'};
          }
          const contact=targets.find(p=>p.pos===enemy.pos);
          if(contact)report.battle=yield* fight(contact,enemy,st,true);
        }
        reports.push(report);
      }
      st.lastEnemyTurns=reports;
      return reports;
    }

    function* resolution(gid,routeId,st=s) {
      if(rulesV2)return yield* resolutionV2(gid,routeId,st);
      const g=st.groups.find(group=>group.id===gid);
      if(routeId&&routeOptions(g,st).some(o=>o.id===routeId))st.pending.route=routeId;
      const origin=g.pos,groupName=name(g),weightBefore=weight(g,st),beforeScore=st.score,path=[];
      const planned=st.lastRoll.skipped?[]:plan(g,st);
      const routeBattles=[];
      let value={n:0,m:0,x:1,gain:0};
      if(st.lastRoll.skipped){
        feedback(st,'윷가락',0,st.lastRoll.skipped);
        yield {type:'score',title:st.lastRoll.skipped,delta:0};
      }else{
        let main=st.pieces[carrier(g,st)];
        const oldMax=stats(main,st).maxHp,old=main.weight;
        main.attackFactor=st.pending.hand.attackX;main.healthFactor=st.pending.hand.healthX;
        value=calculate(st.pending,st,main,g.ids.length);grow(main,value.gain,st,oldMax);
        feedback(st,'윷가락',main.weight-old,st.pending.hand.name);
        main.effects.push({turn:st.turn,hand:st.pending.hand.id,items:[...st.pending.items],n:value.n,m:value.m,x:value.x});
        for(const [key,n] of [['maxGain',value.gain],['maxN',value.n],['maxM',value.m],['maxX',value.x]])st.record[key]=Math.max(st.record[key],n);
        yield {type:'score',title:st.pending.hand.name,delta:main.weight-old,value,pos:g.pos};
        const at=()=>st.guards.find(b=>b.hp>0&&samePos(b.pos,g.pos));
        const special=()=>currentPlan(st).tiles.some(t=>samePos(t.pos,g.pos));
        if(at())routeBattles.push(yield* fight(g,at(),st));
        for(const step of planned){
          if(!g.ids.length||step.pos==='END')break;
          const from=g.pos;
          if(st.pending.hand.move<0)g.history.pop();else g.history.push({pos:g.pos,route:g.route});
          Object.assign(g,step);path.push(step);
          yield {type:'step',id:g.id,origin:from,pos:g.pos,enemy:false};
          if(at())routeBattles.push(yield* fight(g,at(),st));
          if(g.ids.length&&special()){
            const offset=st.lastFeedback.length;applyTile(g,st,[]);
            for(const f of st.lastFeedback.slice(offset))yield {type:'tile',title:f.label,delta:f.delta,detail:f.detail,positive:f.positive,pos:g.pos,
              hpBefore:f.hpBefore,hpAfter:f.hpAfter,maxHp:f.maxHp};
          }
        }
        const partner=g.ids.length&&path.length&&st.groups.find(x=>x!==g&&g.pos!=null&&g.pos!=='END'&&samePos(x.pos,g.pos));
        if(partner){
          const combined=[...g.ids,...partner.ids],id=[...combined].sort((a,b)=>st.pieces[b].weight-st.pieces[a].weight||a-b)[0];
          const previous=g.ids.includes(id)?g.ids.length:partner.ids.length;
          const support=R.scoring.stackSupportBonus+sumTrait('supportPerLevel',st)+(st.trait.id==='piggyback'?0.25:0);
          const p=st.pieces[id],old=p.weight;
          grow(p,Math.floor(old*support*(combined.length-previous)),st);
          g.ids=combined.sort((a,b)=>a-b);st.groups=st.groups.filter(x=>x!==partner);
          feedback(st,'업기',p.weight-old,'지원 말 합류');
          yield {type:'score',title:'업기',delta:p.weight-old,pos:g.pos};
        }
        if(path.length&&g.ids.length&&!special()){
          const offset=st.lastFeedback.length;applyTile(g,st,[]);
          for(const f of st.lastFeedback.slice(offset))yield {type:'tile',title:f.source,delta:f.delta,pos:g.pos};
        }
        if(g.ids.length&&g.pos==='G'&&!st.guards.some(b=>b.hp>0&&samePos(b.pos,'G'))){
          // The HUD still shows the runner as live during the final movement event.
          yield {type:'step',id:g.id,origin:'G',pos:'END',enemy:false};
          g.pos='END';path.push({pos:'END',route:g.route});
          main=st.pieces[carrier(g,st)];
          const old=main.weight,base=calculate(st.pending,st,main,g.ids.length),finish=calculate(st.pending,st,main,g.ids.length,g.ids.length);
          grow(main,finish.gain-base.gain,st);feedback(st,'완주',main.weight-old,'완주 보너스');
          const score=g.ids.reduce((n,id)=>n+(st.pieces[id].settled?0:st.pieces[id].weight),0);
          st.score+=score;feedback(st,'완주 정산',score,name(g)+' 완주 확정','settled');
          for(const id of g.ids)st.pieces[id].settled=true;
          yield {type:'score',title:'완주 정산',delta:score,pos:'END'};
        }
      }
      const arrival=g.pos;
      let enemyTurns=[];
      if(st.score<st.target){
        enemyTurns=yield* enemyPhase(st);
        const offset=st.lastFeedback.length,oldPlan=st.master.index;
        const decision=masterPhase(st,[]);
        for(const f of st.lastFeedback.slice(offset))yield {type:'tile',title:f.source,delta:f.delta};
        if(decision){
          yield decision.popup;
          if(decision.movement)yield decision.movement;
        }else if(st.master.index!==oldPlan)yield {type:'tile',title:'특수칸 재배치',detail:field(st).name,delta:0};
      }
      const alerts=D.presentation.alerts;
      if(alerts&&!st.lowScoreWarned&&st.target>0&&st.tosses>0&&st.tosses<=alerts.lateTosses&&st.score<=st.target*alerts.lowScoreRatio&&living(st).length){
        st.lowScoreWarned=true;
        yield {type:'alert',title:'완주 확정점수 부족',detail:st.score+' / '+st.target+'점 · 남은 투척 '+st.tosses+'회'};
      }
      updateRecord(st);
      const battle=routeBattles.at(-1)||null;
      const battles=[...routeBattles,...enemyTurns.filter(report=>report.battle).map(report=>report.battle)];
      const turnEnd={playerHp:g.ids.reduce((n,id)=>n+st.pieces[id].hp,0),playerMaxHp:g.ids.reduce((n,id)=>n+stats(st.pieces[id],st).maxHp,0),
        bossHp:battle?.bossHpAfter??null,bossMaxHp:battle?.bossMaxHp??null,field:field(st).name};
      return {enemyTurns,turnEnd,groupId:gid,origin,arrival,path,value,battle,battles,weightBefore,weightAfter:weight(g,st),scoreGain:st.score-beforeScore,groupName,carrier:g.ids.length?carrier(g,st):null};
    }
    function drain(steps) {
      const events=[];
      let result;
      while(!(result=steps.next()).done)events.push(result.value);
      return {value:result.value,events};
    }
    function preview(gid,routeId=null) {
      if(s.phase!=='MOVE'||!living().some(g=>g.id===gid))return null;
      const next=copy(s), result=drain(resolution(gid,routeId,next));
      return {...result.value,revision:s.revision,next,events:result.events};
    }
    function recordTurn(p) {
      s.lastTurn={turn:s.turn,hand:s.pending.hand.id,group:p.groupName,n:p.value.n,m:p.value.m,x:p.value.x,poker:p.value.poker,
        gain:p.value.gain,lines:p.value.lines,weightBefore:p.weightBefore,weightAfter:p.weightAfter,scoreGain:p.scoreGain,arrival:p.arrival,
        steps:p.path.length,stationaryFight:!p.path.length&&!!p.battle,skipped:!!s.lastRoll.skipped,events:p.events||[],battles:p.battles||[]};
    }
    function* playMove(gid,routeId) {
      if(s.phase!=='MOVE'||!living().some(g=>g.id===gid))return null;
      s.phase='RESOLVE';
      const steps=resolution(gid,routeId),events=[];
      let event=steps.next();
      while(!event.done){
        events.push(event.value);
        const reply=yield event.value;
        event=steps.next(reply);
      }
      const result={...event.value,events};
      recordTurn(result);finishTurn(true);
      return result;
    }
    function finishTurn(masterApplied=false) {
      if(rulesV2)return finishTurnV2(masterApplied);
      if(!masterApplied&&s.score<s.target){drain(enemyPhase(s));masterPhase(s,[]);}
      if(s.used?.length)s.draw=shuffle([...s.draw,...s.used]);
      s.selected=[];s.pending=null;s.used=[];s.rolled=[];s.rollFaces=[];
      if(s.score>=s.target){
        const base=Math.max(1,Math.round(row().baseReward*s.trait.rewardX)),remaining=Math.floor(s.tosses*D.economy.perRemainingToss),i=interest(),overflow=s.score-s.target,bonus=Math.floor(overflow/C.overflowStep)*C.overflowCoins;
        s.reward={base,remaining,interest:i,overflow,bonus,sum:base+remaining+i+bonus};s.phase='REWARD';log('목표 달성 · 초과 '+overflow+' · 보상 수령 대기.');
      }else if(s.tosses<=0||living().length===0){s.phase='LOSE';log('런 종료. 미완주 weight는 점수로 정산하지 않습니다.');}
      else{s.phase='DRAW';s.lastDraw=[];log('다음 턴 · 사용 윷은 덱에 반환됨. 부족한 손패를 드로우하세요.');}
      touched();
    }
    function commitMove(p) {
      if(s.phase!=='MOVE'||!p||p.revision!==s.revision)return false;
      s=p.next;recordTurn(p);finishTurn(true);return true;
    }
    function rollShop(opening=false) {
      const choose=pool=>pool[Math.floor(random()*pool.length)];
      const third=choose(['pieceTrait','charm']);
      s.shop=[{kind:'stick',ref:choose(D.shopPool.sticks)},{kind:'deckTrait',ref:choose(D.shopPool.deckTraits)},
        {kind:third,ref:choose(third==='pieceTrait'?D.shopPool.pieceTraits:D.shopPool.charms)}].map((o,index)=>({...o,index,sold:false}));s.rerolls=0;
      if(opening&&s.round===0&&D.economy.firstShopJoker&&D.shopPool.sticks.includes('joker'))s.shop[0].ref='joker';
    }
    function claimReward(destination) {
      if(s.phase!=='REWARD')return;
      s.coins+=s.reward.sum;s.total+=s.score;s.hand=[];s.draw=[];s.selected=[];s.lastDraw=[];
      if(s.selectRounds)s.completedRounds.push(s.round);
      if(rulesV2&&D.demo?.lastRound===allRounds[s.round].id){
        if(!s.demoCycle){s.phase='DEMO_END';touched();return;}
        s.demoCycle++;s.completedRounds=[];
      }
      const finished=s.selectRounds?s.completedRounds.length===allRounds.length:s.round===allRounds.length-1;
      s.phase=finished?'WIN':'CHOICE';
      log('라운드 결과 보상 '+s.reward.sum+'냥 1회 수령.');touched();
      if(!finished&&destination==='shop')enterShop();
      if(!finished&&destination==='skip')skipShop();
    }
    function dealRemoveOffers() {s.removeOffers=shuffle(s.collection.map(i=>i.uid)).slice(0,4);}
    function enterShop() {if(s.phase!=='CHOICE')return;s.phase='SHOP';s.roundRefillBought=false;rollShop(true);dealRemoveOffers();log('상점 입장 · 현재 잔액으로 구매와 성장을 선택하세요.');touched();}
    function readyForNextRound() {
      return s.deck.length>=R.minDeckSize&&s.deck.length<=s.capacity;
    }
    function skipShop() {if(s.phase!=='CHOICE'||!readyForNextRound())return;const bonus=interest();s.coins+=bonus;log('상점 건너뛰기 · 추가 이자 +'+bonus+'냥 1회 지급.');advanceRound();}
    function advanceRound() {
      const act=row().act;
      const nextIndex=s.demoCycle?allRounds.findIndex((r,index)=>r.act===1&&!s.completedRounds.includes(index)):
        s.selectRounds?allRounds.findIndex((r,index)=>r.act>=act&&!s.completedRounds.includes(index)):s.round+1;
      if(nextIndex<0||nextIndex>=allRounds.length)return;
      s.round=nextIndex;
      s.practiceFixed=false;s.phase=s.selectRounds?'ROUND':'TRAIT';s.trait=null;s.score=0;s.target=row().target;
      s.groups=[];s.pieces=[];s.guards=[];s.master=null;s.hand=[];s.draw=[];s.lastDraw=[];s.lastRoll=null;s.lastTurn=null;s.activeGroupId=null;
      if(!s.selectRounds)offerRisks();touched();
    }
    function nextRound() {
      if(s.phase==='SHOP'&&readyForNextRound())advanceRound();
    }
    function product(o) {if(o.kind==='stick')return stickById[o.ref];if(o.kind==='deckTrait')return traitById[o.ref];if(o.kind==='pieceTrait')return pieceTraitById[o.ref];return D.charms.find(c=>c.id===o.ref);}
    function buy(index,targetPiece=0,replaceUid=0) {
      if(s.phase!=='SHOP')return;const o=s.shop[index];if(!o||o.sold)return;const data=product(o),cost=price(data.price);if(s.coins<cost){log('엽전이 부족합니다.');return;}
      if(o.kind==='deckTrait'&&(s.deckTraits.length>=R.deckTraitSlots||s.deckTraits.some(t=>t.id===o.ref))){log('덱 특성 슬롯/중복을 확인하세요.');return;}
      if(o.kind==='pieceTrait'&&(s.templates[targetPiece].traits.length>=R.pieceTraitSlots||s.templates[targetPiece].traits.includes(o.ref))){log('말 특성 슬롯/중복을 확인하세요.');return;}
      if(o.kind==='charm'&&(s.charms.length>=R.charmSlots||s.charms.includes(o.ref))){log('부적 슬롯/중복을 확인하세요.');return;}
      if(o.kind==='stick'&&s.collection.length>=C.collectionMax&&!replaceUid){log('보유 코인 상한입니다. 교체할 코인을 선택하세요.');return;}
      if(o.kind==='stick'){
        const old=item(replaceUid),active=old&&s.deck.includes(old.uid);if(old){s.collection=s.collection.filter(i=>i!==old);s.deck=s.deck.filter(uid=>uid!==old.uid);}
        const uid=addItem(o.ref);if(active)s.deck.push(uid);
      }
      if(o.kind==='deckTrait')s.deckTraits.push({id:o.ref,level:1});
      if(o.kind==='pieceTrait')s.templates[targetPiece].traits.push(o.ref);
      if(o.kind==='charm')s.charms.push(o.ref);
      s.coins-=cost;o.sold=true;log(data.name+' 구매 -'+cost+'냥'+(o.kind==='stick'?' · 다음 출전 편집에서 선택.':''));touched();
    }
    function reroll() {if(s.phase!=='SHOP')return;const cost=D.economy.rerollBase+s.rerolls*D.economy.rerollStep;if(s.coins<cost)return;const n=s.rerolls+1;s.coins-=cost;rollShop();s.rerolls=n;log('상점 재진열 -'+cost+'냥.');touched();}
    function rerollRemoveOffers() {
      if(s.phase!=='SHOP'||s.collection.length<=R.minDeckSize)return false;
      const cost=price(D.economy.removeRerollCost??2);
      if(s.coins<cost){log('삭제 후보 다시 뽑기 엽전이 부족합니다.');return false;}
      s.coins-=cost;dealRemoveOffers();log('삭제 후보 4장 다시 뽑기 -'+cost+'냥.');touched();return true;
    }
    function toggleDeck(uid) {
      if(s.phase!=='SHOP')return false;
      if(s.deck.includes(uid)){
        if(s.deck.length<=R.minDeckSize){log('최소 출전 덱 '+R.minDeckSize+'장을 유지해야 합니다.');return false;}
        s.deck=s.deck.filter(id=>id!==uid);touched();return true;
      }
      if(!item(uid)||s.deck.length>=s.capacity){log('출전 슬롯이 가득 찼습니다.');return false;}
      const cost=price(D.economy.equipDeckCost??1);
      if(s.coins<cost){log('출전 추가에 '+cost+'냥이 필요합니다.');return false;}
      s.coins-=cost;s.deck.push(uid);log(stickById[item(uid).type].name+' 출전 추가 -'+cost+'냥.');touched();return true;
    }
    function saleRefund(uid) {return Math.floor(stickById[item(uid).type].price*D.economy.sellRatio);}
    function removeItem(uid,sell=false) {
      if(s.phase!=='SHOP'||s.collection.length<=R.minDeckSize)return false;
      const old=item(uid);if(!old)return false;
      if(!sell&&s.removeOffers?.length&&!s.removeOffers.includes(uid))return false;
      const cost=sell?0:price(D.economy.removeStickCost);
      if(s.coins<cost)return false;
      s.coins+=sell?saleRefund(uid):-cost;
      s.collection=s.collection.filter(i=>i!==old);
      s.deck=s.deck.filter(id=>id!==uid);
      s.removeOffers=(s.removeOffers||[]).filter(id=>id!==uid);
      while(s.deck.length<R.minDeckSize){
        const reserve=s.collection.find(i=>!s.deck.includes(i.uid));
        if(!reserve)break;
        s.deck.push(reserve.uid);
      }
      log(stickById[old.type].name+(sell?' 판매.':' 삭제 -'+cost+'냥.'));touched();return true;
    }
    function upgradeStick(uid) {if(s.phase!=='SHOP')return;const i=item(uid),l=i&&D.stickUpgrade.levels.find(l=>l.level===i.level+1);if(!l||s.coins<price(l.cost))return;s.coins-=price(l.cost);if(random()<l.success){i.level++;log(stickById[i.type].name+' 강화 성공 · Lv.'+i.level);}else {if(l.onFail!=='keep')i.level=Math.max(0,i.level-1);log('강화 실패 · 현재 +'+i.level+' (박싱은 파괴 대신 하락).');}touched();}
    function capacity() {const cost=price(C.deckCapacityCost);if(s.phase!=='SHOP'||s.capacity>=C.deckCapacityMax||s.coins<cost)return;s.coins-=cost;s.capacity++;log('출전 윷 상한 '+s.capacity+'개로 확장.');touched();}
    function upgradeDeckTrait(index) {const t=s.deckTraits[index],cost=t&&price(C.traitUpgradeCost*t.level);if(s.phase!=='SHOP'||!t||t.level>=3||s.coins<cost)return;s.coins-=cost;t.level++;log(traitById[t.id].name+' 특성 Lv.'+t.level);touched();}
    function removeDeckTrait(index) {if(s.phase!=='SHOP')return;const t=s.deckTraits[index];if(!t)return;s.deckTraits.splice(index,1);log(traitById[t.id].name+' 특성 카드 삭제.');touched();}
    function upgradePiece(id) {const p=s.templates[id],cost=p&&price(C.pieceUpgradeCost*(p.level+1));if(s.phase!=='SHOP'||!p||p.level>=6||s.coins<cost)return;s.coins-=cost;p.level++;p.baseWeight+=C.pieceUpgradeWeight;p.baseHealth+=C.pieceUpgradeHealth;p.baseAttack+=C.pieceUpgradeAttack;p.healthCoeff+=0.01;p.attackCoeff+=0.01;if(p.level%3===0)p.moveSpeed++;log('말 '+'ABCD'[id]+' 강화 Lv.'+p.level+' · 다음 라운드 적용.');touched();}
    function setMoveLimit(id,delta) {
      const piece=s.templates[id];
      if(s.phase!=='SHOP'||!piece||![-1,1].includes(delta))return false;
      const next=moveLimit(piece)+delta;
      if(next<1||next>moveRange.max)return false;
      piece.moveLimit=next;touched();return true;
    }
    function piggybackPlan(st=s) {
      if(rulesV2)return null;
      const units=living(st);
      const deployed=units.filter(g=>g.pos!=null).sort((a,b)=>weight(b,st)-weight(a,st)||a.id-b.id);
      const reserves=units.filter(g=>g.pos==null).sort((a,b)=>a.id-b.id);
      if(!deployed.length||!reserves.length)return null;
      const support=R.scoring.stackSupportBonus+sumTrait('supportPerLevel',st)+(st.trait?.id==='piggyback'?0.25:0);
      return {lead:deployed[0],reserve:reserves[0],supportBonusPct:Math.round(support*100)};
    }
    function nextPieceCost() {
      const maxP=R.maxPieces??R.piecesPerPlayer??4;
      if(s.templates.length>=maxP)return null;
      const costs=C.pieceUnlockCosts||[5,8,12];
      return price(costs[Math.min(costs.length-1,Math.max(0,s.templates.length-1))]);
    }
    function buyPiece() {
      const cost=nextPieceCost();
      if(s.phase!=='SHOP'||cost==null||s.coins<cost)return false;
      const id=s.templates.length;
      s.coins-=cost;s.templates.push(makeTemplate(id));
      log('새 말 '+'ABCD'[id]+' 영입 -'+cost+'냥 · 다음 라운드부터 업기·분산 운용 가능.');touched();return true;
    }
    function stickFuseChance(targetUid,materialUid) {
      const t=item(targetUid),m=item(materialUid);
      if(!t||!m||targetUid===materialUid)return 0;
      const maxLv=D.stickUpgrade.levels.length;
      if(t.level>=maxLv)return 0;
      const base=[0.75,0.60,0.45,0.35,0.25][t.level]??0.25;
      const tb=stickById[t.type],mb=stickById[m.type];
      const sameBonus=(tb.rank===mb.rank||tb.rank===null||mb.rank===null)?0.20:0;
      const lvBonus=m.level*0.05;
      return Math.round(Math.min(0.95,Math.max(0.15,base+sameBonus+lvBonus))*100)/100;
    }
    function fuseSticks(targetUid,materialUid) {
      const t=item(targetUid),m=item(materialUid),cost=price(C.fuseStickCost??2);
      const maxLv=D.stickUpgrade.levels.length;
      if(s.phase!=='SHOP'||!t||!m||targetUid===materialUid||t.level>=maxLv||s.collection.length<=R.minDeckSize||s.coins<cost)return null;
      const chance=stickFuseChance(targetUid,materialUid);
      s.coins-=cost;
      s.collection=s.collection.filter(i=>i.uid!==materialUid);
      s.deck=s.deck.filter(id=>id!==materialUid);
      s.removeOffers=(s.removeOffers||[]).filter(id=>id!==materialUid);
      while(s.deck.length<R.minDeckSize){
        const reserve=s.collection.find(i=>!s.deck.includes(i.uid));
        if(!reserve)break;
        s.deck.push(reserve.uid);
      }
      const ok=random()<chance;
      if(ok){t.level++;log('윷 합성 성공 ('+Math.round(chance*100)+'%) · '+stickById[t.type].name+' +'+t.level);}
      else{log('윷 합성 실패 ('+Math.round(chance*100)+'%) · 재료 소모, 대상 +'+t.level+' 유지.');}
      touched();
      return {ok,chance,level:t.level,name:stickById[t.type].name};
    }
    function pieceFuseChance(targetId,materialId) {
      const t=s.templates[targetId],m=s.templates[materialId];
      if(!t||!m||targetId===materialId||t.level>=6)return 0;
      const base=Math.max(0.25,0.70-t.level*0.10);
      return Math.round(Math.min(0.95,Math.max(0.25,base+m.level*0.15))*100)/100;
    }
    function fusePieces(targetId,materialId) {
      const t=s.templates[targetId],m=s.templates[materialId],cost=price(C.fusePieceCost??3);
      if(s.phase!=='SHOP'||s.templates.length<2||!t||!m||targetId===materialId||t.level>=6||s.coins<cost)return null;
      const chance=pieceFuseChance(targetId,materialId);
      s.coins-=cost;
      const ok=random()<chance;
      if(ok){
        t.level=Math.min(6,t.level+1);t.baseWeight+=45;t.baseHealth+=20;t.baseAttack+=8;t.healthCoeff+=0.02;t.attackCoeff+=0.02;
        if(t.level%3===0)t.moveSpeed++;
        for(const tr of m.traits){if(t.traits.length<R.pieceTraitSlots&&!t.traits.includes(tr)){t.traits.push(tr);break;}}
        log('말 합성 성공 ('+Math.round(chance*100)+'%) · Lv.'+t.level+' 대폭 성장!');
      }else{
        t.baseWeight+=12;t.baseHealth+=6;
        log('말 합성 실패 ('+Math.round(chance*100)+'%) · 재료 소모, 대상 소폭 보전(+12W/+6HP).');
      }
      s.templates=s.templates.filter(p=>p!==m);
      s.templates.forEach((p,idx)=>{p.id=idx;});
      touched();
      return {ok,chance,targetId:t.id,level:t.level};
    }
    function removePieceTrait(id,index) {if(s.phase!=='SHOP'||!s.templates[id]?.traits[index])return;s.templates[id].traits.splice(index,1);log('말 '+'ABCD'[id]+' 특성 삭제.');touched();}
    function scenario(kind,practice=false,seed=C.defaultSeed) {
      const [category,value,ref]=kind.split(':');
      reset(seed);s.practice=practice;
      if(category==='round')s.round=Number(value);
      else if(category==='boss')s.round=1;
      else if(category==='field')s.round=3;
      chooseDeck(category==='starter'?value:'woodcutter');
      if(kind==='stack'&&s.templates.length<2)s.templates.push(makeTemplate(1));
      const riskId=category==='risk'?value:'standard';s.riskOffers=[riskId];chooseRisk(riskId);startRound();
      s.practice=practice;s.practiceScene=kind;s.practiceFixed=practice&&kind==='stack';s.lastEnemyTurns=[];s.lastFeedback=[];
      const g=s.groups[0];
      const place=(unit,pos,route='outer')=>{
        const steps=isGrid()?(boardPath('0',pos)||[]).slice(0,-1):board().routes[route].slice(0,board().routes[route].indexOf(pos));
        unit.pos=pos;unit.route=route;unit.history=steps.map(p=>({pos:p==='0'?null:p,route}));
      };
      if(kind==='finish'){place(g,'J');grow(s.pieces[0],Math.max(s.target+C.overflowStep,Math.ceil(stats(s.guards.find(b=>b.role==='gate')).maxHp/(C.pieceAttackWeightCoeff*C.gateDamageX))*2));}
      if(kind==='combat'){
        place(g,'a2','diagA');grow(s.pieces[0],1800);
        for(const plan of s.master.plans)plan.tiles=[{pos:'C',type:'fortune'}];
      }
      if(kind==='stack'){
        s.guards=s.guards.filter(unit=>unit.kind!=='trailScout');
        const scout=s.guards.find(unit=>unit.kind==='scout'&&unit.pos==='1');
        if(scout)scout.pos='2';
        place(g,'4');place(s.groups[1],'5');grow(s.pieces[1],400);
      }
      if(kind==='failure'){s.tosses=1;s.guards=s.guards.filter(g=>g.role!=='monster');}
      if(category==='tile'){
        place(g,'4');s.pieces[0].hp=Math.max(1,s.pieces[0].hp-30);
        s.master.plans=s.master.plans.map(p=>({tiles:[{pos:'5',type:value}],roundTraitId:'calm'}));
      }
      if(category==='field'){
        place(g,'4');s.master.plans=s.master.plans.map(p=>({...p,roundTraitId:value}));
      }
      if(category==='hand'){
        place(g,'4');
        if(value==='backdo'){const marked=s.draw.find(uid=>stickById[item(uid).type].marked);if(marked){s.draw=s.draw.filter(uid=>uid!==marked);s.draw.push(marked);}}
      }
      if(category==='normal'){place(g,value==='loss'?'3':'1');s.guards=s.guards.filter(x=>x.role!=='monster');}
      if(category==='boss'){
        const type=D.guardians.find(b=>b.id===value&&b.kind==='boss');
        const boss=s.guards.find(b=>b.role===(type?'extra':'monster'));
        if(type){const old=D.guardians.find(b=>b.id===boss.kind);boss.healthFactor*=type.healthX/old.healthX;boss.attackFactor*=type.attackX/old.attackX;boss.weight=Math.round(type.weight*row().bossScale);boss.kind=type.id;boss.name=type.name;boss.gimmick=type.gimmick;boss.hp=stats(boss).maxHp;}
        s.master.plans=s.master.plans.map(()=>({tiles:[],roundTraitId:'calm'}));
        place(g,value==='outside'||value==='track'?'1':'2');
        boss.pos=value==='outside'||value==='track'?'10':'4';boss.history=['3'];
        if(value==='detect'){place(g,'1');boss.pos='4';boss.history=[];}
        boss.targetPieceId=value==='track'?0:null;
        const p=s.pieces[0];p.healthScale=6;p.hp=stats(p).maxHp;
      }
      if(['reward','choice','shop'].includes(kind)||category==='product'){
        s.score=s.target+C.overflowStep;finishTurn(true);if(kind!=='reward')claimReward();if(kind==='shop'||category==='product')enterShop();
        s.coins=100;
        if(category==='product')s.shop[0]={kind:value,ref,index:0,sold:false};
      }
      log('[장면] '+kind+' · 고정 투척은 체험 UI에서 확인.');touched();
    }
    function replaceState(next) {s=next;s.lastDraw??=[];s.handFlow=1;touched();}
    function reconcile() {if(['DRAW','REVEAL','SELECT','MOVE'].includes(s.phase)&&(s.score>=s.target||!living().length||(s.phase!=='MOVE'&&s.tosses<=0)))finishTurn(true);}
    function boardV2(id){
      if(mapCacheV2.has(id))return mapCacheV2.get(id);
      const source=D.mapsV2[id],start=source.start||[5,5];
      const ring=[[5,5],[5,4],[5,3],[5,2],[5,1],[5,0],[4,0],[3,0],[2,0],[1,0],[0,0],[0,1],[0,2],[0,3],[0,4],[0,5],[1,5],[2,5],[3,5],[4,5]];
      const offset=ring.findIndex(p=>p[0]===start[0]&&p[1]===start[1]);
      if(offset<0||source.size!==6)throw new Error('6×6 바깥 테두리 출발 맵이 필요합니다: '+id);
      const ordered=[...ring.slice(offset),...ring.slice(0,offset)],nodes=ordered.map(([x,y],i)=>({id:String(i),x,y,gridPos:[x,y],...(i===0?{tag:'start'}:{})}));
      const pos=new Map(nodes.map(n=>[n.x+','+n.y,n.id]));
      const corner=offset%5===0,aa=corner?ordered[5]:[5,0],az=corner?ordered[15]:[0,5],ba=corner?ordered[10]:[0,0],bz=corner?ordered[0]:[5,5];
      const a0=pos.get(aa.join(',')),a1=pos.get(az.join(','))==='0'?'J':pos.get(az.join(','));
      const b0=pos.get(ba.join(',')),b1=pos.get(bz.join(','))==='0'?'J':pos.get(bz.join(','));
      for(let step=1;step<=4;step++)for(const [prefix,first,last] of [['a',aa,az],['b',ba,bz]]){
        const x=first[0]+Math.sign(last[0]-first[0])*step,y=first[1]+Math.sign(last[1]-first[1])*step;
        nodes.push({id:prefix+step,x,y,gridPos:[x,y]});pos.set(x+','+y,prefix+step);
      }
      const [sx,sy]=start,dx=sx===5?1:sx===0?-1:0,dy=dx?0:sy===5?1:-1;
      nodes.push({id:'C',x:2.5,y:2.5,tag:'center'},{id:'J',x:sx,y:sy,aliasOf:'0',tag:'join'},
        {id:'G',x:sx+dx,y:sy+dy,tag:'gate'},{id:'END',x:sx+dx*2,y:sy+dy*2,tag:'finish'});
      const tail=end=>end==='J'?['J','G','END']:[...Array.from({length:20-Number(end)},(_,i)=>String(Number(end)+i)),'J','G','END'];
      const outer=[...Array.from({length:20},(_,i)=>String(i)),'J','G','END'];
      const map={id,name:source.name,size:6,start,nodes,obstacles:[],walls:[],specials:[],units:[],
        routes:{outer,diagA:[a0,'a1','a2','C','a3','a4',...tail(a1)],diagB:[b0,'b1','b2','C','b3','b4',...tail(b1)],center:['C','b3','b4',...tail(b1)]},
        branchOnStop:{[a0]:'diagA',[b0]:'diagB',C:'center'},drawPaths:{outer:outer.slice(0,-2),diagA:[a0,'a1','a2','C','a3','a4',a1],diagB:[b0,'b1','b2','C','b3','b4',b1],finish:['J','G','END']}};
      const aliases={treasure:'fortune',trap:'tax',heal:'well',spring:'well',speed:'haste',spike:'thorns'};
      for(const cell of source.cell||[]){
        const ident=Array.isArray(cell.pos)?pos.get(cell.pos.join(',')):cell.pos;
        if(cell.kind==='wall'){if(Array.isArray(cell.pos))map.walls.push(cell.pos);if(ident)map.obstacles.push(ident);}
        if(cell.kind==='special'&&ident)map.specials.push({pos:ident,type:aliases[cell.special]||cell.special||'fortune'});
        if(['enemy','boss','gatekeeper'].includes(cell.kind)&&ident){
          if(['0','J','G','END'].includes(ident))throw new Error('출발·관문·완주에는 적을 둘 수 없습니다: '+id);
          map.units.push({post:ident,id:cell.enemy==='elite'?'trailScout':cell.enemy||'scout',role:cell.kind==='enemy'?'monster':cell.kind==='boss'?'extra':ident==='C'?'shortcut':'gatekeeper'});
        }
      }
      mapCacheV2.set(id,map);return map;
    }
    function scoreV2(pending,st=s,size=1,arrival=null,steps=0,origin=null,battle=null){
      const hand=pending.hand,entries=[{name:hand.name,mult:hand.mult}];
      const flags={oneShot:pending.oneShot??!(pending.rethrowsUsed>0),streak:!!pending.streak,piggyback:size>=2,
        shortcut:origin!=null&&arrival!==origin&&Object.hasOwn(board(st).branchOnStop||{},arrival)};
      for(const [key,enabled] of Object.entries(flags))if(enabled&&R.scoring.bonusHands[key])entries.push(R.scoring.bonusHands[key]);
      const mult=entries.reduce((n,h)=>n*h.mult,1),tile=(currentPlan(st)?.tiles||[]).find(t=>samePos(t.pos,arrival));
      const effect=tile?D.specialTiles.find(t=>t.id===tile.type):null;
      const cell=battle?(battle.win?battle.reward:0):arrival==='END'?R.scoring.finishReward:steps<=0?0:effect?effect.scoreValue||0:steps*R.scoring.normalPerStep;
      const label=battle?battle.bossName:arrival==='END'?'완주':effect?.name||('일반 '+steps+'칸');
      const gain=Math.floor(mult*cell+.5);
      return {yut_mult:mult,hands:entries,cell_value:cell,cell_label:label,gain,n:cell,m:mult,x:1,stackX:1,poker:null,lines:[entries.map(h=>h.name+' ×'+h.mult).join(' · '),label+' '+cell]};
    }
    function probabilitiesV2(st=s){
      const probabilities=Object.fromEntries(D.hands.map(h=>[h.id,0]));
      if(st.pending?.hand){probabilities[st.pending.hand.id]=1;return {probabilities,assumed:0};}
      const rethrow=st.phase==='RETHROW',items=[...(rethrow?st.rolled:st.selected)],assumed=Math.max(0,4-items.length);
      const bonus=poker(items.filter(uid=>uid!=null),st,true)?.probBonus||0;items.push(...Array(assumed).fill(null));
      // 경우 16개마다 다시 읽지 않도록 윷별 확률을 한 번만 계산한다.
      const chances=items.map(uid=>uid==null?0.5:Math.max(0,Math.min(1,frontProbability(uid,st)+bonus)));
      for(let mask=0;mask<16;mask++){
        let p=1;const faces=[];
        items.forEach((uid,i)=>{const flat=!!(mask&(1<<i));faces.push(flat?'flat':'back');
          if(rethrow&&st.locked?.[i])p*=faces[i]===st.rollFaces[i]?1:0;
          else p*=flat?chances[i]:1-chances[i];});
        probabilities[handFor(items,faces,st).id]+=p;
      }
      return {probabilities,assumed};
    }
    function tossV2(forced=''){
      if(s.phase!=='SELECT'||s.selected.length!==4||s.tosses<=0)return false;
      const items=s.hand.filter(uid=>s.selected.includes(uid)),bonus=poker(items,s,true)?.probBonus||0;
      const faces=items.map(uid=>random()<Math.max(0,Math.min(1,frontProbability(uid)+bonus))?'flat':'back');
      if(forced){const hand=D.hands.find(h=>h.id===forced);if(!hand)return false;faces.fill('back');
        const order=items.map((_,i)=>i).sort((a,b)=>Number(!!stickById[item(items[a]).type].marked)-Number(!!stickById[item(items[b]).type].marked));
        if(forced==='backdo'){const index=items.findIndex(uid=>stickById[item(uid).type].marked);if(index<0)return false;faces[index]='flat';}
        else for(const index of order.slice(0,hand.flats))faces[index]='flat';}
      s.hand=s.hand.filter(uid=>!items.includes(uid));s.rolled=items;s.rollFaces=faces;s.used=[...items];s.selected=[];s.lastDraw=[];
      s.rollBatch={items:[...items],faces:[...faces]};s.locked=items.map(()=>false);s.rethrowsLeft=R.rethrowsPerTurn??2;s.rethrowsUsed=0;
      s.turn++;s.tosses--;s.lastFeedback=[];s.lastEnemyTurns=[];s.pending=null;s.phase='RETHROW';touched();return true;
    }
    function toggleLock(index){if(s.phase==='RETHROW'&&index>=0&&index<s.rolled.length){s.locked[index]=!s.locked[index];touched();}}
    function rethrow(){
      if(s.phase!=='RETHROW'||s.rethrowsLeft<=0||s.locked.every(Boolean))return false;
      const bonus=poker(s.rolled,s,true)?.probBonus||0;
      s.rollFaces=s.rollFaces.map((face,i)=>s.locked[i]?face:random()<Math.max(0,Math.min(1,frontProbability(s.rolled[i])+bonus))?'flat':'back');
      s.rethrowsLeft--;s.rethrowsUsed++;s.rollBatch={items:[...s.rolled],faces:[...s.rollFaces]};touched();return true;
    }
    function confirmToss(){
      if(s.phase!=='RETHROW'||s.rolled.length!==4)return false;
      const hand=handFor(s.rolled,s.rollFaces),items=[...s.rolled],faces=[...s.rollFaces];
      s.pending={items,faces,hand,route:null,oneShot:s.rethrowsUsed===0,streak:s.lastHand===hand.id,rethrowsUsed:s.rethrowsUsed};
      s.lastRoll={turn:s.turn,hand:hand.id,items,faces};
      if(R.extraTossOn.includes(hand.id))s.tosses++;
      if(hand.move<0){const valid=g=>g.pos!=null&&g.history.length>0;const active=activeGroup();
        if(!valid(active)){const fallback=living().find(valid);if(fallback)s.activeGroupId=fallback.id;else s.lastRoll.skipped='돌아갈 말 없음';}}
      s.phase='MOVE';touched();return true;
    }
    function* fightV2(g,boss,st,bossFirst=false){
      const hp=()=>g.ids.reduce((n,id)=>n+st.pieces[id].hp,0),before=hp(),bossBefore=boss.hp;
      const playerMaxHp=g.ids.reduce((n,id)=>n+stats(st.pieces[id],st).maxHp,0),bossMaxHp=stats(boss,st).maxHp;
      yield {type:'telegraph',title:boss.name,detail:bossFirst?'적 선공':'전투 돌입',pos:boss.pos};
      let playerTurn=!bossFirst;
      while(hp()>0&&boss.hp>0){
        if(playerTurn){let attack=g.ids.filter(id=>st.pieces[id].hp>0).reduce((n,id)=>n+stats({...st.pieces[id],weight:Math.floor(st.pieces[id].weight*D.coinRules.battle.pressure)},st).attack,0);
          if(boss.gimmick==='supportResonance')attack=Math.floor(attack*(g.ids.length>=2?1.25:C.shortcutSoloDamageX));
          if(boss.gimmick==='gateArmor')attack=Math.floor(attack*C.gateDamageX);if(boss.gimmick==='chipShield')attack-=10;
          const old=boss.hp,damage=Math.min(old,Math.max(1,attack));boss.hp-=damage;
          yield {type:'strike',side:'player',title:name(g)+' 타격',damage,before:old,after:boss.hp,maxHp:bossMaxHp,pos:boss.pos,id:boss.id};
        }else{const old=hp();let attack=stats(boss,st).attack;
          if(['lastStand','gateArmor'].includes(boss.gimmick)&&boss.hp<=bossMaxHp/2)attack=Math.floor(attack*1.5);
          const damage=Math.min(old,Math.max(1,attack));let remaining=damage;
          for(const id of [...g.ids].sort((a,b)=>st.pieces[a].weight-st.pieces[b].weight||a-b)){const p=st.pieces[id],hit=Math.min(p.hp,remaining);p.hp-=hit;remaining-=hit;}
          yield {type:'strike',side:'enemy',title:boss.name+' 타격',damage,before:old,after:hp(),maxHp:playerMaxHp,pos:boss.pos,id:g.id,defeated:hp()<=0?[...g.ids]:[]};}
        playerTurn=!playerTurn;
      }
      const win=boss.hp===0&&hp()>0,playerAfter=hp();
      const reward=win?(R.scoring.enemyRewards[boss.kind]??(boss.role==='monster'?R.scoring.defaultEnemyReward:R.scoring.defaultBossReward)):0;
      if(win){st.tosses+=R.captureExtraToss;for(const id of g.ids)st.pieces[id].hp=Math.max(1,st.pieces[id].hp);}
      else{Object.assign(g,{pos:null,route:'outer',history:[]});for(const id of g.ids){const p=st.pieces[id];p.dead=false;p.attackFactor=p.healthFactor=1;p.hp=stats(p,st).maxHp;}}
      const result={bossId:boss.id,bossName:boss.name,groupName:name(g),playerMaxHp,bossMaxHp,playerHpBefore:before,playerHpAfter:playerAfter,bossHpBefore:bossBefore,bossHpAfter:boss.hp,win,caught:!win,reward,bossFirst,dead:false};
      yield {type:'battleEnd',title:boss.name,pos:boss.pos,delta:reward,win,caught:!win};return result;
    }
    function* enemyV2(st){
      const reports=[];
      for(const enemy of st.guards.filter(b=>b.kind==='scout'&&b.hp>0)){
        const blocked=new Set(['0','J','G','END',...obstacles(st),...st.guards.filter(b=>b!==enemy&&b.hp>0).map(b=>b.pos)]);
        const targets=living(st).filter(g=>g.pos!=null&&!blocked.has(g.pos)).map(g=>({g,path:boardPath(enemy.pos,g.pos,st,blocked)}))
          .filter(t=>t.path&&t.path.length-1<=enemy.visionRange).sort((a,b)=>a.path.length-b.path.length||a.g.id-b.g.id);
        const report={bossId:enemy.id,name:enemy.name,origin:enemy.pos,arrival:enemy.pos,path:[],battle:null};
        if(targets.length){const {path}=targets[0];if(path.length>1){const origin=enemy.pos;enemy.pos=path[1];report.path.push(enemy.pos);report.arrival=enemy.pos;yield {type:'step',id:enemy.id,origin,pos:enemy.pos,enemy:true};}
          const contact=living(st).find(g=>g.pos===enemy.pos);if(contact)report.battle=yield* fightV2(contact,enemy,st,true);}
        reports.push(report);
      }st.lastEnemyTurns=reports;return reports;
    }
    function masterV2(st){
      const cycle=Math.max(1,st.master?.cycle||3),turn=st.turn,tiles=currentPlan(st)?.tiles;if(!tiles||!turn)return;
      const plan=()=>{const pool=D.specialTiles.map(t=>t.id),old=tiles.length?tiles[Math.floor(rng(st)*tiles.length)]:null;
        const forbidden=new Set(['0','J','G','END',...obstacles(st),...st.guards.filter(b=>b.hp>0).map(b=>b.pos)]);
        const choices=board(st).nodes.filter(n=>!n.aliasOf&&!forbidden.has(n.id));if(!old&&!choices.length)return null;
        const pos=old?.pos||choices[Math.floor(rng(st)*choices.length)].id,kinds=pool.filter(k=>k!==old?.type),type=kinds[Math.floor(rng(st)*kinds.length)];
        return {turn:turn%cycle===0?turn:turn+1,pos,type,name:D.specialTiles.find(t=>t.id===type).name};};
      if(turn%cycle===0){const change=st.masterNext?.turn===turn?st.masterNext:plan();st.masterNext=null;if(!change)return;
        const old=tiles.find(t=>t.pos===change.pos);if(old)old.type=change.type;else tiles.push({pos:change.pos,type:change.type});return change;}
      if(cycle>=2&&(turn+1)%cycle===0)st.masterNext=plan();
    }
    function* resolutionV2(gid,routeId,st){
      const g=st.groups.find(x=>x.id===gid);if(routeId)st.pending.route=routeId;
      const origin=g.pos,beforeScore=st.score,weightBefore=weight(g,st),path=[],battles=[],initialSize=g.ids.length,groupName=name(g);
      const planned=st.lastRoll.skipped?[]:plan(g,st);let battle=null,value;
      if(!st.lastRoll.skipped){
        const p=st.pieces[carrier(g,st)],oldMax=stats(p,st).maxHp;p.attackFactor=st.pending.hand.attackX;p.healthFactor=st.pending.hand.healthX;sync(p,oldMax,st);
        const contact=()=>st.guards.find(b=>b.hp>0&&samePos(b.pos,g.pos));
        if(contact()){battle=yield* fightV2(g,contact(),st);battles.push(battle);}
        for(const step of planned){if(battle&&!battle.win||step.pos==='END')break;const from=g.pos;
          if(st.pending.hand.move<0)g.history.pop();else g.history.push({pos:g.pos,route:g.route});Object.assign(g,step);path.push(step);battle=null;
          yield {type:'step',id:g.id,origin:from,pos:g.pos,enemy:false};if(contact()){battle=yield* fightV2(g,contact(),st);battles.push(battle);}}
        const partner=path.length&&g.pos!=null&&st.groups.find(x=>x!==g&&samePos(x.pos,g.pos));
        if(partner){g.ids=[...g.ids,...partner.ids].sort((a,b)=>a-b);st.groups=st.groups.filter(x=>x!==partner);}
        if(g.pos==='G'&&!contact()){yield {type:'step',id:g.id,origin:'G',pos:'END',enemy:false};g.pos='END';path.push({pos:'END',route:g.route});}
        if(path.length&&g.pos!=null&&g.pos!=='END'&&!battle){const tile=currentPlan(st).tiles.find(t=>samePos(t.pos,g.pos)),effect=tile&&D.specialTiles.find(t=>t.id===tile.type);
          if(effect){const piece=st.pieces[carrier(g,st)],old=piece.hp;piece.hp=Math.max(1,Math.min(stats(piece,st).maxHp,piece.hp+(effect.heal||0)-(effect.damage||0)));piece.moveBonus=Math.min(3,piece.moveBonus+(effect.speed||0));
            yield {type:'tile',title:effect.name,delta:0,pos:g.pos,hpBefore:old,hpAfter:piece.hp,maxHp:stats(piece,st).maxHp};}}
      }
      value=scoreV2(st.pending,st,Math.max(initialSize,g.ids.length),g.pos,path.filter(p=>p.pos!=='END').length,origin,battle);
      if(st.lastRoll.skipped)value={...value,gain:0,n:0,cell_value:0};st.score=Math.max(0,st.score+value.gain);
      feedback(st,value.cell_label,value.gain,st.pending.hand.name,'settled');yield {type:'score',title:st.pending.hand.name+' × '+value.cell_label,value,delta:value.gain,pos:g.pos};
      const arrival=g.pos;
      if(g.pos==='END'){if(st.score>=st.target)for(const id of g.ids)st.pieces[id].settled=true;else Object.assign(g,{pos:null,route:'outer',history:[]});}
      let enemyTurns=[];if(st.score<st.target){enemyTurns=yield* enemyV2(st);const change=masterV2(st);if(change)yield {type:'tile',title:'게임마스터',detail:change.pos+' → '+change.name,pos:change.pos,delta:0};}
      const allBattles=[...battles,...enemyTurns.filter(t=>t.battle).map(t=>t.battle)];
      return {groupId:gid,groupName,origin,arrival,path,value,battle,battles:allBattles,enemyTurns,weightBefore,weightAfter:weight(g,st),scoreGain:st.score-beforeScore,
        turnEnd:{playerHp:g.ids.reduce((n,id)=>n+st.pieces[id].hp,0),playerMaxHp:g.ids.reduce((n,id)=>n+stats(st.pieces[id],st).maxHp,0),bossHp:battle?.bossHpAfter??null,bossMaxHp:battle?.bossMaxHp??null,field:field(st).name}};
    }
    function finishTurnV2(masterApplied){
      if(s.phase==='REWARD')return;
      if(!masterApplied&&s.score<s.target){drain(enemyV2(s));masterV2(s);}
      if(s.used.length)s.draw=shuffle([...s.draw,...s.used]);s.lastHand=s.pending?.hand?.id||s.lastHand;
      s.selected=[];s.pending=null;s.used=[];s.rolled=[];s.rollFaces=[];s.locked=[];s.rethrowsLeft=0;s.rethrowsUsed=0;
      if(s.score>=s.target){const raw=s.score,mult=1+(R.scoring.fastFinishPerToss||0)*Math.max(0,s.tosses);s.score=Math.floor(raw*mult+.5);
        const base=Math.max(1,Math.round(row().baseReward*s.trait.rewardX)),remaining=Math.floor(s.tosses*D.economy.perRemainingToss),i=interest(),overflow=s.score-s.target,bonus=Math.floor(overflow/C.overflowStep)*C.overflowCoins;
        s.reward={base,remaining,interest:i,overflow,bonus,sum:base+remaining+i+bonus,fastFinishMult:mult,fastFinishBonus:s.score-raw};s.phase='REWARD';
      }else s.phase=s.tosses<=0?'LOSE':'DRAW';touched();
    }
    function continueInfinite(){if(s.phase!=='DEMO_END')return false;s.demoCycle=(s.demoCycle||0)+1;s.completedRounds=[];s.phase='CHOICE';enterShop();touched();return true;}
    reset(C.defaultSeed);
    return {get state(){return s;},rounds:allRounds,difficulty,setDifficulty,isGrid,obstacles,lossNodes,moveLimit,moveRange,setMoveLimit,stickById,traitById,pieceTraitById,row,board,boardPath,normalTile,item,weight,boardPos,samePos,living,activeGroup,setActive,routeOptions,movementForecast,carrier,name,stats,field,currentPlan,sumTrait,calculate,poker,comboTable,toggleHints,outcomes,displayDistribution,conditionalOutcomes,frontProbability,handSynergy,scorePreview,interest,price,bossUnits,bossPlacements,risk,
      rulesV2,toggleLock,rethrow,confirmToss,continueInfinite,
      reset,chooseDeck,roundCards,resetRoundSelection,chooseRound,rerollRound,roundRefillCost,buyRoundRefill,chooseRisk,startRound,drawTurn,revealHand,handSize,select,swap,toss,plan,preview,commitMove,playMove,readyForNextRound,claimReward,enterShop,skipShop,nextRound,product,buy,reroll,rerollRemoveOffers,toggleDeck,saleRefund,removeItem,upgradeStick,capacity,upgradeDeckTrait,removeDeckTrait,upgradePiece,removePieceTrait,piggybackPlan,nextPieceCost,buyPiece,stickFuseChance,fuseSticks,pieceFuseChance,fusePieces,scenario,replaceState,reconcile,log,touched,sync,retune,updateRecord};
  }};
})();
