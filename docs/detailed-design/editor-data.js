/* Validate the shared configuration before replacing an active run. */
'use strict';
(() => {
  const anchors=['0','J','G','END'];
  function requireValue(condition,reason){if(!condition)throw new Error(reason);}
  function validate(data){
    requireValue(data?.schemaVersion===8,'1.8 규칙 데이터(schemaVersion 8)가 필요합니다.');
    const coins=new Set(data.sticks.map(coin=>coin.id));
    requireValue(coins.size===data.sticks.length,'중복 코인 ID');
    for(const coin of data.sticks)requireValue(Number.isFinite(coin.pFlat)&&coin.pFlat>=0&&coin.pFlat<=1&&
      (coin.rank===null||Number.isInteger(coin.rank)&&coin.rank>=1&&coin.rank<=6),'잘못된 코인 숫자 또는 앞면 확률');
    for(const deck of data.starterDecks){
      const entries=Object.entries(deck.sticks);
      requireValue(entries.every(([id,count])=>coins.has(id)&&Number.isInteger(count)&&count>=0)&&
        entries.reduce((sum,[,count])=>sum+count,0)===data.rules.deckSize,'시작 덱 코인 유형 또는 개수 오류');
    }
    for(const name of ['board','bigBoard']){
      const board=data[name],ids=new Set(board.nodes.map(node=>node.id));
      requireValue(board.nodes.length===ids.size&&anchors.every(id=>ids.has(id)),name+': 중복 노드 또는 이동 기준점 오류');
      for(const n of board.nodes)requireValue(Number.isFinite(n.x)&&Number.isFinite(n.y)&&(!n.aliasOf||ids.has(n.aliasOf)),name+': 좌표 또는 별칭 오류');
      for(const path of [...Object.values(board.routes),...Object.values(board.drawPaths)]){
        requireValue(path.length>=2&&new Set(path).size===path.length&&path.every(id=>ids.has(id)),name+': 경로 누락 또는 중복');
      }
      for(const path of Object.values(board.routes))requireValue(path.slice(-3).join(',')==='J,G,END',name+': 귀환 → 관문 → 완주 연결 필요');
      requireValue(board.routes.outer[0]==='0',name+': 외곽길은 출발 칸에서 시작해야 합니다.');
      for(const [start,route] of Object.entries(board.branchOnStop))requireValue(board.routes[route]?.[0]===start,name+': 갈림길 연결 오류');
    }
    const tileKinds=new Set(data.specialTiles.map(tile=>tile.id)),units=new Set(data.guardians.map(unit=>unit.id));
    for(const row of data.run.acts.flatMap(act=>act.rounds)){
      const board=data[row.type==='boss'?'bigBoard':'board'];
      const physical=new Map(board.nodes.map(node=>[node.id,node.aliasOf||node.id]));
      const limit=row.turnLimit??data.rules.tossesPerRound,tiles=row.tilePlacements||[];
      requireValue(Number.isInteger(limit)&&limit>=1&&limit<=99,row.id+': 턴 제한은 1~99');
      requireValue(Number.isInteger(row.tileCount)&&tiles.length<=row.tileCount&&row.tileCount<=physical.size-5,row.id+': 특수칸 수 오류');
      requireValue(tiles.every(t=>physical.has(t.pos)&&!anchors.includes(t.pos)&&tileKinds.has(t.type))&&
        new Set(tiles.map(t=>t.pos)).size===tiles.length,row.id+': 특수칸 위치 또는 종류 오류');
      const occupants=[...row.bosses,...(row.monsters||[])];
      requireValue(occupants.every(u=>physical.has(u.post)&&!['0','J','END'].includes(u.post)&&units.has(u.id))&&
        new Set(occupants.map(u=>physical.get(u.post))).size===occupants.length,row.id+': 몬스터·보스 배치 오류');
      requireValue(row.extraBossPosts.every(id=>physical.has(id)),row.id+': 추가 보스 위치 오류');
    }
    const sprites=data.presentation.sprites;
    requireValue(sprites.cell===48&&Object.values(sprites.objects).every(object=>
      /^assets\/sprites\/[A-Za-z][A-Za-z0-9]*\.png$/.test(object.file)&&Object.values(object.clips).every(c=>
        Number.isInteger(c.row)&&c.row>=0&&Number.isInteger(c.frames)&&c.frames>=1)), '스프라이트 규격 오류');
    return data;
  }
  function editBoard(data,action,first,second){
    const board=structuredClone(data),byId=new Map(board.nodes.map(n=>[n.id,n]));
    requireValue(byId.has(first)&&(action==='remove'||byId.has(second)),'보드에 없는 칸입니다.');
    const paths=[...Object.values(board.routes),...Object.values(board.drawPaths)];
    if(action==='remove'){
      const protectedIds=[...anchors,'C',...Object.keys(board.branchOnStop),...Object.values(board.drawPaths).map(path=>path.at(-1))];
      requireValue(!protectedIds.includes(first)&&!byId.get(first).aliasOf&&!board.nodes.some(n=>n.aliasOf===first),'출발·완주·갈림길·별칭 칸은 보호됩니다.');
      for(const path of paths){const index=path.indexOf(first);if(index>=0)path.splice(index,1);}
      board.nodes=board.nodes.filter(n=>n.id!==first);
    }else{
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
