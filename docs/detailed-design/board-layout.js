/* Deterministic bottom-left display geometry. Twin of run-test/board_layout.py. */
(function (root) {
  'use strict';
  const RADIUS = 18, SAFE_MARGIN = 24, ROUTE_ORDER = ['outer', 'fast', 'detour'];
  let registeredData = null;
  function set_data(data) { registeredData = data; }
  function resolveBoard(value) {
    if (typeof value === 'string') {
      let data = registeredData;
      if (!data && typeof module === 'object' && module.exports) {
        data = JSON.parse(require('fs').readFileSync(require('path').join(__dirname, 'game-data.json'), 'utf8').replace(/^\uFEFF/, ''));
      }
      if (!data) throw new Error('Call YutoBoardLayout.set_data(D) before using a board id');
      value = data.boardVariants?.[value] ?? data[value];
    }
    if (!value || !Array.isArray(value.nodes) || !value.nodes.length) {
      throw new Error('Expected a board id or board data with nodes');
    }
    return value;
  }
  const routeType = name => ['outer', 'finish'].includes(name) ? 'outer' : ['west', 'detour'].includes(name) ? 'detour' : 'fast';
  function layout(board_id_or_variant_data, frame = [0, 0, 920, 540]) {
    const board = resolveBoard(board_id_or_variant_data);
    if (!Array.isArray(frame) || frame.length !== 4 || !frame.every(Number.isFinite)) {
      throw new Error('frame must contain four finite numbers');
    }
    const [left, bottom, width, height] = frame, inset = RADIUS + SAFE_MARGIN + 2;
    const loX = Math.ceil((left + inset) / 2) * 2, loY = Math.ceil((bottom + inset) / 2) * 2;
    const hiX = Math.floor((left + width - inset) / 2) * 2, hiY = Math.floor((bottom + height - inset) / 2) * 2;
    if (loX >= hiX || loY >= hiY) throw new Error('frame is too small for markers and safe margin');
    const raw = Object.create(null);
    for (const node of board.nodes) {
      if (typeof node.id !== 'string' || !node.id || Object.hasOwn(raw, node.id)) throw new Error('Node ids must be unique nonempty strings');
      if (!Number.isFinite(node.x) || !Number.isFinite(node.y)) throw new Error('Node coordinates must be finite numbers');
      raw[node.id] = node;
    }
    const ids = Object.keys(raw).sort(), points = Object.create(null);
    for (const id of ids) points[id] = [raw[id].x, raw[id].y];
    for (const id of ids) {
      const alias = raw[id].aliasOf;
      if (alias != null) {
        if (!Object.hasOwn(raw, alias) || alias === id) throw new Error('Invalid alias target');
        // Keep the return corner and J -> G -> END vertical; split its start.
        points[alias] = [raw[alias].x + 1, raw[alias].y];
      }
    }
    const routes = board.routes ?? {};
    if (!routes || Array.isArray(routes) || typeof routes !== 'object') throw new Error('routes must be a mapping');
    for (const name of Object.keys(routes).sort()) {
      const route = routes[name];
      if (!Array.isArray(route) || route.some(id => !Object.hasOwn(raw, id))) throw new Error('Route references an unknown node');
      if (name === 'east' || name === 'west') {
        const pattern = name === 'east' ? /^e\d+$/ : /^w\d+$/, chain = [];
        for (const id of route.slice(1)) {
          if (!pattern.test(id)) break;
          chain.push(id);
        }
        if (chain.length && route.length > chain.length + 1) {
          const a = points[route[0]], b = points[route[chain.length + 1]];
          const laneX = chain.reduce((sum, id) => sum + points[id][0], 0) / chain.length;
          chain.forEach((id, index) => { points[id] = [laneX, a[1] + (b[1] - a[1]) * (index + 1) / (chain.length + 1)]; });
        }
      }
    }
    const all = Object.values(points), minX = Math.min(...all.map(p => p[0])), maxX = Math.max(...all.map(p => p[0]));
    const minY = Math.min(...all.map(p => p[1])), maxY = Math.max(...all.map(p => p[1]));
    const scale = Math.min((hiX - loX) / Math.max(1, maxX - minX), (hiY - loY) / Math.max(1, maxY - minY));
    const snap = value => Math.floor(value / 2 + .5) * 2, centers = Object.create(null);
    for (const id of ids) {
      const [x, y] = points[id];
      const cx = (loX + hiX) / 2 + (x - (minX + maxX) / 2) * scale;
      const cy = (loY + hiY) / 2 - (y - (minY + maxY) / 2) * scale;
      centers[id] = [snap(cx), snap(cy)];
    }
    ids.forEach((id, index) => {
      for (const other of ids.slice(index + 1)) {
        const a = centers[id], b = centers[other];
        if ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 < (2.4 * RADIUS) ** 2) throw new Error('Nodes too close for this frame: ' + id + ', ' + other);
      }
    });
    const edgeMap = new Map();
    function addEdge(a, b, name) {
      if (a === b) return;
      const key = [a, b].sort().join('\0');
      if (!edgeMap.has(key)) edgeMap.set(key, {source: a, target: b, route_ids: []});
      const edge = edgeMap.get(key);
      if (!edge.route_ids.includes(name)) edge.route_ids.push(name);
    }
    for (const name of Object.keys(routes).sort()) {
      const route = routes[name];
      for (let i = 0; i + 1 < route.length; i++) addEdge(route[i], route[i + 1], name);
    }
    if (ids.some(id => /^p\d+x\d+$/.test(id))) {
      const cells = new Map(ids.filter(id => !['G', 'END'].includes(id)).map(id => [raw[id].x + ',' + raw[id].y, id]));
      for (const id of ids) {
        if (['G', 'END'].includes(id)) continue;
        const {x, y} = raw[id];
        for (const [dx, dy] of [[1, 0], [0, 1], [1, 1], [-1, 1]]) {
          const neighbor = cells.get((x + dx) + ',' + (y + dy));
          if (neighbor && (!dx || !dy || (cells.has((x + dx) + ',' + y) && cells.has(x + ',' + (y + dy))))) addEdge(id, neighbor, 'outer');
        }
      }
    }
    const memberships = Object.fromEntries(ids.map(id => [id, new Set()])), edges = [];
    for (const key of [...edgeMap.keys()].sort()) {
      const edge = edgeMap.get(key);
      edge.route_ids.sort();
      const types = new Set(edge.route_ids.map(routeType));
      edge.route = ROUTE_ORDER.find(kind => types.has(kind));
      memberships[edge.source].add(edge.route); memberships[edge.target].add(edge.route);
      edges.push(edge);
    }
    const nodes = Object.create(null);
    for (const id of ids) {
      const node = raw[id], tag = node.tag;
      const kind = tag === 'start' || id === '0' ? 'start' : tag === 'gate' || id === 'G' ? 'gate' :
        tag === 'finish' || id === 'END' ? 'finish' : /^[ewx]\d+$/.test(id) ? 'extra' :
          ['center', 'special'].includes(tag) || node.kind === 'special' ? 'special' : 'normal';
      nodes[id] = {center: centers[id], radius: RADIUS, kind, branch: Object.hasOwn(board.branchOnStop ?? {}, id),
        routes: ROUTE_ORDER.filter(kind => memberships[id].has(kind)), alias_of: node.aliasOf ?? null};
    }
    return {frame: [...frame], coordinate_system: 'bottom-left', grid: 2, safe_margin: SAFE_MARGIN, nodes, edges};
  }
  function hit_test(boardLayout, x, y) {
    for (const id of Object.keys(boardLayout.nodes).sort()) {
      const node = boardLayout.nodes[id], [cx, cy] = node.center;
      if ((cx - x) ** 2 + (cy - y) ** 2 <= node.radius ** 2) return id;
    }
    return null;
  }
  function path_points(boardLayout, nodeIds) {
    return nodeIds.map(id => {
      if (!Object.hasOwn(boardLayout.nodes, id)) throw new Error('Unknown node id: ' + id);
      return [...boardLayout.nodes[id].center];
    });
  }
  const api = {layout, hit_test, path_points, set_data};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.YutoBoardLayout = api;
})(globalThis);
