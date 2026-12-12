"""진행·모달·입력 흐름 정규화용 경량 Behavior Tree(BT) 모듈(2026-12-12).

산재한 phase/rolled/모달 if-elif 분기를 단일 우선순위 Selector/Sequence 트리로 모아
부분 투척 패 들어 올림 누락, MOVE 클릭 가로채기, 모달 배경 단축키 누수 같은 충돌을 구조적으로 막는다.
"""
from __future__ import annotations

SUCCESS = 'SUCCESS'
FAILURE = 'FAILURE'
RUNNING = 'RUNNING'


class Node:
    def __init__(self, name):
        self.name = name

    def tick(self, bb):
        raise NotImplementedError


class Condition(Node):
    def __init__(self, name, pred):
        super().__init__(name)
        self.pred = pred

    def tick(self, bb):
        return SUCCESS if self.pred(bb) else FAILURE


class Action(Node):
    def __init__(self, name, fn):
        super().__init__(name)
        self.fn = fn

    def tick(self, bb):
        res = self.fn(bb)
        if res in (SUCCESS, FAILURE, RUNNING):
            if res == SUCCESS:
                bb['trace'].append(self.name)
            return res
        bb['trace'].append(self.name)
        return SUCCESS


class Sequence(Node):
    def __init__(self, name, *children):
        super().__init__(name)
        self.children = children

    def tick(self, bb):
        for child in self.children:
            status = child.tick(bb)
            if status != SUCCESS:
                return status
        return SUCCESS


class Selector(Node):
    def __init__(self, name, *children):
        super().__init__(name)
        self.children = children

    def tick(self, bb):
        for child in self.children:
            status = child.tick(bb)
            if status != FAILURE:
                return status
        return FAILURE


def build_blackboard(app, key=None):
    """현재 프레임/입력 상태를 한 번만 읽어 정규화된 Blackboard 사전을 만든다."""
    game = app.game
    state = game.state
    v6 = state.get('v6') or {}
    phase = state.get('phase')
    combat = state.get('combat') or {}
    combat_stage = combat.get('stage') if phase == 'COMBAT' else None
    splash = getattr(app, 'splash', None)
    busy = bool(getattr(app, 'action', None) or getattr(app, 'throw_until', 0))
    combat_outro = bool(getattr(app, 'combat_outro', None))
    enemy_turn_fn = getattr(app, 'enemy_turn_active', None)
    enemy_turn = bool(enemy_turn_fn()) if callable(enemy_turn_fn) else False
    dealing_fn = getattr(app, 'combat_dealing_now', None)
    dealing = phase == 'REVEAL' or (bool(dealing_fn()) if callable(dealing_fn) else False)
    fx = getattr(app, 'action_fx', None) or {}
    v6_ui = getattr(app, 'v6_ui', None) or {}
    bet_open_fn = getattr(app, 'v6_bet_open', None)
    bet_open = bool(bet_open_fn()) if callable(bet_open_fn) else False
    p = getattr(app, 'p', None)
    esc_key = getattr(p, 'SDLK_ESCAPE', 27) if p is not None else 27
    tab_key = getattr(p, 'SDLK_TAB', 9) if p is not None else 9
    ret_key = getattr(p, 'SDLK_RETURN', 13) if p is not None else 13
    spc_key = getattr(p, 'SDLK_SPACE', 32) if p is not None else 32
    index = (key - ord('1')) if (key is not None and ord('1') <= key <= ord('8')) else None
    return dict(
        app=app,
        game=game,
        state=state,
        v6=v6,
        splash=splash,
        phase=phase,
        combat_stage=combat_stage,
        busy=busy,
        combat_locked=combat_outro or enemy_turn,
        dealing=dealing,
        pending_loot=bool(not splash and v6.get('pending_loot')),
        gm_overlay=bool(fx.get('type') == 'master' and getattr(app, 'gm_voice', None)),
        inventory_open=bool(not splash and getattr(app, 'inventory_open', False)),
        inspect_coin=getattr(app, 'inspect_coin', None) is not None,
        trait_open=bool(v6_ui.get('trait_open')),
        bet_open=bet_open,
        bet_target=v6_ui.get('bet_target'),
        inspected_tile=getattr(app, 'inspected_tile', None),
        play_pane=getattr(app, 'play_pane', ''),
        v6_tab=v6_ui.get('tab', 'goods'),
        key=key,
        index=index,
        confirm=(key in (ret_key, spc_key)) if key is not None else False,
        is_escape=(key == esc_key) if key is not None else False,
        is_tab=(key == tab_key) if key is not None else False,
        is_return=(key == ret_key) if key is not None else False,
        is_space=(key == spc_key) if key is not None else False,
        modal='none',
        board_mode='none',
        hand_selecting=False,
        handled=False,
        trace=[],
    )


