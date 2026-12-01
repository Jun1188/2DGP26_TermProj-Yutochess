/* Browser shell and scene editor. Rules/forecasts are shared in boxing-core.js. */
(() => {
  'use strict';
  const root=document.getElementById('boxingGame');
  const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num=v=>Math.floor(v||0).toLocaleString('ko-KR');
  const handOdds=(probabilities,id)=>probabilities[id];
  const percent=new Intl.NumberFormat('ko-KR',{style:'percent',maximumFractionDigits:1}).format;
  const fix=v=>Number(v).toFixed(2).replace(/0+$/,'').replace(/\.$/,'');
  function labelPos(p){
    if(p==null)return '출발 대기';
    if(p==='END')return '완주';
    if(p==='G')return '완주 관문';
    if(p==='J')return '귀환';
    if(p==='0')return '출발';
    if(p==='C')return '중앙 C';
    const str=String(p);
    let m;
    if((m=/^h(\d+)$/.exec(str)))return '가로 다리 '+m[1];
    if((m=/^v(\d+)$/.exec(str)))return '세로 다리 '+m[1];
    if((m=/^a(\d+)$/.exec(str)))return '지름길 A'+m[1];
    if((m=/^b(\d+)$/.exec(str)))return '지름길 B'+m[1];
    if((m=/^e(\d+)$/.exec(str)))return '빠른길 '+m[1]+(str==='e1'?' · 감점':'');
    if((m=/^w(\d+)$/.exec(str)))return '우회길 '+m[1];
    if((m=/^x(\d+)$/.exec(str)))return '확장 '+m[1];
    if(/^\d+$/.test(str))return '외곽 '+str+'번';
    return str+'번';
  }
  const button=(text,action,value='',off=false,css='')=>'<button type="button" class="'+css+'" data-action="'+action+'" data-value="'+esc(value)+'"'+(off?' disabled':'')+'>'+text+'</button>';
  let D,core,nodes,edit=false,selection='frame:ui',message='',forced='',hover=null,drag=null,timer=null,previewChoice=null,inspectedPos=null,boardWide=false,refreshingPreview=false,drawing=false,nextPreviewOpen=false,nextPreviewIndex=0,slotHandId='geol',slotPrevN=null,slotPrevEff=null,slotBlueSurgeAt=0,slotRedSurgeAt=0,fuseStickTarget=0,fuseStickMat=0,fusePieceTarget=0,fusePieceMat=1;
  const layout={scoreWidth:180,intelWidth:195,fontSize:14,accent:'#285d8f'};
  const layers={frame:true,pieces:true,guardians:true,threat:true,specials:true};
  const phaseNames={MENU:'메뉴·덱 특성',ROUND:'라운드 선택',TRAIT:'리스크 선택',PREP:'출전 윷 편집',DRAW:'윷 드로우',REVEAL:'손패 공개 대기',SELECT:'던질 윷 선택',MOVE:'갈림길·이동',RESOLVE:'이동·전투',REWARD:'라운드 결과',CHOICE:'상점 / 추가 이자',SHOP:'상점·성장',WIN:'런 완주',LOSE:'런 종료'};
  const s=()=>core.state;
  let splash='title',loading=null,throwing=null,turnStream=null,activeFx=null,animationFrame=0;
  let configDraft=null,configText=null,configSection='board';
  const developerKey='developer';
  const locked=()=>edit||drawing||!!throwing||!!turnStream||!!loading;
  let developerOpen=false,playPane='',playIndex=0,playContext='',selectedEffect=null,wagerIndex=0,notice=null,noticeTimer,mapOverview=true,deckReveal=false,freshDrawUids=new Set(),freshDrawTimer=null,battleView=null;
  const seenActs=new Set([1]);
  let shopReceipts=new WeakMap();
  const compact=()=>!edit&&!s().practice&&!developerOpen;
  const alerts=()=>D.presentation.alerts||{};
  function pane(next=''){
    playPane=next;
    playIndex=0;
  }
  function toggleHints(){core.toggleHints();render();}
  let lastHandClick=null;
  function clickHandCard(uid,trigger,pointer=true){
    const now=performance.now(),st=s();
    const double=pointer&&lastHandClick?.uid===uid&&now-lastHandClick.time<=350&&
      lastHandClick.context===playContext&&lastHandClick.phase===st.phase&&lastHandClick.turn===st.turn;
    if(double){
      lastHandClick=null;
      if(st.phase==='SELECT'&&!st.selected.includes(uid))core.select(uid);
      render();
      showHandDetail(uid,root.querySelector('[data-action="card"][data-value="'+uid+'"]')||trigger);
      return;
    }
    core.select(uid);
    lastHandClick=pointer?{uid,time:now,context:playContext,phase:st.phase,turn:st.turn}:null;
    selectedEffect=st.selected.includes(uid)?{uid,time:now}:null;
    if(compact()&&selectedEffect&&st.selected.length+st.rolled.length===4)announce('윷 결과 슬롯 4개 준비');
    render();
  }
  function announce(text,opening=false){
    clearTimeout(noticeTimer);
    notice={text,opening};
    noticeTimer=setTimeout(()=>{
      notice=null;
      root.querySelector('.yuto-notice')?.remove();
    },opening?2200:2600);
  }
  function noticeHtml(){
    if(!notice||activeFx||throwing)return '';
    return '<div class="yuto-notice'+(notice.opening?' yuto-opening':'')+'" role="status">'+
      (notice.opening?graphic('warning','burst',54)+'<strong>WARNING</strong> ':'')+esc(notice.text)+'</div>';
  }
  const reduced=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
  const assetBase=new URL('.',document.currentScript.src);
  function graphic(key,clip='idle',size=48){
    const object=D.presentation.sprites.objects[key];
    if(!object)return '';
    const animation=object.clips[clip]||Object.values(object.clips)[0];
    return '<span class="yuto-sprite" aria-hidden="true" data-sprite-frames="'+animation.frames+'" style="width:'+size+'px;height:'+size+'px;background:url(&quot;'+esc(new URL(object.file,assetBase).href)+'&quot;) 0 -'+animation.row*size+'px / '+Math.max(...Object.values(object.clips).map(c=>c.frames))*size+'px auto no-repeat"></span>';
  }
  function boardSprite(key,clip='idle',size=48){
    const object=D.presentation.sprites.objects[key];if(!object)return '';
    const spec=object.clips[clip]||Object.values(object.clips)[0],cell=D.presentation.sprites.cell;
    const columns=Math.max(...Object.values(object.clips).map(c=>c.frames));
    const idle=clip==='idle'&&spec.frames>1&&!reduced()?'<animate attributeName="viewBox" dur="1s" calcMode="discrete" repeatCount="indefinite" values="'+
      Array.from({length:spec.frames},(_,i)=>i*cell+' '+spec.row*cell+' '+cell+' '+cell).join(';')+'"/>':'';
    return '<svg class="yuto-board-sprite" data-sprite-idle="'+!!idle+'" data-sprite-frames="'+spec.frames+'" data-sprite-row="'+spec.row+'" x="'+(-size/2)+'" y="'+(-size/2)+'" width="'+size+'" height="'+size+'" viewBox="0 '+spec.row*cell+' '+cell+' '+cell+'" aria-hidden="true"><image href="'+esc(new URL(object.file,assetBase).href)+'" width="'+columns*cell+'" height="'+Object.keys(object.clips).length*cell+'"/>'+idle+'</svg>';
  }
  const lacquerArt=new Map();
  let lacquerLoad;
  function loadLacquerArt(){
    if(lacquerLoad)return lacquerLoad;
    const files=['pieces-disc-v2.png','fx-piece-hover.png','fx-piece-selected.png','tile-candidate-ring-v2.png','fx-dest-ring.png',
      ...['goblin','tiger','reaper'].flatMap(kind=>['enemy-'+kind+'-idle.png','enemy-'+kind+'-portrait.png']),
      ...['outer','fast','detour'].map(route=>'route-'+route+'-segments.png'),
      ...['normal','corner','blocked','bridge','shortcut','special','event','center','gate','finish','hazard','favored','start','extra','branch'].map(kind=>'tile-'+kind+'-v2.png'),
      ...['blue','red'].flatMap(color=>['ui-score-'+color+'.png',...[1,2,3].map(tier=>'flame-box-'+color+'-'+tier+'.png')])];
    lacquerLoad=Promise.all(files.map(file=>new Promise(resolve=>{
      const image=new Image();
      image.onload=()=>{if(image.naturalWidth&&image.naturalHeight)lacquerArt.set(file,image);resolve();};
      image.onerror=()=>resolve();
      image.src=new URL('assets/lacquer/'+file,assetBase).href;
    })));
    return lacquerLoad;
  }
  function lacquerFrame(file,column=0,row=0,columns=1,rows=1,width=28,height=width,idle=false){
    const image=lacquerArt.get(file);if(!image)return '';
    const cw=Math.floor(image.naturalWidth/columns),ch=Math.floor(image.naturalHeight/rows);
    if(!cw||!ch)return '';
    const animation=idle&&!reduced()?'<animate attributeName="viewBox" dur="1s" calcMode="discrete" repeatCount="indefinite" values="0 0 '+cw+' '+ch+';'+cw+' 0 '+cw+' '+ch+'"/>':'';
    return '<svg class="yuto-board-sprite yuto-lacquer-frame" x="'+(-width/2)+'" y="'+(-height/2)+'" width="'+width+'" height="'+height+'" viewBox="'+column*cw+' '+row*ch+' '+cw+' '+ch+'" preserveAspectRatio="none" aria-hidden="true"><image href="'+esc(image.src)+'" width="'+image.naturalWidth+'" height="'+image.naturalHeight+'"/>'+animation+'</svg>';
  }
  function enemyBoardSprite(kind,clip,size=28){
    return (clip==='idle'?lacquerFrame('enemy-'+kind+'-idle.png',0,0,2,1,size,size,true):'')||boardSprite(kind,clip,size);
  }
  function enemyPortrait(kind,clip='idle',size=68){
    const image=lacquerArt.get('enemy-'+kind+'-portrait.png');
    return image?'<img class="yuto-enemy-portrait" src="'+esc(image.src)+'" width="'+size+'" height="'+size+'" alt="" aria-hidden="true">':graphic(kind,clip,size);
  }
  function boardPiece(group,count,clip){
    const row=[1,2,0,3][core.carrier(group)%4],selected=group.id===core.activeGroup()?.id;
    const column=count>1?Math.min(5,count+1):selected?2:0;
    const base=lacquerFrame('pieces-disc-v2.png',column,row,6,4);
    if(!base)return boardSprite(['pawn','scout','trailScout','pawn'][core.carrier(group)%4],clip,28);
    const highlight=selected?lacquerFrame('fx-piece-selected.png'):'';
    const hot=lacquerFrame('pieces-disc-v2.png',count>1?column:1,row,6,4)+lacquerFrame('fx-piece-hover.png');
    return '<g class="yuto-disc'+(selected?' is-selected':'')+'"><g class="yuto-disc-base">'+base+highlight+'</g><g class="yuto-disc-hover">'+hot+'</g></g>';
  }
  function routeSegment(route,a,b){
    const dx=b[0]-a[0],dy=b[1]-a[1],column=!dy?0:!dx?1:dx*dy>0?2:3;
    const art=lacquerFrame('route-'+route+'-segments.png',column,0,4,1,Math.max(8,Math.abs(dx)),Math.max(8,Math.abs(dy)));
    return art?'<g transform="translate('+((a[0]+b[0])/2)+','+((a[1]+b[1])/2)+')" pointer-events="none">'+art+'</g>':'';
  }
  const moveClip=key=>D.presentation.sprites.objects[key]?.clips.move?'move':'walk';
  function coinArt(uid,clip,size=48){
    const coin=core.stickById[core.item(uid).type];
    return graphic(coin.sprite||(coin.rank===null?'joker':'coin'),clip,size);
  }
  let boardKind='',scoreSnapshot=null,feedbackKey='',scoreFrames=[],scoreEvents=[],tempFxEnabled=true;
  const scoreKind=source=>({'윷가락':'roll','일반 칸':'tile','특수칸':'special','업기':'stack','전투':'combat','판 전체':'field','빅 기믹':'field','완주':'finish','완주 정산':'finish'})[source]||'field';
  const signedScore=n=>(n>=0?'+':'−')+num(Math.abs(n));
  function tempScoreBurst(el,power,loss,kind,elapsed=0) {
    if(!tempFxEnabled)return;
    const host=el.parentElement,layer=document.createElement('span');
    layer.innerHTML=graphic(kind==='combat'?'impact':'score','burst',48);
    const fx=layer.firstElementChild;
    if(!fx)return;
    host.classList.add('box-temp-fx-anchor');
    fx.className='yuto-sprite box-temp-score-fx '+(loss?'loss':'gain')+' kind-'+kind;
fx.setAttribute('aria-hidden','true');host.append(fx);
    const distance=(loss?1:-1)*(4+power*3),scale=kind==='finish'?1.2:1;
    const animation=fx.animate([{opacity:0,transform:'translateY(0) scale(.35)'},{opacity:.65,transform:'translateY('+distance/2+'px) scale('+scale+')',offset:.3},{opacity:0,transform:'translateY('+distance+'px) scale('+(scale+.15*power)+')'}],{duration:600,easing:'linear'});
    animation.currentTime=elapsed;animation.finished.catch(()=>{}).finally(()=>fx.remove());
  }
  function syncBoard() {
    const r=core.row();
    const kind=core.isGrid()?'grid:'+r.id:r?.boardVariant?'var:'+r.boardVariant:r?.type==='boss'?'expanded':'standard';
    const source=core.board();
    if(boardKind!==kind||syncBoard.source!==source){nodes=Object.fromEntries(source.nodes.map(n=>[n.id,{...n}]));boardKind=kind;syncBoard.source=source;selection='frame:ui';inspectedPos=null;previewChoice=null;}
    const boardObject={...source,nodes:Object.values(nodes)},key=JSON.stringify(boardObject);
    if(syncBoard.key!==key){
      const geometry=window.YutoBoardLayout.layout(boardObject,[0,0,920,540]);
      syncBoard.geometry=geometry;syncBoard.key=key;
    }
    return syncBoard.geometry;
  }
  function boardPoint(pos) {
    const [x,y]=(syncBoard.geometry||syncBoard()).nodes[pos??'0'].center;
    return [x,540-y];
  }
  function boardHit(event) {
    const svg=event.target.closest('svg[data-board-layout]'),matrix=svg?.getScreenCTM();
    if(!matrix)return null;
    const p=new DOMPoint(event.clientX,event.clientY).matrixTransform(matrix.inverse());
    return window.YutoBoardLayout.hit_test(syncBoard(),p.x,540-p.y);
  }
  const bounds=()=>{
    const expanded=core.row()?.type==='boss'&&!core.isGrid(), all=Object.values(nodes||{});
    return {x:Math.max(core.isGrid()?6.5:expanded?7.65:5.65,...all.map(n=>n.x)),y:Math.max(core.isGrid()?8.5:expanded?9.3:7.3,...all.map(n=>n.y))};
  };

  const inventoryOptions=(empty=false)=> (empty?'<option value="0">교체 없이 보관</option>':'')+s().collection.map(i=>'<option value="'+i.uid+'">'+esc(core.stickById[i.type].name)+' #'+i.uid+' +'+i.level+'</option>').join('');
  // Inline SVG uses a fixed palette of shapes, so no image request or font glyph is required.
  const iconShapes={
    circle:'<circle cx="12" cy="12" r="8"/>',diamond:'<path d="M12 2 22 12 12 22 2 12Z"/>',triangle:'<path d="m12 3 10 18H2Z"/>',square:'<rect x="4" y="4" width="16" height="16" rx="2"/>',
    tree:'<path d="m12 2-7 8h4l-6 7h8v5h2v-5h8l-6-7h4Z"/>',mark:'<path d="m6 6 12 12M18 6 6 18"/>',reverse:'<path d="m9 5-6 6 6 6M3 11h12a5 5 0 0 1 0 10"/>',bamboo:'<path d="M9 2v20M15 2v20M7 7h10M7 16h10m-2-5 6-3M9 13l-6-3"/>',
    flame:'<path d="M12 2c1 6 7 7 7 13a7 7 0 0 1-14 0c0-3 2-5 4-7 0 4 3 4 3-6Z"/>',iron:'<path d="M4 6h16l2 12H2ZM8 6v12M16 6v12"/>',feather:'<path d="M5 19C0 8 15 0 21 3c1 7-4 17-16 16Zm0 0 12-12M5 19l-2 3"/>',twin:'<rect x="3" y="4" width="7" height="16" rx="3"/><rect x="14" y="4" width="7" height="16" rx="3"/>',
    coin:'<circle cx="12" cy="12" r="9"/><path d="M9 9h6v6H9Z"/>',anvil:'<path d="M2 6h20l-5 6h-3v5h4v4H6v-4h4v-5H6Z"/>',dragon:'<path d="m3 20 5-4-3-5 6-3 3-6 2 5 6 1-5 5-4-1 1 6-6 4M17 8h1"/>',star:'<path d="m12 2 3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1Z"/>',
    shield:'<path d="m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6Z"/>',sword:'<path d="m5 19 3-3m-4-2 6 6M8 16 20 4l-1 6-9 8"/>',heart:'<path d="M12 21 3 12C-2 5 8-1 12 7c4-8 14-2 9 5Z"/>',stack:'<path d="m12 2 10 6-10 6L2 8Zm-10 10 10 6 10-6M2 16l10 6 10-6"/>',speed:'<path d="m10 4 8 8-8 8M2 8h6M2 12h4M2 16h6"/>',plus:'<path d="M12 4v16M4 12h16"/>',multiply:'<path d="m5 5 14 14M19 5 5 19"/>',moon:'<path d="M19 17A9 9 0 0 1 7 4a9 9 0 1 0 12 13Z"/>',wave:'<path d="M2 8q5-6 10 0t10 0M2 16q5-6 10 0t10 0"/>',gate:'<path d="M3 22V3h18v19M8 22V8h8v14M1 3h22"/>'
  };
  const iconBody=key=>iconShapes[key]||iconShapes.star;
  const icons=(entry,label='')=>'<span class="box-icons" role="img" aria-label="'+esc(label||entry?.name||'능력')+'" title="'+esc(entry?.effect||label||entry?.name||'')+'">'+(entry?.icons||['star']).map(key=>'<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'+iconBody(key)+'</svg>').join('')+'</span>';
  const pieceIcon=id=>icons({icons:[D.presentation.pieceIcons[id]],name:'말 '+'ABCD'[id]},'말 '+'ABCD'[id]);
  const groupIcons=g=>g.ids.map(pieceIcon).join('');
  const pathKey=r=>r.hand.id+':'+r.route;
  const previewAttrs=(gid,key)=>' data-preview-group="'+gid+'" data-preview-key="'+esc(key)+'"';
  const previewButton=(text,action,value,gid,key,off=false,css='')=>button(text,action,value,off,css).replace(' data-action=',previewAttrs(gid,key)+' data-action=');
  function movementRows(g=core.activeGroup()) {
    const rows=core.movementForecast(g),odds=s().selected.length===4?core.outcomes(s().selected):null;
    return rows.filter(r=>!odds||odds.rows.some(v=>v.hand.id===r.hand.id&&v.p>0));
  }
  function pathContext() {
    if(edit||!['SELECT','MOVE'].includes(s().phase)||(s().phase==='SELECT'&&s().selected.length!==4))return null;
    const valid=previewChoice?.revision===s().revision&&previewChoice.phase===s().phase;
    const g=valid?core.living().find(g=>g.id===previewChoice.groupId)||core.activeGroup():core.activeGroup();
    if(!g)return null;
    const rows=movementRows(g),key=valid?previewChoice.key:null;
    const row=rows.find(r=>pathKey(r)===key)||null;
    return {group:g,rows,row,projection:s().phase==='MOVE'&&row?core.preview(g.id,row.route):null};
  }
  function spaceInfo(pos) {
    const boss=s().guards.find(b=>b.hp>0&&core.samePos(b.pos,pos)),tile=core.currentPlan()?.tiles.find(t=>core.samePos(t.pos,pos));
    const effect=tile&&D.specialTiles.find(t=>t.id===tile.type);
    const parts=[];
    if(pos==null)parts.push('출발 대기. 1번 방향으로 나가 코스를 돌아야 합니다.');
    if(pos==='0')parts.push('출발 0 / 귀환 J의 공용 위치. 미출발 말은 1번으로, 코스를 돌아온 말은 J에서 G로 갑니다.');
    if(pos==='J')parts.push('귀환 지점. 다음은 완주 관문 G입니다.');
    if(pos==='G')parts.push('강제 정지. 수문장을 처치한 뒤 완주 점수를 정산합니다.');
    if(pos==='END')parts.push('완주한 말의 weight만 한 번 정산합니다.');
    if(boss)parts.push(boss.name+' · HP '+num(boss.hp)+' / 공격 '+num(core.stats(boss).attack)+' · '+gimmickText(boss));
    if(effect)parts.push(effect.symbol+' '+effect.name+' · '+effect.effect+' (진입할 때 발동)');
    if(core.board().branchOnStop[pos])parts.push('갈림길. 이 칸에서 다음 이동을 시작할 때 길을 고릅니다.');
    if(!parts.length){const tile=core.normalTile(pos);parts.push('일반 칸 · 도착 보유점수 '+(tile?.weight>=0?'+':'')+(tile?.weight??0)+'. 같은 칸의 아군과 합류하면 업기 효과를 받습니다.');}
    return parts.join(' ');
  }
  function arrivalNotes(r) {
    const st=s(),plan=core.currentPlan(),notes=[],encounters=new Set();
    function describeEnemy(pos,label){
      const enemy=st.guards.find(b=>b.hp>0&&core.samePos(b.pos,pos));
      if(!enemy||encounters.has(enemy.id))return;
      encounters.add(enemy.id);notes.push(label+' '+enemy.name+' 강제 전투');
    }
    describeEnemy(r.origin,'현재 칸');
    for(const step of r.path){
      describeEnemy(step.pos,labelPos(step.pos));
      const tile=plan?.tiles.find(t=>core.samePos(t.pos,step.pos));
      const effect=tile&&D.specialTiles.find(t=>t.id===tile.type);
      if(effect)notes.push(labelPos(step.pos)+' '+effect.name+(encounters.size?' · 생존 시 발동':' 발동'));
    }
    if(core.living().some(g=>g.id!==r.groupId&&core.samePos(g.pos,r.arrival)))notes.push('업기 합류');
    if(r.path.some(step=>step.pos==='G'))notes.push('관문 도착');
    return notes.join(' · ')||'일반 이동';
  }
  function routeInspector() {
    if(inspectedPos!=null)return '<b>'+esc(labelPos(inspectedPos))+' · 칸 안내</b><p>'+esc(spaceInfo(inspectedPos))+'</p>'+button('이동 경로로 돌아가기','clear-preview');
    const ctx=pathContext(),r=ctx?.row,p=ctx?.projection;
    if(!r)return '';
    const path=p?.path||r.path,positions=[r.origin,...path.map(step=>step.pos)].map(labelPos).join(' → ');
    const notes=r.skipped?'이동할 수 있는 말이 없습니다.':arrivalNotes({...r,path,arrival:p?p.arrival:r.arrival});
    const enemyCount=p?.battles.filter(b=>b.bossFirst).length??0;
    const routeCount=(p?.battles.length??0)-enemyCount;
    const battles=[];
    if(routeCount)battles.push('경로 전투 '+routeCount+'회');
    if(enemyCount)battles.push('적 턴 선공 '+enemyCount+'회');
    if(battles.length)battles.push('내기 없이 예상한 턴말 아군 HP '+num(p.turnEnd.playerHp));
    return '<b>말 '+esc(r.groupName)+' · '+esc(r.hand.name)+' / '+esc(r.routeName||'현재 길')+'</b>'+
      '<p class="box-path-itinerary">'+esc(positions)+'</p><strong>'+esc(notes)+'</strong>'+
      (battles.length?'<p>'+battles.join(' · ')+'</p>':'');
  }
  function mapTools() {

    return '<div class="box-map-toolbar"><b>보드 살펴보기</b>'+'<span class="box-muted">전체 지도</span> '+button(nextPreviewOpen?'다음 칸 닫기':'다음 칸 보기','toggle-next','',locked()).replace(' data-action=', ' aria-expanded="'+nextPreviewOpen+'" aria-controls="boxNextPanel" data-action=')+' '+button('미리보기 지우기','clear-preview')+(s().master?'<small>마스터 갱신 '+(s().master.cycle-s().turn%s().master.cycle)+'턴 뒤</small>':'')+'<details data-box-detail="map-help"><summary>칸 범례 · 조작</summary><p>● 내 말　■ 보스　◇ 특수칸</p><p>기물: 현재 칸　선택지에 커서를 올릴 때만 경로 표시　화살촉: 최종 도착점</p><p>칸을 누르면 효과를 확인합니다. Tab으로 초점 이동, 경로 보기에서 Enter로 미리보기, 이동 버튼으로 선택, Esc로 미리보기 지우기. 손패에서 Space로 선택한 코인을 던집니다. 보드는 항상 전체 지도를 표시합니다.</p><p>적이 있는 칸에 들어가면 강제 전투가 시작됩니다. 같은 칸의 특수칸은 전투 뒤 발동합니다. 보스는 제자리를 지키고 몬스터는 시야 안 가장 가까운 말에 한 칸 접근합니다.</p></details></div>';
  }
  function refreshPathPreview() {
    if(refreshingPreview)return;refreshingPreview=true;
    try {
      const svg=root.querySelector('.box-map-viewport > svg,.yuto-main-board .box-map-viewport > div > svg'),focused=document.activeElement;
      const restore=svg?.contains(focused)?{action:focused.dataset.action,value:focused.dataset.value}:null;
      if(svg)svg.outerHTML=board();
      const panel=root.querySelector('#boxRouteInspector');if(panel)panel.innerHTML=routeInspector();
      const ctx=pathContext();
      for(const el of root.querySelectorAll('[data-preview-key]')){
        const selected=!!ctx?.row&&+el.dataset.previewGroup===ctx.group.id&&el.dataset.previewKey===pathKey(ctx.row);
        el.classList.toggle('box-previewing',selected);
        if(el.dataset.action==='preview-path')el.setAttribute('aria-pressed',String(selected));
      }
      if(restore)[...root.querySelectorAll('.box-board [data-action]')].find(el=>el.dataset.action===restore.action&&el.dataset.value===restore.value)?.focus({preventScroll:true});
    }finally{refreshingPreview=false;}
  }
  function showPathPreview(gid,key,mode='pointer') {
    if(!key||refreshingPreview||locked()||!['SELECT','MOVE'].includes(s().phase))return;
    if(previewChoice?.revision===s().revision&&previewChoice.groupId===gid&&previewChoice.key===key&&previewChoice.mode===mode&&inspectedPos==null)return;
    previewChoice={groupId:gid,key,mode,revision:s().revision,phase:s().phase};inspectedPos=null;refreshPathPreview();
  }
  function movementPanel() {
    if(!nextPreviewOpen)return '<section id="boxNextPanel" hidden></section>';
    const st=s(),g=core.activeGroup();
    const rows=g&&['SELECT','MOVE'].includes(st.phase)&&(st.phase==='MOVE'||st.selected.length===4)?movementRows(g):[];
    if(!rows.length)return '<section id="boxNextPanel" class="box-next-panel" aria-label="다음 칸 예측"><h4>다음 칸</h4><p class="box-muted">손패에서 윷 4개를 고르면 이동 후보를 확인할 수 있습니다.</p></section>';
    nextPreviewIndex=Math.min(nextPreviewIndex,rows.length-1);
    const r=rows[nextPreviewIndex],key=pathKey(r),off=locked();
    return '<section id="boxNextPanel" class="box-next-panel" aria-label="다음 칸 예측"><h4>다음 칸</h4><div class="box-preview-pager">'+button('Previous','previous-next','',off||nextPreviewIndex===0)+'<span aria-live="polite">'+(nextPreviewIndex+1)+' / '+rows.length+'</span>'+button('Next','next-next','',off||nextPreviewIndex===rows.length-1)+'</div><article class="box-next-candidate"'+previewAttrs(g.id,key)+'><b>'+esc(r.hand.name)+' · '+esc(r.routeName||'현재 길')+'</b><p>말 '+esc(r.groupName)+' · '+esc(labelPos(r.origin))+'에서</p><strong>'+esc(r.skipped?'이동 없음':labelPos(r.arrival))+'</strong><p>'+esc(r.skipped?'움직일 수 있는 말이 없습니다.':r.path.length+'칸 이동 · '+arrivalNotes(r))+'</p>'+previewButton('경로 보기','preview-path',key,g.id,key,off,'box-preview-choice')+'</article><small>후보 위에 커서를 올리면 경로를 표시합니다. 후보 넘기기는 이동하지 않습니다.</small></section>';
  }
  function captureScoreEvents() {
    const st=s(),time=performance.now(),rows=st.lastFeedback||[];
    const key=st.seed+':'+st.round+':'+st.turn+':'+JSON.stringify(rows);
    const sameRun=scoreSnapshot&&scoreSnapshot.seed===st.seed&&scoreSnapshot.round===st.round;
    if(!sameRun)scoreEvents=[];
    if(feedbackKey===key&&sameRun)return;
    feedbackKey=key;
    if(!sameRun)return;
    scoreEvents=scoreEvents.filter(e=>time<e.start+600);
    let start=Math.max(time,scoreEvents.length?scoreEvents.at(-1).start+650:time);
    for(const row of rows.filter(r=>Number.isFinite(r.delta)&&r.delta!==0)){
      const metric=row.metric||'live',amount=Math.abs(row.delta),ratio=amount/Math.max(1,scoreSnapshot[metric]);
      const power=amount>=1000||ratio>=.5?3:amount>=100||ratio>=.15?2:1;
      scoreEvents.push({...row,metric,power,start});start+=650;
    }
  }
  function metricEvents(metric) {
    return '<div class="box-metric-events" aria-live="polite">'+scoreEvents.map((r,i)=>r.metric===metric?'<span data-score-event="'+i+'" class="'+(r.delta<0?'loss':'gain')+' score-source-'+scoreKind(r.source)+'" title="'+esc(r.label||'')+'">'+esc(r.source)+' '+signedScore(r.delta)+'</span>':'').join('')+'</div>';
  }
  function animateScores() {
    const st=s(),now={seed:st.seed,round:st.round,live:core.living().reduce((n,g)=>n+core.weight(g),0),settled:st.score,needed:Math.max(0,st.target-st.score)};
    const previous=scoreSnapshot;scoreSnapshot=now;
    if(!previous||previous.seed!==now.seed||previous.round!==now.round)return;
    const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches,time=performance.now();
    for(const [index,row] of scoreEvents.entries()){
      const elapsed=time-row.start;if(elapsed>=600)continue;
      const metrics=[...root.querySelectorAll('[data-score-metric="'+row.metric+'"]')],badges=[...root.querySelectorAll('[data-score-event="'+index+'"]')];
      if(!metrics.length||reduced)continue;
      const power=row.power,kind=scoreKind(row.source);
      const lift=(row.delta>0?-1:1)*power*3,shake=kind==='combat'?power*3:0,scale=1+power*(kind==='finish'||kind==='stack'?0.12:0.06);
      const color=row.delta<0?'var(--red)':'var(--green)',tilt=kind==='special'?power:0;
      const frames=[{transform:'translate(0,0) scale(1) rotate(0deg)'},{color,transform:'translate('+shake+'px,'+lift+'px) scale('+scale+') rotate('+tilt+'deg)',offset:.35},{color,transform:'translate('+(-shake)+'px,0) scale(1.03) rotate('+(-tilt)+'deg)',offset:.65},{transform:'translate(0,0) scale(1) rotate(0deg)'}];
      for(const el of metrics){el.classList.add('box-score-number-change');tempScoreBurst(el,power,row.delta<0,kind,elapsed);}
      for(const target of [...metrics,...badges])target.animate(frames,{duration:600,easing:'linear'}).currentTime=elapsed;
    }
    for(const el of root.querySelectorAll('[data-score-metric]')){
      const metric=el.dataset.scoreMetric,delta=now[metric]-previous[metric];if(!Number.isFinite(delta)||delta===0)continue;
      const badge=document.createElement('small');badge.className='box-score-delta';badge.textContent=(delta>0?'↑ +':'↓ −')+num(Math.abs(delta));el.after(badge);
      if(reduced)continue;
      const duration=550,start=performance.now(),from=previous[metric];
      function tick(time){const t=Math.min(1,(time-start)/duration),ease=t;el.textContent=num(from+delta*ease);if(t<1)scoreFrames.push(requestAnimationFrame(tick));else el.textContent=num(now[metric]);}
      scoreFrames.push(requestAnimationFrame(tick));
    }
  }
  function summary() {
    const st=s(),live=core.living().reduce((n,g)=>n+core.weight(g),0);
    return '<div class="box-metrics simple"><div><small>보유점수 · 말 합계</small><b data-score-metric="live">'+num(live)+'</b><span>완주 확정 <strong data-score-metric="settled">'+num(st.score)+'</strong></span>'+metricEvents('live')+metricEvents('settled')+'</div><div><small>남은 필요 점수</small><b data-score-metric="needed">'+num(Math.max(0,st.target-st.score))+'</b><span>목표 '+num(st.target)+'</span></div><div><small>재화 / 이번 예상 이자</small><b>'+st.coins+' <em>+'+core.interest()+'</em></b><span>다음 기본 목표 '+(core.rounds[st.round+1]?num(core.rounds[st.round+1].target):'최종 라운드')+'</span></div></div><details class="box-metric-details"><summary>완주 가정 점수 보기</summary><p>정산+현재 말 '+num(st.score+live)+' / 전원 완주 가정 부족 '+num(Math.max(0,st.target-st.score-live))+'. 승리 판정은 실제 완주 정산으로 합니다.</p></details>';
  }
  function masterPanel() {
    const st=s();if(!st.master)return '';
    const plan=core.currentPlan(),active=core.field(),director=st.master.director;
    if(director){
      const config=D.gameMaster.director,spent=director.beat>=config.beats.length;
      return '<div class="box-master"><b>게임마스터 · '+icons(active)+esc(active.name)+'</b><span>'+esc(active.effect)+
        '</span><small>남은 개입 자원 '+director.budget+' · '+(spent?'이번 라운드 개입 종료':'다음 개입 판단까지 '+(st.master.cycle-st.turn%st.master.cycle)+'턴')+'</small><details><summary>현재 특수칸</summary><p>'+
        plan.tiles.map(t=>esc(labelPos(t.pos))+' '+esc(D.specialTiles.find(e=>e.id===t.type).name)).join(' / ')+'</p></details></div>';
    }
    const next=st.master.plans[(st.master.index+1)%st.master.plans.length],future=D.roundTraits.find(t=>t.id===next.roundTraitId);
    return '<div class="box-master"><b>'+((core.row().type==='boss'?'빅 라운드':'일반 크기')+' · 외곽 '+(core.board().routes.outer.length-3)+'칸'+(core.row().type==='boss'?' / 갱신 충격 HP -'+core.row().pulseDamage:''))+'</b><b>게임 마스터 · '+icons(active)+esc(active.name)+'</b><span>'+esc(active.effect)+'</span><small>다음 갱신 '+(st.master.cycle-st.turn%st.master.cycle)+'턴 뒤 · 다음 판 전체 특성 '+esc(future.name)+'</small><details><summary>특수칸과 다음 갱신 예고</summary><p>현재 '+plan.tiles.map(t=>esc(labelPos(t.pos))+' '+esc(D.specialTiles.find(e=>e.id===t.type).name)).join(' / ')+'</p><p>다음 '+next.tiles.map(t=>esc(labelPos(t.pos))+' '+esc(D.specialTiles.find(e=>e.id===t.type).name)).join(' / ')+'</p><p>'+esc(future.effect)+'</p></details></div>';
  }
  function forecast(p) {
    if(!p)return '<p class="box-muted">말을 선택하면 경로와 교전을 예측합니다.</p>';
    const effects=p.events.filter(e=>e.type==='tile');
    const encounter=b=>'<div class="box-forecast-versus"><div><b>말 '+esc(b.groupName)+'</b><span>HP '+num(b.playerHpBefore)+' → '+num(b.playerHpAfter)+
      '</span></div><b>VS</b><div><b>'+esc(b.bossName)+'</b><span>HP '+num(b.bossHpBefore)+' → '+num(b.bossHpAfter)+
      '</span></div></div><p>'+(b.bossFirst?'적 선공':'아군 선공')+' · '+(b.dead?'아군 사망':'적 처치')+'</p>';
    return '<div class="box-forecast"><h4>'+esc(p.groupName)+' → '+esc(labelPos(p.arrival))+'</h4>'+
      (p.battles.length?p.battles.map(encounter).join(''):'<p>예상 교전 없음</p>')+
      (effects.length?'<p class="box-forecast-effects">'+effects.map(e=>esc(e.title+(e.detail?' · '+e.detail:''))).join('<br>')+'</p>':'')+
      '<p>턴말 아군 HP '+num(p.turnEnd.playerHp)+'</p><details><summary>상세 weight·정산 예측</summary><p class="box-equation">'+
      num(p.value.n)+' × '+num(p.value.m)+' × '+fix(p.value.x)+' = +'+num(p.value.gain)+' W</p><p>묶음 weight '+num(p.weightBefore)+
      ' → '+num(p.weightAfter)+' · 완주 정산 +'+num(p.scoreGain)+'</p></details><small>코인을 걸지 않았을 때의 예상 결과입니다.</small></div>';
  }
  function roster() {
    const st=s(),active=core.activeGroup();
    const card=g=>{
      const hp=g.ids.reduce((n,id)=>n+st.pieces[id].hp,0),max=g.ids.reduce((n,id)=>n+core.stats(st.pieces[id]).maxHp,0);
      const atk=g.ids.reduce((n,id)=>n+core.stats(st.pieces[id]).attack,0),p=st.pieces[core.carrier(g)];
      return '<b>'+groupIcons(g)+' 말 '+esc(core.name(g))+'</b><span>'+esc(labelPos(g.pos))+'</span><strong class="box-weight-number">'+num(core.weight(g))+' <small>점</small></strong><span class="box-mini-hp"><i style="width:'+Math.min(100,hp/max*100)+'%"></i></span><span>HP '+num(hp)+' / '+num(max)+'</span><small>공격 '+num(atk)+' · 이동속도 '+(p.moveSpeed+(p.moveBonus||0)+core.field().speedBonus)+'</small><span>'+g.ids.flatMap(id=>st.pieces[id].traits).map(id=>icons(core.pieceTraitById[id])).join('')+'</span>';
    };
    return '<span class="box-eyebrow">ACTIVE PIECE</span><h4>이번에 움직일 말</h4><div class="box-active-traits">'+st.deckTraits.map(t=>icons(core.traitById[t.id])).join('')+'</div>'+(active?'<div class="box-active-piece">'+card(active)+'</div>':'<p>진행할 말이 없습니다.</p>')+'<p class="box-muted">던지면 이 말이 바로 이동합니다.<br>보유점수는 완주할 때 확정됩니다.</p><details data-box-detail="pieces"><summary>던지기 전 다른 말 선택</summary><div class="box-roster">'+core.living().map(g=>'<button type="button" data-action="active" data-value="'+g.id+'" aria-pressed="'+(g.id===active?.id)+'"'+(locked()||!['DRAW','REVEAL','SELECT'].includes(st.phase)?' disabled':'')+'>'+card(g)+'</button>').join('')+'</div></details>'+st.pieces.filter(p=>p.dead).map(p=>'<p class="box-dead">말 '+'ABCD'[p.id]+' 사망</p>').join('');
  }
  function board() {
    const geometry=syncBoard(),st=s(),active=core.activeGroup(),ctx=pathContext(),xy=boardPoint,walls=core.obstacles(),losses=core.lossNodes();
    const canPickDest=st.phase==='MOVE'&&!turnStream&&!edit&&!!active,destByPos=new Map();
    if(canPickDest)for(const option of core.routeOptions(active)){
      const pos=option.path.at(-1)?.pos;
      if(pos&&!destByPos.has(pos))destByPos.set(pos,option);
    }
    const colors={outer:'#8ec6f5',fast:'#87e0b3',detour:'#f7c46d'};
    const line=(a,b,color,width=2,dash='')=>'<line x1="'+a[0]+'" y1="'+a[1]+'" x2="'+b[0]+'" y2="'+b[1]+'" style="stroke:'+color+';stroke-width:'+width+';stroke-dasharray:'+dash+';fill:none" pointer-events="none"/>';
    const circle=(x,y,r,color,width=1)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" style="fill:none;stroke:'+color+';stroke-width:'+width+'" pointer-events="none"/>';
    const polygon=(x,y,r,count,color,rotation=0)=>'<polygon points="'+Array.from({length:count},(_,i)=>[x+r*Math.cos(rotation+i*Math.PI*2/count),y+r*Math.sin(rotation+i*Math.PI*2/count)].join(',')).join(' ')+'" style="fill:none;stroke:'+color+';stroke-width:2" pointer-events="none"/>';
    const arc=(x,y,r,start,end,color)=>{
      const a=start*Math.PI/180,b=end*Math.PI/180;
      return '<path d="M'+(x+r*Math.cos(a))+' '+(y+r*Math.sin(a))+' A'+r+' '+r+' 0 0 1 '+(x+r*Math.cos(b))+' '+(y+r*Math.sin(b))+'" style="fill:none;stroke:'+color+';stroke-width:2" pointer-events="none"/>';
    };
    const hpPlate=(ratio,enemy=false)=>'<g class="box-hp-bar '+(enemy?'is-enemy':'is-ally')+'" pointer-events="none" transform="translate(0,-11)"><rect x="-17" y="-2" width="34" height="5" rx="1" class="box-hp-track"/><rect x="-16" y="-1" width="'+Math.round(32*ratio)+'" height="3" class="box-hp-fill '+(enemy?'is-enemy':ratio<=.3?'is-low':'is-ally')+'"/></g>';
    let base='<image href="'+esc(new URL('assets/lacquer/ui-board-frame.png',assetBase).href)+'" x="0" y="0" width="920" height="540" preserveAspectRatio="none" pointer-events="none"/>',enemy='',units='',threat='',preview='',specials='',dests='',rings='';
    const occupied=new Set([...st.guards.map(g=>g.pos),...st.groups.filter(g=>g.pos!=null||g.id===active?.id).map(g=>g.pos??'0')]);
    for(const edge of geometry.edges){
      const a=xy(edge.source),b=xy(edge.target),color=colors[edge.route],length=Math.hypot(b[0]-a[0],b[1]-a[1]);
      const dx=(b[0]-a[0])/length,dy=(b[1]-a[1])/length;
      const routeArt=routeSegment(edge.route,a,b);
      base+=routeArt||line(a,b,color,4,edge.route==='detour'?'8 4':'none');
      if(!routeArt&&edge.route==='fast')for(const offset of [-3,3]){
        const x=(a[0]+b[0])/2+offset*dx,y=(a[1]+b[1])/2+offset*dy;
        base+=line([x-5*dy,y+5*dx],[x+5*dy,y-5*dx],color);
      }
      if(edge.source==='END'||edge.target==='END'){
        const end=xy('END'),other=edge.source==='END'?b:a,l=Math.hypot(end[0]-other[0],end[1]-other[1]);
        const ux=(end[0]-other[0])/l,uy=(end[1]-other[1])/l,tip=[end[0]-22*ux,end[1]-22*uy];
        for(const side of [-1,1])base+=line(tip,[tip[0]-6*ux-side*3*uy,tip[1]-6*uy+side*3*ux],'var(--yuto-jade,#b4dfbb)');
      }
    }
    for(const [id,marker] of Object.entries(geometry.nodes)){
      const [x,y]=xy(id),r=marker.radius,k=marker.kind,color=k==='start'?'var(--yuto-jade,#b4dfbb)':['gate','finish','special'].includes(k)?'var(--gold)':colors.outer;
      const info=labelPos(id)+' · '+spaceInfo(id)+(marker.branch?' · 갈림길':''),blocked=walls.has(id);
      const tile=blocked?'blocked':k==='start'?'start':id==='C'?'center':k==='gate'?'gate':k==='finish'?'finish':k==='special'?'event':losses.includes(id)?'hazard':k==='extra'?'extra':marker.branch?'branch':marker.routes.includes('fast')&&marker.routes.includes('detour')?'bridge':marker.routes.includes('fast')?'shortcut':'normal';
      const tileArt=lacquerFrame('tile-'+tile+'-v2.png');
      base+='<g class="box-map-space '+(inspectedPos===id?'inspected':'')+'" role="button" tabindex="'+(compact()?-1:0)+'" data-action="inspect-space" data-value="'+esc(id)+'" data-edit-kind="node" data-edit-id="'+esc(id)+'" aria-label="'+esc(info)+'"><title>'+esc(info)+'</title><circle cx="'+x+'" cy="'+y+'" r="'+r+'" style="fill:transparent;stroke:none"/>'+(tileArt?'<g transform="translate('+x+','+y+')">'+tileArt+'</g>':'')+circle(x,y,r-1,color,2);
      if(!tileArt){
        if(k==='start')base+=line([x-6,y+3],[x-6,y-10],'var(--yuto-jade,#b4dfbb)')+polygon(x-1,y-6,5,3,'var(--yuto-jade,#b4dfbb)');
        else if(k==='gate')base+='<path d="M'+(x-7)+' '+(y+2)+'v-13h14v13m-11 0v-9h8v9" style="fill:none;stroke:var(--gold);stroke-width:2" pointer-events="none"/>'+circle(x,y,r-4,color);
        else if(k==='finish')base+=circle(x,y,r-5,color)+line([x-7,y-3],[x-2,y+1],'var(--yuto-jade,#b4dfbb)')+line([x-2,y+1],[x+7,y-8],'var(--yuto-jade,#b4dfbb)');
        else if(k==='special')base+=polygon(x,y-3,10,4,'var(--gold)',Math.PI/2);
        else if(k==='extra')base+=polygon(x,y,r-4,6,marker.routes.includes('fast')?colors.fast:colors.detour);
        if(marker.branch)base+=circle(x,y,r-4,'var(--gold)')+line([x,y-7],[x,y-11],'var(--gold)')+line([x,y-11],[x-4,y-14],'var(--gold)')+line([x,y-11],[x+4,y-14],'var(--gold)');
      }
      if(occupied.has(id)){
        rings+=circle(x,y,r-1,color,2);
        if(marker.branch)rings+=circle(x,y,r-4,'var(--gold)')+line([x,y-7],[x,y-11],'var(--gold)')+line([x,y-11],[x-4,y-14],'var(--gold)')+line([x,y-11],[x+4,y-14],'var(--gold)');
      }
      base+='<text x="'+x+'" y="'+(k==='normal'?y+3:y+11)+'" class="box-node-id" style="font:10px monospace;text-anchor:middle;fill:var(--yuto-ink,#f4e7ca);pointer-events:none">'+esc(id)+'</text>';
      if(losses.includes(id))base+=line([x+5,y-7],[x+12,y-7],'var(--red)');
      if(blocked)base+=line([x-10,y-10],[x+10,y+10],'var(--red)',3)+line([x-10,y+10],[x+10,y-10],'var(--red)',3);
      base+='</g>';
      const dest=destByPos.get(id);
      if(dest){
        const key=st.pending.hand.id+':'+dest.id,selected=previewChoice?.key===key;
        dests+='<g class="box-dest'+(selected?' is-selected':'')+'" role="button" tabindex="0" data-action="pick-dest" data-value="'+esc(dest.id)+'" data-board-pos="'+esc(id)+'" data-preview-group="'+active.id+'" data-preview-key="'+esc(key)+'" aria-label="'+esc(labelPos(id)+' · '+dest.path.length+'칸 이동 후보')+'"><title>'+esc(labelPos(id)+' ('+dest.path.length+'칸) · 클릭해 경로 확인/이동')+'</title><circle cx="'+x+'" cy="'+y+'" r="'+r+'" style="fill:transparent;stroke:none"/>';
        const candidate=lacquerFrame('tile-candidate-ring-v2.png',0,0,2,1,2*r+8,2*r+8,true)||lacquerFrame('fx-dest-ring.png',0,0,1,1,2*r);
        if(candidate)dests+='<g transform="translate('+x+','+y+')">'+candidate+'</g>';
        else{
          for(const angle of [0,90,180,270])dests+=arc(x,y,r-2,angle+12,angle+58,'var(--yuto-jade,#b4dfbb)');
          dests+=circle(x,y-r+4,1,'var(--yuto-jade,#b4dfbb)',2);
        }
        if(selected)dests+=circle(x,y,r-5,'var(--gold)')+circle(x,y,r-7,'var(--gold)');
        dests+='</g>';
      }
    }
    for(const tile of core.currentPlan()?.tiles||[]){
      const [x,y]=xy(tile.pos),t=D.specialTiles.find(t=>t.id===tile.type);
      specials+='<g transform="translate('+x+','+y+')" class="box-special" role="button" tabindex="'+(compact()?-1:0)+'" data-action="inspect-space" data-value="'+esc(tile.pos)+'" aria-label="'+esc(labelPos(tile.pos)+' · '+t.name+' · '+t.effect)+'" data-edit-kind="tile" data-edit-id="'+esc(tile.pos)+'"><title>'+esc(t.name+' · '+t.effect)+'</title>'+polygon(0,0,13,4,'var(--gold)',Math.PI/2)+boardSprite(tile.type,activeFx?.type==='tile'&&activeFx.pos===tile.pos?'activate':'idle',22)+'</g>';
    }
    for(const g of st.guards){
      const finalHit=activeFx?.type==='strike'&&activeFx.side==='player'&&activeFx.id===g.id&&activeFx.after===0;
      if(g.hp===0&&!edit&&!finalHit)continue;
      const stepping=activeFx?.type==='step'&&activeFx.enemy&&activeFx.id===g.id,[x,y]=xy(stepping?activeFx.origin:g.pos);
      if(g.hp>0)threat+=circle(x,y,geometry.nodes[g.pos].radius-3,'var(--red)',2);
      const maximum=Math.max(1,core.stats(g).maxHp),ratio=Math.max(0,Math.min(1,g.hp/maximum));
      enemy+='<g transform="translate('+x+','+y+')" data-edit-kind="boss" data-edit-id="'+g.id+'" role="button" tabindex="'+(compact()?-1:0)+'" data-action="inspect-space" data-value="'+esc(g.pos)+'" aria-label="'+esc(g.name+' · '+spaceInfo(g.pos))+'" class="box-guard '+(g.hp===0&&!finalHit?'fallen':'')+'"><title>'+esc(g.name)+' · HP '+num(g.hp)+'/'+num(maximum)+' · 공 '+num(core.stats(g).attack)+' · '+esc(gimmickText(g))+'</title>'+enemyBoardSprite(g.kind,finalHit?'defeat':stepping?moveClip(g.kind):activeFx?.type==='strike'&&activeFx.pos===g.pos?(activeFx.side==='player'?'hit':'attack'):'idle',28)+hpPlate(ratio,true)+'</g>';
    }
    // Display ids stay separate; waiting pieces remain in the external roster.
    const markers=new Map();
    for(const g of st.groups.filter(g=>g.pos!=='END'||activeFx?.type==='step'&&!activeFx.enemy&&activeFx.id===g.id)){
      const moving=activeFx?.type==='step'&&!activeFx.enemy&&activeFx.id===g.id,pos=moving?activeFx.origin:g.pos;
      if(!moving&&pos==null&&g.id!==active?.id)continue;
      const key=moving?'move-'+g.id:pos??'0',entry=markers.get(key);
      if(entry){entry.groups.push(g);if(g.id===active?.id)entry.g=g;}
      else markers.set(key,{g,groups:[g],point:xy(pos)});
    }
    if(activeFx?.type==='strike'&&activeFx.side==='enemy'&&activeFx.defeated?.length){
      const [x,y]=xy(activeFx.pos);units+='<g transform="translate('+x+','+y+')">'+boardSprite('pawn','defeat',28)+'</g>';
    }
    for(const {g,groups,point:[x,y]} of markers.values()){
      const description=groups.map(unit=>'말 '+core.name(unit)+' · '+labelPos(unit.pos)).join(' / '),label=groups.flatMap(unit=>unit.ids.map(id=>'ABCD'[id])).join('');
      const hp=g.ids.reduce((n,id)=>n+st.pieces[id].hp,0),maximum=Math.max(1,g.ids.reduce((n,id)=>n+core.stats(st.pieces[id]).maxHp,0));
      units+='<g transform="translate('+x+','+y+')" class="box-piece '+(g.id===active?.id?'active':'')+'" role="button" tabindex="'+(compact()?-1:0)+'" data-action="active" data-value="'+g.id+'" data-board-pos="'+esc(g.pos??'0')+'" data-edit-kind="unit" data-edit-id="'+core.carrier(g)+'" aria-label="'+esc(description)+'"><title>'+esc(description)+' · HP '+num(hp)+'/'+num(maximum)+' · 보유 '+num(core.weight(g))+'</title><circle r="14"/>'+boardPiece(g,groups.reduce((n,unit)=>n+unit.ids.length,0),activeFx?.type==='step'&&activeFx.id===g.id&&!activeFx.enemy?moveClip('pawn'):activeFx?.type==='strike'&&core.samePos(activeFx.pos,g.pos)?(activeFx.side==='player'?'attack':'hit'):'idle')+'<text y="11" style="font-size:10px">'+esc(label)+'</text>'+hpPlate(Math.max(0,Math.min(1,hp/maximum)))+'</g>';
    }
    const route=!turnStream&&ctx?.row;
    if(route&&!route.skipped&&route.path.length){
      const ids=[route.origin??'0',...route.path.map(step=>step.pos??'0')];
      const points=window.YutoBoardLayout.path_points(geometry,ids).map(([x,y])=>[x,540-y]);
      const first=points[0],second=points[1],last=points.at(-1),previous=points.at(-2);
      const startLength=Math.hypot(second[0]-first[0],second[1]-first[1]),endLength=Math.hypot(last[0]-previous[0],last[1]-previous[1]);
      if(startLength>0&&endLength>0){
        const startRadius=geometry.nodes[ids[0]].radius,endRadius=geometry.nodes[ids.at(-1)].radius;
        points[0]=[first[0]+(second[0]-first[0])*startRadius/startLength,first[1]+(second[1]-first[1])*startRadius/startLength];
        points[points.length-1]=[last[0]-(last[0]-previous[0])*endRadius/endLength,last[1]-(last[1]-previous[1])*endRadius/endLength];
        preview='<polyline points="'+points.map(point=>point.join(',')).join(' ')+'" class="box-hover-route" style="stroke-width:2;stroke-dasharray:4 5" marker-end="url(#boxArrow)"/>';
      }
    }
    const layer=(id,body)=>'<g data-layer="'+id+'"'+(!layers[id]?' style="display:none"':'')+'>'+body+'</g>';
    return '<svg data-board-layout="true" viewBox="0 0 920 540" role="group" aria-label="경로 미리보기 보드. 칸을 선택해 효과 확인. 최종 도착점에 화살촉을 표시합니다."><defs><marker id="boxArrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="m0 0 10 5-10 5Z" fill="var(--blue)"/></marker></defs><g data-layer="board">'+base+'</g>'+layer('specials',specials)+layer('threat',threat)+'<g class="box-move-overlay" pointer-events="none">'+preview+'</g>'+layer('guardians',enemy)+layer('pieces',units)+'<g pointer-events="none">'+rings+'</g><g class="box-dest-layer">'+dests+'</g>'+layer('frame','<path d="M15 48V15H48 M872 15H905V48 M905 492V525H872 M48 525H15V492" class="box-frame-line"/><text x="460" y="25" class="box-frame-title">외곽길 · 빠른길 ║ · 우회길 ┄</text>')+'</svg>';
  }
  function gimmickText(g){return [({supportResonance:'단독 선공 ×0.6 / 업기 선공 ×1.25',gateArmor:'받는 피해 ×0.75 / 절반 HP 반격 ×1.5',lastStand:'HP 절반 이하 반격 ×1.5',chipShield:'선공 피해 10 경감',heavyStrike:'강한 공격 계수'}[g.gimmick]||''),({lastStand:'픽: 절반 이하 반격 강화',loneHunter:'픽: 단독 말 상대 반격 ×1.25',calm:'픽: HP·공격 완화'}[g.pickGimmick]||'')].filter(Boolean).join(' / ');}
  function intel() {
    const st=s(),g=core.activeGroup(),early=st.round===0&&st.turn<=3;
    const bosses=st.guards.map(b=>'<div class="box-enemy"><b>'+esc(b.name)+' / '+esc(labelPos(b.pos))+'</b><span>HP '+num(b.hp)+' / '+num(core.stats(b).maxHp)+'</span><span>공격 '+num(core.stats(b).attack)+'</span><small>'+esc(gimmickText(b))+(b.role==='monster'?'<br>시야 '+b.visionRange+'칸 · '+(b.targetPieceId==null?'대기':'말 '+'ABCD'[b.targetPieceId]+' 접근'):' · 고정')+'</small></div>').join('');
    return '<h4>적 정보</h4><p>보스는 배치된 칸을 지킵니다. 몬스터는 플레이어 이동 뒤 시야 안 가장 가까운 말을 향해 한 칸 이동합니다. 먼저 접촉한 쪽이 공격합니다.</p>'+(early?'<details data-box-detail="bosses"><summary>수문장 HP·공격·기믹</summary>'+bosses+'</details>':bosses)+(st.pending&&core.routeOptions(g).length<=1?'<div id="boxForecast">'+forecast(g?core.preview(g.id):null)+'</div>':'');
  }
  function scoreFeedback() {
    const rows=s().lastFeedback;if(!rows?.length)return '';
    const signed=signedScore;
    return '<section class="box-score-feedback" aria-live="polite" aria-label="이번 턴 보유점수 변화"><b>'+'이번 턴 보유점수 변화'+'</b><div>'+rows.map(r=>'<span class="'+(r.delta<0?'loss':'gain')+' score-source-'+scoreKind(r.source)+' score-power-'+(Math.abs(r.delta)>=1000?3:Math.abs(r.delta)>=100?2:1)+'" title="'+esc(r.label)+'"><small>'+esc(r.source)+'</small><strong>'+signed(r.delta)+'</strong><small>'+esc(r.label)+'</small></span>').join('')+'</div><p>이번 변화 합계 <strong>'+signed(rows.filter(r=>r.metric!=='settled').reduce((n,r)=>n+r.delta,0))+'</strong> · 말에 쌓인 점수는 완주할 때 목표 점수로 정산합니다.</p></section>';
  }
  function rollFaces(roll) {
    if(!Array.isArray(roll?.faces)||!roll.faces.length)return '';
    return '<div class="box-faces" role="group" aria-label="던진 윷 네 개">'+roll.faces.map((face,index)=>{
      const stick=core.stickById[core.item(roll.items?.[index])?.type], flat=face==='flat';
      const side=flat?'배':'등', marked=stick?.marked?'표시 윷':'';
      return '<span class="'+(flat?'flat':'back')+'" title="'+esc([stick?.name,marked,side].filter(Boolean).join(' · '))+'">'+
        coinArt(roll.items[index],throwing?.flipping&&throwing.items.includes(roll.items[index])?'toss':flat?'front':'back',42)+
        '<small>'+esc((marked?'★ ':'')+(stick?.rank??'J')+' · '+side)+'</small></span>';
    }).join('')+'</div>';
  }
  function turnResult() {
    const st=s(),r=st.pending?{hand:st.pending.hand.id}:st.lastTurn||st.lastRoll;
    if(!r)return '';
    const h=D.hands.find(h=>h.id===r.hand),value=st.pending?null:st.lastTurn,hasValue=value&&value.n>0;
    const stationary=!st.pending&&st.lastTurn?.stationaryFight,steps=st.pending?undefined:st.lastTurn?.steps;
    const distance=stationary?'제자리 교전':!h||r.skipped?'이동 없음':h.move<0?'뒤로 1칸':(steps??h.move)+'칸';
    const faces=rollFaces(st.pending||st.lastRoll);
    return scoreFeedback()+'<div class="box-roll-result" aria-live="polite"><div class="box-roll-name"><small>'+(r.hand==='fall'?'결과 무효':'확정된 윷 결과')+'</small><b>'+esc(h?.name||'낙')+'</b><strong>'+distance+'</strong><small>'+(!st.pending&&st.lastTurn?.skipped?'이번 턴 성장 없음':st.pending?'갈림길에서 이동 경로를 선택하세요.':(stationary?'교전 위치 · ':'이동 완료 · ')+esc(st.lastTurn?.scoreGain>0?'완주':labelPos(st.lastTurn?.arrival)))+'</small></div>'+faces+(hasValue?'<div class="box-score-equation"><div><small>기본점수</small><b>'+num(value.n)+'</b></div><span>×</span><div><small>배율</small><b>'+num(value.m)+'</b></div><span>×</span><div><small>추가배율</small><b>'+fix(value.x)+'</b></div><strong>= +'+num(value.gain)+'<small>말의 보유점수</small></strong></div>':'<p>보유점수는 말에 쌓이고, 완주해야 확정됩니다.</p>') +(hasValue&&value.lines?.length?'<details data-box-detail="score-breakdown"><summary>점수 세부사항</summary><ul>'+value.lines.map(line=>'<li>'+esc(line)+'</li>').join('')+'</ul></details>':'')+(st.lastTurn&&!st.pending&&!st.lastTurn.skipped?'<p>말 '+esc(st.lastTurn.group)+' 보유점수 '+num(st.lastTurn.weightBefore)+' → <b>'+num(st.lastTurn.weightAfter)+'</b> · 이번 완주 확정 <b>+'+num(st.lastTurn.scoreGain)+'</b></p>':'')+'</div>';
  }
  function handCards(conceal=false,selectable=true) {
    const st=s();return '<div class="box-hand">'+st.hand.map((uid,i)=>{
      const drawn=st.lastDraw?.includes(uid);
      if(conceal&&drawn)return '<article class="box-card box-hidden-stick" data-hand-uid="'+uid+'" data-new-draw="true" aria-label="새로 드로우한 비공개 윷">'+graphic('coin','back',52)+'</article>';
      const item=core.item(uid),b=core.stickById[item.type],picked=st.selected.includes(uid),tag=selectable?'button':'article';
      const art='<div class="yuto-coin-face">'+coinArt(uid,'front',66)+'<strong>'+esc((b.marked?'★ ':'')+(b.rank??'J'))+'</strong></div>';
      return '<'+tag+(selectable?' type="button" data-action="card" data-value="'+uid+'" aria-pressed="'+picked+'"'+(locked()||(!picked&&st.selected.length+(st.rolled?.length||0)>=4)?' disabled':''):'')+' data-hand-uid="'+uid+'" class="box-card '+(picked?'chosen':'')+'"><small class="box-card-index">'+(i+1)+' · '+(picked?'선택됨':drawn?'새 윷':'남은 윷')+'</small>'+art+'<b>'+esc(b.name)+' +'+item.level+'</b><span>앞면 '+Math.round(core.frontProbability(uid)*100)+'% · +'+b.chips+'칩</span></'+tag+'>';
    }).join('')+'</div>';
  }
  function deckPanel(clickable=false) {
    const count=s().draw.length,canDraw=clickable&&s().phase==='DRAW'&&!locked();
    const cover='<img class="yuto-card-back" src="'+esc(new URL('assets/yut-card-back.png',assetBase).href)+'" alt="">';
    if(canDraw)return '<aside class="box-deck-pane"><button type="button" class="box-deck-stack is-ready" data-action="draw-hand" aria-label="덱에서 윷 뽑기 · 남은 '+count+'장">'+cover+'<span>윷 뽑기 · '+count+'장</span></button></aside>';
    return '<aside class="box-deck-pane"><div class="box-deck-stack" role="img" aria-label="드로우 더미 '+count+'장">'+cover+'<span>윷 덱 · '+count+'장</span></div></aside>';
  }
  const drawButton=()=>button('윷 뽑기','draw-hand','',locked(),'box-primary');
  function routePanel() {
    const st=s(),g=core.activeGroup();if(st.phase!=='MOVE'||throwing||turnStream||!g)return '';
    const options=core.routeOptions(g);
    return '<section class="box-route-dock" aria-label="보드 옆 도착 칸 선택"><b>'+esc(st.pending.hand.name)+' · 말 '+esc(core.name(g))+'</b><p>현재 '+esc(labelPos(g.pos))+' · 상한 '+core.moveLimit(g)+'칸 · 보유 '+num(core.weight(g))+'점</p><h4>도착 칸 선택 ('+options.length+'곳)</h4><div class="box-route-buttons" style="max-height:380px;overflow:auto">'+options.map(o=>{
      const p=core.preview(g.id,o.id),key=st.pending.hand.id+':'+o.id;
      return '<article class="box-route-option"'+previewAttrs(g.id,key)+'><b>'+esc(o.name)+' → '+esc(labelPos(p.arrival))+'</b><small>'+p.path.length+'칸 · '+esc(arrivalNotes({arrival:p.arrival,path:p.path,origin:g.pos,groupId:g.id}))+'</small><p>보유 '+num(p.weightBefore)+' → '+num(p.weightAfter)+(p.battles.length?' / 내기 없이 예상한 턴말 HP '+num(p.turnEnd.playerHp):'')+'</p>'+previewButton('경로 보기','preview-path',key,g.id,key,locked())+' '+button('이 칸으로 이동','route',o.id,locked(),'box-primary')+'</article>';
    }).join('')+'</div><small>보드의 빛나는 칸을 클릭하거나 아래에서 고르세요. 가리키면 경로만 표시합니다.</small></section>';
  }
  function handPanel() {
    const st=s();if(!['DRAW','REVEAL','SELECT','MOVE'].includes(st.phase))return '';
    const g=core.activeGroup();
    if(st.phase==='MOVE')return '<div class="box-hand-area"><div class="box-draw-layout">'+deckPanel()+'<div><h4>남은 손패</h4>'+handCards(false,false)+'</div></div></div>';
    if(st.phase==='DRAW')return '<div class="box-hand-area"><div class="box-draw-layout">'+deckPanel()+'<div><h4>손패 보충</h4>'+drawButton()+handCards(false,false)+'</div></div></div>';
    if(st.phase==='REVEAL')return '<div class="box-hand-area"><div class="box-draw-layout">'+deckPanel()+'<div><h4>'+(drawing?'덱에서 손패로 옮기는 중':'손패 공개')+'</h4>'+handCards(true,false)+(drawing?'':button('손패 공개','reveal-hand','',locked(),'box-primary'))+'</div></div></div>';
    const total=st.rolled.length,{assumed}=core.conditionalOutcomes(st),probabilities=core.displayDistribution();
    return '<div class="box-hand-area"><div class="box-hand-heading"><h4>말 '+esc(g?core.name(g):'—')+' · 던짐 '+total+'/4 · 선택 '+st.selected.length+'</h4>'+
      button('선택한 코인 던지기','toss','',locked()||!st.selected.length||!g,'box-primary')+'</div>'+
      '<div class="box-draw-layout">'+deckPanel()+'<div>'+handCards()+
      '<p class="box-prob">'+D.hands.filter(h=>!h.markedOnly).map(h=>h.name+' '+percent(handOdds(probabilities,h.id))).join(' · ')+
      (assumed?' · 빈 '+assumed+'칸 50:50 가정':'')+' · 도에 빽도 포함</p>'+
      button('손패 교체 · '+st.swaps,'swap','',locked()||!!total||!st.selected.length||st.swaps<=0)+'</div></div></div>';
  }
  async function drawCards() {
    if(locked()||s().phase!=='DRAW')return;
    const owner=core,flights=[],beforeDeck=root.querySelector('.box-deck-stack')?.getBoundingClientRect();
    core.drawTurn();const drawn=[...(s().lastDraw||[])];drawing=true;render();
    try {
      if(!matchMedia('(prefers-reduced-motion: reduce)').matches){
        const m=D.presentation.motion||{},dur=m.drawMs??380,stagger=m.drawStaggerMs??60,arc=m.drawArcPx??34,deg=m.drawAngleDeg??-12;
        const deck=root.querySelector('.box-deck-stack')?.getBoundingClientRect()||beforeDeck;
        const cards=[...root.querySelectorAll('[data-new-draw="true"]')];
        if(deck&&cards.length)await Promise.all(cards.map((card,index)=>{
          if(!card.animate)return Promise.resolve();
          const target=card.getBoundingClientRect(),x=deck.x+deck.width/2-target.x-target.width/2,y=deck.y+deck.height/2-target.y-target.height/2;
          const ghost=card.cloneNode(true);ghost.classList.add('box-draw-ghost');ghost.setAttribute('aria-hidden','true');
          Object.assign(ghost.style,{left:target.x+'px',top:target.y+'px',width:target.width+'px',height:target.height+'px'});
          document.body.append(ghost);card.style.visibility='hidden';flights.push({ghost,card});
          return ghost.animate([
            {transform:'translate('+x+'px,'+(y-8)+'px) scale(.62) rotate('+deg+'deg)',opacity:.45},
            {transform:'translate('+(x*.42)+'px,'+(y*.42-arc)+'px) scale(1.04) rotate('+(-deg*.35)+'deg)',opacity:1,offset:.52},
            {transform:'translate(0,0) scale(1) rotate(0deg)',opacity:1}
          ],{duration:dur,delay:index*stagger,easing:'cubic-bezier(.22,.88,.28,1)',fill:'backwards'}).finished.catch(()=>{}).then(()=>{ghost.remove();card.style.visibility='';});
        }));
      }
    }catch(error){if(core===owner)core.log('드로우 연출을 생략하고 손패를 공개합니다.');}
    finally{
      for(const {ghost,card} of flights){ghost.remove();card.style.visibility='';}
      if(core===owner){
        drawing=false;core.revealHand();
        freshDrawUids=new Set(drawn);
        clearTimeout(freshDrawTimer);
        freshDrawTimer=setTimeout(()=>{freshDrawUids.clear();},460);
        render();
        const tray=root.querySelector('.box-play-controls');
        if(tray)tray.scrollIntoView({block:tray.offsetHeight<=innerHeight?'nearest':'start',behavior:'instant'});
        root.querySelector('[data-action="card"]')?.focus({preventScroll:true});
      }
    }
  }
  function traitCards() {
    return s().deckTraits.map((t,index)=>'<article class="box-trait-card"><small>DECK TRAIT / Lv.'+t.level+'</small><b>'+icons(core.traitById[t.id])+esc(core.traitById[t.id].name)+'</b><p>'+esc(core.traitById[t.id].effect)+'</p>'+(['SHOP','PREP'].includes(s().phase)?button('삭제','remove-trait',index,locked())+(s().phase==='SHOP'?button('강화 '+core.price(D.boxing.traitUpgradeCost*t.level)+'냥','upgrade-trait',index,locked()||t.level>=3):''):'')+'</article>').join('');
  }
  function loadoutButtons() {
    const st=s();
    return st.collection.map(i=>{
      const equipped=st.deck.includes(i.uid),stick=core.stickById[i.type];
      const label=icons(stick)+(equipped?'[출전] ':'[보관] ')+esc(stick.name)+' +'+i.level+' #'+i.uid;
      return button(label,'loadout',i.uid,locked()||(!equipped&&st.deck.length>=st.capacity),equipped?'box-selected-card':'')
        .replace(' data-action=', ' aria-pressed="'+equipped+'" data-action=');
    }).join('');
  }
  function picker(title,entries,back,cycle='다음',extra=''){
    const row=entries[playIndex%Math.max(1,entries.length)];
    return '<div class="yuto-pick"><h4>'+title+'</h4>'+extra+(row?'<p class="yuto-count">'+(playIndex%entries.length+1)+' / '+entries.length+'</p>'+row.body:'<p>선택할 항목이 없습니다.</p>')+
      '<div class="yuto-actions">'+(row?button(row.label,row.action,row.value,row.off,'box-primary'):'')+
      (entries.length>1?button(cycle,'play-page',entries.length):'')+back+'</div></div>';
  }
  const backTo=(key='')=>button('돌아가기','play-pane',key);
  function coinSummary(id){
    const item=core.item(id),coin=core.stickById[item.type],rank=coin.rank??'J';
    const condition={flat:'앞면이면 ',back:'뒷면이면 '}[coin.trigger]||'';
    const bonuses=[];
    if(condition&&coin.chips)bonuses.push('기본점수 +'+coin.chips);
    if(coin.addMult)bonuses.push('배율 +'+coin.addMult);
    if(coin.xMult!==1)bonuses.push('추가배율 ×'+fix(coin.xMult));
    const hint=coin.rank===null?'족보에 필요한 숫자를 대신함':coin.marked?'이 패만 앞면이면 빽도 · 배율 +4':condition+bonuses.join(' · ');
    const chips=!condition&&coin.chips?' · 기본점수 +'+num(coin.chips):'';
    const effect=selectedEffect?.uid===id&&performance.now()-selectedEffect.time<300;
    return '<div class="yuto-read-card'+(s().selected.includes(id)?' is-selected':'')+(effect?' has-selection-fx':'')+'">'+
      '<b class="yuto-rank">'+esc(rank)+(coin.marked?' ★':'')+'</b>'+coinArt(id,'front',76)+
      (effect?graphic('select','burst',54):'')+'<div><strong>'+esc(coin.name)+(item.level?' +'+item.level:'')+'</strong><span>앞면 '+Math.round(core.frontProbability(id)*100)+'%'+chips+'</span>'+
      (hint?'<small>'+esc(hint)+'</small>':'')+'</div></div>';
  }
  function resonanceMaxFactor(matchCount){
    const table=D.coinRules.faceResonance||{2:1.15,3:1.3,4:1.5};
    return table[String(Math.min(4,Math.max(2,matchCount)))]||1.15;
  }
  function compactHandCards(selectable,concealFresh=false){
    const st=s(),full=st.selected.length+st.rolled.length>=4;
    const syn=selectable?core.handSynergy():null;
    const backSrc=esc(new URL('assets/yut-card-back.png',assetBase).href);
    return '<div class="yuto-hand-fan">'+st.hand.map((uid,index)=>{
      const fresh=st.lastDraw?.includes(uid);
      if(concealFresh&&fresh){
        return '<div class="yuto-yut-slot"><div class="yuto-yut-card yuto-yut-back" data-hand-uid="'+uid+'" data-new-draw="true" aria-label="새로 뽑은 윷"><img class="yuto-card-back" src="'+backSrc+'" alt=""></div></div>';
      }
      const item=core.item(uid),coin=core.stickById[item.type],picked=st.selected.includes(uid);
      const name=esc(coin.name)+(item.level?' +'+item.level:'');
      const isMatched=!!(picked&&syn&&syn.matchedUids.has(uid));
      const comboCls=isMatched?' combo-t'+syn.tier:'';
      const rec=!picked&&syn?syn.recommended.get(uid):null;
      const openPair=!picked&&!rec&&syn&&syn.total===0&&syn.openingHint?.uids.has(uid);
      const kindClass=(coin.rank===null?' is-joker':'')+(coin.marked?' is-marked':'')+(item.level?' is-upgraded':'')+(freshDrawUids.has(uid)?' is-fresh-draw':'')+comboCls+(rec?' is-rec':'')+(openPair?' is-pair-hint':'');
      const effect=selectedEffect?.uid===uid&&performance.now()-selectedEffect.time<300;
      const rankLabel=esc(coin.rank??'J')+(coin.marked?'★':'');
      const badgeMark=coin.rank===null?'만능':coin.marked?'빽도':item.level?'+'+item.level:'';
      let topBadge='';
      if(picked){
        const stampText=isMatched&&syn.tier>=4?'포카드':isMatched&&syn.tier===3?'트리플':isMatched&&syn.tier===2?'페어':'선택';
        const stampCls=isMatched?' is-t'+syn.tier:'';
        topBadge='<span class="yuto-yut-stamp'+stampCls+'" aria-hidden="true">'+stampText+'</span>';
      }else if(rec){
        topBadge='<span class="yuto-rec-pill is-next-'+rec.next+'" aria-hidden="true">'+esc(rec.label)+'</span>';
      }else if(openPair){
        topBadge='<span class="yuto-hint-pill" aria-hidden="true">짝 '+syn.openingHint.count+'장</span>';
      }
      const face='<span class="yuto-yut-corner"><b>'+rankLabel+'</b>'+(badgeMark?'<small>'+badgeMark+'</small>':'')+'</span>'+
        '<span class="yuto-yut-art">'+coinArt(uid,'front',76)+(effect?graphic('select','burst',58):'')+'</span>'+
        '<span class="yuto-yut-name">'+name+'</span>'+topBadge;
      const slotCls='yuto-yut-slot'+(picked?' is-picked':'')+comboCls+(rec?' is-rec':'')+(openPair?' is-pair-hint':'');
      return '<div class="'+slotCls+'">'+
        (selectable?'<button type="button" class="yuto-yut-card'+kindClass+'" data-action="card" data-value="'+uid+'" aria-pressed="'+picked+'"'+
          (full&&!picked?' disabled':'')+'>'+face+'</button>':'<div class="yuto-yut-card'+kindClass+'">'+face+'</div>')+
        '<button type="button" class="yuto-card-info-btn" data-action="hand-detail" data-value="'+uid+'" aria-haspopup="dialog" aria-label="'+
        (index+1)+'번 '+name+' 상세 보기" title="상세 정보">i</button></div>';
    }).join('')+'</div>';
  }
  function coinEffectPills(coin){
    const pills=[];
    const cond={flat:'앞면일 때',back:'뒷면일 때'}[coin.trigger]||'항상';
    if(coin.rank===null)pills.push('<span>조커 · 필요한 숫자 자동 대체</span>');
    if(coin.marked)pills.push('<span class="is-crimson">단독 앞면 시 빽도 · 배율 +4</span>');
    if(coin.chips)pills.push('<span>'+cond+' 기본점수 +'+num(coin.chips)+'</span>');
    if(coin.addMult)pills.push('<span>'+cond+' 배율 +'+coin.addMult+'</span>');
    if(coin.xMult!==1)pills.push('<span class="is-gold">'+cond+' 추가배율 ×'+fix(coin.xMult)+'</span>');
    if(!pills.length)pills.push('<span>기본 이동용 윷패</span>');
    return '<div class="yuto-stat-pills">'+pills.join('')+'</div>';
  }
  function showHandDetail(uid,trigger){
    const item=core.item(uid),coin=core.stickById[item.type];
    const front=core.frontProbability(uid),grade={basic:'기본',common:'일반',rare:'희귀',legendary:'전설'}[coin.rarity]||'기본';
    const rank=esc(coin.rank??'J')+(coin.marked?' ★':'');
    const upgrades=D.stickUpgrade.levels.filter(row=>row.level<=item.level).map(row=>row.bonus);
    const upChips=upgrades.reduce((a,b)=>a+(b.chips||0),0),upMult=upgrades.reduce((a,b)=>a+(b.addMult||0),0),upX=upgrades.reduce((a,b)=>a*(b.xMult||1),1);
    const upParts=[upChips&&'기본점수 +'+num(upChips),upMult&&'배율 +'+upMult,upX!==1&&'추가배율 ×'+fix(upX)].filter(Boolean);
    const dialog=document.createElement('dialog');
    dialog.className='yuto-hand-dialog';
    dialog.setAttribute('aria-labelledby','yutoHandDetailTitle');
    dialog.innerHTML='<div class="yuto-detail-head"><div class="yuto-detail-art">'+coinArt(uid,'front',88)+'<b>'+rank+'</b></div>'+
      '<div><span class="yuto-detail-tag">'+(coin.rank===null?'조커 패':coin.marked?'표시 패':'숫자 '+rank+' 패')+(item.level?' · 강화 +'+item.level:'')+'</span>'+
      '<h4 id="yutoHandDetailTitle">'+esc(coin.name)+(item.level?' +'+item.level:'')+'</h4>'+
      '<p class="yuto-detail-copy">'+(coin.rank===null?'가장 높은 숫자 족보를 만들도록 숫자를 자동으로 대신합니다.':coin.marked?'이 패만 앞면으로 나오면 빽도(뒤로 1칸 · 배율 +4)가 발동합니다.':'같은 숫자 패를 모으면 숫자 족보 점수가 크게 올라갑니다.')+'</p></div></div>'+
      '<p class="yuto-detail-copy">앞면 '+percent(front)+' · 뒷면 '+percent(1-front)+' · '+esc(grade)+' · 강화 '+item.level+'단계</p>'+
      '<p class="yuto-detail-copy">'+esc(coin.effect||'숫자 족보에 사용합니다.')+'</p>'+
      (upParts.length?'<p class="yuto-detail-upgrade">강화 보너스 · '+upParts.join(' · ')+'</p>':'')+
      '<form method="dialog"><button type="submit" class="box-primary" autofocus>닫기</button></form>';
    dialog.addEventListener('close',()=>{
      dialog.remove();
      (root.querySelector('[data-action="card"][data-value="'+uid+'"]')||trigger)?.focus({preventScroll:true});
    },{once:true});
    root.append(dialog);
    dialog.showModal();
  }
  function helpPanel(){
    const pokerRows=core.comboTable();
    const moveChips=D.hands.map(hand=>'<div class="yuto-move-chip"><b>'+esc(hand.name)+'</b><span>'+(hand.move<0?'뒤로 1칸':hand.move+'칸')+'</span><small>+'+hand.chips+' · ×'+hand.mult+'</small></div>').join('');
    const previous=s().lastTurn;
    const result=previous?.lines?.length?'<div class="yuto-help-block"><h5>직전 투척 내역 · '+num(previous.n)+' × '+fix(previous.m)+' × '+fix(previous.x)+' = +'+num(previous.gain)+'</h5><ul class="yuto-help-list">'+previous.lines.map(line=>'<li>'+esc(line)+'</li>').join('')+'</ul></div>':'';
    const detail=playPane==='hands'
      ?'<div class="yuto-help-block"><h5>윷 족보 (이동 + 기본 점수)</h5><div class="yuto-move-strip">'+moveChips+'</div></div>'+
       '<div class="yuto-help-block"><h5>숫자 족보 보너스</h5><div class="yuto-combo-grid">'+pokerRows.map(row=>{
         const bonus=[row.n&&'기본 +'+row.n,row.m&&'배율 +'+row.m,row.x!==1&&'×'+fix(row.x)].filter(Boolean);
         return '<div class="yuto-combo-row"><strong>'+esc(row.name)+'</strong><small>'+esc(row.condition)+'</small><span>'+bonus.join(' · ')+'</span></div>';
       }).join('')+'</div><p class="yuto-help-tip">조커(J)는 가장 점수가 큰 숫자 족보에 필요한 숫자를 자동으로 대신합니다.</p></div>'
      :'<div class="yuto-formula-banner"><span><b>기본점수</b><small>윷 족보 + 숫자 족보</small></span><i>×</i><span><b>배율</b><small>윷 배율 + 숫자 족보</small></span><i>×</i><span><b>추가배율</b><small>숫자 족보 · 업기</small></span><i>=</i><span class="is-total"><b>말 보유점수</b><small>완주 시 확정</small></span></div>'+
       '<div class="yuto-rule-cards"><div><strong>1. 숫자 족보 + 윷 족보로 점수 계산</strong><p>같은 숫자 패를 모을수록 숫자 족보가 올라가고, 나온 윷 결과의 기본 점수·배율과 합쳐져 점수를 얻습니다.</p></div>'+
       '<div><strong>2. 말에 쌓고 완주로 확정</strong><p>얻은 점수는 이동한 말에 쌓이며, 말이 완주해야 목표 점수에 더해집니다.</p></div></div>'+result;
    return '<div class="yuto-pick yuto-wide yuto-help-sheet"><h4>'+(playPane==='hands'?'족보표':'점수 공식')+'</h4>'+detail+'<div class="yuto-actions">'+
      button(playPane==='hands'?'점수 공식 보기':'족보표 보기','play-pane',playPane==='hands'?'points':'hands')+
      button(s().hints_off?'추천 켜기 [H/G]':'추천 끄기 [H/G]','toggle-hints')+backTo('menu')+'</div></div>';
  }
  function slotMachinePanel(){
    const st=s(),filled=st.rolled.length,count=st.selected.length;
    const syn=core.handSynergy();
    const isSelect=st.phase==='SELECT'&&!throwing&&!turnStream;
    const crownSrc=esc(new URL('assets/slot-header.png',assetBase).href);
    const blueBoxSrc=lacquerArt.get('ui-score-blue.png')?.src;
    const redBoxSrc=lacquerArt.get('ui-score-red.png')?.src;
    if(st.pending?.hand)slotHandId=st.pending.hand.id;
    else if(slotHandId==='backdo')slotHandId='do';
    const preview=core.scorePreview(slotHandId);
    const liveVal=activeFx?.value||null;
    const reels=[];
    for(let i=0;i<4;i++){
      if(i<filled){
        const uid=st.rolled[i],coin=core.stickById[core.item(uid).type],flat=st.rollFaces[i]==='flat';
        reels.push('<div class="yuto-reel is-rolled"><b>'+esc(coin.rank??'J')+'</b><small>'+(flat?'앞':'뒤')+'</small></div>');
      }else if(i<filled+count){
        const uid=st.selected[i-filled],coin=core.stickById[core.item(uid).type],matched=syn.matchedUids.has(uid);
        reels.push('<div class="yuto-reel is-picked'+(matched?' combo-t'+syn.tier:'')+'"><b>'+esc(coin.rank??'J')+'</b><small>'+(coin.rank===null?'만능':coin.marked?'표시':'대기')+'</small></div>');
      }else{
        reels.push('<div class="yuto-reel is-empty"><b>·</b><small>빈칸</small></div>');
      }
    }
    const showN=liveVal?liveVal.n:preview.totalN;
    const showM=liveVal?liveVal.m:preview.totalM;
    const showX=liveVal?liveVal.x:preview.totalX;
    const showEff=Math.round(showM*showX*100)/100;
    const showGain=liveVal?activeFx.delta:preview.gain;
    const ft=D.uiSpec?.flameThresholds||{};
    const tiers=D.uiSpec?.flameTiers||{};
    const bBon=tiers.blueBonus||[20,50,85],bLiv=tiers.blueLive||[65,100,140];
    const rAdd=tiers.redAdd||[1,2.5,5],rX=tiers.redX||[1.1,1.25,1.6];
    const hasSelection=count>0||filled>0||!!liveVal;
    const blueDiff=showN-preview.baseChips,redDiff=showEff-preview.baseMult;
    const blueTier=!hasSelection?0:(blueDiff>=bBon[2]||(!!liveVal&&showN>=bLiv[2]))?3:(blueDiff>=bBon[1]||(!!liveVal&&showN>=bLiv[1]))?2:(blueDiff>=bBon[0]||(!!liveVal&&showN>=bLiv[0]))?1:0;
    const redTier=!hasSelection?0:(showX>=rX[2]||redDiff>=rAdd[2])?3:(showX>=rX[1]||redDiff>=rAdd[1])?2:(showX>=rX[0]||redDiff>=rAdd[0])?1:0;
    const blueHot=blueTier>0,redHot=redTier>0;
    const fireLevel=Math.max(blueTier,redTier);
    const now=performance.now();
    if(!hasSelection){
      slotBlueSurgeAt=0;slotRedSurgeAt=0;
    }else{
      if(blueHot&&slotPrevN!==null&&showN>=slotPrevN+(ft.blueSurgeDelta??20))slotBlueSurgeAt=now;
      if(redHot&&slotPrevEff!==null&&showEff>=slotPrevEff+(ft.redSurgeDelta??1))slotRedSurgeAt=now;
    }
    slotPrevN=showN;slotPrevEff=showEff;
    const blueElapsed=now-slotBlueSurgeAt,redElapsed=now-slotRedSurgeAt;
    const blueIgnite=blueHot&&slotBlueSurgeAt>0&&blueElapsed<440&&!reduced();
    const redIgnite=redHot&&slotRedSurgeAt>0&&redElapsed<440&&!reduced();
    const nParts=[preview.baseChips,preview.comboChips&&'+'+preview.comboChips,preview.upChips&&'+'+preview.upChips].filter(Boolean).join(' ');
    const mParts=[preview.baseMult,preview.comboMult&&'+'+preview.comboMult,preview.extraMult&&'+'+preview.extraMult].filter(Boolean).join(' ');
    const mSub=liveVal?(showX!==1?fix(showM)+' ×'+fix(showX):'확정 배율'):(mParts+(preview.totalX!==1?' · ×'+fix(preview.totalX):''));
    const cb=liveVal?liveVal.poker:preview.combo;
    const comboName=cb?(cb.label||cb.name):preview.tier===1?'단일':'없음';
    const pct=Math.min(100,Math.round(preview.targetRatio*100));
    const blueCls='yuto-b-box is-blue'+(blueHot?' is-blazing flame-t'+blueTier:'')+(blueIgnite?' is-surge':'');
    const redCls='yuto-b-box is-red'+(redHot?' is-blazing flame-t'+redTier:'')+(redIgnite?' is-surge':'');
    const scoreBg=(color,tier,base)=>{
      const image=tier&&lacquerArt.get('flame-box-'+color+'-'+tier+'.png');
      if(image){
        const fw=Math.floor(image.naturalWidth/4),fh=image.naturalHeight;
        return '<span class="yuto-fb-bg yuto-lacquer-flame" style="background-image:url(&quot;'+esc(image.src)+'&quot;);--flame-width:'+fw+';--flame-height:'+fh+'" aria-hidden="true"></span>';
      }
      return base?'<span class="yuto-score-base" style="background-image:url(&quot;'+esc(base)+'&quot;)" aria-hidden="true"></span>':'';
    };
    const blueBg=scoreBg('blue',blueTier,blueBoxSrc),redBg=scoreBg('red',redTier,redBoxSrc);
    const digits=value=>'<b style="--score-digits:'+Math.max(3,String(value).length)+'">'+esc(value)+'</b>';
    const anyBlazing=blueHot||redHot;
    const balatroStage='<div class="yuto-balatro-stage fire-'+fireLevel+(anyBlazing?' has-flame-box':'')+'" aria-label="실시간 점수 계산기">'+
      '<div class="yuto-balatro-head"><span>'+esc(preview.hand.name)+' 기준</span><strong class="yuto-combo-tag tier-'+preview.tier+'">'+esc(comboName)+'</strong></div>'+
      '<div class="yuto-balatro-boxes">'+
        '<div class="'+blueCls+'">'+blueBg+'<small>기본점수</small>'+digits(num(showN))+'<em>'+esc(liveVal?'확정 합계':nParts)+'</em></div>'+
        '<span class="yuto-b-op" aria-hidden="true">×</span>'+
        '<div class="'+redCls+'">'+redBg+'<small>배율</small>'+digits(fix(showEff))+'<em>'+esc(mSub)+'</em></div>'+
      '</div>'+
      '<div class="yuto-balatro-total"><span>'+(liveVal?'확정 획득':'예상 획득')+'</span><strong>+'+num(showGain)+'점</strong><small>목표 '+pct+'%</small></div>'+
      '<div class="yuto-target-bar" aria-hidden="true"><i style="width:'+pct+'%"></i></div>'+
    '</div>';
    let bottom='';
    if(st.phase==='MOVE'&&st.pending&&!activeFx?.value){
      bottom='<p class="yuto-sm-guide is-move"><b>'+esc(st.pending.hand.name)+'</b> · '+(st.pending.hand.move<0?'뒤로 1칸':st.pending.hand.move+'칸')+' — 지도에서 빛나는 도착점을 선택하세요.</p>';
    }else{
      const {assumed}=core.conditionalOutcomes(st),probabilities=core.displayDistribution();
      const handsToShow=D.hands.filter(h=>!h.markedOnly);
      const handTabs='<div class="yuto-sm-hand-tabs" role="tablist" aria-label="윷 족보별 점수 미리보기">'+handsToShow.map(h=>{
        const hp=core.scorePreview(h.id),active=h.id===preview.hand.id;
        return '<button type="button" role="tab" aria-selected="'+active+'" class="yuto-sm-tab'+(active?' is-active':'')+(hp.fireLevel>=2?' is-hot':'')+'" data-action="slot-hand" data-value="'+h.id+'">'+
          '<b>'+esc(h.name)+'</b><small>'+percent(handOdds(probabilities,h.id))+'</small><strong>+'+num(hp.gain)+'</strong></button>';
      }).join('')+'</div>';
      let note='';
      if(isSelect&&syn.total<4&&syn.recommended.size>0){
        const bestNext=Math.max(...[...syn.recommended.values()].map(r=>r.next));
        const nextName=[...syn.recommended.values()].find(r=>r.next===bestNext)?.label||'숫자 족보';
        note='<p class="yuto-sm-guide is-blue">추천 <b>'+esc(nextName)+'</b></p>';
      }else if(isSelect&&syn.total===0&&syn.openingHint){
        note='<p class="yuto-sm-guide is-blue"><b>'+esc(syn.openingHint.name||'숫자 '+syn.openingHint.rank)+'</b> 후보</p>';
      }else if(st.phase==='DRAW'){
        note='<p class="yuto-sm-guide">덱을 눌러 이번 턴 윷패를 뽑으세요.</p>';
      }
      bottom=handTabs+'<p class="yuto-sm-guide">'+(assumed?'빈 '+assumed+'칸 50:50 가정 · ':'')+'도에 빽도 포함</p>'+note;
    }
    return '<aside class="yuto-slot-machine fire-'+fireLevel+(syn.total===4||throwing?' is-pulled':'')+'" aria-label="투척 슬롯 머신">'+
      '<div class="yuto-sm-crown-wrap"><img class="yuto-sm-crown" src="'+crownSrc+'" alt="" onerror="this.style.display=\'none\'">'+
      '<header class="yuto-sm-head"><strong>투척 슬롯</strong><span>'+syn.total+' / 4</span></header></div>'+
      '<div class="yuto-sm-cabinet"><div class="yuto-sm-reels">'+reels.join('')+'</div>'+
      '<span class="yuto-sm-lever" aria-hidden="true"><i></i></span></div>'+
      balatroStage+bottom+'</aside>';
  }
  function compactHand(){
    const st=s(),g=core.activeGroup();
    if(playPane==='hands'||playPane==='points')return helpPanel();
    if(turnStream)return '';
    if(throwing)return '<div class="yuto-pick yuto-status-bar" aria-live="polite">윷이 굴러가는 중…</div>';
    if(st.phase==='DRAW'&&!playPane){
      const kept=st.hand.length?compactHandCards(false)
        :'<p class="yuto-note yuto-empty-hand">'+(st.round===0&&st.turn===0&&D.onboarding.opening?.firstHandJoker?'왼쪽 덱이나 아래 버튼을 눌러 조커가 든 첫 손패를 뽑으세요.':'왼쪽 덱이나 아래 버튼을 눌러 부족한 손패를 뽑으세요.')+'</p>';
      return '<div class="yuto-pick yuto-wide yuto-hand-tray"><div class="yuto-deck-hand-row">'+deckPanel(true)+'<div class="yuto-hand-col"><div class="yuto-hand-bar"><h4>손패 보충</h4><span class="yuto-slots">덱 '+st.draw.length+'장 남음</span></div>'+kept+'<div class="yuto-actions">'+drawButton()+button('행동 메뉴','play-pane','menu')+'</div></div></div></div>';
    }
    if(st.phase==='REVEAL')return '<div class="yuto-pick yuto-wide yuto-hand-tray"><div class="yuto-deck-hand-row">'+deckPanel(false)+'<div class="yuto-hand-col"><div class="yuto-hand-bar"><h4>'+(drawing?'손패를 뽑는 중…':'손패 공개')+'</h4><span class="yuto-slots">덱 '+st.draw.length+'장 남음</span></div>'+compactHandCards(false,true)+(drawing?'':'<div class="yuto-actions">'+button('손패 공개','reveal-hand','',false,'box-primary')+'</div>')+'</div></div></div>';
    if(st.phase==='MOVE'&&g){
      const options=core.routeOptions(g);
      const selectedKey=previewChoice?.revision===st.revision&&previewChoice.phase==='MOVE'?previewChoice.key:null;
      const pickedOpt=options.find(o=>st.pending.hand.id+':'+o.id===selectedKey)||options[0];
      const p=pickedOpt?core.preview(g.id,pickedOpt.id):null;
      const pages=Math.max(1,Math.ceil(options.length/6)),page=playIndex%pages;
      const visible=options.slice(page*6,page*6+6);
      const limit=core.moveLimit(st.pieces[core.carrier(g)]);
      const pickedDest=pickedOpt?labelPos(pickedOpt.path.at(-1)?.pos||pickedOpt.id):'';
      const canStackOn=pos=>pos!=null&&pos!=='END'&&core.living().some(other=>other.id!==g.id&&core.samePos(other.pos,pos));
      const pickedStacks=p&&canStackOn(p.arrival);
      return '<div class="yuto-pick yuto-wide yuto-move-panel"><h4>도착점 선택 · '+esc(st.pending.hand.name)+' <small>최대 '+limit+'칸 · 후보 '+options.length+'곳</small></h4>'+
        (pickedOpt&&p?'<div class="yuto-dest-summary'+(pickedStacks?' is-stack-hit':'')+'"><strong>'+esc(labelPos(p.arrival))+'</strong><span>'+p.path.length+'칸 이동</span><span>예상 보유 '+num(p.weightAfter)+'점</span>'+
          (pickedStacks?'<em class="is-stack">★ 업기 합류!</em>':'')+
          (p.battles.length?'<em class="is-fight">교전 '+p.battles.length+'회</em>':'')+'<p class="yuto-note">'+esc(arrivalNotes({arrival:p.arrival,path:p.path,origin:g.pos,groupId:g.id}))+'</p></div>':'')+
        '<div class="yuto-dest-chips">'+visible.map(option=>{
          const key=st.pending.hand.id+':'+option.id,open=previewChoice?.key===key||(pickedOpt?.id===option.id&&!selectedKey);
          const endPos=option.path.at(-1)?.pos||option.id;
          const stacks=canStackOn(endPos);
          const posName=labelPos(endPos);
          return previewButton(esc(posName)+' · '+option.path.length+'칸'+(stacks?' ★업기':''),'preview-path',key,g.id,key,false,(open?'box-primary':'')+(stacks?' is-piggyback-chip':''));
        }).join('')+'</div><div class="yuto-actions">'+
        (pickedOpt?button(esc(pickedDest)+'(으)로 이동','route',pickedOpt.id,false,'box-primary'):'')+
        (pages>1?button('이전 후보','play-page-prev',pages,page===0)+button('다음 후보 ('+(page+1)+'/'+pages+')','play-page',pages):'')+
        '<span class="box-muted">전체 지도</span>'+'</div></div>';
    }
    if(playPane==='piece'){
      const groups=core.living();
      return '<div class="yuto-pick yuto-wide"><h4>움직일 말 선택</h4><div class="yuto-grid yuto-grid-4">'+groups.map(group=>
        '<article class="yuto-option-card'+(group.id===g?.id?' is-active':'')+'"><strong>말 '+esc(core.name(group))+'</strong><p>'+esc(labelPos(group.pos))+' · 보유 '+num(core.weight(group))+'점</p>'+
        button(group.id===g?.id?'현재 선택됨':'이 말을 움직이기','active',group.id,group.id===g?.id,'box-primary')+'</article>'
      ).join('')+'</div><div class="yuto-actions">'+backTo()+'</div></div>';
    }
    if(playPane==='menu'){
      const canChange=!st.rolled.length&&['DRAW','SELECT'].includes(st.phase);
      return '<div class="yuto-pick yuto-wide yuto-menu-tray"><h4>행동 메뉴</h4><div class="yuto-menu-grid">'+
        '<button type="button" class="yuto-menu-card" data-action="play-pane" data-value="hands"><strong>족보표 [J]</strong><span>이동 칸수와 같은 숫자 보너스 확인</span></button>'+
        '<button type="button" class="yuto-menu-card" data-action="play-pane" data-value="points"><strong>점수 공식</strong><span>기본점수 × 배율 계산과 직전 투척 내역</span></button>'+
        '<button type="button" class="yuto-menu-card" data-action="play-pane" data-value="piece"'+(canChange?'':' disabled')+'><strong>말 바꾸기</strong><span>'+(canChange?'이번 턴에 움직일 말 선택':'던지는 중에는 변경 불가')+'</span></button>'+
        '</div><div class="yuto-actions yuto-menu-footer">'+button(st.hints_off?'추천 켜기 [H/G]':'추천 끄기 [H/G]','toggle-hints')+button('개발자 보기','play-developer')+backTo()+'</div></div>';
    }
    if(st.phase!=='SELECT')return '';
    const count=st.selected.length,filled=st.rolled.length;
    const syn=core.handSynergy();
    const canSwapPiece=!filled&&core.living().length>1;
    const pb=!filled?core.piggybackPlan():null;
    const isReserveActive=!!(pb&&g&&g.pos==null);
    let piggyBanner='';
    if(pb){
      if(isReserveActive){
        piggyBanner='<div class="yuto-piggyback-cue is-ready"><strong>★ 업기 출발 대기 · 말 '+esc(core.name(g))+'</strong><span>앞선 말 '+esc(core.name(pb.lead))+'('+esc(labelPos(pb.lead.pos))+')에 합류하면 보유점수 +'+pb.supportBonusPct+'% 증폭!</span>'+
          button('앞선 말 '+esc(core.name(pb.lead))+'로 전환','active',pb.lead.id,false,'yuto-pb-btn')+'</div>';
      }else{
        piggyBanner='<div class="yuto-piggyback-cue"><strong>업기 선택지</strong><span>대기 중인 말 '+esc(core.name(pb.reserve))+'를 출발시켜 앞선 말 '+esc(core.name(pb.lead))+'('+esc(labelPos(pb.lead.pos))+')에 업을 수 있습니다 (+'+pb.supportBonusPct+'%).</span>'+
          button('+ 말 '+esc(core.name(pb.reserve))+' 출발 (업기 준비)','active',pb.reserve.id,false,'yuto-pb-btn is-launch')+'</div>';
      }
    }
    let hint='같은 숫자를 모으면 숫자 족보 점수가 올라갑니다.';
    if(syn.total===4)hint='4장 준비 완료 · 왼쪽 슬롯에서 윷 족보별 점수를 확인하고 던지세요.';
    else if(syn.recommended.size>0)hint='파란 표시 패를 추가하면 숫자 족보가 승격됩니다.';
    else if(syn.total===0&&syn.openingHint)hint=(syn.openingHint.name||'숫자 '+syn.openingHint.rank)+' 후보가 있습니다.';
    return '<div class="yuto-pick yuto-wide yuto-hand-tray"><div class="yuto-deck-hand-row">'+deckPanel(false)+'<div class="yuto-hand-col">'+
      '<div class="yuto-hand-bar"><h4>손패 · 말 '+esc(g?core.name(g):'-')+(g?.pos==null&&pb?' (출발 대기)':'')+'</h4><span class="yuto-hand-hint">'+esc(hint)+'</span></div>'+
      piggyBanner+compactHandCards(true)+'<div class="yuto-actions">'+
      button(count?count+'개 던지기':'던질 윷 선택','toss','',!count||!g,'box-primary')+
      button('교체 · '+st.swaps+'회','swap','',!count||!!filled||st.swaps<=0)+
      (canSwapPiece?button(pb&&!isReserveActive?'+ 말 '+esc(core.name(pb.reserve))+' 출발':'말 바꾸기 ('+esc(g?core.name(g):'-')+')','play-pane','piece'):'')+
      button('메뉴','play-pane','menu',false,'yuto-cta-sub')+'</div></div></div></div>';
  }
  function nextRoundRow(){
    const st=s(),act=core.row().act;
    return st.selectRounds?core.rounds.find((row,index)=>row.act>=act&&!st.completedRounds.includes(index)&&index!==st.round):core.rounds[st.round+1];
  }
  function actCompletion(){
    const next=nextRoundRow();
    return core.row().type==='boss'&&next&&next.act>core.row().act
      ?'<p class="yuto-act-complete">'+core.row().act+'막 완료 · 다음: '+next.act+'막</p>':'';
  }
  function servicePreview(cost,target,timing='다음 라운드부터 적용'){
    const coins=s().coins;
    return '<p class="yuto-purchase-preview'+(coins<cost?' is-poor':'')+'"><span>대상: '+esc(target)+'</span><span>비용 '+cost+'냥 · '+
      (coins<cost?'구매 불가 · '+(cost-coins)+'냥 부족':'구매 후 잔액 '+coins+'→'+(coins-cost)+'냥')+'</span><span>'+esc(timing)+'</span></p>';
  }
  function shopOfferStatus(o){
    const st=s(),product=core.product(o),price=shopReceipts.get(o)?.price??core.price(product.price),kind=o.kind;
    const targets={stick:'새 윷 · 보유함 보관',deckTrait:'덱 전체',pieceTrait:'선택할 말 1마리',charm:'런 전체'};
    const inDeck=kind==='stick'&&st.deck.includes(shopReceipts.get(o)?.uid);
    const timing=kind==='stick'?(inDeck?'다음 라운드부터 적용 · 출전 편입 완료':'다음 라운드: 출전 편입 후 적용 · 덱 편집에서 별도 '+core.price(D.economy.equipDeckCost??1)+'냥'):product.discountPerLevel||product.interestCapPerLevel?'할인·이자 지금 적용 · 다음 라운드도 유지':'다음 라운드부터 적용';
    let reason=o.sold?'판매 완료':st.coins<price?'잔액 부족 · '+(price-st.coins)+'냥 더 필요':'';
    if(!reason&&kind==='stick'&&st.collection.length>=D.boxing.collectionMax)reason='보유함 가득';
    if(!reason&&kind==='deckTrait')reason=st.deckTraits.some(t=>t.id===o.ref)?'이미 보유한 덱 특성':st.deckTraits.length>=D.rules.deckTraitSlots?'덱 특성 슬롯 가득':'';
    if(!reason&&kind==='pieceTrait'&&!st.templates.some(t=>!t.traits.includes(o.ref)&&t.traits.length<D.rules.pieceTraitSlots))reason='적용 가능한 말 없음';
    if(!reason&&kind==='charm')reason=st.charms.includes(o.ref)?'이미 보유한 부적':st.charms.length>=D.rules.charmSlots?'부적 슬롯 가득':'';
    return {price,reason,target:shopReceipts.get(o)?.target||targets[kind],timing};
  }
  function shopOfferCard(o){
    const product=core.product(o),status=shopOfferStatus(o);
    const kindLabel={stick:'윷',deckTrait:'덱 특성',pieceTrait:'말 특성',charm:'부적'}[o.kind];
    return '<article class="yuto-option-card yuto-shop-offer kind-'+o.kind+(status.reason?' is-unavailable':'')+'">'+
      '<header><span>'+kindLabel+'</span><b>'+status.price+'냥</b></header><strong>'+esc(product.name)+'</strong><p class="yuto-offer-effect">'+esc(product.effect)+'</p>'+
      shopPurchasePreview(o)+
      '<p class="yuto-offer-reason" role="status">'+esc(status.reason)+'</p>'+
      button(o.sold?'구매 완료':(o.kind==='pieceTrait'?'말 선택':'구매')+' ['+(o.index+1)+']',o.kind==='pieceTrait'?'play-target':'buy',o.index,locked()||!!status.reason,'box-primary')+'</article>';
  }
  function shopPurchasePreview(o){
    const status=shopOfferStatus(o);
    return o.sold?'<p class="yuto-purchase-preview"><span>대상: '+esc(status.target)+'</span><span>'+
      (shopReceipts.has(o)?'구매 직후 잔액 '+shopReceipts.get(o).balance:'구매 완료 · 현재 잔액 '+s().coins)+'냥</span><span>'+esc(status.timing)+'</span></p>':servicePreview(status.price,status.target,status.timing);
  }
  function shopExitButton(label){
    const missing=Math.max(0,D.rules.minDeckSize-s().deck.length);
    return button(missing?'출전 윷 '+missing+'장 부족':label,'next','',locked()||!core.readyForNextRound(),'box-primary');
  }
  function compactShop(){
    const st=s();
    const minDeck=D.rules.minDeckSize,equipCost=core.price(D.economy.equipDeckCost??1);
    const removeCost=core.price(D.economy.removeStickCost),removeRerollCost=core.price(D.economy.removeRerollCost??2);
    if(playPane==='target'){
      const o=st.shop.find(row=>row.index===shopTarget);
      if(!o)return '';
      const product=core.product(o),price=core.price(product.price);
      return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 말 특성 적용</p><h4>특성을 붙일 말 · '+esc(product.name)+'</h4><p>'+esc(product.effect)+'</p><div class="yuto-grid yuto-grid-4">'+
        st.templates.map(t=>{
          const reason=o.sold?'판매 완료':st.coins<price?'잔액 부족':t.traits.includes(o.ref)?'이미 보유한 특성':t.traits.length>=D.rules.pieceTraitSlots?'특성 슬롯 가득':'';
          return '<article class="yuto-option-card"><strong>말 '+('ABCD'[t.id])+'</strong><p>특성 '+t.traits.length+'/'+D.rules.pieceTraitSlots+'</p>'+
            servicePreview(price,'말 '+'ABCD'[t.id])+'<p class="yuto-offer-reason">'+esc(reason)+'</p>'+
            button('이 말에 적용 · '+price+'냥','buy',o.index+':'+t.id,locked()||!!reason,'box-primary')+'</article>';
        }).join('')+'</div><div class="yuto-actions">'+backTo()+'</div></div>';
    }
    if(playPane==='deck-tree'){
      const capPrice=core.price(D.boxing.deckCapacityCost),capFull=st.capacity>=D.boxing.deckCapacityMax;
      const canRemove=st.collection.length>minDeck;
      const pieceCost=core.nextPieceCost();
      const fuseStickCost=core.price(D.boxing.fuseStickCost??2),fusePieceCost=core.price(D.boxing.fusePieceCost??3);
      return '<div class="yuto-pick yuto-wide yuto-shop-tree"><p class="yuto-crumb">상점 › 덱 편집</p>'+
        '<h4>덱 편집 · 출전 '+st.deck.length+'/'+st.capacity+'장 (최소 '+minDeck+'장) · 말 '+st.templates.length+'마리</h4>'+
        '<div class="yuto-grid yuto-service-list">'+
        '<article class="yuto-option-card"><strong>윷 추가 · 출전 편성</strong><p>출전 추가 '+equipCost+'냥 · 강화 · 상한 '+st.capacity+'장</p>'+
          button('보유함 열기','play-pane','inventory',false,'box-primary')+'</article>'+
        '<article class="yuto-option-card"><strong>윷 삭제 (랜덤 4장)</strong><p>'+
          (canRemove?'랜덤 4장 중 선택 삭제 · '+removeCost+'냥':'최소 '+minDeck+'장 도달 (삭제 불가)')+'</p>'+
          button('삭제 후보 보기','play-pane','remove-draft',false,'box-primary')+'</article>'+
        '<article class="yuto-option-card"><strong>윷·말 확률 합성</strong><p>윷 '+fuseStickCost+'냥 · 말 '+fusePieceCost+'냥 (재료 합성 강화)</p>'+
          button('합성소 열기','play-pane','fuse-hub',false,'box-primary')+'</article>'+
        '<article class="yuto-option-card"><strong>말 영입 · 강화</strong><p>보유 '+st.templates.length+'/4마리'+(pieceCost!=null?' · 영입 '+pieceCost+'냥':' · 최대 보유')+'</p>'+
          button('말 관리 열기','play-pane','shop-pieces',false,'box-primary')+'</article>'+
        '</div><div class="yuto-actions">'+
        button('덱 특성 ('+st.deckTraits.length+'/'+D.rules.deckTraitSlots+')','play-pane','traits')+
        button(capFull?'출전 상한 최대':'출전 상한 +1 · '+capPrice+'냥','capacity','',capFull||st.coins<capPrice)+
        roundRefillButton()+backTo('')+'</div><p class="yuto-note">편성·전투 효과는 다음 라운드부터 적용됩니다. 할인·이자 효과는 지금 반영됩니다.</p></div>';
    }
    if(playPane==='fuse-hub'){
      const fsCost=core.price(D.boxing.fuseStickCost??2),fpCost=core.price(D.boxing.fusePieceCost??3);
      const canStick=st.collection.length>minDeck;
      const canPiece=st.templates.length>=2;
      return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 덱 편집 › 확률 합성소</p>'+
        '<h4>윷·말 확률 합성 · 잔액 '+st.coins+'냥</h4>'+
        '<div class="yuto-grid yuto-grid-2">'+
          '<article class="yuto-option-card"><strong>윷 합성 (확률 강화 · '+fsCost+'냥)</strong>'+
            '<p>재료 윷 1장을 합성해 대상 윷을 강화합니다. 같은 숫자나 조커를 재료로 쓰면 성공 확률 +20% (최대 95%). 실패 시 재료만 소모되고 대상 윷은 유지됩니다.</p>'+
            button(canStick?'윷 합성 열기':'최소 '+minDeck+'장 도달 (합성 불가)','play-pane','fuse-stick',!canStick,'box-primary')+'</article>'+
          '<article class="yuto-option-card"><strong>말 합성 (확률 강화 · '+fpCost+'냥)</strong>'+
            '<p>재료 말 1마리를 합성해 대상 말을 대폭 강화하고 특성 1개를 계승합니다. 실패 시에도 소폭 성장합니다.</p>'+
            button(canPiece?'말 합성 열기':'말 2마리 이상 필요 (현재 '+st.templates.length+'마리)','play-pane','fuse-piece',!canPiece,'box-primary')+'</article>'+
        '</div><div class="yuto-actions">'+backTo('deck-tree')+'</div></div>';
    }
    if(playPane==='fuse-stick'){
      const fsCost=core.price(D.boxing.fuseStickCost??2),maxLv=D.stickUpgrade.levels.length;
      const list=st.collection;
      if(!list.some(i=>i.uid===fuseStickTarget&&i.level<maxLv))fuseStickTarget=(list.find(i=>i.level<maxLv)||list[0])?.uid||0;
      if(!list.some(i=>i.uid===fuseStickMat&&i.uid!==fuseStickTarget))fuseStickMat=(list.find(i=>i.uid!==fuseStickTarget)||list[0])?.uid||0;
      const tItem=core.item(fuseStickTarget),mItem=core.item(fuseStickMat);
      const chance=tItem&&mItem?core.stickFuseChance(tItem.uid,mItem.uid):0;
      const tb=tItem&&core.stickById[tItem.type],mb=mItem&&core.stickById[mItem.type];
      const sameBonus=tb&&mb&&(tb.rank===mb.rank||tb.rank===null||mb.rank===null);
      const canFuse=tItem&&mItem&&tItem.uid!==mItem.uid&&tItem.level<maxLv&&st.collection.length>minDeck&&st.coins>=fsCost;
      const opts=cur=>list.map(i=>{const b=core.stickById[i.type];return '<option value="'+i.uid+'"'+(i.uid===cur?' selected':'')+'>['+(b.rank??'J')+'] '+esc(b.name)+' +'+i.level+' (#'+i.uid+')</option>';}).join('');
      return '<div class="yuto-pick yuto-wide yuto-fuse-panel"><p class="yuto-crumb">상점 › 덱 편집 › 확률 합성소 › 윷 합성</p>'+
        '<h4>윷 합성 · 잔액 '+st.coins+'냥 · 보유 '+st.collection.length+'장 (최소 '+minDeck+'장)</h4>'+
        '<div class="yuto-fuse-grid">'+
          '<div class="yuto-fuse-slot"><label>대상 윷 (강화)<select data-fuse-select="stick-target">'+opts(fuseStickTarget)+'</select></label>'+(tItem?coinSummary(tItem.uid):'')+'</div>'+
          '<div class="yuto-fuse-mid"><span class="yuto-fuse-chance"><b>'+Math.round(chance*100)+'%</b><small>성공 확률</small></span>'+
            (sameBonus?'<em class="is-bonus">같은 숫자·조커 +20%!</em>':'<em class="is-tip">같은 숫자 재료 시 +20%</em>')+
            '<small>실패 시 대상 윷 유지</small></div>'+
          '<div class="yuto-fuse-slot"><label>재료 윷 (소모)<select data-fuse-select="stick-mat">'+opts(fuseStickMat)+'</select></label>'+(mItem?coinSummary(mItem.uid):'')+'</div>'+
        '</div>'+servicePreview(fsCost,'윷 #'+fuseStickTarget+' 강화 · 재료 #'+fuseStickMat+' 소모')+'<div class="yuto-actions">'+
        button('윷 합성 시도 · '+fsCost+'냥 ('+Math.round(chance*100)+'%)','do-fuse-stick','',!canFuse,'box-primary')+
        backTo('fuse-hub')+'</div></div>';
    }
    if(playPane==='fuse-piece'){
      const fpCost=core.price(D.boxing.fusePieceCost??3);
      if(st.templates.length<2)return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 덱 편집 › 말 합성</p><p>말 합성은 2마리 이상 보유해야 합니다. 말 영입 후 이용하세요.</p><div class="yuto-actions">'+backTo('fuse-hub')+'</div></div>';
      if(fusePieceTarget>=st.templates.length)fusePieceTarget=0;
      if(fusePieceMat>=st.templates.length||fusePieceMat===fusePieceTarget)fusePieceMat=st.templates.findIndex((_,i)=>i!==fusePieceTarget);
      const tP=st.templates[fusePieceTarget],mP=st.templates[fusePieceMat];
      const chance=tP&&mP?core.pieceFuseChance(tP.id,mP.id):0;
      const canFuse=tP&&mP&&tP.id!==mP.id&&tP.level<6&&st.coins>=fpCost;
      const pOpts=cur=>st.templates.map(t=>'<option value="'+t.id+'"'+(t.id===cur?' selected':'')+'>말 '+'ABCD'[t.id]+' · Lv.'+t.level+' (W '+t.baseWeight+' / HP '+t.baseHealth+' / 공 '+t.baseAttack+')</option>').join('');
      return '<div class="yuto-pick yuto-wide yuto-fuse-panel"><p class="yuto-crumb">상점 › 덱 편집 › 확률 합성소 › 말 합성</p>'+
        '<h4>말 합성 · 잔액 '+st.coins+'냥 · 보유 '+st.templates.length+'마리</h4>'+
        '<div class="yuto-fuse-grid">'+
          '<div class="yuto-fuse-slot"><label>대상 말 (강화)<select data-fuse-select="piece-target">'+pOpts(fusePieceTarget)+'</select></label>'+
            '<article class="yuto-option-card"><strong>말 '+('ABCD'[tP.id])+' · Lv.'+tP.level+'</strong><p>W '+tP.baseWeight+' / HP '+tP.baseHealth+' / 공 '+tP.baseAttack+'</p><small>성공 시 +45W / +20HP / +8공 + 특성 계승</small></article></div>'+
          '<div class="yuto-fuse-mid"><span class="yuto-fuse-chance"><b>'+Math.round(chance*100)+'%</b><small>성공 확률</small></span>'+
            '<em class="is-tip">재료 Lv당 +15%</em><small>실패 시 +12W/+6HP 보전</small></div>'+
          '<div class="yuto-fuse-slot"><label>재료 말 (소모)<select data-fuse-select="piece-mat">'+pOpts(fusePieceMat)+'</select></label>'+
            '<article class="yuto-option-card"><strong>말 '+('ABCD'[mP.id])+' · Lv.'+mP.level+'</strong><p>W '+mP.baseWeight+' / HP '+mP.baseHealth+' / 공 '+mP.baseAttack+'</p><small>합성 후 소모됩니다</small></article></div>'+
        '</div>'+servicePreview(fpCost,'말 '+'ABCD'[tP.id]+' 강화 · 말 '+'ABCD'[mP.id]+' 소모')+'<div class="yuto-actions">'+
        button('말 합성 시도 · '+fpCost+'냥 ('+Math.round(chance*100)+'%)','do-fuse-piece','',!canFuse,'box-primary')+
        backTo('fuse-hub')+'</div></div>';
    }
    if(playPane==='remove-draft'){
      const canRemove=st.collection.length>minDeck;
      const offers=(st.removeOffers||[]).map(uid=>core.item(uid)).filter(Boolean);
      return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 덱 편집 › 윷 삭제 (랜덤 4장)</p>'+
        '<h4>윷 삭제 · 잔액 '+st.coins+'냥 · 보유 '+st.collection.length+'장 (최소 '+minDeck+'장 유지)</h4>'+
        '<p class="yuto-note">무작위로 뽑힌 4장 중 원하는 윷을 '+removeCost+'냥에 삭제합니다. 원하는 패가 없으면 '+removeRerollCost+'냥으로 후보를 다시 뽑을 수 있습니다.</p>'+
        (offers.length
          ?'<div class="yuto-hand-grid">'+offers.map(item=>{
            const equipped=st.deck.includes(item.uid);
            return '<div class="yuto-hand-slot"><small class="yuto-badge '+(equipped?'is-in':'is-bag')+'">'+(equipped?'출전 중':'보관 중')+' · Lv.'+item.level+'</small>'+
              coinSummary(item.uid)+servicePreview(removeCost,'윷 #'+item.uid+' 삭제','지금 보유함에서 삭제 · 다음 라운드 덱에 반영')+button(canRemove?'삭제 · '+removeCost+'냥':'최소 '+minDeck+'장 유지','delete-stick',item.uid,!canRemove||st.coins<removeCost,'box-primary')+'</div>';
          }).join('')+'</div>'
          :'<p class="yuto-note">이번 4장 후보를 모두 삭제했습니다. 다시 뽑기로 새 후보를 확인할 수 있습니다.</p>')+
        '<div class="yuto-actions">'+
        button('후보 4장 다시 뽑기 · '+removeRerollCost+'냥','reroll-remove','',!canRemove||st.coins<removeRerollCost)+
        backTo('deck-tree')+'</div></div>';
    }
    if(playPane==='inventory'){
      const items=[...st.collection].sort((a,b)=>Number(st.deck.includes(a.uid))-Number(st.deck.includes(b.uid))||b.uid-a.uid);
      const pages=Math.max(1,Math.ceil(items.length/4)),page=playIndex%pages;
      const visible=items.slice(page*4,page*4+4);
      return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 덱 편집 › 윷 추가·출전 편성</p>'+
        '<h4>보유함 · 출전 '+st.deck.length+'/'+st.capacity+' (최소 '+minDeck+'장 · '+(page+1)+'/'+pages+'쪽)</h4><div class="yuto-hand-grid">'+
        visible.map(item=>{
          const equipped=st.deck.includes(item.uid);
          return '<div class="yuto-hand-slot"><small class="yuto-badge '+(equipped?'is-in':'is-bag')+'">'+(equipped?'출전 중':'보관 중')+' · Lv.'+item.level+'</small>'+
            coinSummary(item.uid)+button('관리 · 강화','play-item',item.uid,false,'box-primary')+'</div>';
        }).join('')+'</div><div class="yuto-actions">'+
        (pages>1?button('이전 4장','play-page-prev',pages,page===0)+button('다음 4장','play-page',pages):'')+
        backTo('deck-tree')+'</div></div>';
    }
    if(playPane==='item'){
      const item=core.item(managedItem);
      if(!item)return '<div class="yuto-pick"><p>이 윷은 보유함에서 빠졌습니다.</p><div class="yuto-actions">'+backTo('inventory')+'</div></div>';
      const equipped=st.deck.includes(item.uid);
      const upgrade=D.stickUpgrade.levels.find(row=>row.level===item.level+1);
      const canUnequip=st.deck.length>minDeck;
      const canEquip=st.deck.length<st.capacity&&st.coins>=equipCost;
      const canSell=st.collection.length>minDeck;
      return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 덱 편집 › 윷 관리</p>'+
        '<h4>윷 관리 · '+(equipped?'출전 중':'보관 중')+' · Lv.'+item.level+' · 잔액 '+st.coins+'냥</h4>'+coinSummary(item.uid)+
        (!equipped?servicePreview(equipCost,'윷 #'+item.uid+' 출전 편입'):'')+
        (upgrade?'<p>강화 성공 '+percent(upgrade.success)+' · 실패 시 '+(upgrade.onFail==='keep'?'현재 단계 유지':'1단계 하락')+'</p>'+servicePreview(core.price(upgrade.cost),'윷 #'+item.uid+' Lv.'+item.level+'→'+upgrade.level):'')+
        '<div class="yuto-actions">'+
        button(equipped?(canUnequip?'출전에서 빼기':'최소 '+minDeck+'장 유지'):'출전에 넣기 · '+equipCost+'냥','loadout',item.uid,equipped?!canUnequip:!canEquip,'box-primary')+
        button(upgrade?'강화 · '+core.price(upgrade.cost)+'냥 ('+Math.round(upgrade.success*100)+'%)':'최대 강화','upgrade-stick',item.uid,!upgrade||st.coins<core.price(upgrade.cost))+
        button('판매 · +'+core.saleRefund(item.uid)+'냥','sell-stick',item.uid,!canSell)+
        button('윷 삭제 (랜덤 4장)','play-pane','remove-draft')+
        backTo('inventory')+'</div></div>';
    }
    if(playPane==='traits'){
      return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 덱 편집 › 덱 특성</p><h4>덱 특성 · 잔액 '+st.coins+'냥</h4>'+(st.deckTraits.length
        ?'<div class="yuto-grid yuto-grid-3">'+st.deckTraits.map((t,index)=>{
          const cost=core.price(D.boxing.traitUpgradeCost*t.level),maxed=t.level>=3;
          const info=core.traitById[t.id],timing=info.discountPerLevel||info.interestCapPerLevel?'할인·이자 지금 적용 · 다음 라운드도 유지':'다음 라운드부터 적용';
          return '<article class="yuto-option-card"><strong>'+esc(info.name)+' Lv.'+t.level+'</strong><p>'+esc(info.effect)+'</p>'+(!maxed?servicePreview(cost,'덱 전체 · Lv.'+t.level+'→'+(t.level+1),timing):'<p>최대 단계</p>')+'<div class="yuto-actions">'+
            button(maxed?'최대 단계':'특성 강화 · '+cost+'냥','upgrade-trait',index,maxed||st.coins<cost,'box-primary')+
            button('삭제','remove-trait',index)+'</div></article>';
        }).join('')+'</div>'
        :'<p>보유한 덱 특성이 없습니다.</p>')+'<div class="yuto-actions">'+backTo('deck-tree')+'</div></div>';
    }
    if(playPane==='shop-pieces'){
      const pieceCost=core.nextPieceCost(),nextName=st.templates.length<4?'ABCD'[st.templates.length]:'';
      return '<div class="yuto-pick yuto-wide"><p class="yuto-crumb">상점 › 덱 편집 › 말 영입·강화</p>'+
        '<h4>말 영입·강화 · 잔액 '+st.coins+'냥 · 보유 '+st.templates.length+'/4마리</h4><div class="yuto-grid yuto-grid-4">'+
        st.templates.map(t=>{
          const cost=core.price(D.boxing.pieceUpgradeCost*(t.level+1)),maxed=t.level>=6,lim=core.moveLimit(t);
          return '<article class="yuto-option-card"><strong>말 '+('ABCD'[t.id])+' · Lv.'+t.level+'</strong><p>W '+t.baseWeight+' / HP '+t.baseHealth+' / 공격 '+t.baseAttack+'</p>'+
            (!maxed?'<p>강화: +'+D.boxing.pieceUpgradeWeight+'W / +'+D.boxing.pieceUpgradeHealth+'HP / +'+D.boxing.pieceUpgradeAttack+'공격</p>'+servicePreview(cost,'말 '+'ABCD'[t.id]):'<p>최대 단계</p>')+
            '<div class="yuto-limit-row"><span>이동 상한 '+lim+'칸</span>'+
            button('−','move-limit',t.id+':-1',lim<=1)+button('+','move-limit',t.id+':1',lim>=core.moveRange.max)+'</div>'+
            button(maxed?'최대 단계':'말 강화 · '+cost+'냥','upgrade-piece',t.id,maxed||st.coins<cost,'box-primary')+
            t.traits.map((id,index)=>button(esc(core.pieceTraitById[id].name)+' 삭제','remove-piece-trait',t.id+':'+index)).join('')+
            '</article>';
        }).join('')+
        (pieceCost!=null?'<article class="yuto-option-card is-recruit"><strong>+ 새 말 영입 (말 '+nextName+')</strong><p>말을 추가해 대기 말 출발 → 앞선 말에 업기(+50%) 전략을 해금하세요.</p>'+
          servicePreview(pieceCost,'새 말 '+nextName)+
          button('말 '+nextName+' 영입 · '+pieceCost+'냥','buy-piece','',st.coins<pieceCost,'box-primary')+'</article>':'')+
        '</div><div class="yuto-actions">'+
        (st.templates.length>=2?button('말 확률 합성','play-pane','fuse-piece'):'')+
        backTo('deck-tree')+'</div></div>';
    }
    const reload=D.economy.rerollBase+st.rerolls*D.economy.rerollStep;
    const next=nextRoundRow(),exitLabel=next?(next.act!==core.row().act?next.act+'막 라운드 선택':next.id+' 라운드 선택'):'다음 라운드 선택';
    return '<div class="yuto-pick yuto-wide yuto-shop-root"><h4>상점 · '+esc(core.row().id)+' 완료</h4><p>예상 이자 +'+core.interest()+'냥</p>'+actCompletion()+'<div class="yuto-grid yuto-grid-3">'+
      st.shop.map(shopOfferCard).join('')+'</div><p class="yuto-shop-ready">덱 '+st.deck.length+'/'+st.capacity+'장 · 최소 '+minDeck+'장 · 잔액 '+st.coins+'냥</p><div class="yuto-actions yuto-shop-root-actions">'+
      button('덱 편집','play-pane','deck-tree')+
      button('상품 다시 뽑기 · '+reload+'냥','reroll','',st.coins<reload)+
      shopExitButton(exitLabel)+'</div><p class="yuto-note">출구를 클릭하거나 Tab 선택 후 Enter로 이동합니다.</p></div>';
  }
  let shopTarget=0,managedItem=0;
  function roundPicker(){
    const st=s(),cards=core.roundCards(),available=cards.filter(card=>card.available);
    const act=core.row().act;
    if(!seenActs.has(act)){
      seenActs.add(act);
      announce(act+'막 시작 · 출전 목표 '+num(Math.min(...(available.length?available:cards).map(card=>card.target)))+'점부터 · 판과 위험을 확인하세요');
    }
    const types={normal:'일반',elite:'정예',boss:'보스'};
    const sprites={normal:'goblin',elite:'tiger',boss:'reaper'};
    const lockSrc=esc(new URL('assets/lacquer/lock-seal.png',assetBase).href);
    const lockOverlay='<span class="yuto-round-lock-overlay" aria-hidden="true"><img src="'+lockSrc+'" alt="" onerror="this.style.display=\'none\'"></span>';
    const lockedInfo=available.length?'':'<p class="yuto-round-empty" role="status">지금 시작할 수 있는 라운드가 없습니다. 선택 초기화로 완료 기록에 맞춰 다시 확인할 수 있습니다.</p>';
    const actTitle=core.row()?core.row().act+'막':'전장';
    const progress=cards.length?'<ol class="yuto-act-track" aria-label="막 진행 단계">'+cards.map(card=>{
      const cls=card.done?'is-done':card.available?'is-open':'is-locked';
      return '<li class="'+cls+'"><i>'+(card.done?'✓':card.available?'●':'🔒')+'</i><span>'+esc(card.id)+' '+esc(types[card.type])+'</span></li>';
    }).join('')+'</ol>':'';
    return '<section class="yuto-pick yuto-wide yuto-round-picker">'+
      '<header class="yuto-stage-head"><div><h4>'+actTitle+' 라운드 선택</h4></div>'+
      '<div class="yuto-reroll-pill" aria-label="남은 라운드 조건 초기화권"><span>초기화권</span><b>'+st.roundRerolls+'</b>'+(st.roundRerolls?'':'<small>상점 덱 편집에서 충전</small>')+'</div></header>'+
      progress+lockedInfo+'<div class="yuto-grid yuto-grid-3 yuto-blind-grid">'+cards.map(card=>{
      const stateClass=card.done?' is-done':card.available?' is-open':' is-locked';
      const tierClass=' tier-'+card.type;
      const lockedCard=!card.done&&!card.available;
      const row=core.rounds[card.index],condition=D.run.roundSelection?.conditions[st.roundConditions?.[card.index]??0];
      const threat=[row.obstacles?.length?'지름길('+row.obstacles.join(',')+') 봉인':'',row.extraBosses?'추가 보스 '+row.extraBosses:'',row.monsters?.length?'몬스터 '+row.monsters.length:'',row.pulseDamage?'갱신 충격 -'+row.pulseDamage+'HP':''].filter(Boolean).join(' · ')||'기본 수문장 교전';
      return '<article class="yuto-blind-card'+tierClass+stateClass+'">'+
        '<div class="yuto-blind-ribbon"><span>'+esc(card.id)+'</span><b>'+esc(types[card.type])+'</b></div>'+
        '<p class="yuto-round-map">'+esc(row.mapName||'기본 윷판')+'</p>'+
        '<div class="yuto-blind-hero"><small>완주 목표</small><strong>'+num(card.target)+'<span>점</span></strong></div>'+
        '<div class="yuto-blind-meta"><span class="yuto-meta-reward">보상 +'+card.reward+'냥</span><b class="yuto-meta-cond">'+esc(card.condition)+'</b></div>'+
        '<p class="yuto-round-condition">목표 ×'+fix(condition?.targetX??1)+' / 보상 ×'+fix(condition?.rewardX??1)+'</p>'+
        '<div class="yuto-blind-crest">'+enemyPortrait(sprites[card.type]||'goblin','idle',68)+(lockedCard?lockOverlay:'')+
        (card.done?'<span class="yuto-round-done-stamp">✓ 완료</span>':'')+'</div>'+
        '<p class="yuto-round-threat">위험 · '+esc(threat)+'</p>'+
        (card.done?'<div class="yuto-blind-state is-done">✓ 클리어 완료</div>':
          lockedCard?'<div class="yuto-blind-state is-locked">'+esc(card.unlock)+'</div>':
          '<div class="yuto-blind-cta">'+button(card.id+' 출전 ['+(available.indexOf(card)+1)+']','choose-round',card.index,locked(),'box-primary yuto-cta-main')+
          button('↻ 조건 바꾸기','reroll-round',card.index,locked()||st.roundRerolls<=0,'yuto-cta-sub')+'</div>')+'</article>';
    }).join('')+'</div>'+(!available.length?'<div class="yuto-actions">'+
      button('라운드 선택 초기화','reset-round-selection','',locked(),'box-primary')+
      button('타이틀로 돌아가기','exit-round-selection','',locked())+'</div>':'')+'</section>';
  }
  function roundRefillButton(){
    const st=s();
    if(!st.selectRounds)return '';
    const price=core.roundRefillCost();
    return button(st.roundRefillBought?'초기화권 충전 완료':'초기화권 +1 · '+price+'냥','round-refill','',st.roundRefillBought||st.coins<price);
  }
  function transitionModal(){
    const st=s(),choosing=st.phase==='TRAIT'&&(compact()||st.selectRounds);
    if(!choosing&&!deckReveal)return '';
    const start='<div class="box-battle-scrim yuto-dialog-scrim"><section class="yuto-risk-popup'+(choosing?' yuto-augment-modal':'')+'" role="dialog" aria-modal="true" aria-labelledby="yutoDialogTitle" tabindex="-1">';
    const end='</section></div>';
    if(choosing){
      const tiers=[{cls:'tier-silver',label:'안전'},{cls:'tier-gold',label:'도전'},{cls:'tier-prism',label:'고위험'}];
      return start+'<header class="yuto-augment-head"><h4 id="yutoDialogTitle">'+esc(core.row().id)+' 리스크 선택</h4></header>'+
        '<div class="yuto-grid yuto-grid-3 yuto-augment-grid">'+
        st.riskOffers.map(id=>{
          const risk=D.riskChoices.find(row=>row.id===id),tier=id==='standard'?{cls:'tier-standard',label:'기본'}:tiers[Math.min(2,risk.risk)];
          const goal=Math.round(core.row().target*risk.targetX);
          const reward=Math.max(1,Math.round(core.row().baseReward*risk.rewardX));
          const delta=(value,base)=>(value>=base?'+':'')+Math.round((value/base-1)*100)+'%';
          return '<article class="yuto-augment-card '+tier.cls+'">'+
            '<span class="yuto-augment-tier">'+tier.label+'</span>'+
            '<div class="yuto-augment-emblem">'+graphic(['well','tax','thorns'][Math.min(2,risk.risk)],'idle',62)+'</div>'+
            '<strong class="yuto-augment-name">'+esc(risk.name)+'</strong>'+
            '<div class="yuto-augment-effects">'+
              '<div class="yuto-aug-row is-gain"><i>▲</i><div><small>얻는 것</small><span>'+esc(risk.upside||'보상 ×'+fix(risk.rewardX))+'</span></div></div>'+
              '<div class="yuto-aug-row is-cost"><i>▼</i><div><small>감수할 것</small><span>'+esc(risk.downside||'목표 ×'+fix(risk.targetX))+'</span></div></div>'+
            '</div>'+
            '<div class="yuto-augment-goal">완주 목표 <b>'+num(goal)+'점</b><small>기본 '+num(core.row().target)+'점 대비 '+signedScore(goal-core.row().target)+'점 ('+delta(goal,core.row().target)+')</small>'+
            '보상 <b>+'+reward+'냥</b><small>기본 +'+core.row().baseReward+'냥 대비 '+signedScore(reward-core.row().baseReward)+'냥 ('+delta(reward,core.row().baseReward)+')</small></div>'+
            (playPane==='risk-detail'?'<p class="yuto-augment-detail">'+esc(risk.effect)+'</p>':'')+
            button(tier.label+' 선택 ['+(st.riskOffers.indexOf(id)+1)+']','risk',id,false,'box-primary yuto-cta-main')+'</article>';
        }).join('')+'</div><div class="yuto-actions">'+button(playPane==='risk-detail'?'상세 닫기':'효과 상세 보기','play-detail','risk-detail',false,'yuto-cta-sub')+'</div>'+end;
    }
    const deck=D.starterDecks.find(row=>row.id===st.starter);
    const contents=new Map();
    for(const uid of st.deck){
      const {type,level}=core.item(uid),key=type+':'+level;
      const row=contents.get(key)||{coin:core.stickById[type],level,count:0};
      row.count++;contents.set(key,row);
    }
    return start+'<p>'+esc(st.trait.name)+' · 완주 목표 '+num(st.target)+'점</p>'+
      '<h4 id="yutoDialogTitle" class="yuto-deck-name">'+esc(deck?.name||'출전 덱')+'</h4>'+
      '<p class="yuto-deck-count">출전 윷 <strong>'+st.deck.length+'장</strong></p><p class="yuto-round-threat">감수할 것 · '+esc(st.trait?.downside||st.trait?.effect||'기본 조건')+'</p>'+
      '<div class="yuto-deck-contents"><div><ul aria-label="숫자별 출전 윷 목록">'+[...contents.values()].map(({coin,level,count})=>
        '<li><b>'+esc(coin.rank??'J')+'</b><span>'+esc(coin.name)+(level?' +'+level:'')+'</span><strong>'+count+'장</strong></li>'
      ).join('')+'</ul></div></div><div class="yuto-actions">'+button('계속','continue-round','',false,'box-primary')+'</div>'+end;
  }
  function compactStage(){
    const st=s();
    if(st.phase==='MENU'&&splash==='deck'&&!loading){
      const pages=Math.max(1,Math.ceil(D.starterDecks.length/3)),page=playIndex%pages;
      const visible=D.starterDecks.slice(page*3,page*3+3);
      const themes=['deck-jade','deck-sky','deck-gold'];
      return '<section class="yuto-pick yuto-wide yuto-deck-picker"><header class="yuto-stage-head is-centered"><h4>출전 덱 선택'+(pages>1?' ('+(page+1)+'/'+pages+')':'')+'</h4></header><div class="yuto-grid yuto-grid-3 yuto-deck-grid">'+
        visible.map((deck,idx)=>{
          const i=page*3+idx,trait=core.traitById[deck.trait];
          return '<article class="yuto-deck-card '+themes[i%3]+'">'+
            '<div class="yuto-deck-ribbon"><span>'+esc(deck.style||deck.theme)+'</span><strong>'+esc(deck.name)+'</strong></div>'+
            '<div class="yuto-deck-crest">'+graphic(['coin1','feather','anvil'][i%3],'front',76)+'</div>'+
            '<div class="yuto-deck-trait"><small>고유 특성</small><b>'+esc(trait?.name||deck.theme)+'</b><p>'+esc(deck.summary||deck.modifier)+'</p></div>'+
            (playPane==='deck-detail'?'<p class="yuto-deck-list">'+esc(Object.entries(deck.sticks).filter(([,n])=>n).map(([id,n])=>core.stickById[id].name+' ×'+n).join(' · '))+'</p>'
              :'<div class="yuto-deck-stats"><span><b>'+num(D.rules.deckSize)+'</b><small>기본 윷</small></span><span><b>'+num(deck.sticks.joker)+'</b><small>조커</small></span><span class="is-coin"><b>'+deck.coins+'냥</b><small>시작 재화</small></span></div>')+
            button('이 덱으로 출발','deck',deck.id,false,'box-primary yuto-cta-main')+'</article>';
        }).join('')+'</div><div class="yuto-actions">'+
        (pages>1?button('다음 덱 목록','play-page',pages,false,'yuto-cta-sub'):'')+
        button(playPane==='deck-detail'?'구성 닫기':'덱 구성 보기','play-detail','deck-detail',false,'yuto-cta-sub')+
        button('타이틀로','title','',false,'yuto-cta-sub')+'</div></section>';
    }
    if(st.phase==='ROUND')return roundPicker();
    if(st.phase==='TRAIT')return '<p class="yuto-context">'+esc(core.row().id)+' · '+esc(D.starterDecks.find(deck=>deck.id===st.starter)?.name||'출전 덱')+' · 윷 '+st.deck.length+'장</p>';
    if(st.phase==='SHOP')return compactShop();
    if(st.phase==='WIN'||st.phase==='LOSE')return '<div class="yuto-pick"><h4>'+ (st.phase==='WIN'?'3막 완주':'라운드 종료')+'</h4><p>확정점수 '+num(st.score)+' / '+num(st.target)+'</p><div class="yuto-actions">'+
      button('같은 시드로 다시 시작','start-real')+button('개발자 보기','play-developer')+'</div></div>';
    return stage();
  }
  function stage() {
    const st=s(),phase=st.phase;
    if(phase==='MENU'){
      if(loading)return '<section class="yuto-title yuto-hero-stage"><div class="yuto-title-card"><span class="yuto-kicker">잠시만 기다려 주세요</span><h4>보드 준비 중</h4><progress id="yutoLoad" max="1" value="0">0%</progress><p id="yutoLoadText" aria-live="polite">에셋 읽는 중</p></div></section>';
      if(splash==='deck'){
        return '<section class="yuto-title"><h4>시작 덱 선택</h4><div class="box-offers">'+D.starterDecks.map((deck,i)=>
          '<article class="yuto-choice">'+graphic(['coin','joker','deck'][i%3],'front',72)+button(esc(deck.name),'deck',deck.id,false,'box-primary')+
          '<b>'+esc(deck.theme)+' · '+deck.coins+'냥 · '+D.rules.deckSize+'개</b><details><summary>세부사항</summary>'+
          '<p>'+esc(deck.modifier)+'</p><p>'+esc(Object.entries(deck.sticks).filter(([,count])=>count).map(([id,count])=>core.stickById[id].name+' '+count).join(' · '))+'</p></details></article>').join('')+
          '</div>'+button('뒤로','title')+'</section>';
      }
      const crestSrc=esc(new URL('assets/lacquer/title-crest.png',assetBase).href);
      return '<section class="yuto-title yuto-hero-stage"><div class="yuto-title-card">'+
        '<div class="yuto-hero-emblem">'+graphic('coin1','front',52)+'<div class="yuto-crest-ring"><img src="'+crestSrc+'" alt="윷토체스 문장"></div>'+graphic('joker','front',52)+'</div>'+
        '<h4>윷토체스</h4><p>윷패를 조합하고 말을 업어 전장을 돌파하세요.</p>'+
        '<div class="yuto-hero-actions">'+button('게임 시작 [Enter]','choose-starter','',false,'box-primary yuto-cta-hero')+'</div><p>Enter 또는 Space</p></div></section>';
    }
    if(phase==='ROUND')return roundPicker();
    if(phase==='TRAIT'&&st.selectRounds)return '';
    if(phase==='TRAIT')return '<h4>'+core.row().id+' · 리스크 선택</h4><div class="box-offers">'+st.riskOffers.map(id=>{
      const risk=D.riskChoices.find(x=>x.id===id);
      return '<article class="yuto-choice">'+graphic(['node','fortune','impact'][Math.min(2,risk.risk)],'idle',54)+
        button(esc(risk.name),'risk',risk.id,false,'box-primary')+'<b>목표 '+num(core.row().target*risk.targetX)+' · 보상 ×'+fix(risk.rewardX)+
        '</b><details><summary>세부사항</summary><p>'+esc(risk.effect)+'</p></details></article>';
    }).join('')+'</div>';
    if(phase==='PREP')return button('라운드 출전','start','',locked(),'box-primary');
    if(phase==='REWARD'){
      const r=st.reward;
      const finalRound=st.selectRounds?st.completedRounds.length+1===core.rounds.length:st.round===core.rounds.length-1;
      const primary=finalRound?'보상 받고 런 결과 보기':st.selectRounds?'보상 받고 상점으로':'보상 +'+r.sum+'냥 받기';
      const actions=button(primary,'reward',st.selectRounds?'shop':'',locked(),'box-primary')+
        (st.selectRounds&&!finalRound?button('상점 없이 이자 +'+core.interest({...st,coins:st.coins+r.sum})+'냥','reward','skip',locked()||!core.readyForNextRound(),'yuto-cta-sub yuto-skip-shop'):'');
      const basis=['라운드 '+core.row().baseReward+' × 리스크 '+fix(st.trait.rewardX),'투척 '+st.tosses+' × '+D.economy.perRemainingToss+'냥',D.economy.interestPer+'냥당 1냥 · 최대 '+core.interest({...st,coins:Number.MAX_SAFE_INTEGER})+'냥','초과 '+D.boxing.overflowStep+'점당 '+D.boxing.overflowCoins+'냥',''];
      return '<section class="box-round-result yuto-between-center"><small>ROUND CLEAR · '+esc(core.row().id)+'</small><h4>라운드 결과</h4>'+actCompletion()+'<div class="box-memory-grid"><div>완주 정산<b>'+num(st.score)+' / '+num(st.target)+'</b></div><div>초과 점수<b>+'+num(r.overflow)+'</b></div></div><dl class="box-rewards">'+[['기본',r.base],['남은 투척',r.remaining],['이번 이자',r.interest],['초과 보너스',r.bonus],['받을 합계',r.sum]].map(([n,v],i)=>'<dt>'+n+' <small>'+basis[i]+'</small></dt><dd>'+v+'냥</dd>').join('')+'</dl><p>잔액 '+st.coins+'→'+(st.coins+r.sum)+'냥</p><div class="yuto-actions">'+actions+'</div>'+(!finalRound&&st.selectRounds?'<p class="yuto-note">상점을 포기하면 보상 수령 후 잔액 기준 이자를 한 번 더 받습니다.</p>':'')+'</section>';
    }
    if(phase==='CHOICE')return '<section class="yuto-between-center"><h4>보상 +'+st.reward.sum+'냥 수령 · 잔액 '+st.coins+'냥</h4><p>상점에서 윷·특성 구매와 말 강화를 준비하세요.</p><div class="yuto-actions">'+button('상점으로','enter-shop','',locked(),'box-primary')+button('상점 없이 이자 +'+core.interest()+'냥','skip-shop','',locked()||!core.readyForNextRound(),'yuto-cta-sub yuto-skip-shop')+'</div><p class="yuto-note">상점을 포기하면 현재 잔액 기준 이자를 한 번 더 받습니다.</p></section>';
    if(phase==='SHOP')return shopPanel();
    if(phase==='WIN'||phase==='LOSE'){
      const r=st.record;return '<div class="box-run-memory"><small>YUTOCHESS / REMEMBER THIS BUILD</small><h4>'+(phase==='WIN'?'윷토체스 · 3막 돌파':'윷토체스 · 다음에는 더 크게')+'</h4><p>완주 정산 '+num(st.total)+' · 이번 라운드 '+num(st.score)+'/'+num(st.target)+' · 보스 '+r.bosses+'체</p><div class="box-memory-grid"><div>최고 증가량<b>'+num(r.maxGain)+' W</b></div><div>N × M × X<b>'+num(r.maxN)+' × '+num(r.maxM)+' × '+fix(r.maxX)+'</b><small>각 항목의 개별 최대치</small></div><div>최대 전투 피해<b>'+num(r.maxHit)+'</b></div><div>최대 HP / 공격<b>'+num(r.maxHp)+' / '+num(r.maxAttack)+'</b></div></div><div class="box-traits">'+traitCards()+'</div><p>시드 '+st.seed+' · 가장 크게 터진 조합을 다음 런에서 다시 만들어 보세요.</p>'+button('같은 시드로 새 런','reset','','','box-primary')+' '+button('빌드·사건 기록 저장','save')+'</div>';
    }
    return '';
  }
  function shopPanel() {
    const st=s(),minDeck=D.rules.minDeckSize,equipCost=core.price(D.economy.equipDeckCost??1),removeCost=core.price(D.economy.removeStickCost),removeRerollCost=core.price(D.economy.removeRerollCost??2);
    const offer=o=>{const d=core.product(o),canBuy=!locked()&&!o.sold&&st.coins>=core.price(d.price);
      return '<article class="box-shop-card"><small>'+esc({stick:'윷가락',deckTrait:'덱 특성',pieceTrait:'말 특성',charm:'부적'}[o.kind])+'</small><b>'+icons(d)+esc(d.name)+'</b><p>'+esc(d.effect)+'</p>'+shopPurchasePreview(o)+'<p class="yuto-offer-reason">'+esc(shopOfferStatus(o).reason)+'</p>'+(o.kind==='pieceTrait'?'<span>'+core.price(d.price)+'냥 · 붙일 말 선택</span><div class="box-target-pieces">'+st.templates.map(t=>button(pieceIcon(t.id)+' '+('ABCD'[t.id]),'buy',o.index+':'+t.id,!canBuy||t.traits.length>=D.rules.pieceTraitSlots||t.traits.includes(o.ref))).join('')+'</div>':button(o.sold?(o.kind==='stick'?'구매 완료 · 보유함에 추가':'구매 완료'):core.price(d.price)+'냥 구매','buy',o.index,!canBuy))+(o.sold&&o.kind==='pieceTrait'?'<small>구매 완료</small>':'')+'</article>';};
    const owned=loadoutButtons();
    const removeOffers=(st.removeOffers||[]).map(uid=>core.item(uid)).filter(Boolean);
    const removeDraftHtml='<div class="box-shop-services"><h4>윷 삭제 (랜덤 4장 · 최소 '+minDeck+'장)</h4>'+
      '<div class="box-loadout">'+removeOffers.map(i=>button(esc(core.stickById[i.type].name)+' #'+i.uid+' 삭제 · '+removeCost+'냥','delete-stick',i.uid,locked()||st.collection.length<=minDeck||st.coins<removeCost)).join('')+'</div>'+
      button('삭제 후보 4장 다시 뽑기 · '+removeRerollCost+'냥','reroll-remove','',locked()||st.collection.length<=minDeck||st.coins<removeRerollCost)+'</div>';
    return '<h4>상점 · 다음 라운드를 준비하세요.</h4><div class="box-shop-columns"><section class="box-shop-area" aria-label="윷 구매와 덱 편집"><h4>'+icons({icons:['bamboo']},'윷')+'윷 구매 · 덱 편집</h4><div class="box-offers">'+st.shop.filter(o=>o.kind==='stick').map(offer).join('')+'</div><label>구매와 동시에 삭제할 윷<select id="boxReplace">'+inventoryOptions(true)+'</select></label><details class="box-deck-edit" data-box-detail="deck-edit"><summary>덱 편집 · 출전 '+st.deck.length+'/'+st.capacity+'개</summary><p>구매한 윷은 [보관]에 들어갑니다. 보관 윷을 출전에 넣을 때 '+equipCost+'냥이 소모되며, 최소 '+minDeck+'장을 유지해야 합니다.</p><div class="box-loadout">'+owned+'</div>'+button('출전 상한 +1 / '+core.price(D.boxing.deckCapacityCost)+'냥','capacity','',locked()||st.capacity>=D.boxing.deckCapacityMax)+'<div class="box-shop-services"><h4>윷 강화 · 판매</h4><label>보유 윷<select id="boxOwned">'+inventoryOptions()+'</select></label><p id="boxUpgradeInfo"></p>'+button('강화 시도','upgrade-stick','',locked())+' '+button('판매','sell-stick','',locked()||st.collection.length<=minDeck)+'<small>확률 강화는 유지/하락을 적용합니다.</small></div>'+removeDraftHtml+'</details></section><section class="box-shop-area" aria-label="특성 구매와 편집"><h4>'+icons({icons:['star']},'특성')+'특성 구매</h4><div class="box-offers">'+st.shop.filter(o=>o.kind!=='stick').map(offer).join('')+'</div><details data-box-detail="deck-traits"><summary>보유 덱 특성 '+st.deckTraits.length+'/'+D.rules.deckTraitSlots+' · 강화/삭제</summary><div class="box-traits">'+traitCards()+'</div></details></section></div><section class="box-piece-management" aria-label="말별 강화와 특성"><h4>말 관리 · 각 말에 적용</h4><div class="box-offers">'+st.templates.map(t=>{const cost=core.price(D.boxing.pieceUpgradeCost*(t.level+1)),lim=core.moveLimit(t);return '<article class="box-shop-card box-piece-template"><b>'+pieceIcon(t.id)+'말 '+'ABCD'[t.id]+' Lv.'+t.level+'</b><span>시작 W '+t.baseWeight+' / HP '+t.baseHealth+' / 공격 '+t.baseAttack+' / 속도 '+t.moveSpeed+'</span><div class="yuto-limit-row"><span>이동 상한 '+lim+'칸</span>'+button('−','move-limit',t.id+':-1',locked()||lim<=1)+button('+','move-limit',t.id+':1',locked()||lim>=core.moveRange.max)+'</div><small>weight 계수 HP '+fix(t.healthCoeff)+' · 공격 '+fix(t.attackCoeff)+'</small>'+button(t.level>=6?'최대 강화':'이 말 강화 '+cost+'냥','upgrade-piece',t.id,locked()||t.level>=6||st.coins<cost)+'<small>다음 라운드부터 적용</small><div>'+t.traits.map((id,index)=>'<p>'+icons(core.pieceTraitById[id])+esc(core.pieceTraitById[id].name)+' '+button('삭제','remove-piece-trait',t.id+':'+index,locked())+'</p>').join('')+(t.traits.length<D.rules.pieceTraitSlots?'<p class="box-muted">빈 특성 '+(D.rules.pieceTraitSlots-t.traits.length)+'칸</p>':'')+'</div></article>';}).join('')+'</div></section><div class="box-shop-footer">'+button('상품 다시 뽑기 '+(D.economy.rerollBase+st.rerolls*D.economy.rerollStep)+'냥','reroll','',locked())+roundRefillButton()+shopExitButton(st.selectRounds?'다음 라운드 선택':'다음 리스크 선택')+'</div>';
  }
  function machine() {
    return '<details class="box-tools" data-box-detail="machine"><summary>장면 도구 · 레이어 / 고정 투척 / 저장</summary><div class="box-tool-grid">'+button(tempFxEnabled?'점수 이펙트: 켜짐':'점수 이펙트: 꺼짐','toggle-temp-fx')+'<fieldset><legend>레이어 표시</legend>'+Object.entries({frame:'UI 프레임',pieces:'말',guardians:'보스',threat:'보스 칸',specials:'특수칸'}).map(([id,name])=>'<label><input type="checkbox" data-layer-toggle="'+id+'"'+(layers[id]?' checked':'')+'> '+name+'</label>').join('')+'</fieldset><label>투척 결과<select id="boxForced">'+(s().practiceFixed?'<option selected disabled>업기 체험 · 도 → 걸 → 모 → 난수</option>':'')+'<option value="">시드 난수</option>'+D.hands.map(h=>'<option value="'+h.id+'"'+(!s().practiceFixed&&forced===h.id?' selected':'')+'>'+esc(h.name)+' 고정</option>').join('')+'</select></label><div>별도 새 런의 확인 장면<br>'+['combat','stack','finish','failure','reward','choice','shop'].map((id,i)=>button(['보스 예측·전투','작은 말 업기','완주·초과 보상','투척 소진','라운드 결과','상점 / 추가 이자','상점 UI'][i],'scenario',id,locked())).join(' ')+'</div>'+button('장면·빌드 저장','save','',!!turnStream||!!throwing||drawing)+'<label>장면 불러오기<input type="file" id="boxScene" accept=".json,application/json"'+(turnStream||throwing||drawing?' disabled':'')+'></label></div><p>시드·손패·확률·재화·다음 목표는 공개합니다. 리스크 선택지·손패·상품은 난수로 뽑고, 투척 후 예측과 실제 전투는 같은 계산을 사용합니다.</p></details>';
  }
  function practicePanel() {
    const groups=[
      ['기본 흐름', [['stack','업기 · 첫 3턴'],['combat','지름길 수문장'],['finish','완주 수문장 · 정산'],['failure','투척 소진'],['reward','라운드 결과'],['choice','상점 / 추가 이자'],['shop','상점 · 강화 · 삭제 · 판매']]],
      ['적 행동과 전투', [['boss:outside','몬스터 시야 밖 대기'],['boss:detect','시야 안에서 한 칸 접근'],['boss:combat','몬스터 선공 · 말 반격'],...D.guardians.filter(g=>g.kind==='boss').map(g=>['boss:'+g.id,g.name+' 전투'])]],
      ['일반 칸 점수',[['normal:gain','일반 칸 +점수'],['normal:loss','일반 칸 -점수']]],
      ['모든 특수칸',D.specialTiles.map(t=>['tile:'+t.id,t.name+' · '+t.effect])],
      ['판 전체 기믹',D.roundTraits.map(t=>['field:'+t.id,t.name])],
      ['일반 / 빅 라운드',core.rounds.map((r,i)=>['round:'+i,r.id+' · '+(r.type==='boss'?'빅 ':'')+'외곽 '+(D[r.type==='boss'?'bigBoard':'board'].routes.outer.length-3)+'칸'+(r.type==='boss'?' / 충격 '+r.pulseDamage:'')+' / 특수칸 '+r.tileCount])],
      ['모든 윷 결과',D.hands.map(h=>['hand:'+h.id,h.name])],
      ['모든 리스크',D.riskChoices.map(t=>['risk:'+t.id,t.name])],
      ['시작 덱',D.starterDecks.map(d=>['starter:'+d.id,d.name])],
      ['상점 상품',Object.entries(D.shopPool).flatMap(([key,ids])=>{const kind={sticks:'stick',deckTraits:'deckTrait',pieceTraits:'pieceTrait',charms:'charm'}[key];return ids.map(id=>{const item=kind==='stick'?core.stickById[id]:kind==='deckTrait'?core.traitById[id]:kind==='pieceTrait'?core.pieceTraitById[id]:D.charms.find(c=>c.id===id);return ['product:'+kind+':'+id,item.name];});})]
    ];
    return '<section class="box-practice" aria-label="전체 요소 체험"><b>체험 장면 · 실제 런과 분리</b><label>확인할 요소<select id="boxPracticeScene">'+groups.map(([name,rows])=>'<optgroup label="'+esc(name)+'">'+rows.map(([id,label])=>'<option value="'+esc(id)+'"'+(s().practiceScene===id?' selected':'')+'>'+esc(label)+'</option>').join('')+'</optgroup>').join('')+'</select></label>'+button('선택한 장면 시작','practice-scene','',locked(),'box-primary')+' '+button('체험 종료 · 실제 런 시작','start-real','',locked())+'<p>장면을 시작하면 체험 상태를 새로 만듭니다. 드로우 → 직접 4개 선택 → 던지기로 진행하세요. 업기는 첫 3턴 도→걸→모, 다른 장면은 플레이어 도 고정(윷 결과 장면은 해당 결과 고정)입니다. 몬스터는 시야 안의 가장 가까운 말에 접근합니다. 장면 도구에서 플레이어 고정을 바꿀 수 있습니다. 빽도는 표시 윷을 선택하세요.</p><p>특수칸은 5번 도착 시 확인합니다. 몬스터 탐지·접근 장면은 한 번 던져서 확인하세요. 시야는 편집 모드에서 몬스터를 선택해 0~30칸으로 바꿀 수 있습니다. 빅 라운드 충격은 3턴 종료 시 발생합니다.</p></section>';
  }
  function enemySummary(turns) {
    if(!turns?.length)return '';
    return '<section class="box-enemy-turns" aria-label="몬스터 턴 결과"><h4>몬스터 턴</h4>'+turns.map(r=>'<article><b>'+esc(r.name)+'</b><p>'+esc(r.message)+'</p>'+(r.battle?'<p>말 '+esc(r.battle.groupName)+' HP '+num(r.battle.playerHpBefore)+' → '+num(r.battle.playerHpAfter)+' / '+esc(r.battle.bossName)+' HP '+num(r.battle.bossHpBefore)+' → '+num(r.battle.bossHpAfter)+' · 보스 선공'+(r.battle.dead?' · 말 사망':r.battle.win?' · 보스 처치':' · 양쪽 생존')+'</p>':'')+'</article>').join('')+'</section>';
  }
  function hpBox(value,max) {
    const percent=Math.min(100,Math.max(0,value/Math.max(1,max)*100));
    return '<div class="box-hp-box"><div><b>HP '+num(value)+'</b><small>/ '+num(max)+'</small></div><div class="box-hp-track" role="meter" aria-label="남은 HP" aria-valuemin="0" aria-valuemax="'+Math.max(1,max)+'" aria-valuenow="'+value+'"><i style="width:'+percent+'%"></i></div></div>';
  }
  function gallery(){
    const hands=D.hands.map(h=>'<li>'+esc(h.name)+' · '+h.chips+'칩 ×'+h.mult+' · '+(h.move<0?'뒤로 1칸':h.move+'칸')+'</li>').join('');
    const poker=core.comboTable().map(p=>'<li>'+esc(p.name)+' · '+esc(p.condition)+' · +'+p.n+'칩 / +'+p.m+'배수 / ×'+p.x+'</li>').join('');
    return '<details class="yuto-gallery" data-box-detail="gallery"><summary>족보 보기</summary><div><ul>'+hands+'</ul><ul>'+poker+'</ul></div><p>칩 × 배수 × 곱배수로 보유점수를 얻습니다. 완주한 말의 보유점수가 목표 점수에 정산됩니다.</p></details>';
  }
  function syncBattleView(fx){
    const st=s();
    if(fx.type==='telegraph'&&fx.pos){
      const guard=st.guards.find(b=>core.samePos(b.pos,fx.pos))||st.guards.find(b=>b.name===fx.title);
      const group=st.groups.find(g=>core.samePos(g.pos,fx.pos)&&g.ids.length)||core.activeGroup();
      const playerHp=group?group.ids.reduce((n,id)=>n+st.pieces[id].hp,0):0;
      const playerMaxHp=group?group.ids.reduce((n,id)=>n+core.stats(st.pieces[id]).maxHp,0):Math.max(1,playerHp);
      const enemyHp=guard?guard.hp:0,enemyMaxHp=guard?core.stats(guard).maxHp:Math.max(1,enemyHp);
      battleView={groupName:group?'말 '+core.name(group):'아군 말',enemyName:guard?.name||fx.title,enemyKind:guard?.kind||'goblin',
        playerHp,playerMaxHp,enemyHp,enemyMaxHp,bossFirst:fx.detail==='적 선공',exchange:0,log:[fx.detail==='적 선공'?'적 선공으로 전투 시작':'아군 선공으로 전투 시작']};
      return;
    }
    if(fx.type==='strike'){
      if(!battleView){
        const guard=st.guards.find(b=>b.id===fx.id||core.samePos(b.pos,fx.pos));
        battleView={groupName:'아군 말',enemyName:guard?.name||'적',enemyKind:guard?.kind||'goblin',
          playerHp:fx.side==='enemy'?fx.before:1,playerMaxHp:fx.side==='enemy'?Math.max(1,fx.maxHp??fx.before):1,
          enemyHp:fx.side==='player'?fx.before:1,enemyMaxHp:fx.side==='player'?Math.max(1,fx.maxHp??fx.before):1,
          bossFirst:fx.side==='enemy',exchange:0,log:[]};
      }
      battleView.exchange++;
      if(fx.side==='player'){
        battleView.enemyHp=fx.after;battleView.enemyMaxHp=Math.max(battleView.enemyMaxHp,fx.maxHp??fx.before);
        battleView.log.push({kind:'player',text:battleView.exchange+'합 · '+battleView.groupName+' 공격 → '+battleView.enemyName+' −'+fx.damage+' (HP '+fx.after+')'});
      }else{
        battleView.playerHp=fx.after;battleView.playerMaxHp=Math.max(battleView.playerMaxHp,fx.maxHp??fx.before);
        battleView.log.push({kind:'enemy',text:battleView.exchange+'합 · '+battleView.enemyName+' 공격 → '+battleView.groupName+' −'+fx.damage+' (HP '+fx.after+')'});
      }
      return;
    }
    if(fx.type==='battleEnd'&&battleView){
      battleView.log.push({kind:fx.win?'win':'lose',text:fx.win?battleView.enemyName+' 격파! 보유점수 '+signedScore(fx.delta):battleView.groupName+' 쓰러짐'});
    }
  }
  function battleArena(fx){
    const bv=battleView;
    const isStrike=fx.type==='strike',isEnd=fx.type==='battleEnd',isWagerRes=fx.type==='wagerResult',isStart=fx.type==='telegraph';
    const pStrike=isStrike&&fx.side==='player',eStrike=isStrike&&fx.side==='enemy';
    const limit=(fx.maxHp??bv.playerMaxHp)*(alerts().lowHpRatio??.25);
    const warn=eStrike&&fx.before>limit&&fx.after<=limit&&fx.after>0;
    const jackpot=isEnd&&fx.win&&fx.multiplier>=(alerts().luckyFactor??1.8);
    const pClip=pStrike?'attack':eStrike?(fx.after<=0?'defeat':'hit'):(isEnd&&!fx.win?'defeat':'idle');
    const eClip=eStrike?'attack':pStrike?(fx.after<=0?'defeat':'hit'):(isEnd&&fx.win?'defeat':'idle');
    const pVal=eStrike?fx.before:bv.playerHp,eVal=pStrike?fx.before:bv.enemyHp;
    const header=isStart?'전투 돌입 · '+(bv.bossFirst?'적 선공':'아군 선공')
      :isWagerRes?(fx.flipping&&!reduced()?'코인 내기 판정 중…':'코인 내기 · '+esc(fx.title)+' ×'+fix(fx.factor))
      :isStrike?(bv.exchange+'합 · '+(pStrike?esc(bv.groupName)+' 공격!':esc(bv.enemyName)+' 공격!'))
      :(fx.win?'전투 승리 · '+esc(bv.enemyName)+' 격파!':'전투 패배 · '+esc(bv.groupName)+' 쓰러짐');
    const center=isStart?'<div class="yuto-clash-badge"><b>VS</b><small>'+(bv.bossFirst?'적 선공':'아군 선공')+'</small></div>'
      :isWagerRes?'<div class="yuto-clash-badge">'+coinArt(fx.item,fx.flipping&&!reduced()?'toss':fx.face==='flat'?'front':'back',62)+
        '<small>'+(fx.flipping&&!reduced()?'뒤집는 중':'×'+fix(fx.factor))+'</small></div>'
      :isStrike?'<div class="yuto-clash-badge '+(pStrike?'is-player-hit':'is-enemy-hit')+'">'+graphic(warn?'warning':'impact','burst',58)+
        '<strong>'+(pStrike?'▶ ':'◀ ')+'−'+fx.damage+'</strong><small>'+(pStrike?'아군 타격':'적 반격')+'</small></div>'
      :'<div class="yuto-clash-badge '+(fx.win?'is-win':'is-lose')+'">'+graphic(fx.win?'score':'impact','burst',60)+
        '<strong>'+(fx.win?signedScore(fx.delta):'패배')+'</strong><small>'+(fx.win?'보유점수 ×'+fix(fx.multiplier):'말 이탈')+'</small></div>';
    const logs=bv.log.slice(-4).map((row,idx,arr)=>{
      const text=typeof row==='string'?row:row.text,kind=typeof row==='string'?'info':row.kind;
      return '<li class="is-'+kind+(idx===arr.length-1?' is-latest':'')+'">'+esc(text)+'</li>';
    }).join('');
    return '<section class="yuto-live-fx yuto-battle-arena'+(warn?' yuto-alert':jackpot?' yuto-lucky':'')+'" role="status">'+
      '<div class="yuto-arena-head"><span class="yuto-arena-tag">'+(jackpot?'LUCKY · ':warn?'WARNING · ':'')+header+'</span></div>'+
      '<div class="yuto-arena-vs">'+
        '<div class="yuto-fighter is-player'+(pStrike?' is-attacking':eStrike?' is-hit':'')+'">'+
          graphic('pawn',pClip,68)+'<strong>'+esc(bv.groupName)+'</strong>'+
          '<div class="yuto-fighter-hp"><span>HP <b'+(eStrike?' data-hp-value':'')+'>'+num(pVal)+'</b> / '+num(bv.playerMaxHp)+'</span>'+
          '<progress'+(eStrike?' data-hp-bar':'')+' value="'+pVal+'" max="'+Math.max(1,bv.playerMaxHp)+'"></progress></div></div>'+
        center+
        '<div class="yuto-fighter is-enemy'+(eStrike?' is-attacking':pStrike?' is-hit':'')+'">'+
          enemyPortrait(bv.enemyKind,eClip,68)+'<strong>'+esc(bv.enemyName)+'</strong>'+
          '<div class="yuto-fighter-hp"><span>HP <b'+(pStrike?' data-hp-value':'')+'>'+num(eVal)+'</b> / '+num(bv.enemyMaxHp)+'</span>'+
          '<progress'+(pStrike?' data-hp-bar':'')+' value="'+eVal+'" max="'+Math.max(1,bv.enemyMaxHp)+'"></progress></div></div>'+
      '</div>'+
      (logs?'<ul class="yuto-battle-log" aria-label="전투 진행 과정">'+logs+'</ul>':'')+'</section>';
  }
  function turnFlowSteps(activeStep){
    const steps=['1. 투척','2. 점수','3. 이동','4. 효과·전투'];
    return '<ol class="yuto-flow-steps" aria-hidden="true">'+steps.map((lbl,i)=>
      '<li class="'+(i+1<activeStep?'is-done':i+1===activeStep?'is-now':'')+'">'+lbl+'</li>'
    ).join('')+'</ol>';
  }
  function animationPanel(location) {
    const fx=activeFx,st=s();
    if(!fx){
      if(!st.rolled?.length||location!==(throwing?'board':'dock'))return '';
      const style=throwing?'yuto-roll-overlay yuto-top-ribbon':'yuto-roll-docked';
      return '<section class="'+style+'" aria-live="polite">'+(throwing?turnFlowSteps(1):'')+'<b>윷코인 '+st.rolled.length+'/4'+
        (!throwing?.flipping&&st.pending?' · '+esc(st.pending.hand.name)+' · '+(st.lastRoll?.skipped?'이동 없음':st.pending.hand.move<0?'뒤로 1칸':st.pending.hand.move+'칸'):'')+'</b>'+rollFaces({items:st.rolled,faces:st.rollFaces})+'</section>';
    }
    if(location!=='board')return '';
    if(fx.type==='step'){
      const who=fx.enemy?'적 이동':'말 이동';
      const detail=fx.title?esc(fx.title):who+' · '+esc(labelPos(fx.origin))+' → '+esc(labelPos(fx.pos));
      return '<section class="yuto-live-fx yuto-top-ribbon yuto-step-cue" role="status">'+turnFlowSteps(3)+'<strong>'+detail+'</strong></section>';
    }
    if(fx.type==='master')return '<section class="yuto-live-fx yuto-top-ribbon yuto-master-cue" role="status">'+turnFlowSteps(4)+
      '<div class="yuto-ribbon-body"><strong>'+esc(fx.title)+'</strong><span>'+esc(fx.detail)+' · 남은 개입 '+fx.budget+'</span></div></section>';
    if(battleView&&((fx.type==='telegraph'&&fx.pos)||fx.type==='strike'||fx.type==='battleEnd')){
      return battleArena(fx);
    }
    if(fx.type==='telegraph'||fx.type==='alert'){
      return '<section class="yuto-live-fx yuto-alert" role="status">'+graphic('warning','burst',64)+'<strong>WARNING</strong><b>'+esc(fx.title)+'</b><span>'+esc(fx.detail||'')+'</span></section>';
    }
    if(fx.type==='strike'){
      const limit=fx.maxHp*(alerts().lowHpRatio??.25),warn=fx.side==='enemy'&&fx.before>limit&&fx.after<=limit&&fx.after>0;
      return '<section class="yuto-live-fx'+(warn?' yuto-alert':'')+'" role="status">'+graphic(warn?'warning':'impact','burst',64)+
        (warn?'<strong>WARNING · 아군 HP 위험</strong>':'')+'<strong>'+esc(fx.title)+' · 피해 '+fx.damage+
        '</strong><span>남은 HP <b data-hp-value>'+fx.before+'</b></span><progress data-hp-bar value="'+fx.before+'" max="'+Math.max(1,fx.maxHp??fx.before)+'"></progress></section>';
    }
    if(fx.type==='battleEnd'){
      const jackpot=fx.win&&fx.multiplier>=(alerts().luckyFactor??1.8);
      return '<section class="yuto-live-fx'+(jackpot?' yuto-lucky':'')+'" role="status">'+graphic(fx.win?'score':'impact','burst',64)+
        (jackpot?'<strong>LUCKY</strong>':'')+'<b>'+esc(fx.title)+
        (fx.win?' 격파 · 보유점수 ×'+fix(fx.multiplier):' · 말 쓰러짐')+'</b><b>'+
        signedScore(fx.delta)+'</b></section>';
    }
    const value=fx.value,lucky=(value?.x??fx.multiplier??1)>=(alerts().luckyFactor??1.8)||(fx.type==='tile'&&fx.positive);
    const limit=fx.maxHp*(alerts().lowHpRatio??.25),warn=fx.type==='tile'&&fx.hpBefore>limit&&fx.hpAfter<=limit&&fx.hpAfter>0;
    const health=fx.hpAfter!=null&&fx.hpBefore!==fx.hpAfter?'<span>HP <b data-tile-hp>'+fx.hpBefore+'</b> / '+fx.maxHp+'</span>':'';
    const ranks=value?.poker?.jokerRanks||[];
    const score=value?'<div class="yuto-equation">'+[['기본점수',num(value.n)],['배율','×'+fix(value.m)],['추가배율','×'+fix(value.x)],['보유점수',signedScore(fx.delta)]].map(([label,amount],index)=>
      '<span data-score-reveal="'+index+'"><small>'+label+'</small><b>'+amount+'</b></span>').join('')+'</div>':'';
    return '<section class="yuto-live-fx yuto-top-ribbon'+(warn?' yuto-alert':lucky?' yuto-lucky':'')+'" role="status">'+turnFlowSteps(value?2:4)+
      '<div class="yuto-ribbon-head"><b>'+esc(fx.title)+(value?'':' · '+signedScore(fx.delta))+'</b>'+(fx.detail?'<span>'+esc(fx.detail)+'</span>':'')+
      (value?.poker?'<em>'+esc(value.poker.label||value.poker.name)+(ranks.length?' · 조커 '+ranks.join(', '):'')+'</em>':'')+health+'</div>'+score+'</section>';
  }
  async function pickStarter(id){
    if(loading||s().phase!=='MENU')return;
    seenActs.clear();seenActs.add(1);
    shopReceipts=new WeakMap();
    const owner=core,entries=Object.values(D.presentation.sprites.objects),start=performance.now();
    const current={count:0},minTime=reduced()?0:800;loading=current;render();
    let scan;
    function progress(now){
      if(loading!==current)return;
      const bar=root.querySelector('#yutoLoad'),label=root.querySelector('#yutoLoadText');
      const amount=Math.min(current.count/entries.length,minTime?(now-start)/minTime:1,1);
      if(bar)bar.value=amount;
      if(label)label.textContent=Math.round(amount*100)+'%';
      scan=requestAnimationFrame(progress);
    }
    scan=requestAnimationFrame(progress);
    try{
      await Promise.all(entries.map(entry=>new Promise((resolve,reject)=>{
        const img=new Image();
        img.onload=()=>{
          const clips=Object.values(entry.clips),cell=D.presentation.sprites.cell;
          if(img.naturalWidth!==cell*Math.max(...clips.map(clip=>clip.frames))||img.naturalHeight!==cell*clips.length){
            reject(new Error(entry.file+' 크기 오류'));return;
          }
          current.count++;resolve();
        };
        img.onerror=()=>reject(new Error(entry.file+' 읽기 실패'));
        img.src=new URL(entry.file,assetBase).href;
      })));
      if(minTime)await new Promise(resolve=>setTimeout(resolve,Math.max(0,minTime-(performance.now()-start))));
      if(core!==owner)return;
      core.chooseDeck(id,true);forced='';message='';
    }catch(error){
      if(core===owner)message=error.message;
    }finally{
      cancelAnimationFrame(scan);
      if(loading===current){
        loading=null;render();
        root.querySelector('[data-action="choose-round"]:not(:disabled),[data-action="reset-round-selection"],[data-action="risk"],[data-action="deck"]')?.focus({preventScroll:true});
      }
    }
  }
  function quickRun(){
    clearTimeout(freshDrawTimer);freshDrawUids.clear();battleView=null;
    seenActs.clear();seenActs.add(1);
    shopReceipts=new WeakMap();
    core.reset(s().seed);mapOverview=true;deckReveal=false;splash='title';forced='';hover=null;scoreSnapshot=null;feedbackKey='';
  }
  function advanceSpriteFrames(t){
    for(const node of root.querySelectorAll('[data-sprite-frames]')){
      const count=Number(node.dataset.spriteFrames);
      if(count<=1||node.dataset.spriteIdle==='true')continue;
      const frame=Math.min(count-1,Math.floor(count*t));
      if(node instanceof SVGElement){
        const cell=D.presentation.sprites.cell;
        node.setAttribute('viewBox',frame*cell+' '+Number(node.dataset.spriteRow)*cell+' '+cell+' '+cell);
      }else node.style.backgroundPositionX=String(-frame*parseFloat(node.style.width))+'px';
    }
  }
  function animateFor(ms,draw,done){
    const start=performance.now();
    function tick(now){
      const t=Math.min(1,(now-start)/ms);
      draw(t);
      if(t<1)animationFrame=requestAnimationFrame(tick);
      else done();
    }
    animationFrame=requestAnimationFrame(tick);
  }
  function tossAndMove(){
    if(locked())return;
    const hand=s().practiceFixed?(D.onboarding.firstThreeHands[s().turn]||''):forced;
    previewChoice=null;inspectedPos=null;
    if(!core.toss(hand)){render();return;}
    if(compact())pane();
    hover=null;throwing={items:s().rollBatch.items,flipping:!reduced()};render();
    if(compact())root.querySelector('.yuto-main-board')?.scrollIntoView({block:'center',behavior:'instant'});
    animateFor(reduced()?100:D.presentation.motion.tossMs,advanceSpriteFrames,()=>{
      throwing.flipping=false;render();
      timer=setTimeout(()=>{throwing=null;resolveRoll();},s().phase==='MOVE'?1350:540);
    });
  }
  function resolveRoll(){
    const g=core.activeGroup();
    if(s().phase==='MOVE'&&g&&(core.routeOptions(g).length<=1||s().lastRoll.skipped)){beginMove(g.id);return;}
    render();
    if(s().phase==='MOVE')root.querySelector('[data-action="route"]')?.focus({preventScroll:true});
    if(compact()&&s().phase==='SELECT'){
      const card=root.querySelector('[data-action="card"]');
      card?.scrollIntoView({block:'nearest',behavior:'instant'});
      card?.focus({preventScroll:true});
    }
  }
  function beginMove(id,routeId=null){
    if(locked()||s().phase!=='MOVE')return;
    turnStream=core.playMove(id,routeId);
    hover=null;previewChoice=null;inspectedPos=null;advanceTurn();
  }
  function advanceTurn(choice){
    if(!turnStream)return;
    const result=turnStream.next(choice);
    if(result.done){
      turnStream=null;activeFx=null;battleView=null;render();
      root.querySelector('[data-action="draw-hand"],.box-stage .box-primary')?.focus({preventScroll:true});
      return;
    }
    const fx=activeFx={...result.value};
    if(!['telegraph','wager','wagerResult','strike','battleEnd'].includes(fx.type))battleView=null;
    syncBattleView(fx);
    if(fx.type==='wagerResult')fx.flipping=true;
    if(fx.type==='wager')wagerIndex=0;
    render();
    if(fx.type==='wagerResult'){
      animateFor(reduced()?100:D.presentation.motion.tossMs,advanceSpriteFrames,()=>{
        fx.flipping=false;render();timer=setTimeout(()=>advanceTurn(),reduced()?160:520);
      });
      return;
    }
    if(fx.type==='wager'){
      root.querySelector('[data-action="wager"]')?.focus({preventScroll:true});
      return;
    }
    const baseMs=fx.type==='master'?(alerts().masterMs??2200):fx.type==='telegraph'||fx.type==='alert'?(alerts().telegraphMs??900):fx.value?(alerts().scoreRevealMs??960):
      D.presentation.motion[{score:'scoreMs',tile:'scoreMs',step:'stepMs',strike:'strikeMs',battleEnd:'resultMs'}[fx.type]||'scoreMs'];
    const duration=fx.type==='strike'?Math.max(820,baseMs):fx.type==='battleEnd'?Math.max(1200,baseMs):baseMs;
    const token=fx.type==='step'?root.querySelector(fx.enemy?'[data-edit-id="'+fx.id+'"].box-guard':'[data-action="active"][data-value="'+fx.id+'"].box-piece'):null;
    const [ax,ay]=fx.type==='step'?boardPoint(fx.origin):[0,0], [bx,by]=fx.type==='step'?boardPoint(fx.pos):[0,0];
    const hpValue=root.querySelector('[data-hp-value]'),hpBar=root.querySelector('[data-hp-bar]');
    const activeHp=fx.type==='strike'&&fx.side==='enemy'&&core.activeGroup()?.id===fx.id?root.querySelector('[data-active-hp]'):null;
    const scores=[...root.querySelectorAll('[data-score-reveal]')],tileHp=root.querySelector('[data-tile-hp]');
    const pause=reduced()?(fx.type==='step'?70:fx.type==='strike'?300:fx.type==='tile'?Math.min(520,duration):duration):duration;
    animateFor(pause,t=>{
      advanceSpriteFrames(t);
      for(const [index,node] of scores.entries())node.style.opacity=reduced()?1:Math.max(.12,Math.min(1,(t-index*.19)*6));
      const position=reduced()?1:t;
      if(token)token.setAttribute('transform','translate('+(ax+(bx-ax)*position)+' '+(ay+(by-ay)*position)+')');
      if(tileHp)tileHp.textContent=num(Math.round(fx.hpBefore+(fx.hpAfter-fx.hpBefore)*position));
      if(hpBar){
        const hp=fx.before+(fx.after-fx.before)*(reduced()?1:t);hpBar.value=hp;hpValue.textContent=num(Math.round(hp));
        if(activeHp)activeHp.textContent=num(Math.round(hp));
      }
    },()=>advanceTurn());
  }
  function difficultySlidersHtml(){
    const diff=core.difficulty();
    const rows=[
      ['enemyHpScale','적 HP 배율'],
      ['enemyAttackScale','적 공격 배율'],
      ['targetScale','목표 점수 배율'],
      ['rewardScale','보상 배율']
    ];
    return '<div class="yuto-diff-box"><div class="yuto-diff-head"><b>전역 난이도 배율</b>'+button('1.0× 초기화','reset-difficulty')+'</div><div class="yuto-diff-grid">'+
      rows.map(([key,label])=>'<label class="yuto-diff-row"><span>'+label+'</span><input type="range" min="0.5" max="3.0" step="0.1" value="'+diff[key]+'" data-difficulty-key="'+key+'"><strong>'+fix(diff[key])+'×</strong></label>').join('')+
      '</div></div>';
  }
  function draftTarget(section){
    if(section==='board'||section==='bigBoard'||section==='gridBoard'||section==='difficulty')return [configDraft,section];
    if(section.startsWith('variant:'))return [configDraft.boardVariants,section.slice('variant:'.length)];
    if(section==='motion')return [configDraft.presentation,'motion'];
    for(const act of configDraft.run.acts){
      const i=act.rounds.findIndex(row=>row.id===section);
      if(i>=0)return [act.rounds,i];
    }
    throw new Error('라운드 ID는 고정입니다.');
  }
  function syncDraft(){
    const box=root.querySelector('#boxConfigValue'),[parent,key]=draftTarget(configSection);
    const value=JSON.parse(box.value);
    if(!value||typeof value!=='object'||Array.isArray(value))throw new Error('보드 또는 라운드 JSON 객체를 입력하세요.');
    if(typeof key==='number'&&value?.id!==configSection)throw new Error('라운드 ID는 고정입니다.');
    parent[key]=value;configText=null;
  }
  function draftRound(){
    const [rounds,index]=draftTarget(core.row().id);
    return rounds[index];
  }
  function portablePosition(pos,kind){
    return Object.hasOwn(nodes,pos)&&!nodes[pos].aliasOf&&!core.obstacles().has(pos)&&!['0','J','END'].includes(pos)&&
      (kind!=='tile'||pos!=='G');
  }
  function storeNode(id,x,y){
    const r=core.row();
    const targetBoard=core.isGrid()?configDraft.gridBoard:r?.boardVariant&&configDraft.boardVariants?.[r.boardVariant]?configDraft.boardVariants[r.boardVariant]:configDraft[r.type==='boss'?'bigBoard':'board'];
    const node=targetBoard?.nodes.find(n=>n.id===id);
    if(!node)throw new Error('설정을 먼저 적용한 뒤 보드 좌표를 편집하세요.');
    Object.assign(node,{x,y});
  }
  function storeTiles(tiles){
    const row=draftRound();
    row.tileCount=tiles.length;
    row.tilePlacements=tiles.map(({pos,type})=>({pos,type}));
  }
  function storeEnemyPost(enemy,position){
    const origin=core.bossPlacements()[Number(enemy.id.slice('boss-'.length))];
    if(!origin)throw new Error('이 적의 기본 배치는 공통 JSON에서 편집하세요.');
    const {source,sourceIndex,id}=origin,entries=draftRound()[source];
    const slot=entries?.[sourceIndex];
    if(source==='extraBossPosts'){
      if(typeof slot!=='string')throw new Error('추가 보스 목록을 먼저 적용하세요.');
      if(entries.some((post,index)=>index!==sourceIndex&&post===position))throw new Error('다른 추가 보스의 배치 칸입니다.');
      entries[sourceIndex]=position;
    }else{
      if(slot?.id!==id||slot.role&&slot.role!==origin.role)throw new Error('적 배치 목록을 먼저 적용하세요.');
      slot.post=position;
    }
  }
  function configPanel(){
    if(!configDraft)return '';
    const [parent,key]=draftTarget(configSection);
    const variantScopes=Object.keys(configDraft.boardVariants||{}).map(k=>'variant:'+k);
    const scopes=['difficulty','board','bigBoard',...variantScopes,...(configDraft.gridBoard?['gridBoard']:[]),'motion',...core.rounds.map(row=>row.id)];
    const board=configSection==='board'||configSection==='bigBoard'||configSection==='gridBoard'||configSection.startsWith('variant:');
    return '<details data-box-detail="config"><summary>턴 · 보드 · 배치 데이터 편집</summary><div class="yuto-config">'+
      '<label>편집 대상<select id="boxConfigScope">'+scopes.map(id=>'<option value="'+esc(id)+'"'+(id===configSection?' selected':'')+'>'+esc(id)+'</option>').join('')+'</select></label>'+
      '<textarea id="boxConfigValue" rows="13" aria-label="보드 또는 라운드 데이터">'+esc(configText??JSON.stringify(parent[key],null,2))+'</textarea>'+
      (board?'<div class="yuto-config-edge"><input id="boxEdgeFirst" placeholder="기준 칸 ID" aria-label="기준 칸 ID"><input id="boxEdgeSecond" placeholder="연결 칸 ID" aria-label="연결 칸 ID">'+
      button('연결에 칸 추가','config-add')+' '+button('기준 칸 삭제','config-remove')+'</div>':
      configSection==='motion'?'<p>drawMs(속도 60~1500), drawStaggerMs(간격 0~300), drawArcPx(포물선 0~120), drawAngleDeg(각도 -90~90)를 조정합니다.</p>':
      '<p>turnLimit은 기본 턴 수입니다. bosses와 monsters에서 배치를, tileCount와 tilePlacements에서 특수칸을 수정합니다.</p>')+
      button('적용 후 라운드 재시작','config-apply')+' '+button('공통 JSON 내보내기','config-export')+
      '<p id="boxConfigError" role="status"></p></div></details>';
  }
  function handleConfig(action){
    if(!edit||!configDraft)return;
    try{
      syncDraft();
      if(action==='config-add'||action==='config-remove'){
        if(!['board','bigBoard'].includes(configSection))throw new Error('먼저 보드 범위를 선택하세요.');
        const first=root.querySelector('#boxEdgeFirst').value.trim(),second=root.querySelector('#boxEdgeSecond').value.trim();
        configDraft[configSection]=window.YutoEditor.editBoard(configDraft[configSection],action==='config-add'?'add':'remove',first,second);
        render();return;
      }
      window.YutoEditor.validate(configDraft);
      if(action==='config-export'){
        const url=URL.createObjectURL(new Blob(['\ufeff',JSON.stringify(configDraft,null,2),'\n'],{type:'application/json;charset=utf-8'}));
        const link=document.createElement('a');link.href=url;link.download='game-data.edited.json';link.click();
        setTimeout(()=>URL.revokeObjectURL(url),1000);return;
      }
      const round=s().round,newCore=window.YutoCore.create(structuredClone(configDraft));
      newCore.scenario('round:'+round,false,s().seed);D=configDraft;configDraft=null;core=newCore;
      forced='';edit=false;boardKind='';scoreSnapshot=null;feedbackKey='';message='편집한 데이터로 라운드를 다시 시작했습니다.';
      render();
    }catch(error){
      root.querySelector('#boxConfigError').textContent=error.message;
    }
  }
  function editorPanel() {
    const st=s(),opts=[['difficulty:global','전역 난이도 배율'],['frame:ui','UI 프레임'],['motion:draw','드로우 연출 (속도·각도)'],['rules:round','라운드 자원·위험도'],...(st.master?[['master:stage','마스터·판 전체 특성'],...core.currentPlan().tiles.map(t=>['tile:'+t.pos,'특수칸 '+labelPos(t.pos)])]:[]),...Object.keys(nodes).filter(id=>!nodes[id].aliasOf).map(id=>['node:'+id,'보드 '+labelPos(id)]),
      ...st.pieces.filter(p=>!p.settled).map(p=>['unit:'+p.id,'말 '+'ABCD'[p.id]+(p.dead?' (사망)':'')]),...st.guards.map(b=>['boss:'+b.id,b.name])];
    if(!opts.some(([id])=>id===selection))selection='difficulty:global';
    const [kind,id]=selection.split(':');
    const field=(key,title,value,min=0,max=1000000,step=1)=>'<label>'+title+'<input type="number" data-edit="'+key+'" value="'+value+'" min="'+min+'" max="'+max+'" step="'+step+'"></label>';
    const pos=value=>'<label>배치 칸<select data-edit="pos">'+(kind==='unit'?'<option value="WAIT"'+(value==null?' selected':'')+'>출발 대기</option>':'')+Object.keys(nodes).filter(p=>p!=='END'&&(kind==='unit'||p===value||portablePosition(p,kind))).map(p=>'<option value="'+p+'"'+(value===p?' selected':'')+'>'+esc(labelPos(p))+'</option>').join('')+'</select></label>';
    let fields='';
    if(kind==='difficulty')fields=difficultySlidersHtml()+'<p class="box-muted">슬라이더를 움직이면 현재 전투 중인 적 HP·공격과 라운드 목표 점수에 즉시 반영되며 공통 JSON 내보내기에도 포함됩니다.</p>';
    if(kind==='frame')fields=field('scoreWidth','점수 패널 너비',layout.scoreWidth,140,280)+field('intelWidth','보스 패널 너비',layout.intelWidth,150,300)+field('fontSize','글자 크기',layout.fontSize,12,20)+'<label>강조색<input type="color" data-edit="accent" value="'+layout.accent+'"></label>';
    if(kind==='motion'){const m=D.presentation.motion||{};fields=field('drawMs','드로우 속도 (ms)',m.drawMs??340,60,1500,10)+field('drawStaggerMs','카드 간격 (ms)',m.drawStaggerMs??45,0,300,5)+field('drawArcPx','포물선 높이 (px)',m.drawArcPx??24,0,120,2)+field('drawAngleDeg','출발 각도 (°)',m.drawAngleDeg??-8,-90,90,1)+'<p class="box-muted">적용 시 즉시 반영되며 공통 JSON 내보내기에도 포함됩니다.</p>';}
    if(kind==='node')fields=field('x','X 시각 좌표',nodes[id].x,0,bounds().x,.01)+field('y','Y 시각 좌표',nodes[id].y,0,bounds().y,.01);
    if(kind==='rules')fields=field('turnLimit','기본 턴 수(공통 JSON)',draftRound().turnLimit??D.rules.tossesPerRound,1,99)+field('target','목표 점수',st.target,1,D.boxing.maxWeight)+field('score','정산 점수(장면용)',st.score,0,D.boxing.maxWeight*4)+field('turn','경과 턴',st.turn,0,99)+field('tosses','남은 투척',st.tosses,0,99)+field('swaps','남은 교체',st.swaps,0,99)+field('coins','재화',st.coins,0,1000000000)+field('risk','특성 위험도',st.trait?.risk||0,0,5);
    if(kind==='unit'||kind==='boss'){
      const p=kind==='unit'?st.pieces[+id]:st.guards.find(b=>b.id===id),g=kind==='unit'?st.groups.find(g=>g.ids.includes(+id)):p;
      fields=pos(g?.pos??null)+field('weight','weight',p.weight,0,D.boxing.maxWeight)+field('baseHealth','기본 HP',p.baseHealth,1,1000000,.01)+field('baseAttack','기본 공격',p.baseAttack,0,1000000,.01)+field('healthScale','추가 HP 배율',p.healthScale??1,.1,10,.1)+field('attackScale','추가 공격 배율',p.attackScale??1,.1,10,.1)+(kind==='boss'&&p.role==='monster'?field('visionRange','탐지 시야(칸)',p.visionRange,0,30):'')+(kind==='unit'?field('moveSpeed','기본 이동속도',p.moveSpeed,1,6)+field('moveBonus','라운드 이동 보너스',p.moveBonus||0,-2,3):'')+
        '<output id="boxDerivedStats" class="box-derived-stats" aria-live="polite"></output><p class="box-muted">현재 HP·최대 HP·공격은 계산 결과이며 직접 입력하지 않습니다. 받은 피해량을 유지합니다. 고정 weight 계수 HP '+fix(p.healthCoeff)+' / 공격 '+fix(p.attackCoeff)+' · 윷/보스 HP ×'+fix(p.healthFactor)+' / 공격 ×'+fix(p.attackFactor)+'. 추가 배율은 윷 결과에 덮어쓰이지 않습니다.</p>';
      if(kind==='unit')fields+='<label><input type="checkbox" data-edit="persist"> 기본값·추가 배율을 이후 라운드 원형에도 반영</label>';
    }
    if(kind==='master')fields=field('cycle','갱신 주기(턴)',st.master.cycle,1,9)+'<label>현재 판 전체 특성<select data-edit="roundTrait">'+D.roundTraits.map(t=>'<option value="'+t.id+'"'+(core.currentPlan().roundTraitId===t.id?' selected':'')+'>'+esc(t.name+' · '+t.effect)+'</option>').join('')+'</select></label>'+button('특수칸 추가','add-tile');
    if(kind==='tile'){const tile=core.currentPlan().tiles.find(t=>t.pos===id);fields=pos(tile.pos)+'<label>종류<select data-edit="tileType">'+D.specialTiles.map(t=>'<option value="'+t.id+'"'+(tile.type===t.id?' selected':'')+'>'+esc(t.name+' · '+t.effect)+'</option>').join('')+'</select></label>'+button('이 특수칸 삭제','delete-tile',id);}
    return '<div class="box-editor"><h4>장면 편집 · 진행 일시정지</h4><label>편집 대상<select id="boxEditObject">'+opts.map(([value,text])=>'<option value="'+value+'"'+(selection===value?' selected':'')+'>'+esc(text)+'</option>').join('')+'</select></label><div class="box-editor-grid">'+fields+'</div>'+button('변경 적용','apply-edit','','','box-primary')+' '+button('장면 저장','save')+'<p class="box-editor-message" role="status">'+esc(message)+'</p><p class="box-muted">칸은 시각 좌표, 말·보스는 가까운 칸으로 드래그합니다. 말 위치를 바꾸면 해당 묶음의 빽도 이력을 다시 구성합니다. 보드 좌표·기본 턴 수·적 위치·특수칸은 공통 JSON에도 반영됩니다. 특수칸을 편집하면 현재 배치를 고정합니다. 현재 HP와 남은 턴 등 런 상태는 장면 저장으로 보관하세요.</p></div>';
  }
  function warp(g,pos) {
    g.pos=pos;if(pos==null){g.route='outer';g.history=[];return;}
    if(core.isGrid()){g.route='outer';g.history=pos==='0'?[]:[{pos:'0',route:'outer'}];return;}
    if(!core.board().routes[g.route].includes(pos))g.route=Object.keys(core.board().routes).find(r=>core.board().routes[r].includes(pos))||'outer';
    g.history=core.board().routes[g.route].slice(0,Math.max(0,core.board().routes[g.route].indexOf(pos))).map(p=>({pos:p==='0'?null:p,route:g.route}));
  }
  function unitEditValues() {
    const keys=['weight','baseHealth','baseAttack','healthScale','attackScale','moveSpeed','moveBonus','visionRange'],values={};
    for(const el of root.querySelectorAll('[data-edit]'))if(keys.includes(el.dataset.edit)){
      const value=el.valueAsNumber;
      if(!Number.isFinite(value)||value<+el.min||value>+el.max||(el.step==='1'&&!Number.isInteger(value)))throw new Error(el.parentElement.textContent.trim()+' 범위를 확인하세요.');
      values[el.dataset.edit]=value;
    }
    return values;
  }
  function updateUnitNumbers() {
    const box=root.querySelector('#boxDerivedStats');if(!box)return;
    const [kind,id]=selection.split(':'),p=kind==='unit'?s().pieces[+id]:s().guards.find(b=>b.id===id);
    try{const next=core.retune(p,unitEditValues()),value=core.stats(next);box.innerHTML='<b>적용 예정 · HP '+num(next.hp)+' / '+num(value.maxHp)+' · 공격 '+num(value.attack)+'</b><small>현재 HP '+num(p.hp)+' / '+num(core.stats(p).maxHp)+' · 공격 '+num(core.stats(p).attack)+' · 변경 적용 전 미리보기</small>';}
    catch(error){box.textContent=error.message;}
  }
  function applyEdit() {
    if(!edit)return;
    try {
      const values=Object.fromEntries([...root.querySelectorAll('[data-edit]')].map(el=>[el.dataset.edit,el.type==='checkbox'?el.checked:el.value]));
      const read=(key,min,max,integer=false)=>{const v=+values[key];if(values[key]===''||!Number.isFinite(v)||v<min||v>max||(integer&&!Number.isInteger(v)))throw new Error(key+' 범위 '+min+'~'+max);return v;};
      const [kind,id]=selection.split(':'),st=s();
      if(['node','rules','tile','boss','motion'].includes(kind))syncDraft();
      if(kind==='frame'){
        const frame={scoreWidth:read('scoreWidth',140,280,true),intelWidth:read('intelWidth',150,300,true),fontSize:read('fontSize',12,20,true),accent:values.accent};
        if(!/^#[0-9a-f]{6}$/i.test(frame.accent))throw new Error('강조색은 HEX 6자리입니다.');Object.assign(layout,frame);
      }
      if(kind==='motion'){
        const next={drawMs:read('drawMs',60,1500),drawStaggerMs:read('drawStaggerMs',0,300),drawArcPx:read('drawArcPx',0,120),drawAngleDeg:read('drawAngleDeg',-90,90)};
        Object.assign(D.presentation.motion,next);
        Object.assign(configDraft.presentation.motion,next);
      }
      if(kind==='node'){
        const x=read('x',0,bounds().x),y=read('y',0,bounds().y);
        storeNode(id,x,y);Object.assign(nodes[id],{x,y});
      }
      if(kind==='rules'){
        if(!['DRAW','REVEAL','SELECT','MOVE'].includes(st.phase))throw new Error('출전 후 자원을 편집하세요.');
        const next={turn:read('turn',0,99,true),target:read('target',1,D.boxing.maxWeight,true),score:read('score',0,D.boxing.maxWeight*4,true),tosses:read('tosses',0,99,true),swaps:read('swaps',0,99,true),coins:read('coins',0,1000000000,true)};
        const r=read('risk',0,5,true),oldRisk=st.trait.risk;
        draftRound().turnLimit=read('turnLimit',1,99,true);Object.assign(st,next);st.trait={...st.trait,risk:r};
        if(r!==oldRisk){const fresh=core.bossUnits();for(const b of st.guards){const base=fresh.find(n=>n.id===b.id);if(base)Object.assign(b,core.retune(b,{healthFactor:base.healthFactor,attackFactor:base.attackFactor}));}}
      }
      if(kind==='master'){const cycle=read('cycle',1,9,true);if(!D.roundTraits.some(t=>t.id===values.roundTrait))throw new Error('없는 판 전체 특성입니다.');st.master.cycle=cycle;core.currentPlan().roundTraitId=values.roundTrait;}
      if(kind==='tile'){const tile=core.currentPlan().tiles.find(t=>t.pos===id);if(!portablePosition(values.pos,kind)||!D.specialTiles.some(t=>t.id===values.tileType)||core.currentPlan().tiles.some(t=>t!==tile&&t.pos===values.pos))throw new Error('특수칸의 위치·종류·중복을 확인하세요.');tile.pos=values.pos;tile.type=values.tileType;storeTiles(core.currentPlan().tiles);selection='tile:'+tile.pos;}
      if(kind==='unit'||kind==='boss'){
        const p=kind==='unit'?st.pieces[+id]:st.guards.find(b=>b.id===id);
        const changes=unitEditValues(),next=core.retune(p,changes);
        const position=values.pos==='WAIT'?null:values.pos;
        if(position!=null&&(!Object.hasOwn(nodes,position)||position==='END'))throw new Error('유효한 칸을 선택하세요.');
        if(kind==='boss'&&p.pos!==position){
          if(!portablePosition(position)||st.guards.some(b=>b!==p&&core.samePos(b.pos,position))){
            throw new Error('적 배치 칸과 중복을 확인하세요.');
          }
          storeEnemyPost(p,position);next.history=[];next.pos=position;
        }
        Object.assign(p,next);
        if(kind==='unit'){
          p.dead=p.hp===0||p.weight===0;if(p.dead){p.hp=0;p.weight=0;for(const g of st.groups)g.ids=g.ids.filter(v=>v!==p.id);st.groups=st.groups.filter(g=>g.ids.length);}
          else {let g=st.groups.find(g=>g.ids.includes(p.id));if(!g){g={id:Math.max(3,...st.groups.map(g=>g.id))+1,ids:[p.id],pos:null,route:'outer',history:[]};st.groups.push(g);}warp(g,position);}
          if(values.persist)Object.assign(st.templates[p.id],{baseWeight:Math.max(1,changes.weight),baseHealth:p.baseHealth,baseAttack:p.baseAttack,healthCoeff:p.healthCoeff,attackCoeff:p.attackCoeff,healthScale:p.healthScale??1,attackScale:p.attackScale??1,moveSpeed:p.moveSpeed});
        }
      }
      core.updateRecord(st);core.log('[편집] '+selection+' 적용.');core.touched();message='적용했습니다. 편집 종료 후 같은 장면에서 플레이하세요.';
    }catch(error){message=error.message;}
    render();
  }
  function saveScene() {
    if(turnStream||throwing)return;
    const data={kind:'yutochess-boxing-scene',sceneVersion:3,dataVersion:D.version,layout,layers,nodes:Object.values(nodes),forced,state:s()};
    const blob=new Blob(['\uFEFF'+JSON.stringify(data,null,2)],{type:'application/json;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');
    a.href=url;a.download='yutochess-build-'+s().seed+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function loadScene(data) {
    const check=(ok,text)=>{if(!ok)throw new Error(text);};
    const number=(v,min=0,max=Number.MAX_SAFE_INTEGER/2)=>Number.isFinite(v)&&v>=min&&v<=max;
    const integer=(v,min=0,max=1000000)=>Number.isInteger(v)&&v>=min&&v<=max;
    const list=(v,max)=>Array.isArray(v)&&v.length<=max;
    const position=p=>p==null||p==='END'||Object.hasOwn(sceneNodes,p);
    check(data?.kind==='yutochess-boxing-scene'&&data.sceneVersion===3&&data.dataVersion===D.version,'1.8 데이터 / 장면 형식 3의 JSON이 필요합니다.');
    const q=data.state,ui=data.layout;
    check(q&&ui&&Object.hasOwn(phaseNames,q.phase)&&integer(q.round,0,core.rounds.length-1)&&integer(q.turn,0,10000)&&integer(q.seed,0,4294967295)&&integer(q.rng,0,4294967295)&&integer(q.serial,0,1000000)&&integer(q.revision,0,10000000),'진행/시드 값 오류');
    if(q.selectRounds!=null)check(typeof q.selectRounds==='boolean','라운드 선택 모드 값 오류');
    if(q.phase==='ROUND'||q.selectRounds){
      const selection=D.run.roundSelection;
      check(selection&&q.selectRounds===true&&list(q.completedRounds,core.rounds.length)&&
        new Set(q.completedRounds).size===q.completedRounds.length&&q.completedRounds.every(index=>integer(index,0,core.rounds.length-1))&&
        q.roundConditions&&typeof q.roundConditions==='object'&&!Array.isArray(q.roundConditions)&&Object.entries(q.roundConditions).every(
          ([key,value])=>/^\d+$/.test(key)&&integer(+key,0,core.rounds.length-1)&&integer(value,0,selection.conditions.length-1))&&
        integer(q.roundRerolls,0,10000)&&typeof q.roundRefillBought==='boolean','라운드 선택 상태 값 오류');
    }
    const sceneBoard=core.board(q),sceneNodes=Object.fromEntries(sceneBoard.nodes.map(n=>[n.id,{...n}])),gridScene=core.isGrid(q),limit=gridScene?{x:6.65,y:8.3}:core.rounds[q.round].type==='boss'?{x:7.65,y:9.3}:{x:5.65,y:7.3};
    check(number(q.coins,0,Number.MAX_SAFE_INTEGER/2)&&number(q.score)&&number(q.total)&&number(q.target)&&integer(q.tosses,0,10000)&&integer(q.swaps,0,99)&&integer(q.capacity,4,D.boxing.deckCapacityMax),'라운드 자원 값 오류');
    check(list(q.collection,D.boxing.collectionMax)&&q.collection.every(i=>integer(i.uid,1,1000000)&&Object.hasOwn(core.stickById,i.type)&&integer(i.level,0,10))&&new Set(q.collection.map(i=>i.uid)).size===q.collection.length,'보유 윷 값 오류');
    const owned=new Set(q.collection.map(i=>i.uid));
    for(const key of ['deck','hand','draw','selected','rolled','used'])check(list(q[key],D.boxing.deckCapacityMax)&&q[key].every(uid=>owned.has(uid))&&new Set(q[key]).size===q[key].length,'덱/손패 값 오류');
    check(q.deck.length<=q.capacity&&q.selected.length+q.rolled.length<=4&&q.selected.every(uid=>q.hand.includes(uid)),'출전 구성/선택 값 오류');
    if(['DRAW','REVEAL','SELECT','MOVE'].includes(q.phase)){const pool=[...q.hand,...q.draw,...q.used];check(q.deck.length>=4&&pool.length===q.deck.length&&new Set(pool).size===pool.length&&pool.every(uid=>q.deck.includes(uid)),'손패와 셔플 덱의 구성이 다릅니다.');}
    check(Array.isArray(q.rollFaces)&&q.rollFaces.length===q.rolled.length&&q.rollFaces.every(f=>f==='flat'||f==='back')&&q.rolled.every(uid=>q.used.includes(uid)),'순차 투척 기록 오류');
    check(list(q.deckTraits,3)&&q.deckTraits.every(t=>Object.hasOwn(core.traitById,t.id)&&integer(t.level,1,3))&&new Set(q.deckTraits.map(t=>t.id)).size===q.deckTraits.length,'덱 특성 값 오류');
    const validTraits=traits=>list(traits,2)&&traits.every(id=>Object.hasOwn(core.pieceTraitById,id))&&new Set(traits).size===traits.length;
    const baseUnit=p=>p&&(p.healthScale==null||number(p.healthScale,.1,10))&&(p.attackScale==null||number(p.attackScale,.1,10))&&number(p.baseHealth,1,1000000)&&number(p.baseAttack,0,1000000)&&number(p.healthCoeff,0,5)&&number(p.attackCoeff,0,5)&&(p.moveSpeed==null||integer(p.moveSpeed,1,6))&&(p.moveLimit==null||integer(p.moveLimit,1,core.moveRange().max))&&validTraits(p.traits);
    check(list(q.templates,4)&&q.templates.length>=1&&q.templates.every((p,i)=>p.id===i&&integer(p.level,0,6)&&number(p.baseWeight,1,D.boxing.maxWeight)&&baseUnit(p)&&integer(p.moveSpeed,1,6)),'말 원형 값 오류');
    const liveUnit=p=>baseUnit(p)&&number(p.weight,0,D.boxing.maxWeight)&&number(p.healthFactor,.1,10)&&number(p.attackFactor,.1,10)&&number(p.hp,0,core.stats(p).maxHp);
    check(list(q.pieces,4)&&q.pieces.every((p,i)=>p.id===i&&liveUnit(p)&&typeof p.dead==='boolean'&&typeof p.settled==='boolean'&&integer(p.moveSpeed,1,6)&&integer(p.moveBonus,-2,3)&&(p.dead?(p.hp===0&&p.weight===0):(p.hp>0&&p.weight>0))&&list(p.effects,10000)),'라운드 말 값 오류');
    check(list(q.groups,4)&&new Set(q.groups.map(g=>g.id)).size===q.groups.length&&q.groups.every(g=>integer(g.id,0,1000000)&&list(g.ids,4)&&g.ids.length&&g.ids.every(id=>integer(id,0,3)&&q.pieces[id]&&!q.pieces[id].dead)&&position(g.pos)&&Object.hasOwn(sceneBoard.routes,g.route)&&(g.pos==null||gridScene||sceneBoard.routes[g.route].includes(g.pos))&&list(g.history,10000)&&g.history.every(h=>position(h.pos)&&Object.hasOwn(sceneBoard.routes,h.route))),'묶음/경로 값 오류');
    const ids=q.groups.flatMap(g=>g.ids);check(new Set(ids).size===ids.length&&ids.length===q.pieces.filter(p=>!p.dead).length&&q.groups.every(g=>g.ids.every(id=>q.pieces[id].settled===(g.pos==='END'))),'말의 생존/완주 소속 값 오류');
    check(list(q.guards,sceneBoard.nodes.length)&&q.guards.every(b=>liveUnit(b)&&/^boss-\d+$/.test(b.id)&&D.guardians.some(d=>d.id===b.kind)&&['shortcut','gate','extra','monster'].includes(b.role)&&integer(b.visionRange,0,30)&&(b.targetPieceId==null||integer(b.targetPieceId,0,3))&&list(b.history,10000)&&b.history.every(p=>Object.hasOwn(sceneNodes,p)&&!['END','J'].includes(p))&&typeof b.name==='string'&&b.name.length<80&&Object.hasOwn(sceneNodes,b.pos)&&b.pos!=='END'&&(!sceneNodes[b.pos].aliasOf||b.role==='monster'&&b.pos==='J'))&&new Set(q.guards.map(b=>b.id)).size===q.guards.length,'보스 값 오류');
    check(list(q.riskOffers,3)&&q.riskOffers.every(id=>D.riskChoices.some(t=>t.id===id))&&list(q.charms,5)&&q.charms.every(id=>D.shopPool.charms.includes(id)),'특성 선택지/부적 값 오류');
    if(q.trait)check(D.riskChoices.some(t=>t.id===q.trait.id)&&integer(q.trait.risk,0,5)&&number(q.trait.targetX,.1,10)&&number(q.trait.rewardX,.1,10),'라운드 특성 값 오류');
    if(['PREP','DRAW','REVEAL','SELECT','MOVE','REWARD','CHOICE','SHOP','WIN','LOSE'].includes(q.phase))check(!!q.trait,'선택한 라운드 특성이 없습니다.');
    if(q.phase==='MOVE')check(q.pending&&list(q.pending.items,4)&&q.pending.items.length===4&&new Set(q.pending.items).size===4&&q.pending.items.every(uid=>owned.has(uid))&&list(q.pending.faces,4)&&q.pending.faces.length===4&&q.pending.faces.every(f=>['flat','back'].includes(f))&&D.hands.some(h=>h.id===q.pending.hand?.id),'투척 결과 값 오류');
    check(list(q.shop,3)&&q.shop.every(o=>integer(o.index,0,2)&&['stick','deckTrait','pieceTrait','charm'].includes(o.kind)&&typeof o.sold==='boolean'&&(o.kind==='stick'?D.shopPool.sticks:o.kind==='deckTrait'?D.shopPool.deckTraits:o.kind==='pieceTrait'?D.shopPool.pieceTraits:D.shopPool.charms).includes(o.ref))&&integer(q.rerolls,0,10000),'상점 값 오류');
    if(['REWARD','CHOICE'].includes(q.phase))check(q.reward&&['base','remaining','interest','overflow','bonus','sum'].every(key=>number(q.reward[key]))&&q.reward.sum===q.reward.base+q.reward.remaining+q.reward.interest+q.reward.bonus,'보상 값 오류');
    check(q.record&&Object.keys(s().record).every(key=>number(q.record[key]))&&list(q.log,100000)&&q.log.every(e=>typeof e.round==='string'&&e.round.length<20&&integer(e.turn,0,10000)&&typeof e.message==='string'&&e.message.length<4000),'기록 값 오류');
    check(integer(ui.scoreWidth,140,280)&&integer(ui.intelWidth,150,300)&&integer(ui.fontSize,12,20)&&/^#[0-9a-f]{6}$/i.test(ui.accent),'UI 값 오류');
    check(list(data.nodes,Object.keys(sceneNodes).length)&&data.nodes.length===Object.keys(sceneNodes).length&&new Set(data.nodes.map(n=>n.id)).size===data.nodes.length&&data.nodes.every(n=>Object.hasOwn(sceneNodes,n.id)&&number(n.x,0,limit.x)&&number(n.y,0,limit.y)),'보드 좌표 값 오류');
    check(data.forced===''||D.hands.some(h=>h.id===data.forced),'고정 결과 값 오류');
    if(['DRAW','REVEAL','SELECT','MOVE','REWARD','CHOICE','SHOP','WIN','LOSE'].includes(q.phase))check(q.pieces.length>=1&&q.guards.length>=2,'라운드 말·보스 구성이 필요합니다.');
    if(q.master)check(integer(q.master.cycle,1,9)&&list(q.master.plans,36)&&q.master.plans.length>0&&integer(q.master.index,0,q.master.plans.length-1)&&q.master.plans.every(p=>D.roundTraits.some(t=>t.id===p.roundTraitId)&&list(p.tiles,sceneBoard.nodes.length)&&new Set(p.tiles.map(t=>t.pos)).size===p.tiles.length&&p.tiles.every(t=>Object.hasOwn(sceneNodes,t.pos)&&t.pos!=='END'&&!sceneNodes[t.pos].aliasOf&&D.specialTiles.some(d=>d.id===t.type))),'마스터 계획 값 오류');
    if(q.master?.director){
      const config=D.gameMaster.director,director=q.master.director;
      check(config&&q.selectRounds&&integer(director.budget,0,config.budget)&&integer(director.beat,0,config.beats.length),'마스터 개입 값 오류');
    }
    if(['DRAW','REVEAL','SELECT','MOVE','REWARD','CHOICE','SHOP','WIN','LOSE'].includes(q.phase))check(!!q.master,'마스터 계획이 없습니다.');
    check(q.activeGroupId==null||integer(q.activeGroupId,0,1000000),'진행 말 값 오류');
    if(q.lastTurn)check(integer(q.lastTurn.turn,0,10000)&&typeof q.lastTurn.hand==='string'&&q.lastTurn.hand.length<20&&typeof q.lastTurn.group==='string'&&q.lastTurn.group.length<20&&['n','m','x','gain','weightBefore','weightAfter','scoreGain'].every(k=>number(q.lastTurn[k]))&&position(q.lastTurn.arrival),'직전 결과 값 오류');
    if(q.handFlow!=null)check(q.handFlow===1,'손패 단계 버전 오류');
    if(q.lastDraw!=null)check(list(q.lastDraw,16)&&new Set(q.lastDraw).size===q.lastDraw.length&&q.lastDraw.every(uid=>q.hand.includes(uid)),'드로우 기록 값 오류');
    if(['DRAW','REVEAL'].includes(q.phase))check(q.selected.length===0,'공개 전에는 윷을 선택할 수 없습니다.');
    const restored=structuredClone(q);restored.lastEnemyTurns=[];restored.lastFeedback=[];
    check(typeof q.practice==='boolean'&&(q.practiceFixed==null||typeof q.practiceFixed==='boolean'),'체험 설정 값 오류');
    if(q.handFlow!==1&&q.phase==='SELECT'){restored.phase='REVEAL';restored.selected=[];restored.lastDraw=[...q.hand];}
    restored.lastDraw??=[];restored.serial=Math.max(restored.serial,...q.collection.map(i=>i.uid),0);
    if(restored.pending)restored.pending.hand=D.hands.find(h=>h.id===restored.pending.hand.id);
    if(restored.trait)restored.trait={...D.riskChoices.find(t=>t.id===restored.trait.id),risk:restored.trait.risk};
    scoreSnapshot=null;feedbackKey='';deckReveal=false;core.replaceState(restored);boardKind='';syncBoard();nodes=sceneNodes;Object.assign(layout,{scoreWidth:ui.scoreWidth,intelWidth:ui.intelWidth,fontSize:ui.fontSize,accent:ui.accent});for(const n of data.nodes)Object.assign(nodes[n.id],{x:n.x,y:n.y});for(const key of Object.keys(layers))if(typeof data.layers?.[key]==='boolean')layers[key]=data.layers[key];
    forced=s().practiceFixed?'':data.forced;configDraft=structuredClone(D);configText=null;edit=true;hover=null;message='장면을 복원했습니다. 편집 종료 후 플레이하세요.';core.log('[장면] 배치·시드·손패·성장·상점 복원.');
  }
  function render() {
    for(const frame of scoreFrames)cancelAnimationFrame(frame);scoreFrames=[];
    captureScoreEvents();syncBoard();
    const openDetails=new Set([...root.querySelectorAll('details[data-box-detail][open]')].map(el=>el.dataset.boxDetail));
    const focused=document.activeElement?.closest('[data-action]'),focusAction=focused?.dataset.action,focusValue=focused?.dataset.value;
    const st=s(),focus=root.contains(document.activeElement),play=['DRAW','REVEAL','SELECT','MOVE','RESOLVE'].includes(st.phase),showBoard=play||edit;
    root.dataset.phase=st.phase;
    const showResult=showBoard||st.phase==='LOSE';
    const context=[st.phase,st.round,splash].join(':');
    if(context!==playContext){pane();playContext=context;}
    if(compact()){
      root.classList.toggle('editing',false);
      root.classList.toggle('choosing-route',st.phase==='MOVE'&&!turnStream);
      root.classList.toggle('board-wide',false);
      root.classList.add('yuto-focus-mode');
      const live=core.living().reduce((sum,group)=>sum+core.weight(group),0),active=core.activeGroup();
      const hp=active?active.ids.reduce((sum,id)=>sum+st.pieces[id].hp,0):0;
      const maxHp=active?active.ids.reduce((sum,id)=>sum+core.stats(st.pieces[id]).maxHp,0):0;
      const mapTag=core.row().mapName?' · '+core.row().mapName:'';
      const stats=st.phase!=='MENU'?'<div class="yuto-main-metrics" aria-label="라운드 현황"><div class="yuto-hud-context"><strong>'+esc(core.row().id+mapTag)+'</strong>'+
        (play&&active?'<small>말 '+esc(core.name(active))+' · HP <span data-active-hp>'+hp+'</span> / '+maxHp+'</small>':'<small>출전 '+st.deck.length+'/'+st.capacity+'장</small>')+
        (play?'<small class="yuto-map-btn">전체 지도</small>':'<small>'+esc(phaseNames[st.phase])+'</small>')+'</div>'+
        '<div class="yuto-hud-goal"><small>완주 점수 / 목표</small><strong><b data-score-metric="settled">'+num(st.score)+'</b> / '+num(st.target)+'</strong><progress max="'+Math.max(1,st.target)+'" value="'+st.score+'" aria-label="완주 목표 진행"></progress></div>'+
        '<div class="yuto-hud-live"><small>보유점수</small><b data-score-metric="live">'+num(live)+'</b></div>'+
        '<div class="yuto-hud-toss'+(st.tosses<=2?' is-low':'')+'"><small>남은 투척 / 교체</small><b>'+st.tosses+' / '+st.swaps+'</b></div>'+
        '<div class="yuto-hud-coins"><small>소지금</small><b>'+st.coins+'냥</b></div></div>':'';
      const interactiveMap=st.phase==='MOVE'&&!turnStream;
      const arena=play?'<div class="yuto-arena-grid">'+slotMachinePanel()+'<div class="box-board yuto-main-board">'+animationPanel('dock')+
        '<div class="box-map-viewport"><div'+(interactiveMap?'':' inert')+'>'+board()+'</div>'+animationPanel('board')+'</div></div></div><div class="box-play-controls">'+compactHand()+'</div>':'';
      root.innerHTML=stats+arena+'<div class="box-stage">'+compactStage()+'</div>'+
        (message?'<p class="box-feedback" role="status">'+esc(message)+'</p>':'')+
        noticeHtml()+transitionModal()+animationPanel('modal');
      const modal=root.querySelector('.box-battle-scrim');
      if(modal)for(const child of root.children)child.inert=child!==modal;
      refreshPathPreview();
      animateScores();
      if(focus||modal){
        const buttons=[...root.querySelectorAll('button:not(:disabled)')].filter(node=>!node.closest('[inert]'));
        const next=buttons.find(el=>el.dataset.action===focusAction&&el.dataset.value===focusValue);
        (next||buttons[0]||root).focus({preventScroll:true});
      }
      return;
    }
    root.classList.remove('yuto-focus-mode');
    const result=showResult&&!throwing&&!turnStream&&!st.rolled?.length?turnResult():'';
    root.classList.toggle('choosing-route',st.phase==='MOVE'&&!turnStream);root.classList.toggle('next-preview-open',nextPreviewOpen);root.classList.toggle('editing',edit);root.classList.toggle('board-wide',boardWide);root.style.setProperty('--box-score-width',layout.scoreWidth+'px');root.style.setProperty('--box-intel-width',layout.intelWidth+'px');root.style.setProperty('--box-accent',layout.accent);root.style.fontSize=layout.fontSize+'px';
    const toolbar='<div class="box-top"><div><h3>윷토체스</h3></div><details data-box-detail="'+developerKey+'" class="box-header-tools"><summary>개발자</summary><label>런 시드<input id="boxSeed" type="number" min="0" max="4294967295" value="'+st.seed+'"></label>'+
      button('새 런','reset','',locked()&&!edit)+' '+button(edit?'편집 종료 → 플레이':'편집 모드','editor','',!!turnStream||!!throwing||drawing||!!loading)+' '+button('체험 장면','practice','',locked())+
      '<small>난수 '+st.rng+' · revision '+st.revision+'</small>'+difficultySlidersHtml()+'</details>'+(developerOpen&&!edit&&!st.practice?button('간결한 플레이로','play-developer'):'')+'</div>';
    const status=st.phase==='MENU'?'':'<div class="box-status" aria-live="polite"><b>'+core.row().act+'막 · '+core.row().id+'</b><span>'+phaseNames[st.phase]+'</span>'+(play?'<span>투척 '+st.tosses+' / 교체 '+st.swaps+'</span><span>출전 '+st.deck.length+'/'+st.capacity+'</span>':'')+(st.practice?'<b>체험 모드 · 실제 런과 분리</b>':'')+'</div>';
    const intro=st.practice?practicePanel():'';
    const game=showBoard?(!turnStream?enemySummary(st.lastEnemyTurns):'')+'<div class="box-layout"><aside class="box-score">'+roster()+'</aside><div class="box-board">'+mapTools()+animationPanel('dock')+'<div class="box-map-and-route"><div class="box-map-viewport" tabindex="0" role="region" aria-label="윷판 지도">'+board()+animationPanel('board')+'</div>'+routePanel()+'</div><section id="boxRouteInspector" class="box-route-inspector" aria-live="polite">'+routeInspector()+'</section><p class="box-board-key">● 내 말　■ 보스　◇ 특수칸</p></div><aside class="box-intel">'+movementPanel()+intel()+'</aside></div><div class="box-play-controls" aria-label="하단 덱과 손패 조작">'+handPanel()+'</div>':'';
    const wallet=!showBoard&&st.phase!=='MENU'?'<div class="box-wallet"><div><small>현재 가진 금액</small><b>'+st.coins+'냥</b></div><div><small>다음 라운드 예상 이자</small><b>+'+core.interest()+'냥</b></div></div>':'';
    root.innerHTML=toolbar+status+(showResult?summary():'')+intro+result+wallet+(edit?configPanel()+editorPanel():'')+(showBoard?(st.master&&st.round===0&&st.turn<=3?'<details class="box-master-fold" data-box-detail="master"><summary>마스터 · '+esc(core.field().effect)+'</summary>'+masterPanel()+'</details>':masterPanel()):'')+game+'<div class="box-stage">'+stage()+'</div>'+(showBoard?gallery():'')+
      (message?'<p class="box-feedback" role="status">'+esc(message)+'</p>':'')+(edit||st.practice?machine():'')+'<details class="box-events"><summary>상세 사건 기록 · '+st.log.length+'건</summary><ol>'+st.log.slice(-50).reverse().map(e=>'<li><small>'+esc(e.round)+' / '+e.turn+'T</small> '+esc(e.message)+'</li>').join('')+'</ol></details>'+noticeHtml()+transitionModal()+animationPanel('modal');
    const modal=root.querySelector('.box-battle-scrim');
    if(modal)for(const child of root.children)child.inert=child!==modal;
    for(const el of root.querySelectorAll('details[data-box-detail]'))el.open=openDetails.has(el.dataset.boxDetail);
    updateUpgradeInfo();updateUnitNumbers();refreshPathPreview();animateScores();
    if(focus||modal){
      const candidates=[...(modal||root).querySelectorAll('[data-action]:not(:disabled)')];
      const next=candidates.find(el=>el.dataset.action===focusAction&&el.dataset.value===focusValue);
      (next||candidates[0]||root).focus({preventScroll:true});
    }
  }

  function updateUpgradeInfo() {
    const select=root.querySelector('#boxOwned'),el=root.querySelector('#boxUpgradeInfo');if(!select||!el)return;
    const i=core.item(+select.value),sell=root.querySelector('[data-action="sell-stick"]');
    if(sell&&i)sell.textContent='판매 · +'+core.saleRefund(i.uid)+'냥';
    const next=i&&D.stickUpgrade.levels.find(l=>l.level===i.level+1);el.textContent=next?'다음 강화 '+core.price(next.cost)+'냥 / 성공 '+(next.success*100).toFixed(0)+'% / 실패 '+(next.onFail==='keep'?'유지':'하락'):'최대 단계입니다.';
  }
  root.addEventListener('click',event=>{
    const svg=event.target.closest('svg[data-board-layout]');
    const nodeId=svg&&event.detail!==0?boardHit(event):null;
    if(svg&&event.detail!==0&&nodeId===null)return;
    const object=event.target.closest('[data-edit-kind]');if(edit&&object){selection=object.dataset.editKind+':'+object.dataset.editId;render();return;}
    let target=event.target.closest('[data-action]');
    if(svg&&event.detail!==0){
      const candidates=[...svg.querySelectorAll('.box-dest[data-board-pos]')];
      const destination=!locked()&&s().phase==='MOVE'?candidates.find(el=>el.dataset.boardPos===nodeId):null;
      const piece=target?.dataset.action==='active'&&target.dataset.boardPos===nodeId?target:null;
      target=destination||piece||[...svg.querySelectorAll('[data-action="inspect-space"]')].find(el=>el.dataset.value===nodeId);
    }
    if(!target||target.disabled)return;const action=target.dataset.action,value=target.dataset.value;
    if(action!=='card')lastHandClick=null;
    if(action==='wager'&&activeFx?.type==='wager'){advanceTurn(value?Number(value):undefined);return;}
    if(action==='wager-page'&&activeFx?.type==='wager'){wagerIndex=(wagerIndex+1)%Math.max(1,Number(value)||1);render();return;}
    if(turnStream||throwing||drawing||loading)return;
    if(action==='hand-detail'){showHandDetail(Number(value),target);return;}
    if(action==='toggle-hints'){toggleHints();return;}
    if(action==='exit-round-selection'){
      if(window.confirm('현재 런을 종료하고 타이틀로 돌아갈까요?')){
        quickRun();message='';render();
      }
      return;
    }
    if(action==='continue-round'){
      deckReveal=false;
      if(s().round===0&&D.onboarding.opening)announce('첫 길목 · 도깨비 길잡이',true);
      render();root.querySelector('[data-action="draw-hand"]')?.focus({preventScroll:true});return;
    }
    if(action==='toggle-map'){mapOverview=true;render();return;}
    if(action==='pick-dest'&&s().phase==='MOVE'&&!turnStream){
      const g=core.activeGroup();if(!g)return;
      const key=s().pending.hand.id+':'+value;
      if(previewChoice?.key===key){beginMove(g.id,value);return;}
      showPathPreview(g.id,key,'explicit');
      if(compact())render();
      return;
    }
    if(action==='slot-hand'){slotHandId=value;render();return;}
    if(action==='reset-difficulty'){
      core.setDifficulty({enemyHpScale:1,enemyAttackScale:1,targetScale:1,rewardScale:1});
      if(configDraft)configDraft.difficulty=core.difficulty();
      render();return;
    }
    if(action==='play-developer'){developerOpen=!developerOpen;pane();render();return;}
    if(action==='play-pane'){pane(value);render();return;}
    if(action==='play-detail'){playPane=playPane===value?'':value;render();return;}
    if(action==='play-page'){playIndex=(playIndex+1)%Number(value);previewChoice=null;render();return;}
    if(action==='play-page-prev'){const n=Number(value);playIndex=(playIndex-1+n)%n;previewChoice=null;render();return;}
    if(action==='play-target'){shopTarget=Number(value);pane('target');render();return;}
    if(action==='play-item'){managedItem=Number(value);pane('item');render();return;}
    if(action.startsWith('config-')){handleConfig(action);return;}
    if(action==='choose-starter'||action==='title'){splash=action==='title'?'title':'deck';message='';render();return;}
    if(action==='editor'){
      previewChoice=null;inspectedPos=null;edit=!edit;message='';
      configText=null;
      if(!edit){configDraft=null;core.reconcile();resolveRoll();}
      else {
        configDraft=structuredClone(D);
        if(!core.currentPlan()){core.scenario('play',false,s().seed);}
        render();
      }
      return;
    }
    if(action==='save'){saveScene();return;}
    if(action==='toggle-temp-fx'){tempFxEnabled=!tempFxEnabled;render();return;}
    if(action==='map-size'){boardWide=false;render();return;}
    if(action==='toggle-next'){nextPreviewOpen=!nextPreviewOpen;previewChoice=null;inspectedPos=null;render();return;}
    if(action==='previous-next'||action==='next-next'){const rows=movementRows();nextPreviewIndex=Math.max(0,Math.min(rows.length-1,nextPreviewIndex+(action==='next-next'?1:-1)));previewChoice=null;inspectedPos=null;render();return;}
    if(action==='clear-preview'){previewChoice=null;inspectedPos=null;refreshPathPreview();return;}
    if(action==='inspect-space'&&!edit){inspectedPos=value;refreshPathPreview();return;}
    if(action==='preview-path'){
      const explicit=compact()||event.detail===0||event.pointerType==='touch';
      if(compact()&&previewChoice?.key===value)previewChoice=null;
      else showPathPreview(+target.dataset.previewGroup,value,explicit?'explicit':'pointer');
      if(compact())render();
      if(explicit)root.querySelector('.box-map-viewport')?.scrollIntoView({block:'nearest',behavior:reduced()?'auto':'smooth'});
      return;
    }
    if(edit&&['add-tile','delete-tile'].includes(action)){
      try{
        syncDraft();
        const plan=core.currentPlan();
        if(action==='add-tile'){
          const free=Object.keys(nodes).find(id=>portablePosition(id,'tile')&&!plan.tiles.some(t=>t.pos===id));
          if(!free)throw new Error('사용할 수 있는 특수칸 위치가 없습니다.');
          plan.tiles.push({pos:free,type:'fortune'});selection='tile:'+free;
        }else{
          plan.tiles=plan.tiles.filter(t=>t.pos!==value);selection='master:stage';
        }
        storeTiles(plan.tiles);core.touched();message='';
      }catch(error){message=error.message;}
      render();return;
    }
    if(action==='apply-edit'){applyEdit();return;}
    if(edit&&action!=='reset')return;
    previewChoice=null;inspectedPos=null;nextPreviewIndex=0;
    const shopRevision=s().phase==='SHOP'?s().revision:null;
    switch(action){
      case 'reset':seenActs.clear();seenActs.add(1);scoreSnapshot=null;feedbackKey='';mapOverview=true;deckReveal=false;core.reset(Number(root.querySelector('#boxSeed').value)||0);splash='title';edit=false;forced='';hover=null;break;
      case 'start-real':quickRun();break;
      case 'enter-shop':core.enterShop();break;
      case 'skip-shop':core.skipShop();hover=null;break;
      case 'quickstart':quickRun();break;
      case 'practice':scoreSnapshot=null;feedbackKey='';core.scenario('stack',true);forced='';break;
      case 'practice-scene':{scoreSnapshot=null;feedbackKey='';const scene=root.querySelector('#boxPracticeScene').value;core.scenario(scene,true);forced=s().practiceFixed?'':scene.startsWith('hand:')?scene.split(':')[1]:scene==='combat'?'gae':'do';hover=null;break;}
      case 'deck':pickStarter(value);return;
      case 'choose-round':if(core.chooseRound(Number(value)))message='';break;
      case 'reroll-round':core.rerollRound(Number(value));break;
      case 'reset-round-selection':
        message=core.resetRoundSelection()?'':'완료 기록으로 열 수 있는 라운드가 없습니다. 타이틀로 돌아가 새 런을 시작할 수 있습니다.';
        break;
      case 'round-refill':if(core.buyRoundRefill())announce('라운드 초기화권 '+s().roundRerolls+'개');break;
      case 'risk':
        core.chooseRisk(value);
        if(s().phase==='PREP'){core.startRound();deckReveal=s().phase==='DRAW';mapOverview=true;}
        break;
      case 'loadout':core.toggleDeck(+value);if(compact())announce('출전 윷 '+s().deck.length+' / '+s().capacity+'장');break;
      case 'start':core.startRound();break;
      case 'draw-hand':drawCards();return;
      case 'reveal-hand':core.revealHand();render();root.querySelector('[data-action="card"]')?.focus({preventScroll:true});return;
      case 'card':{
        clickHandCard(+value,target,event.detail!==0);
        return;
      }
      case 'swap':core.swap();break;
      case 'toss':tossAndMove();return;
      case 'active':core.setActive(+value);if(compact()){pane();announce('이동할 말 '+core.name(core.activeGroup()));}break;
      case 'route':beginMove(core.activeGroup().id,value);return;
      case 'resume':resolveRoll();return;
      case 'reward':core.claimReward(value);break;
      case 'next':core.nextRound();hover=null;break;
      case 'buy':{
        const [index,target=0]=value.split(':').map(Number),offer=s().shop[index],alreadySold=offer?.sold;
        const price=offer?core.price(core.product(offer).price):0;
        core.buy(index,target,Number(root.querySelector('#boxReplace')?.value)||0);
        if(!alreadySold&&offer?.sold){
          const uid=offer.kind==='stick'?s().collection.at(-1).uid:null;
          const applied=offer.kind==='stick'?'윷 #'+uid+' · '+core.product(offer).name:offer.kind==='pieceTrait'?'말 '+'ABCD'[target]:offer.kind==='deckTrait'?'덱 전체':'런 전체';
          shopReceipts.set(offer,{target:applied,balance:s().coins,price,uid});
        }
        if(compact()&&!alreadySold&&offer?.sold){announce(core.product(offer).name+' 구매 · '+(offer.kind==='stick'?'보유함 보관 · 덱 편집에서 출전 편입':offer.kind==='pieceTrait'?'말 '+'ABCD'[target]+' · 다음 라운드 적용':shopOfferStatus(offer).timing)+' · 잔액 '+s().coins+'냥');if(playPane==='target')pane();}
        break;
      }
      case 'reroll':core.reroll();break;
      case 'reroll-remove':core.rerollRemoveOffers();break;
      case 'capacity':{const capacity=s().capacity;core.capacity();if(compact()&&capacity!==s().capacity)announce('출전 상한 '+s().capacity+'장');break;}
      case 'upgrade-stick':core.upgradeStick(compact()?+value:+root.querySelector('#boxOwned').value);break;
      case 'delete-stick':core.removeItem(+value);if(compact())pane('remove-draft');break;
      case 'sell-stick':core.removeItem(compact()?+value:+root.querySelector('#boxOwned').value,true);if(compact())pane('inventory');break;
      case 'upgrade-trait':core.upgradeDeckTrait(+value);break;
      case 'remove-trait':core.removeDeckTrait(+value);break;
      case 'upgrade-piece':core.upgradePiece(+value);break;
      case 'buy-piece':if(core.buyPiece()&&compact())announce('새 말 영입 완료 · 보유 '+s().templates.length+'마리 · 잔액 '+s().coins+'냥');break;
      case 'do-fuse-stick':{
        const res=core.fuseSticks(fuseStickTarget,fuseStickMat);
        if(res&&compact())announce((res.ok?'윷 합성 성공! ':'윷 합성 실패 · ')+res.name+' +'+res.level+' ('+Math.round(res.chance*100)+'%) · 잔액 '+s().coins+'냥');
        break;
      }
      case 'do-fuse-piece':{
        const res=core.fusePieces(fusePieceTarget,fusePieceMat);
        if(res&&compact())announce((res.ok?'말 합성 성공! ':'말 합성 실패 · ')+'말 '+'ABCD'[res.targetId]+' Lv.'+res.level+' ('+Math.round(res.chance*100)+'%) · 잔액 '+s().coins+'냥');
        break;
      }
      case 'move-limit':{const [id,delta]=value.split(':').map(Number);if(core.setMoveLimit(id,delta)&&compact())announce('말 '+'ABCD'[id]+' 이동 상한 '+core.moveLimit(s().templates[id])+'칸 · 다음 라운드 적용');break;}
      case 'remove-piece-trait':{const [id,index]=value.split(':').map(Number);core.removePieceTrait(id,index);break;}
      case 'scenario':scoreSnapshot=null;feedbackKey='';core.scenario(value,s().practice);forced=s().practiceFixed?'':value==='combat'?'gae':'do';hover=null;break;
    }
    if(compact()&&shopRevision!==null&&s().revision!==shopRevision&&
       ['upgrade-stick','upgrade-trait','upgrade-piece','remove-trait','remove-piece-trait','reroll','reroll-remove','sell-stick','delete-stick'].includes(action)){
      const report=s().log.at(-1)?.message;
      if(report)announce(report+' · 잔액 '+s().coins+'냥');
    }
    render();
    if(action==='buy'){
      const offer=s().shop[parseInt(value,10)];
      const detail=root.querySelector('details[data-box-detail="deck-edit"]');
      if(offer?.kind==='stick'&&offer.sold&&detail)detail.open=true;
    }
    const onward={reward:s().phase==='ROUND'?'choose-round':s().phase==='SHOP'?'play-pane':s().phase==='WIN'?'start-real':'enter-shop','enter-shop':'buy',next:s().selectRounds?'choose-round':'risk','skip-shop':s().selectRounds?'choose-round':'risk',risk:'continue-round','choose-round':'risk','reset-round-selection':s().phase==='WIN'?'start-real':'choose-round'}[action];
    if(onward)root.querySelector('[data-action="'+onward+'"]:not(:disabled)')?.focus();
    if(s().phase==='DRAW'&&['quickstart','start-real','practice','practice-scene','start','swap','scenario'].includes(action))root.querySelector('[data-action="draw-hand"]')?.focus();
  });
  root.addEventListener('pointerover',event=>{
    if(event.pointerType==='touch')return;
    const el=event.target.closest('[data-preview-key]');
    if(el?.closest('svg[data-board-layout]')){
      if(boardHit(event)!==el.dataset.boardPos)return;
    }else if(compact())return;
    if(el?.dataset.previewKey&&!el.disabled)showPathPreview(+el.dataset.previewGroup,el.dataset.previewKey);
  });
  root.addEventListener('pointerout',event=>{
    if(refreshingPreview||previewChoice?.mode!=='pointer')return;
    const next=event.relatedTarget?.closest?.('[data-preview-key]');
    if(next&&+next.dataset.previewGroup===previewChoice.groupId&&next.dataset.previewKey===previewChoice.key)return;
    previewChoice=null;refreshPathPreview();
  });
  root.addEventListener('focusout',event=>{
    if(compact()||refreshingPreview||previewChoice?.mode!=='explicit')return;
    const next=event.relatedTarget?.closest?.('[data-preview-key]');
    if(next&&+next.dataset.previewGroup===previewChoice.groupId&&next.dataset.previewKey===previewChoice.key)return;
    previewChoice=null;refreshPathPreview();
  });
  root.addEventListener('input',event=>{
    if(event.target.id==='boxConfigValue')configText=event.target.value;
    if(event.target.matches('[data-edit]'))updateUnitNumbers();
    if(event.target.dataset.difficultyKey){
      const key=event.target.dataset.difficultyKey,val=Number(event.target.value);
      core.setDifficulty({[key]:val});
      if(configDraft)configDraft.difficulty=core.difficulty();
      const out=event.target.nextElementSibling;
      if(out)out.textContent=fix(val)+'×';
    }
  });
  root.addEventListener('change',async event=>{
    if(event.target.dataset.difficultyKey){render();return;}
    if(event.target.dataset.fuseSelect){
      const kind=event.target.dataset.fuseSelect,val=Number(event.target.value);
      if(kind==='stick-target'){fuseStickTarget=val;if(fuseStickMat===val)fuseStickMat=s().collection.find(i=>i.uid!==val)?.uid||0;}
      else if(kind==='stick-mat'){fuseStickMat=val;if(fuseStickTarget===val)fuseStickTarget=s().collection.find(i=>i.uid!==val)?.uid||0;}
      else if(kind==='piece-target'){fusePieceTarget=val;if(fusePieceMat===val)fusePieceMat=s().templates.findIndex((_,i)=>i!==val);}
      else if(kind==='piece-mat'){fusePieceMat=val;if(fusePieceTarget===val)fusePieceTarget=s().templates.findIndex((_,i)=>i!==val);}
      render();return;
    }
    if(event.target.id==='boxConfigScope'){
      try{syncDraft();configSection=event.target.value;message='';}
      catch(error){message=error.message;event.target.value=configSection;const status=root.querySelector('#boxConfigError');if(status)status.textContent=message;return;}
      render();return;
    }
    if(turnStream||throwing||drawing)return;
    const el=event.target;
    if(el.id==='boxForced'){forced=el.value;s().practiceFixed=false;core.touched();return;}
    if(el.id==='boxOwned'){updateUpgradeInfo();return;}
    if(el.id==='boxEditObject'){selection=el.value;message='';render();return;}
    if(el.dataset.layerToggle){layers[el.dataset.layerToggle]=el.checked;const layer=root.querySelector('[data-layer="'+el.dataset.layerToggle+'"]');if(layer)layer.style.display=el.checked?'':'none';return;}
    if(el.id==='boxScene'&&el.files[0]){
      try{
        const text=await el.files[0].text();
        if(!root.contains(el)||turnStream||drawing)return;
        loadScene(JSON.parse(text.replace(/^\uFEFF/,'')));
      }catch(error){if(!root.contains(el))return;message='불러오기 실패: '+error.message;}
      render();
    }
  });
  root.addEventListener('keydown',event=>{
    if(event.target.closest('.yuto-hand-dialog'))return;
    if(event.repeat&&['Enter',' '].includes(event.key)&&['MENU','ROUND','TRAIT','REWARD','CHOICE','SHOP'].includes(s().phase)){
      event.preventDefault();return;
    }
    if(activeFx?.type==='wager'){
      const buttons=[...root.querySelectorAll('.box-battle-panel button:not(:disabled)')];
      if(event.key==='Tab'&&buttons.length){
        event.preventDefault();
        const current=buttons.indexOf(document.activeElement);
        const next=current<0?(event.shiftKey?buttons.length-1:0)
          :(current+(event.shiftKey?-1:1)+buttons.length)%buttons.length;
        buttons[next].focus();
      }else if(event.key==='Escape'){
        event.preventDefault();if(!event.repeat)advanceTurn();
      }else if(!compact()&&/^[1-8]$/.test(event.key)){
        const uid=activeFx.coins[Number(event.key)-1];
        if(uid!==undefined){event.preventDefault();if(!event.repeat)advanceTurn(uid);}
      }
      return;
    }
    const transition=root.querySelector('.yuto-dialog-scrim');
    if(transition){
      if(event.key==='Tab'){
        const buttons=[...transition.querySelectorAll('button:not(:disabled)')];
        if(buttons.length){event.preventDefault();const index=buttons.indexOf(document.activeElement);
          buttons[(index+(event.shiftKey?-1:1)+buttons.length)%buttons.length].focus();}
      }else if(!event.repeat&&/^[1-3]$/.test(event.key)&&s().phase==='TRAIT'){
        event.preventDefault();transition.querySelectorAll('[data-action="risk"]')[Number(event.key)-1]?.click();
      }else if(event.key==='Escape'&&playPane==='risk-detail'){
        event.preventDefault();pane();render();
      }
      return;
    }
    if(event.target.matches('input,select,textarea,summary')||locked())return;
    if(!event.repeat&&!event.ctrlKey&&!event.metaKey&&!event.altKey){
      if(s().phase==='MENU'&&splash==='title'&&['Enter',' '].includes(event.key)&&!event.target.closest('button')){
        event.preventDefault();root.querySelector('[data-action="choose-starter"]')?.click();return;
      }
      if(/^[1-3]$/.test(event.key)){
        const index=Number(event.key)-1;
        const choices=s().phase==='ROUND'?root.querySelectorAll('[data-action="choose-round"]:not(:disabled)'):
          s().phase==='SHOP'&&!playPane?root.querySelectorAll('.yuto-shop-offer button'):
          s().phase==='MENU'&&splash==='deck'?root.querySelectorAll('[data-action="deck"]'):null;
        if(choices){event.preventDefault();if(!choices[index]?.disabled)choices[index]?.click();return;}
      }
    }
    if(s().phase==='SHOP'&&['Enter',' '].includes(event.key)&&!event.target.closest('button')){
      event.preventDefault();return;
    }
    if(!event.repeat&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&['DRAW','REVEAL','SELECT','MOVE'].includes(s().phase)){
      if(event.key.toLowerCase()==='j'){event.preventDefault();pane(playPane==='hands'?'':'hands');render();return;}
      if(['h','g'].includes(event.key.toLowerCase())){event.preventDefault();toggleHints();return;}
    }
    if(!event.repeat&&(event.key.toLowerCase()==='m'||event.key==='+')&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&['DRAW','REVEAL','SELECT','MOVE','RESOLVE'].includes(s().phase)){
      event.preventDefault();mapOverview=true;return;
    }
    if(event.key==='Escape'){
      event.preventDefault();previewChoice=null;inspectedPos=null;
      if(compact()&&playPane){
        const parent={item:'inventory',inventory:'deck-tree','remove-draft':'deck-tree',traits:'deck-tree','shop-pieces':'deck-tree','fuse-hub':'deck-tree','fuse-stick':'fuse-hub','fuse-piece':'fuse-hub'};
        pane(s().phase==='SHOP'?(parent[playPane]||''):'');render();
      }
      else if(compact()&&s().phase==='MENU'&&splash==='deck'){splash='title';render();}
      else if(compact())render();
      else refreshPathPreview();
      return;
    }
    const mapNode=event.target.closest('[data-action="inspect-space"]');
    if(mapNode&&['Enter',' '].includes(event.key)){event.preventDefault();inspectedPos=mapNode.dataset.value;refreshPathPreview();return;}
    const token=event.target.closest('.box-piece');
    if(token&&['Enter',' '].includes(event.key)){event.preventDefault();core.setActive(+token.dataset.value);render();return;}
    if(s().phase==='SELECT'&&(!compact()||!playPane)&&!event.ctrlKey&&!event.metaKey&&!event.altKey){
      const handCard=event.target.closest('[data-action="card"]');
      if(event.key===' '&&((!compact()&&handCard)||!event.target.closest('button,a,[role="button"],.box-map-viewport'))){
        event.preventDefault();if(!event.repeat)tossAndMove();
      }else if(event.key.toLowerCase()==='r'){
        event.preventDefault();if(!event.repeat){core.swap();render();}
      }else if(/^[1-8]$/.test(event.key)&&s().hand[+event.key-1]){
        event.preventDefault();
        if(!event.repeat){
          const uid=s().hand[+event.key-1];
          root.querySelector('[data-action="card"][data-value="'+uid+'"]:not(:disabled)')?.click();
        }
      }
    }
  });
  root.addEventListener('contextmenu',event=>{
    const card=event.target.closest('[data-action="card"], [data-action="hand-detail"]');
    if(!card||locked())return;
    event.preventDefault();lastHandClick=null;showHandDetail(Number(card.dataset.value),card);
  });
  root.addEventListener('pointerdown',event=>{
    if(!edit||event.button!==0||turnStream)return;const target=event.target.closest('[data-edit-kind]');if(!target)return;
    if(target.closest('svg[data-board-layout]')&&boardHit(event)===null)return;
    event.preventDefault();
    const kind=target.dataset.editKind,id=target.dataset.editId;
    try{if(kind!=='unit')syncDraft();}
    catch(error){message=error.message;render();return;}
    selection=kind+':'+id;drag={kind,id,pointer:event.pointerId,moved:false};
    if(kind==='node'){
      const svg=target.closest('svg[data-board-layout]'),matrix=svg?.getScreenCTM();if(!matrix){drag=null;return;}
      const point=new DOMPoint(event.clientX,event.clientY).matrixTransform(matrix.inverse());
      const anchors=Object.values(nodes).filter(n=>n.id!=='0'&&!n.aliasOf&&!/^[ew]\d+$/.test(n.id));
      let distance=0,scale=1;
      for(const a of anchors)for(const b of anchors){
        const logical=Math.hypot(b.x-a.x,b.y-a.y);
        if(logical>distance){const ap=boardPoint(a.id),bp=boardPoint(b.id);distance=logical;scale=Math.hypot(bp[0]-ap[0],bp[1]-ap[1])/logical;}
      }
      drag.start={point,node:{...nodes[id]},scale};
    }
    root.setPointerCapture(event.pointerId);
  });
  root.addEventListener('pointermove',event=>{
    if(!drag||event.pointerId!==drag.pointer)return;const svg=root.querySelector('svg[data-board-layout]'),matrix=svg?.getScreenCTM();if(!matrix)return;
    const p=new DOMPoint(event.clientX,event.clientY).matrixTransform(matrix.inverse());
    try{
      if(drag.kind==='node'){
        const start=drag.start;
        const x=Math.max(0,Math.min(bounds().x,start.node.x+(p.x-start.point.x)/start.scale));
        const y=Math.max(0,Math.min(bounds().y,start.node.y+(p.y-start.point.y)/start.scale));
        const next={x:Math.round(x*100)/100,y:Math.round(y*100)/100};
        window.YutoBoardLayout.layout({...core.board(),nodes:Object.values(nodes).map(n=>n.id===drag.id?{...n,...next}:n)},[0,0,920,540]);
        storeNode(drag.id,next.x,next.y);Object.assign(nodes[drag.id],next);
      }else{
        const nearest=window.YutoBoardLayout.hit_test(syncBoard(),p.x,540-p.y);
        if(nearest===null||nearest==='END'||(drag.kind!=='unit'&&!portablePosition(nearest,drag.kind)))return;
        if(drag.kind==='unit'){
          const g=s().groups.find(g=>g.ids.includes(+drag.id));
          if(g)warp(g,nearest);
        }else if(drag.kind==='tile'){
          const tiles=core.currentPlan().tiles,tile=tiles.find(t=>t.pos===drag.id);
          if(!tile||tiles.some(t=>t!==tile&&t.pos===nearest))return;
          tile.pos=nearest;drag.id=nearest;selection='tile:'+nearest;storeTiles(tiles);
        }else if(drag.kind==='boss'){
          const enemy=s().guards.find(g=>g.id===drag.id);
          if(enemy.pos===nearest||s().guards.some(b=>b!==enemy&&core.samePos(b.pos,nearest)))return;
          storeEnemyPost(enemy,nearest);enemy.history=[];enemy.pos=nearest;
        }
      }
    }catch(error){message=error.message;return;}
    drag.moved=true;svg.outerHTML=board();
  });
  function endDrag(event){if(!drag||event.pointerId!==drag.pointer)return;if(root.hasPointerCapture(drag.pointer))root.releasePointerCapture(drag.pointer);if(drag.moved){core.log('[편집] '+selection+' 드래그 배치.');core.touched();}drag=null;render();}
  root.addEventListener('pointerup',endDrag);root.addEventListener('pointercancel',endDrag);
  window.YutoBoxing={icons,mount(data){
    window.YutoEditor.validate(data);
    loadLacquerArt().then(()=>{if(D===data)render();});
    clearTimeout(noticeTimer);
    notice=null;developerOpen=false;mapOverview=true;deckReveal=false;playContext='';pane();
    selectedEffect=null;managedItem=0;shopTarget=0;wagerIndex=0;
    if(timer!=null)clearTimeout(timer);cancelAnimationFrame(animationFrame);drawing=false;throwing=null;turnStream=null;activeFx=null;loading=null;splash='title';configDraft=null;configText=null;scoreSnapshot=null;feedbackKey='';D=data;nextPreviewOpen=false;nextPreviewIndex=0;previewChoice=null;inspectedPos=null;boardWide=false;core=window.YutoCore.create(data);boardKind='';syncBoard();edit=false;forced='';hover=null;message='';render();
  }};
})();
