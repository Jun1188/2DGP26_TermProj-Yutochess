/* Validate the shared configuration before replacing an active run. */
'use strict';
(() => {
  const anchors=['0','J','G','END'];
  const finishEdges=[['J','G'],['G','END']];
  const motionKeys=['stepMs','tossMs','scoreMs','strikeMs','resultMs'];
  const requiredSprites=['coin','joker','pawn','deck','node','felt','impact','score','tile'];
  function requireValue(condition,reason){if(!condition)throw new Error(reason);}
  function validate(data){
    requireValue(data?.schemaVersion===8,'1.8 규칙 데이터(schemaVersion 8)가 필요합니다.');
    const int=(value,min,max)=>Number.isInteger(value)&&value>=min&&value<=max;
    const selection=data.run.roundSelection;
    if(selection!==undefined){
      requireValue(selection&&int(selection.initialRerolls,0,99)&&int(selection.refillCost,1,1000)&&
        Array.isArray(selection.conditions)&&selection.conditions.length>=2&&selection.conditions.length<=12&&
        new Set(selection.conditions.map(c=>c.id)).size===selection.conditions.length&&selection.conditions.every(c=>
          typeof c.id==='string'&&c.id&&typeof c.name==='string'&&c.name&&
          [c.targetX,c.rewardX].every(value=>Number.isFinite(value)&&value>=.25&&value<=4))&&
        selection.conditions[0].targetX===1&&selection.conditions[0].rewardX===1,'라운드 선택 조건 값 오류');
    }
    const director=data.gameMaster.director;
    if(director!==undefined)requireValue(director&&int(director.budget,1,50)&&
      int(director.firstTurn,1,100)&&int(director.tutorialFirstTurn,1,100)&&int(director.heal,1,500)&&
      int(director.iterations,16,160)&&int(director.horizon,1,5)&&Array.isArray(director.beats)&&
      director.beats.length>=1&&director.beats.length<=12&&director.beats.every(beat=>
        int(beat.maxSpend,0,director.budget)&&['tempo','support','pressure'].includes(beat.tone)&&typeof beat.line==='string'&&beat.line),
      '게임마스터 개입 값 오류');
    const coins=new Set(data.sticks.map(coin=>coin.id));
    requireValue(coins.size===data.sticks.length,'중복 코인 ID');
    for(const coin of data.sticks)requireValue(Number.isFinite(coin.pFlat??0.5)&&(coin.pFlat??0.5)>=0&&(coin.pFlat??0.5)<=1&&
      (coin.rank===null||Number.isInteger(coin.rank)&&coin.rank>=1&&coin.rank<=6),'잘못된 코인 숫자 또는 앞면 확률');
    requireValue(data.starterDecks.length>0,'시작 덱이 하나 이상 필요합니다.');
    for(const deck of data.starterDecks){
      const entries=Object.entries(deck.sticks);
      requireValue(entries.every(([id,count])=>coins.has(id)&&Number.isInteger(count)&&count>=0)&&
        entries.reduce((sum,[,count])=>sum+count,0)===data.rules.deckSize,'시작 덱 코인 유형 또는 개수 오류');
    }
    if(data.difficulty!==undefined){
      const diff=data.difficulty;
      requireValue(diff&&typeof diff==='object'&&['enemyHpScale','enemyAttackScale','targetScale','rewardScale'].every(k=>
        !Object.hasOwn(diff,k)||(Number.isFinite(diff[k])&&diff[k]>=0.5&&diff[k]<=3.0)),'전역 난이도 배율 값 오류(0.5~3.0)');
    }
    const boardEntries=[['board',data.board],['bigBoard',data.bigBoard],...(data.gridBoard?[['gridBoard',data.gridBoard]]:[])];
    if(data.boardVariants!==undefined){
      requireValue(data.boardVariants&&typeof data.boardVariants==='object'&&!Array.isArray(data.boardVariants),'boardVariants 구조 오류');
      for(const [k,v] of Object.entries(data.boardVariants))boardEntries.push(['boardVariants.'+k,v]);
    }
    for(const [name,board] of boardEntries){
      const ids=new Set(board.nodes.map(node=>node.id));
      requireValue(board.nodes.length===ids.size&&anchors.every(id=>ids.has(id)),name+': 중복 노드 또는 이동 기준점 오류');
      for(const n of board.nodes)requireValue(Number.isFinite(n.x)&&n.x>=0&&Number.isFinite(n.y)&&n.y>=0&&
        (!Object.hasOwn(n,'aliasOf')||ids.has(n.aliasOf)),name+': 좌표 또는 별칭 오류');
      requireValue(['x','y'].every(key=>board.nodes.some(node=>node[key]>0)),name+': 보드의 가로·세로 범위는 양수여야 합니다.');
      for(const path of [...Object.values(board.routes),...Object.values(board.drawPaths)]){
        requireValue(path.length>=2&&new Set(path).size===path.length&&path.every(id=>ids.has(id)),name+': 경로 누락 또는 중복');
      }
      for(const path of Object.values(board.routes))requireValue(path.slice(-3).join(',')==='J,G,END',name+': 귀환 → 관문 → 완주 연결 필요');
      requireValue(board.routes.outer[0]==='0',name+': 외곽길은 출발 칸에서 시작해야 합니다.');
      for(const [start,route] of Object.entries(board.branchOnStop))requireValue(board.routes[route]?.[0]===start,name+': 갈림길 연결 오류');
    }
    if(Object.hasOwn(data.boxing,'moveRange')){
      const mr=data.boxing.moveRange;
      requireValue(mr&&Number.isInteger(mr.default)&&Number.isInteger(mr.max)&&mr.default>=1&&mr.default<=mr.max,'이동 상한 설정 오류');
    }
    const tileKinds=new Set(data.specialTiles.map(tile=>tile.id)),units=new Set(data.guardians.map(unit=>unit.id));
    const fields=new Set(data.roundTraits.map(trait=>trait.id));
    const bossKinds=new Set(data.guardians.filter(unit=>unit.kind==='boss').map(unit=>unit.id));
    for(const row of data.run.acts.flatMap(act=>act.rounds)){
      const grid=Boolean(data.gridBoard&&row.boardType==='grid');
      const variant=row.boardVariant&&data.boardVariants?.[row.boardVariant];
      const board=grid?data.gridBoard:(variant||data[row.type==='boss'?'bigBoard':'board']);
      const physical=new Map(board.nodes.map(node=>[node.id,node.aliasOf||node.id]));
      const walls=Object.hasOwn(row,'obstacles')?row.obstacles:[];
      requireValue(Array.isArray(walls)&&new Set(walls).size===walls.length&&walls.every(pos=>physical.has(pos)&&physical.get(pos)===pos&&!anchors.includes(pos)),row.id+': 장애물 위치 오류');
      const wallSet=new Set(walls);
      if(Object.hasOwn(row,'lossNodes')){
        requireValue(Array.isArray(row.lossNodes)&&new Set(row.lossNodes).size===row.lossNodes.length&&row.lossNodes.every(pos=>physical.has(pos)&&physical.get(pos)===pos&&!anchors.includes(pos)&&!wallSet.has(pos)),row.id+': 손실 칸 위치 오류');
      }
      const limit=Object.hasOwn(row,'turnLimit')?row.turnLimit:data.rules.tossesPerRound,tiles=Object.hasOwn(row,'tilePlacements')?row.tilePlacements:[];
      requireValue(Number.isInteger(limit)&&limit>=1&&limit<=99,row.id+': 턴 제한은 1~99');
      for(const [key,ids] of [['tileKinds',tileKinds],['fieldTraits',fields],['extraBossKinds',bossKinds]]){
        requireValue(Array.isArray(row[key])&&row[key].length&&row[key].every(id=>ids.has(id)),
          row.id+': '+key+' 목록이 비었거나 ID가 올바르지 않습니다.');
      }
      requireValue(Array.isArray(tiles)&&tiles.every(t=>physical.has(t.pos)&&physical.get(t.pos)===t.pos&&!anchors.includes(t.pos)&&!wallSet.has(t.pos)&&tileKinds.has(t.type))&&
        new Set(tiles.map(t=>t.pos)).size===tiles.length,row.id+': 특수칸 위치 또는 종류 오류');
      const pinned=new Set(tiles.map(t=>t.pos));
      const available=board.nodes.filter(n=>!anchors.includes(n.id)&&!wallSet.has(n.id)&&(grid||n.id!=='C'||pinned.has('C'))&&!n.aliasOf).length;
      requireValue(Number.isInteger(row.tileCount)&&tiles.length<=row.tileCount&&row.tileCount<=available,row.id+': 특수칸 수 오류');
      const occupants=[...row.bosses,...(row.monsters||[])];
      requireValue(occupants.every(u=>physical.has(u.post)&&!['0','J','END'].includes(u.post)&&!wallSet.has(u.post)&&units.has(u.id))&&
        new Set(occupants.map(u=>physical.get(u.post))).size===occupants.length,row.id+': 몬스터·보스 배치 오류');
      requireValue(Array.isArray(row.extraBossPosts)&&row.extraBossPosts.every(id=>physical.has(id)&&physical.get(id)===id&&!['0','J','END'].includes(id)&&!wallSet.has(id))&&
        new Set(row.extraBossPosts).size===row.extraBossPosts.length,row.id+': 추가 보스 위치 오류');
    }
    const {sprites,motion,alerts}=data.presentation;
    requireValue(sprites.cell===48&&[...requiredSprites,...tileKinds,...units].every(key=>Object.hasOwn(sprites.objects,key)),
      '필수 스프라이트 또는 48px 셀 규격 오류');
    for(const [key,sheet] of Object.entries(sprites.objects)){
      const clips=Object.values(sheet.clips);
      requireValue(typeof sheet.file==='string'&&/^assets\/(?:(?:pixel|lacquer)\/)?sprites\/[A-Za-z][A-Za-z0-9]*\.png$/.test(sheet.file)&&clips.length,
        '스프라이트 파일 경로 또는 클립 오류: '+key);
      requireValue(clips.every(clip=>Number.isInteger(clip.row)&&clip.row>=0&&Number.isInteger(clip.frames)&&clip.frames>=1),
        '스프라이트 행 또는 프레임 수 오류: '+key);
      requireValue(clips.map(clip=>clip.row).sort((a,b)=>a-b).every((row,i)=>row===i),
        '스프라이트 행은 0부터 연속되어야 합니다: '+key);
    }
    for(const key of motionKeys)requireValue(Number.isFinite(motion[key])&&motion[key]>0,'애니메이션 시간은 양수여야 합니다: '+key);
    for(const [key,min,max] of [['drawMs',60,1500],['drawStaggerMs',0,300],['drawArcPx',0,120],['drawAngleDeg',-90,90]]){
      if(Object.hasOwn(motion,key))requireValue(Number.isFinite(motion[key])&&motion[key]>=min&&motion[key]<=max,'드로우 연출 수치 범위 오류('+min+'~'+max+'): '+key);
    }
    for(const coin of data.sticks)if(Object.hasOwn(coin,'sprite')){
      requireValue(typeof coin.sprite==='string'&&Object.hasOwn(sprites.objects,coin.sprite),'윷 스프라이트 참조 오류: '+coin.id);
    }
    if(alerts!==undefined)requireValue(alerts&&['lowHpRatio','lowScoreRatio'].every(key=>Number.isFinite(alerts[key])&&alerts[key]>0&&alerts[key]<1)&&
      Number.isInteger(alerts.lateTosses)&&alerts.lateTosses>0&&Number.isFinite(alerts.luckyFactor)&&alerts.luckyFactor>=1&&
      ['telegraphMs','scoreRevealMs',...(Object.hasOwn(alerts,'masterMs')?['masterMs']:[])].every(key=>Number.isFinite(alerts[key])&&alerts[key]>0),'경고·배율 연출 기준 오류');
    return data;
  }
  function editBoard(data,action,first,second){
    requireValue(action==='add'||action==='remove','지원하지 않는 보드 편집');
    const board=structuredClone(data),byId=new Map(board.nodes.map(n=>[n.id,n]));
    requireValue(byId.has(first)&&(action==='remove'||byId.has(second)),'보드에 없는 칸입니다.');
    const paths=[...Object.values(board.routes),...Object.values(board.drawPaths)];
    if(action==='remove'){
      const protectedIds=[...anchors,'C',...Object.keys(board.branchOnStop),...Object.values(board.drawPaths).map(path=>path.at(-1))];
      requireValue(!protectedIds.includes(first)&&!byId.get(first).aliasOf&&!board.nodes.some(n=>n.aliasOf===first),'출발·완주·갈림길·별칭 칸은 보호됩니다.');
      for(const path of paths){const index=path.indexOf(first);if(index>=0)path.splice(index,1);}
      board.nodes=board.nodes.filter(n=>n.id!==first);
    }else{
      requireValue(!finishEdges.some(edge=>edge.includes(first)&&edge.includes(second)&&first!==second),
        '귀환–관문–완주 구간에는 칸을 추가할 수 없습니다.');
      let i=1;
      while(byId.has('edit'+i))i++;
      const id='edit'+i,matches=[];
      for(const path of paths){
        const edge=path.findIndex((a,index)=>a===first&&path[index+1]===second||a===second&&path[index+1]===first);
        if(edge>=0)matches.push([path,edge+1]);
      }
      requireValue(matches.length,'서로 연결된 두 칸을 선택하세요.');
      for(const [path,index] of matches)path.splice(index,0,id);
      const a=byId.get(first),b=byId.get(second);
      board.nodes.push({id,x:(a.x+b.x)/2,y:(a.y+b.y)/2});
    }
    return board;
  }
  window.YutoEditor={validate,editBoard};
})();