def _set_modal(name):
    def _fn(bb):
        bb['modal'] = name
        return SUCCESS
    return Action(f'modal:{name}', _fn)


def _set_board(mode, hand_selecting=False):
    def _fn(bb):
        bb['board_mode'] = mode
        bb['hand_selecting'] = hand_selecting
        return SUCCESS
    return Action(f'board:{mode}', _fn)


# ── 1. MODAL_TREE: 단일 모달·오버레이 우선순위 ──────────────────────────
MODAL_TREE = Selector(
    'modal_priority',
    Sequence('m_pending_loot', Condition('has_pending_loot', lambda bb: bb['pending_loot']), _set_modal('pending_loot')),
    Sequence('m_gm_overlay', Condition('has_gm_overlay', lambda bb: bb['gm_overlay']), _set_modal('gm_overlay')),
    Sequence('m_inventory', Condition('has_inventory', lambda bb: bb['inventory_open']), _set_modal('inventory')),
    Sequence('m_inspect_coin', Condition('has_inspect_coin', lambda bb: bb['inspect_coin']), _set_modal('inspect_coin')),
    Sequence('m_trait_detail',
             Condition('not_combat', lambda bb: bb['phase'] != 'COMBAT'),
             Condition('has_trait_open', lambda bb: bb['trait_open']),
             _set_modal('trait_detail')),
    Sequence('m_guide_preview',
             Condition('in_select', lambda bb: bb['phase'] == 'SELECT'),
             Condition('has_bet_target', lambda bb: bb['bet_target'] is not None),
             _set_modal('guide_preview')),
    Sequence('m_tile_inspector',
             Condition('not_combat', lambda bb: bb['phase'] != 'COMBAT'),
             Condition('has_inspected_tile', lambda bb: bb['inspected_tile'] is not None),
             _set_modal('tile_inspector')),
    _set_modal('none'),
)


# ── 2. BOARD_INPUT_TREE: 보드·손패 상호작용 단일 결정 ───────────────────
BOARD_INPUT_TREE = Selector(
    'board_input_mode',
    Sequence('b_locked',
             Condition('is_locked', lambda bb: bb['busy'] or bb['combat_locked'] or bb['dealing']),
             _set_board('locked', False)),
    Sequence('b_modal_block',
             Condition('is_blocking_modal', lambda bb: bb['modal'] in ('pending_loot', 'gm_overlay', 'inventory', 'inspect_coin')),
             _set_board('modal_block', False)),
    Sequence('b_combat',
             Condition('in_combat', lambda bb: bb['phase'] == 'COMBAT'),
             Action('board:combat', lambda bb: (bb.update(board_mode='combat',
                                                          hand_selecting=(bb['combat_stage'] == 'select')) or SUCCESS))),
    Sequence('b_move',
             Condition('in_move', lambda bb: bb['phase'] == 'MOVE'),
             _set_board('move_routes', False)),
    Sequence('b_bet_pick',
             Condition('in_select', lambda bb: bb['phase'] == 'SELECT'),
             Condition('is_bet_open', lambda bb: bb['bet_open']),
             _set_board('bet_pick', True)),
    Sequence('b_select_inspect',
             Condition('in_select', lambda bb: bb['phase'] == 'SELECT'),
             _set_board('inspect', True)),
    Sequence('b_draw_rethrow',
             Condition('in_draw_or_rethrow', lambda bb: bb['phase'] in ('DRAW', 'RETHROW')),
             _set_board('inspect', False)),
    _set_board('none', False),
)


