(() => {
  'use strict';
  const clamp = (value, max = 1) => Math.max(0, Math.min(max, value));

  // Search a short projection of pace, health and board pressure. Root actions come from the live board.
  function choose(actions, state, config, seed) {
    const node = (state, parent = null, action = null) => ({state, parent, action, children: [], visits: 0, value: 0, depth: parent ? parent.depth + 1 : 0});
    const root = node(state);
    const random = () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    const future = state => {
      const moves = [{cost: 0}];
      if (state.budget >= 1) moves.push({cost: 1, health: .10, pressure: -.08}, {cost: 1, pace: .06, pressure: .06});
      if (state.budget >= 2) moves.push({cost: 2, pace: -.04, pressure: .22});
      return moves;
    };
    function step(state, action, noise = 0) {
      return {
        pace: clamp(state.pace + .09 + (action.pace || 0) + noise, 1.35),
        expected: clamp(state.expected + .10),
        health: clamp(state.health + (action.health || 0) - state.pressure * .11 + noise / 2),
        pressure: clamp(state.pressure * .82 + (action.pressure || 0)),
        budget: state.budget - action.cost,
        bias: state.bias + (action.bias || 0),
      };
    }
    function evaluate(state) {
      const targetPressure = state.health > .55 ? .32 : .12;
      return state.bias - Math.abs(state.pace - state.expected)
        - Math.max(0, .50 - state.health) * 1.6 - Math.abs(state.pressure - targetPressure) * .7
        + state.budget * .012;
    }
    for (let iteration = 0; iteration < config.iterations; iteration++) {
      let at = root;
      while (at.depth < config.horizon) {
        const moves = at === root ? actions : future(at.state);
        if (at.children.length < moves.length) {
          const action = moves[at.children.length];
          const child = node(step(at.state, action), at, action);
          at.children.push(child);
          at = child;
          break;
        }
        const explore = child => child.value / child.visits + .7 * Math.sqrt(Math.log(at.visits) / child.visits);
        at = at.children.reduce((best, child) => explore(child) > explore(best) ? child : best);
      }
      let result = at.state;
      for (let depth = at.depth; depth < config.horizon; depth++) {
        const moves = future(result);
        result = step(result, moves[Math.floor(random() * moves.length)], (random() - .5) * .14);
      }
      const value = evaluate(result);
      for (let visited = at; visited; visited = visited.parent) {
        visited.visits++;
        visited.value += value;
      }
    }
    return root.children.reduce((best, child) => child.visits > best.visits ||
      (child.visits === best.visits && child.value > best.value) ? child : best).action;
  }

  window.YutoSearch = {choose};
})();
