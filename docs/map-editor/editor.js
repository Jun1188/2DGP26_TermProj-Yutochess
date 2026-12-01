(() => {
  'use strict';

  const SIZE = 6;
  const OUTER_RING = [
    [5, 5], [5, 4], [5, 3], [5, 2], [5, 1],
    [5, 0], [4, 0], [3, 0], [2, 0], [1, 0],
    [0, 0], [0, 1], [0, 2], [0, 3], [0, 4],
    [0, 5], [1, 5], [2, 5], [3, 5], [4, 5],
  ];
  const CORNERS = new Set(['5,5', '5,0', '0,0', '0,5']);

  const SPECIAL_LABELS = {
    treasure: '보물',
    fortune: '축복',
    well: '샘',
    tax: '통행세',
    trap: '함정',
    haste: '질주',
    thorns: '가시',
  };
  const ENEMY_LABELS = {
    scout: '정찰',
    elite: '정예',
    trailScout: '정예',
    goblin: '도깨비',
    tiger: '호랑이',
    reaper: '저승사자',
    shortcutKeeper: '지름길',
    finishKeeper: '완주',
  };

  const state = {
    id: '1-2',
    name: '정예 길목',
    size: SIZE,
    start: [5, 5],
    paths: 'yut',
    // Map keyed by "col,row" | "C" | "G" -> { kind, special?, enemy? }
    cells: new Map(),
    tool: 'wall',
    painting: false,
    showPaths: true,
    showCoords: true,
  };

  const els = {
    mapId: document.getElementById('map-id'),
    mapName: document.getElementById('map-name'),
    pillStart: document.getElementById('pill-start'),
    palette: document.getElementById('palette'),
    suboptions: document.getElementById('suboptions'),
    optSpecial: document.getElementById('opt-special'),
    optEnemy: document.getElementById('opt-enemy'),
    optBoss: document.getElementById('opt-boss'),
    optGatekeeper: document.getElementById('opt-gatekeeper'),
    btnClearStart: document.getElementById('btn-clear-start'),
    chkPaths: document.getElementById('chk-paths'),
    chkCoords: document.getElementById('chk-coords'),
    gridWrap: document.getElementById('grid-wrap'),
    grid: document.getElementById('grid-6x6'),
    overlay: document.getElementById('path-overlay'),
    nodeC: document.getElementById('node-C'),
    nodeG: document.getElementById('node-G'),
    stats: document.getElementById('board-stats'),
    validation: document.getElementById('validation-list'),
    tomlOutput: document.getElementById('toml-output'),
    tomlStatus: document.getElementById('toml-status'),
    btnPresetDefault: document.getElementById('btn-preset-default'),
    btnPresetSample: document.getElementById('btn-preset-sample'),
    btnDownload: document.getElementById('btn-download'),
    btnCopy: document.getElementById('btn-copy'),
    btnApplyToml: document.getElementById('btn-apply-toml'),
    fileImport: document.getElementById('file-import'),
  };

  function posKey(col, row) {
    return `${col},${row}`;
  }

  function findOuterIndex(pos) {
    if (!pos) return -1;
    return OUTER_RING.findIndex(([x, y]) => x === pos[0] && y === pos[1]);
  }

  function buildSkeleton(start) {
    const startIdx = findOuterIndex(start);
    const effectiveStart = startIdx >= 0 ? start : [5, 5];
    const k = startIdx >= 0 ? startIdx : 0;
    const ring = OUTER_RING.slice(k).concat(OUTER_RING.slice(0, k));

    const posToId = new Map();
    const idToCoord = new Map();
    ring.forEach(([x, y], i) => {
      const id = String(i);
      posToId.set(posKey(x, y), id);
      idToCoord.set(id, [x, y]);
    });

    let aStartCoord, aEndCoord, bStartCoord, bEndCoord;
    let aStartId, aEndId, bStartId, bEndId;
    if (k === 0 || k === 5 || k === 10 || k === 15) {
      aStartCoord = ring[5];
      aEndCoord = ring[15];
      bStartCoord = ring[10];
      bEndCoord = ring[0];
      aStartId = '5';
      aEndId = '15';
      bStartId = '10';
      bEndId = 'J';
    } else {
      aStartCoord = [5, 0];
      aEndCoord = [0, 5];
      bStartCoord = [0, 0];
      bEndCoord = [5, 5];
      aStartId = posToId.get(posKey(5, 0));
      aEndId = posToId.get(posKey(0, 5));
      bStartId = posToId.get(posKey(0, 0));
      bEndId = posToId.get(posKey(5, 5));
      if (aEndId === '0') aEndId = 'J';
      if (bEndId === '0') bEndId = 'J';
    }

    const dxA = aEndCoord[0] > aStartCoord[0] ? 1 : -1;
    const dyA = aEndCoord[1] > aStartCoord[1] ? 1 : -1;
    const dxB = bEndCoord[0] > bStartCoord[0] ? 1 : -1;
    const dyB = bEndCoord[1] > bStartCoord[1] ? 1 : -1;

    for (let step = 1; step <= 4; step++) {
      const ax = aStartCoord[0] + step * dxA;
      const ay = aStartCoord[1] + step * dyA;
      posToId.set(posKey(ax, ay), `a${step}`);
      idToCoord.set(`a${step}`, [ax, ay]);

      const bx = bStartCoord[0] + step * dxB;
      const by = bStartCoord[1] + step * dyB;
      posToId.set(posKey(bx, by), `b${step}`);
      idToCoord.set(`b${step}`, [bx, by]);
    }

    idToCoord.set('C', [2.5, 2.5]);
    idToCoord.set('J', effectiveStart);

    const outerTail = (endId) => {
      if (endId === 'J') return ['J', 'G', 'END'];
      const out = [];
      for (let i = Number(endId); i < 20; i++) out.push(String(i));
      out.push('J', 'G', 'END');
      return out;
    };

    const outerDraw = Array.from({ length: 20 }, (_, i) => String(i)).concat(['J']);
    const diagADraw = [aStartId, 'a1', 'a2', 'C', 'a3', 'a4', aEndId];
    const diagBDraw = [bStartId, 'b1', 'b2', 'C', 'b3', 'b4', bEndId];

    const routes = {
      outer: outerDraw.concat(['G', 'END']),
      diagA: [aStartId, 'a1', 'a2', 'C', 'a3', 'a4'].concat(outerTail(aEndId)),
      diagB: [bStartId, 'b1', 'b2', 'C', 'b3', 'b4'].concat(outerTail(bEndId)),
      center: ['C', 'b3', 'b4'].concat(outerTail(bEndId)),
    };

    return {
      posToId,
      idToCoord,
      drawPaths: { outer: outerDraw, diagA: diagADraw, diagB: diagBDraw },
      routes,
    };
  }

  function getObstacles(skeleton) {
    const walls = new Set();
    for (const [key, cell] of state.cells.entries()) {
      if (cell.kind !== 'wall') continue;
      if (key === 'C' || key === 'G') {
        walls.add(key);
      } else {
        const nid = skeleton.posToId.get(key);
        if (nid) walls.add(nid);
      }
    }
    return walls;
  }

  function buildPlayerEdges(skeleton, walls) {
    const edges = new Map();
    const ensure = (id) => {
      if (!edges.has(id)) edges.set(id, []);
    };
    for (const route of Object.values(skeleton.routes)) {
      for (const n of route) ensure(n);
      for (let i = 0; i < route.length - 1; i++) {
        const a = route[i];
        const b = route[i + 1];
        if (a === 'END' || b === 'END' || a === b || walls.has(a) || walls.has(b)) continue;
        if (!edges.get(a).includes(b)) edges.get(a).push(b);
        if (!edges.get(b).includes(a)) edges.get(b).push(a);
      }
    }
    for (const nbr of (edges.get('0') || []).slice()) {
      const list = edges.get(nbr);
      const idx = list.indexOf('0');
      if (idx >= 0) list.splice(idx, 1);
    }
    edges.set('J', !walls.has('J') && !walls.has('G') ? ['G'] : []);
    return edges;
  }

  function analyzeReachability(skeleton, walls) {
    const edges = buildPlayerEdges(skeleton, walls);
    const seen = new Set(['0']);
    const queue = [['0', 0]];
    let minSteps = -1;
    while (queue.length) {
      const [cur, dist] = queue.shift();
      if (cur === 'G' && minSteps < 0) minSteps = dist;
      for (const nxt of edges.get(cur) || []) {
        if (!seen.has(nxt)) {
          seen.add(nxt);
          queue.push([nxt, dist + 1]);
        }
      }
    }
    const pathNodes = Array.from(skeleton.idToCoord.keys()).filter((id) => id !== 'J' && !walls.has(id));
    if (!walls.has('G')) pathNodes.push('G');
    const unreachable = pathNodes.filter((id) => !seen.has(id));
    return { minSteps, unreachable };
  }

  const UNIT_KINDS = new Set(['enemy', 'boss', 'gatekeeper']);

  function validateMap(skeleton) {
    const messages = [];
    const walls = getObstacles(skeleton);

    const trimmedId = state.id.trim();
    if (!trimmedId) {
      messages.push({ level: 'error', text: '라운드 ID가 비어 있습니다. (예: 1-2, 2-3)' });
    } else if (!/^[A-Za-z0-9_-]+$/.test(trimmedId)) {
      messages.push({ level: 'error', text: '라운드 ID에는 영문, 숫자, -, _만 사용할 수 있습니다.' });
    }

    let startValid = true;
    if (!state.start) {
      startValid = false;
      messages.push({ level: 'error', text: '출발/완주 칸(start)이 지정되지 않았습니다. 바깥 테두리에 출발 칸을 지정하세요.' });
    } else if (findOuterIndex(state.start) < 0) {
      startValid = false;
      messages.push({ level: 'error', text: `출발 칸 [${state.start[0]}, ${state.start[1]}]은 6×6 바깥 테두리에 있어야 합니다.` });
    } else {
      const sKey = posKey(state.start[0], state.start[1]);
      const startCell = state.cells.get(sKey);
      if (startCell?.kind === 'wall') {
        startValid = false;
        messages.push({ level: 'error', text: '출발/완주 칸에 벽이 놓여 있습니다. 벽을 제거하세요.' });
      } else if (startCell && UNIT_KINDS.has(startCell.kind)) {
        messages.push({ level: 'error', text: '출발/귀환 칸(0·J)에는 적·보스·수문장을 둘 수 없습니다.' });
      }
    }

    if (UNIT_KINDS.has(state.cells.get('J')?.kind)) {
      messages.push({ level: 'error', text: '귀환 칸(J)에는 적·보스·수문장을 둘 수 없습니다.' });
    }
    if (UNIT_KINDS.has(state.cells.get('G')?.kind)) {
      messages.push({ level: 'error', text: '관문 칸(G)에는 적·보스·수문장을 둘 수 없습니다.' });
    }

    let minSteps = -1;
    if (startValid) {
      if (walls.has('G')) {
        messages.push({ level: 'error', text: '관문 칸(G)에 벽을 둘 수 없습니다.' });
      } else {
        const reach = analyzeReachability(skeleton, walls);
        minSteps = reach.minSteps;
        if (minSteps < 0) {
          messages.push({ level: 'error', text: '벽이 모든 경로를 막아 출발에서 완주까지 도달할 수 없습니다.' });
        } else if (reach.unreachable.length > 0) {
          messages.push({
            level: 'error',
            text: `벽으로 인해 출발에서 도달할 수 없는 고립 칸이 있습니다: ${reach.unreachable.join(', ')}`,
          });
        }
      }
    }

    let offPathEntities = 0;
    for (const [key, cell] of state.cells.entries()) {
      if (key === 'C' || key === 'J' || key === 'G' || cell.kind === 'wall' || cell.kind === 'path') continue;
      if (!skeleton.posToId.has(key)) offPathEntities++;
    }
    if (offPathEntities > 0) {
      messages.push({
        level: 'warn',
        text: `정석 윷판 경로 밖 내부 칸에 배치된 요소가 ${offPathEntities}개 있습니다. 플레이 시 말이 지나가지 않습니다.`,
      });
    }

    const outerBlocked = Array.from({ length: 20 }, (_, i) => String(i)).some((id) => walls.has(id));
    if (startValid && minSteps > 0 && outerBlocked) {
      messages.push({
        level: 'info',
        text: '바깥길 일부가 벽으로 막혀 대각선 지름길 경유가 필요한 맵입니다. (정상 플레이 가능)',
      });
    }

    if (!messages.some((m) => m.level === 'error')) {
      messages.unshift({
        level: 'ok',
        text: `유효한 6×6 윷판입니다. 출발→관문 최단 ${minSteps}칸 (저장 가능)`,
      });
    }
    return { messages, minSteps, walls };
  }

  function escapeTomlString(str) {
    return String(str).replace(/\\/g, '\\\\').replace(/"/g, '\\"');
  }

  function serializeToml() {
    const lines = [
      `# 윷토체스 6×6 맵 (${state.id.trim() || 'custom'})`,
      `id = "${escapeTomlString(state.id.trim() || 'custom')}"`,
      `name = "${escapeTomlString(state.name.trim() || '사용자 맵')}"`,
      `size = ${SIZE}`,
    ];
    if (state.start) {
      lines.push(`start = [${state.start[0]}, ${state.start[1]}]`);
    }
    lines.push(`paths = "yut"`);

    const orderedKeys = [];
    for (let row = 0; row < SIZE; row++) {
      for (let col = 0; col < SIZE; col++) {
        const k = posKey(col, row);
        if (state.cells.has(k)) orderedKeys.push(k);
      }
    }
    if (state.cells.has('C')) orderedKeys.push('C');
    if (state.cells.has('J')) orderedKeys.push('J');
    if (state.cells.has('G')) orderedKeys.push('G');

    for (const key of orderedKeys) {
      const cell = state.cells.get(key);
      if (!cell || cell.kind === 'path') continue;
      lines.push('');
      lines.push('[[cell]]');
      if (key === 'C' || key === 'J' || key === 'G') {
        lines.push(`pos = "${key}"`);
      } else {
        const [col, row] = key.split(',').map(Number);
        lines.push(`pos = [${col}, ${row}]`);
      }
      lines.push(`kind = "${escapeTomlString(cell.kind)}"`);
      if (cell.kind === 'special' && cell.special) {
        lines.push(`special = "${escapeTomlString(cell.special)}"`);
      }
      if ((cell.kind === 'enemy' || cell.kind === 'boss' || cell.kind === 'gatekeeper') && cell.enemy) {
        lines.push(`enemy = "${escapeTomlString(cell.enemy)}"`);
      }
    }
    return lines.join('\n') + '\n';
  }

  function stripComment(line) {
    let inQuotes = false;
    let escaped = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (escaped) {
        escaped = false;
        continue;
      }
      if (ch === '\\' && inQuotes) {
        escaped = true;
        continue;
      }
      if (ch === '"') {
        inQuotes = !inQuotes;
      } else if (ch === '#' && !inQuotes) {
        return line.slice(0, i);
      }
    }
    return line;
  }

  function parseTomlValue(raw) {
    const v = raw.trim();
    if (v.startsWith('"') && v.endsWith('"')) {
      return v.slice(1, -1).replace(/\\"/g, '"').replace(/\\\\/g, '\\');
    }
    if (v.startsWith('[') && v.endsWith(']')) {
      const inner = v.slice(1, -1).trim();
      if (!inner) return [];
      return inner.split(',').map((part) => Number(part.trim()));
    }
    if (/^-?\d+(\.\d+)?$/.test(v)) {
      return Number(v);
    }
    return v;
  }

  function importTomlText(text) {
    const clean = text.replace(/^\uFEFF/, '');
    const header = { id: 'custom', name: '불러온 맵', size: SIZE, start: null, paths: 'yut' };
    const cellList = [];
    let current = null;

    for (const rawLine of clean.split(/\r?\n/)) {
      const line = stripComment(rawLine).trim();
      if (!line) continue;
      if (line === '[[cell]]') {
        current = {};
        cellList.push(current);
        continue;
      }
      const eq = line.indexOf('=');
      if (eq < 0) continue;
      const key = line.slice(0, eq).trim();
      const val = parseTomlValue(line.slice(eq + 1));
      if (current) {
        current[key] = val;
      } else {
        header[key] = val;
      }
    }

    if (header.size !== undefined && header.size !== SIZE) {
      throw new Error(`맵 크기는 6만 지원합니다 (입력값: ${header.size})`);
    }
    state.id = String(header.id ?? 'custom');
    state.name = String(header.name ?? '불러온 맵');
    state.paths = String(header.paths ?? 'yut');
    state.start = Array.isArray(header.start) && header.start.length === 2
      && header.start.every((n) => Number.isInteger(n) && n >= 0 && n < SIZE)
      ? [header.start[0], header.start[1]]
      : null;

    const nextCells = new Map();
    for (const item of cellList) {
      if (item.pos === undefined || !item.kind) continue;
      let k = null;
      if (item.pos === 'C' || (Array.isArray(item.pos) && item.pos[0] === 2.5 && item.pos[1] === 2.5)) {
        k = 'C';
      } else if (item.pos === 'J') {
        k = 'J';
      } else if (item.pos === 'G') {
        k = 'G';
      } else if (Array.isArray(item.pos) && item.pos.length === 2) {
        const [col, row] = item.pos;
        if (Number.isInteger(col) && Number.isInteger(row) && col >= 0 && col < SIZE && row >= 0 && row < SIZE) {
          k = posKey(col, row);
        }
      }
      if (!k || item.kind === 'path') continue;
      const entry = { kind: String(item.kind) };
      if (item.special) entry.special = String(item.special);
      if (item.enemy) entry.enemy = String(item.enemy);
      nextCells.set(k, entry);
    }
    state.cells = nextCells;
    els.mapId.value = state.id;
    els.mapName.value = state.name;
    render();
  }

  function applyBrush(key, erase = false) {
    if (erase || state.tool === 'path') {
      state.cells.delete(key);
      render();
      return;
    }
    if (state.tool === 'start') {
      if (key === 'C' || key === 'G') return;
      const [col, row] = key.split(',').map(Number);
      state.start = [col, row];
      if (state.cells.get(key)?.kind === 'wall') {
        state.cells.delete(key);
      }
      render();
      return;
    }
    if (state.tool === 'wall') {
      if (key === 'G') return;
      if (state.start && key === posKey(state.start[0], state.start[1])) return;
      state.cells.set(key, { kind: 'wall' });
      render();
      return;
    }
    if (state.tool === 'special') {
      if (key === 'G') return;
      if (state.start && key === posKey(state.start[0], state.start[1])) return;
      state.cells.set(key, { kind: 'special', special: els.optSpecial.value });
      render();
      return;
    }
    if (state.tool === 'enemy') {
      if (key === 'G') return;
      if (state.start && key === posKey(state.start[0], state.start[1])) return;
      state.cells.set(key, { kind: 'enemy', enemy: els.optEnemy.value });
      render();
      return;
    }
    if (state.tool === 'boss') {
      if (key === 'G') return;
      if (state.start && key === posKey(state.start[0], state.start[1])) return;
      state.cells.set(key, { kind: 'boss', enemy: els.optBoss.value });
      render();
      return;
    }
    if (state.tool === 'gatekeeper') {
      if (key === 'G') return;
      if (state.start && key === posKey(state.start[0], state.start[1])) return;
      state.cells.set(key, { kind: 'gatekeeper', enemy: els.optGatekeeper.value });
      render();
    }
  }

  function cellSummary(cell) {
    if (!cell) return { badge: '', sub: '' };
    if (cell.kind === 'wall') return { badge: '벽', sub: '이동 불가' };
    if (cell.kind === 'special') {
      return { badge: '★특수', sub: SPECIAL_LABELS[cell.special] || cell.special || '축복' };
    }
    if (cell.kind === 'enemy') {
      return { badge: '적', sub: ENEMY_LABELS[cell.enemy] || cell.enemy || '정찰' };
    }
    if (cell.kind === 'boss') {
      return { badge: '보스', sub: ENEMY_LABELS[cell.enemy] || cell.enemy || '보스' };
    }
    if (cell.kind === 'gatekeeper') {
      return { badge: '수문장', sub: ENEMY_LABELS[cell.enemy] || cell.enemy || '수문장' };
    }
    return { badge: '', sub: '' };
  }

  function renderOverlay(skeleton, walls) {
    const svg = els.overlay;
    svg.innerHTML = '';
    if (!state.showPaths) return;

    const toPx = ([col, row]) => [(col + 0.5) * 100, (row + 0.5) * 100];
    const drawRoute = (ids, color, width) => {
      for (let i = 0; i < ids.length - 1; i++) {
        const a = ids[i];
        const b = ids[i + 1];
        const ca = skeleton.idToCoord.get(a);
        const cb = skeleton.idToCoord.get(b);
        if (!ca || !cb) continue;
        const [x1, y1] = toPx(ca);
        const [x2, y2] = toPx(cb);
        const blocked = walls.has(a) || walls.has(b);
        const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        line.setAttribute('x1', String(x1));
        line.setAttribute('y1', String(y1));
        line.setAttribute('x2', String(x2));
        line.setAttribute('y2', String(y2));
        line.setAttribute('stroke-linecap', 'round');
        if (blocked) {
          line.setAttribute('stroke', '#cf564c');
          line.setAttribute('stroke-width', '5');
          line.setAttribute('stroke-dasharray', '10 10');
          line.setAttribute('opacity', '0.65');
        } else {
          line.setAttribute('stroke', color);
          line.setAttribute('stroke-width', String(width));
          line.setAttribute('opacity', '0.78');
        }
        svg.appendChild(line);
      }
    };

    drawRoute(skeleton.drawPaths.diagA, '#8eb0e6', 9);
    drawRoute(skeleton.drawPaths.diagB, '#8eb0e6', 9);
    drawRoute(skeleton.drawPaths.outer, '#bcd0ba', 12);
  }

  function renderVirtualNode(el, key, defaultTag) {
    const cell = state.cells.get(key);
    el.classList.remove('kind-wall', 'kind-special', 'kind-enemy', 'kind-boss', 'kind-gatekeeper');
    const tagEl = el.querySelector('.v-tag');
    if (cell && cell.kind !== 'path') {
      el.classList.add(`kind-${cell.kind}`);
      const info = cellSummary(cell);
      tagEl.textContent = info.sub ? `${info.badge}·${info.sub}` : info.badge;
    } else {
      tagEl.textContent = defaultTag;
    }
  }

  function render() {
    const skeleton = buildSkeleton(state.start);
    const { messages, walls } = validateMap(skeleton);

    els.pillStart.textContent = state.start
      ? `출발 [${state.start[0]}, ${state.start[1]}]`
      : '출발 미지정';
    els.gridWrap.classList.toggle('hide-coords', !state.showCoords);

    const startKey = state.start ? posKey(state.start[0], state.start[1]) : '';
    const buttons = els.grid.children;
    for (let i = 0; i < buttons.length; i++) {
      const btn = buttons[i];
      const col = Number(btn.dataset.col);
      const row = Number(btn.dataset.row);
      const key = posKey(col, row);
      const nid = skeleton.posToId.get(key);
      const cell = state.cells.get(key);

      btn.className = 'cell';
      if (!nid) btn.classList.add('non-path');
      if (CORNERS.has(key)) btn.classList.add('corner-cell');
      if (key === startKey) btn.classList.add('is-start');
      if (cell && cell.kind !== 'path') btn.classList.add(`kind-${cell.kind}`);

      btn.querySelector('.cell-node-id').textContent = nid || '';
      const badgeEl = btn.querySelector('.cell-badge');
      const subEl = btn.querySelector('.cell-sub');

      if (key === startKey) {
        badgeEl.textContent = '출발/완주';
        subEl.textContent = '0 · J';
      } else if (cell && cell.kind !== 'path') {
        const info = cellSummary(cell);
        badgeEl.textContent = info.badge;
        subEl.textContent = info.sub;
      } else {
        badgeEl.textContent = '';
        subEl.textContent = '';
      }
    }

    renderVirtualNode(els.nodeC, 'C', '중앙');
    renderVirtualNode(els.nodeG, 'G', '관문');
    renderOverlay(skeleton, walls);

    // 통계
    let wallCount = 0;
    let specialCount = 0;
    let enemyCount = 0;
    for (const cell of state.cells.values()) {
      if (cell.kind === 'wall') wallCount++;
      else if (cell.kind === 'special') specialCount++;
      else if (cell.kind === 'enemy' || cell.kind === 'boss' || cell.kind === 'gatekeeper') enemyCount++;
    }
    const openStations = 29 - Array.from(walls).filter((id) => id !== 'G').length;
    els.stats.textContent = `열린 정석 칸 ${openStations}/29 · 벽 ${wallCount} · 특수 ${specialCount} · 적/보스/수문장 ${enemyCount}`;

    // 검증 목록
    els.validation.innerHTML = '';
    for (const msg of messages) {
      const li = document.createElement('li');
      li.className = msg.level;
      li.textContent = msg.text;
      els.validation.appendChild(li);
    }

    // TOML 출력
    els.tomlOutput.value = serializeToml();
    els.tomlStatus.innerHTML = `저장 위치: <code>run-test/maps/${state.id.trim() || 'custom'}.toml</code>`;
  }

  function updateSuboptions() {
    for (const box of els.suboptions.querySelectorAll('.suboption')) {
      box.classList.toggle('hidden', box.dataset.for !== state.tool);
    }
  }

  function initGrid() {
    els.grid.innerHTML = '';
    for (let row = 0; row < SIZE; row++) {
      for (let col = 0; col < SIZE; col++) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'cell';
        btn.dataset.col = String(col);
        btn.dataset.row = String(row);
        btn.innerHTML = `
          <span class="cell-coord">${col},${row}</span>
          <span class="cell-node-id"></span>
          <span class="cell-badge"></span>
          <span class="cell-sub"></span>
        `;
        const key = posKey(col, row);
        btn.addEventListener('mousedown', (e) => {
          e.preventDefault();
          state.painting = true;
          applyBrush(key, e.button === 2);
        });
        btn.addEventListener('mouseenter', (e) => {
          if (!state.painting) return;
          applyBrush(key, (e.buttons & 2) !== 0);
        });
        btn.addEventListener('contextmenu', (e) => e.preventDefault());
        els.grid.appendChild(btn);
      }
    }

    window.addEventListener('mouseup', () => {
      state.painting = false;
    });

    for (const [el, key] of [[els.nodeC, 'C'], [els.nodeG, 'G']]) {
      el.addEventListener('mousedown', (e) => {
        e.preventDefault();
        applyBrush(key, e.button === 2);
      });
      el.addEventListener('contextmenu', (e) => e.preventDefault());
    }
  }

  function loadSamplePreset() {
    importTomlText(`# run-test/maps/1-2.toml 예시
id = "1-2"
name = "정예 길목"
size = 6
start = [5, 5]
paths = "yut"

[[cell]]
pos = [2, 0]
kind = "wall"

[[cell]]
pos = [0, 3]
kind = "special"
special = "treasure"

[[cell]]
pos = [3, 3]
kind = "enemy"
enemy = "scout"

[[cell]]
pos = [0, 0]
kind = "gatekeeper"
enemy = "tiger"
`);
  }

  function loadDefaultPreset() {
    importTomlText(`# 기본 정석 윷판 (벽 없음)
id = "default"
name = "정석 윷판"
size = 6
start = [5, 5]
paths = "yut"
`);
  }

  function bindEvents() {
    els.mapId.addEventListener('input', () => {
      state.id = els.mapId.value;
      render();
    });
    els.mapName.addEventListener('input', () => {
      state.name = els.mapName.value;
      render();
    });

    els.palette.addEventListener('click', (e) => {
      const btn = e.target.closest('.tool');
      if (!btn) return;
      state.tool = btn.dataset.kind;
      for (const t of els.palette.querySelectorAll('.tool')) {
        t.classList.toggle('active', t === btn);
      }
      updateSuboptions();
    });

    els.btnClearStart.addEventListener('click', () => {
      state.start = null;
      render();
    });

    els.chkPaths.addEventListener('change', () => {
      state.showPaths = els.chkPaths.checked;
      render();
    });
    els.chkCoords.addEventListener('change', () => {
      state.showCoords = els.chkCoords.checked;
      render();
    });

    els.btnPresetDefault.addEventListener('click', loadDefaultPreset);
    els.btnPresetSample.addEventListener('click', loadSamplePreset);

    els.btnDownload.addEventListener('click', () => {
      const text = serializeToml();
      const filename = `${(state.id.trim() || 'map').replace(/[^A-Za-z0-9_-]/g, '_')}.toml`;
      const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      els.tomlStatus.textContent = `${filename} 다운로드 완료 — run-test/maps/ 폴더에 넣으세요.`;
    });

    els.fileImport.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const text = await file.text();
        importTomlText(text);
        els.tomlStatus.textContent = `${file.name} 불러오기 완료.`;
      } catch (err) {
        els.tomlStatus.textContent = `불러오기 오류: ${err.message}`;
      } finally {
        els.fileImport.value = '';
      }
    });

    els.btnCopy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(els.tomlOutput.value);
        els.tomlStatus.textContent = 'TOML을 클립보드에 복사했습니다.';
      } catch {
        els.tomlOutput.select();
        document.execCommand('copy');
        els.tomlStatus.textContent = 'TOML을 복사했습니다.';
      }
    });

    els.btnApplyToml.addEventListener('click', () => {
      try {
        importTomlText(els.tomlOutput.value);
        els.tomlStatus.textContent = '편집한 TOML 텍스트를 보드에 반영했습니다.';
      } catch (err) {
        els.tomlStatus.textContent = `TOML 해석 오류: ${err.message}`;
      }
    });
  }

  initGrid();
  bindEvents();
  updateSuboptions();
  loadSamplePreset();
})();