def evaluate(app):
    """모달 우선순위와 보드·손패 입력 모드를 단일 BT 평가로 반환한다."""
    bb = build_blackboard(app)
    MODAL_TREE.tick(bb)
    BOARD_INPUT_TREE.tick(bb)
    return bb


def active_modal(app):
    return evaluate(app)['modal']


def close_top_modal(app):
    """MODAL_TREE 기준 최상단의 닫을 수 있는 모달 1개만 닫는다."""
    modal = active_modal(app)
    if modal == 'inventory':
        app.inventory_open = False
        app.key_focus = None
        return True
    if modal == 'tile_inspector':
        app.inspected_tile = None
        return True
    if modal == 'trait_detail':
        app.v6_ui['trait_open'] = False
        return True
    if modal == 'guide_preview':
        app.v6_ui.update(bet_target=None, bet_cache=None)
        return True
    return False


# ── 3. KEY_DISPATCH_TREE: 모달 격리 + 플레이 단계 키 라우팅 ─────────────
def _handle_pending_loot_key(bb):
    app = bb['app']
    choices = getattr(app, 'loot_buttons', ())
    if bb['is_tab'] and choices:
        app.key_focus = 0 if app.key_focus is None else (app.key_focus + 1) % len(choices)
    elif bb['confirm'] and app.key_focus is not None and app.key_focus < len(choices):
        app.activate(choices[app.key_focus][4])
    bb['handled'] = True
    return SUCCESS


def _handle_escape_modal(bb):
    if close_top_modal(bb['app']):
        bb['handled'] = True
        return SUCCESS
    return FAILURE


def _handle_workshop_guard(bb):
    bb['handled'] = True
    return SUCCESS


def _handle_combat_skill_card_key(bb):
    app = bb['app']
    hand = (bb['state'].get('combat') or {}).get('skill_hand') or ()
    idx = bb['index']
    if idx is not None and idx < len(hand):
        app.activate(lambda i=idx: app.play_combat_card(i))
        bb['handled'] = True
        return SUCCESS
    return FAILURE


MODAL_KEY_TREE = Selector(
    'modal_key_dispatch',
    Sequence('k_escape_modal',
             Condition('not_splash', lambda bb: not bb['splash']),
             Condition('is_esc', lambda bb: bb['is_escape']),
             Condition('closable_modal', lambda bb: bb['modal'] in ('inventory', 'tile_inspector', 'trait_detail')),
             Action('key:close_modal', _handle_escape_modal)),
    Sequence('k_pending_loot',
             Condition('is_pending_loot', lambda bb: bb['pending_loot']),
             Action('key:pending_loot', _handle_pending_loot_key)),
    Sequence('k_workshop_number_guard',
             Condition('not_splash', lambda bb: not bb['splash']),
             Condition('in_shop_v6', lambda bb: bb['phase'] == 'SHOP' and bool(bb['state'].get('v6'))),
             Condition('not_goods_tab', lambda bb: bb['v6_tab'] != 'goods'),
             Condition('is_num_key', lambda bb: bb['index'] is not None),
             Action('key:workshop_guard', _handle_workshop_guard)),
    Sequence('k_combat_skill_card',
             Condition('not_splash', lambda bb: not bb['splash']),
             Condition('in_combat_choose', lambda bb: bb['phase'] == 'COMBAT' and bb['combat_stage'] == 'choose'),
             Condition('has_skill_hand', lambda bb: bool(bb['state'].get('v6') and (bb['state'].get('combat') or {}).get('skill_hand'))),
             Condition('not_locked', lambda bb: not bb['busy'] and not bb['combat_locked'] and not bb['play_pane']),
             Condition('card_num_key', lambda bb: bb['index'] is not None and bb['index'] < 3),
             Action('key:combat_skill_card', _handle_combat_skill_card_key)),
)


