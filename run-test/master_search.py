"""Bounded MCTS for projected stage pace, health and board pressure."""

from math import log, sqrt


def clamp(value, maximum=1):
    return max(0, min(maximum, value))


class SearchNode:
    def __init__(self, state, parent=None, action=None):
        self.state = state
        self.parent = parent
        self.action = action
        self.children = []
        self.visits = 0
        self.value = 0
        self.depth = parent.depth + 1 if parent else 0


def choose(actions, state, config, seed):
    root = SearchNode(state)

    def random():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xffffffff
        return seed / 4294967296

    def future(state):
        moves = [dict(cost=0)]
        if state['budget'] >= 1:
            moves.extend((dict(cost=1, health=.10, pressure=-.08), dict(cost=1, pace=.06, pressure=.06)))
        if state['budget'] >= 2:
            moves.append(dict(cost=2, pace=-.04, pressure=.22))
        return moves

    def step(state, action, noise=0):
        return dict(
            pace=clamp(state['pace'] + .09 + action.get('pace', 0) + noise, 1.35),
            expected=clamp(state['expected'] + .10),
            health=clamp(state['health'] + action.get('health', 0) - state['pressure'] * .11 + noise / 2),
            pressure=clamp(state['pressure'] * .82 + action.get('pressure', 0)),
            budget=state['budget'] - action['cost'],
            bias=state['bias'] + action.get('bias', 0),
        )

    def evaluate(state):
        target_pressure = .32 if state['health'] > .55 else .12
        return (state['bias'] - abs(state['pace'] - state['expected'])
                - max(0, .50 - state['health']) * 1.6 - abs(state['pressure'] - target_pressure) * .7
                + state['budget'] * .012)

    for _ in range(config['iterations']):
        node = root
        while node.depth < config['horizon']:
            moves = actions if node is root else future(node.state)
            if len(node.children) < len(moves):
                action = moves[len(node.children)]
                child = SearchNode(step(node.state, action), node, action)
                node.children.append(child)
                node = child
                break
            parent_visits = node.visits
            node = max(node.children, key=lambda child: child.value / child.visits + .7 * sqrt(log(parent_visits) / child.visits))
        result = node.state
        for _ in range(node.depth, config['horizon']):
            moves = future(result)
            result = step(result, moves[int(random() * len(moves))], (random() - .5) * .14)
        value = evaluate(result)
        while node:
            node.visits += 1
            node.value += value
            node = node.parent

    return max(root.children, key=lambda child: (child.visits, child.value)).action
