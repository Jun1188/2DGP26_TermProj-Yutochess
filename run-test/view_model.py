"""Renderer-neutral layer data and revision-cached ViewModel for HTML/pico2d parity."""
from copy import deepcopy

LAYER_NAMES = ('board', 'pieces', 'bosses', 'specials', 'path', 'ui', 'fx')


def snapshot_layers(game, projection=None, fast=False):
    s = game.state
    data = dict(
        board=dict(
            nodes=[n for n in game.board['nodes'] if not n.get('aliasOf')],
            paths=game.board['drawPaths'],
            obstacles=list(game.obstacles),
            walls=list(game.board.get('walls', [])),
            size=game.board.get('size', 6),
            start=list(game.board.get('start', [5, 5])),
            name=game.board.get('name', ''),
            grid=game.is_grid,
        ),
        pieces=[dict(id=g['id'], ids=g['ids'], pos=g['pos'], name=game.name(g), weight=game.weight(g)) for g in game.living()],
        bosses=[b for b in s['guards'] if b['hp'] > 0],
        specials=game.plan_now()['tiles'],
        path=projection['path'] if projection else [],
        ui=dict(phase=s['phase'], score=s['score'], target=s.get('target', 0), coins=s['coins'], turn=s['turn']),
        fx=s['feedback'],
    )
    return data if fast else deepcopy(data)


def visible_layers(snapshot, enabled):
    return {key: value for key, value in snapshot.items() if enabled.get(key, True)}


class FrameViewModel:
    """Caches expensive per-frame synergy, score previews, and UI spec lookups by game state key."""

    def __init__(self):
        self._syn_key = None
        self._syn_val = None
        self._pv_key = None
        self._pv_map = {}
        self._prob_key = None
        self._prob_val = None
        self._opt_key = None
        self._opt_val = []

    def _state_key(self, game):
        s = game.state
        pending_hid = (s.get('pending') or {}).get('hand', {}).get('id')
        return (
            s['revision'], s['round'], s['phase'], s['turn'], s['score'], s.get('target', 0),
            tuple(s['selected']), tuple(s.get('rolled', ())), tuple(s.get('roll_faces', ())),
            tuple(s.get('locked', ())), s.get('rethrows_left', 0), s.get('rethrows_used', 0),
            s.get('last_roll'), s.get('active', 0), tuple(s['hand']), pending_hid,
            s.get('round_mult', 1.0), s.get('turn_buff', 0), s.get('turn_jackpot'),
            bool(s.get('combat')), (s.get('combat') or {}).get('turn', -1),
            (s.get('combat') or {}).get('enemy_block', 0), (s.get('combat') or {}).get('player_block', 0),
            (s.get('combat') or {}).get('buff', 0),
            tuple((b['id'], b['hp']) for b in s.get('guards', [])),
            tuple((p['id'], p['hp']) for p in s.get('pieces', [])),
            tuple(g.get('carry', 0) for g in s.get('groups', ())),
        )

    def ui_spec(self, game):
        return game.data.get('uiSpec') or {}

    def flame_thresholds(self, game):
        base = dict(blueBonusChips=20, blueLiveMin=65, redXMin=1.1, redRatioMin=1.35,
                    redAddMin=1.0, blueSurgeDelta=20, redSurgeDelta=1.0, flameFps=7.5)
        base.update(self.ui_spec(game).get('flameThresholds') or {})
        return base

    def flame_tiers(self, game):
        base = dict(blueBonus=[20, 50, 85], blueLive=[65, 100, 140],
                    redAdd=[1.0, 2.5, 5.0], redX=[1.1, 1.25, 1.6], fpsByTier=[0, 6.0, 8.0, 10.5])
        base.update(self.ui_spec(game).get('flameTiers') or {})
        return base

    def route_options(self, game):
        s = game.state
        key = (s['revision'], s['round'], s['phase'], s.get('active', 0), bool(s.get('pending')))
        if key != self._opt_key:
            self._opt_key = key
            self._opt_val = list(game.route_options())
        return self._opt_val

    def hand_synergy(self, game):
        key = self._state_key(game)
        if key != self._syn_key:
            self._syn_key = key
            self._syn_val = game.hand_synergy()
        return self._syn_val

    def score_preview(self, game, hand_id):
        key = self._state_key(game)
        if key != self._pv_key:
            self._pv_key = key
            self._pv_map = {}
        if hand_id not in self._pv_map:
            self._pv_map[hand_id] = game.score_preview(hand_id)
        return self._pv_map[hand_id]

    def hand_probabilities(self, game):
        key = self._state_key(game)
        if key != self._prob_key:
            self._prob_key = key
            self._prob_val = game.conditional_outcomes()
        return self._prob_val