def _handle_move_key(bb):
    app, game = bb['app'], bb['game']
    options = game.route_options()
    if not options:
        return FAILURE
    pages = max(1, (len(options) + 5) // 6)
    page = app.play_index % pages
    visible = options[page * 6:page * 6 + 6]
    if bb['index'] is not None:
        if bb['index'] < len(visible):
            app.activate(lambda d=visible[bb['index']]: app.pick_destination(d))
        bb['handled'] = True
        return SUCCESS
    if bb['confirm'] and app.key_focus is None:
        dest = app.key_route if app.key_route in options else visible[0]
        app.activate(lambda d=dest: app.move(d))
        bb['handled'] = True
        return SUCCESS
    return FAILURE


def _handle_rethrow_key(bb):
    app, game, state = bb['app'], bb['game'], bb['state']
    p = app.p
    if bb['index'] is not None and bb['index'] < len(state.get('rolled', [])):
        app.activate(lambda idx=bb['index']: app.toggle_lock(idx))
        bb['handled'] = True
        return SUCCESS
    if bb['is_return'] and app.key_focus is None:
        app.activate(app.confirm_toss)
        bb['handled'] = True
        return SUCCESS
    if bb['key'] in (getattr(p, 'SDLK_SPACE', 32), getattr(p, 'SDLK_r', ord('r'))) and app.key_focus is None:
        app.activate(app.rethrow if game.can_rethrow() else app.confirm_toss)
        bb['handled'] = True
        return SUCCESS
    return FAILURE


def _handle_select_key(bb):
    app, state = bb['app'], bb['state']
    p = app.p
    if bb['index'] is not None:
        if bb['index'] < len(state['hand']):
            app.activate(lambda: app.compact_pick(state['hand'][bb['index']]))
        bb['handled'] = True
        return SUCCESS
    picked_opts = app.picked_options()
    if bb['key'] == getattr(p, 'SDLK_r', ord('r')):
        if 'reroll' in picked_opts:
            app.activate(lambda: app.picked_action('reroll'))
        elif state['selected'] and state['swaps'] and not state.get('rolled'):
            app.activate(app.compact_swap)
        bb['handled'] = True
        return SUCCESS
    if bb['key'] == getattr(p, 'SDLK_o', ord('o')):
        app.activate(app.toss_one_by_one)
        bb['handled'] = True
        return SUCCESS
    if bb['is_return'] and app.key_focus is None and picked_opts:
        kind = next((k for k in ('select', 'unselect') if k in picked_opts), None)
        if kind:
            app.activate(lambda k=kind: app.picked_action(k))
        bb['handled'] = True
        return SUCCESS
    if bb['confirm'] and app.key_focus is None:
        app.activate(app.toss)
        bb['handled'] = True
        return SUCCESS
    return FAILURE


PLAY_KEY_TREE = Selector(
    'play_key_dispatch',
    Sequence('k_move',
             Condition('move_ready', lambda bb: bb['phase'] == 'MOVE' and not bb['play_pane'] and not bb['busy']),
             Action('key:move', _handle_move_key)),
    Sequence('k_rethrow',
             Condition('rethrow_ready', lambda bb: bb['phase'] == 'RETHROW' and not bb['play_pane'] and not bb['busy']),
             Action('key:rethrow', _handle_rethrow_key)),
    Sequence('k_select',
             Condition('select_ready', lambda bb: bb['phase'] == 'SELECT' and not bb['play_pane'] and not bb['busy']),
             Action('key:select', _handle_select_key)),
)


def dispatch_modal_key(app, key):
    bb = build_blackboard(app, key=key)
    MODAL_TREE.tick(bb)
    MODAL_KEY_TREE.tick(bb)
    return bb['handled']


def dispatch_play_key(app, key):
    bb = build_blackboard(app, key=key)
    PLAY_KEY_TREE.tick(bb)
    return bb['handled']
