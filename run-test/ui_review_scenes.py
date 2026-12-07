"""화면 검토용 고정 장면. 강제 정산은 실제 완주 검증을 대신하지 않는다."""
import time
from copy import deepcopy
from unittest.mock import patch

from app import DEAL_FLIGHT, DEAL_STAGGER, REROLL_FLIGHT

# 파생 장면 → 기준 장면. 기준 장면과 같은 게임 상태에 덮개(튜토리얼 등)만 더한 장면이다.
# 테스트는 장면 이름으로 기대값을 찾을 때 base_scene()을 거쳐, 파생 장면을 더할 때마다
# 기대값을 따로 적지 않아도 되게 한다(2026-12-07, 기대값 누락 실패 반복 방지).
VARIANT_OF = {}


def base_scene(name):
    return VARIANT_OF.get(name, name)


def scenes(app):
    g = app.game

    def tutorial(name, base):
        # 1라운드 게임마스터 튜토리얼(2026-12-07). 같은 상태에 튜토리얼만 켠 장면을 하나 더 본다.
        VARIANT_OF[name] = base
        app.tutorial = dict(seen=set(), last=None, round=g.state['round'])
        yield name
        app.tutorial = None
    app.splash = 'title'
    yield '01-title'
    app.splash = 'deck'
    yield '02-deck'
    app.splash = None
    app.toggle_map()
    app.starter = g.data['starterDecks'][0]['id']
    g.start(starter=app.starter, prepare=True, select_rounds=True)
    yield '03-round-select'
    app.choose_round(0)
    yield '04-risk'
    app.choose_risk('standard')
    yield '05-deck-reveal'
    app.continue_round()
    yield '06-play-draw'
    yield from tutorial('06t-tutorial-draw', '06-play-draw')
    g.draw_hand()
    now = time.monotonic()
    app.reduced = False
    app.drawing_until = now + DEAL_FLIGHT + DEAL_STAGGER * (len(g.state['last_draw']) - 1) - .22
    # yield 중의 렌더·캡처도 같은 시각을 사용해 비행 오버레이를 보존한다.
    with patch('time.monotonic', return_value=now):
        yield '06b-play-deal-flight'
    app.reduced = True
    app.drawing_until = 0
    yield '07-play-reveal'
    g.reveal_hand()
    yield '08-play-select'
    yield from tutorial('08t-tutorial-pick', '08-play-select')
    last = g.state['hand'][-1]
    app.click_hand_card(last)
    yield '08a-play-card-menu'
    yield from tutorial('08u-tutorial-select', '08a-play-card-menu')
    app.card_menu_action(last, 'select')
    yield '08b-play-select-last-card'
    g.select(last)
    before_two_rows = deepcopy(g.state)
    g.state['hand'] = list(g.state['deck'])[:16]
    g.state['selected'] = [g.state['hand'][-1]]
    yield '08c-play-two-rows'
    g.state = before_two_rows
    g.touch()
    app.click_hand_card(g.state['hand'][0])
    app.card_menu_action(g.state['hand'][0], 'reroll')
    app.reduced = False
    with patch('time.monotonic', return_value=app.reroll_fx['start'] + REROLL_FLIGHT / 4):
        yield '08d-reroll-out'
    with patch('time.monotonic', return_value=app.reroll_fx['start'] + REROLL_FLIGHT * 3 / 4):
        yield '08e-reroll-in'
    app.reroll_fx = None
    app.reduced = True
    g.state['inventory'] = ['potion', 'luck', 'power']
    app.toggle_inventory()
    yield '08f-inventory'
    app.toggle_inventory()
    seal = g.state['hand'][0]
    g.state.update(gm_seal=dict(uid=seal, until=2), gm_ban=dict(combo='pair', name='페어', until=2),
                   gm_luck=dict(delta=-.15, until=2))
    g.touch()
    app.notice_until = 0
    yield '08g-gm-interference'
    app.open_card_menu(seal)
    yield '08h-gm-sealed-menu'
    app.card_menu = None
    app.reduced = False
    event = dict(type='master', kind='announce', line='다음 턴에는 윷 하나를 봉인하겠다.')
    app.action = (frame for frame in (event,))
    app.advance_animation()
    with patch('time.monotonic', return_value=app.gm_voice['start'] + .45):
        yield '08i-gm-overlay'
    app.advance_animation()
    g.state.update(gm_seal=None, gm_ban=None, gm_luck=None)
    g.touch()
    # 여러 장 집기: 아직 넣지 않은 패 3장을 집으면 패널이 [선택 3]과 묶음 리롤을 보여 준다.
    app.card_menu = None
    for uid in [u for u in g.state['hand'] if u not in g.state['selected']][:3]:
        app.open_card_menu(uid)
    yield '08j-multi-pick'
    app.card_menu = None
    app.reduced = True
    for uid in g.state['hand'][::2][:4]:
        g.select(uid)
    yield '09-play-selected'
    yield from tutorial('09t-tutorial-throw', '09-play-selected')
    app.reduced = False
    app._v2_score_motion = None
    # 불꽃 규칙 (가): 이번 턴 안에 배율 A가 +1 오른 상황(전투 승리 등)을 만들어 빨간 상자 점화를 본다.
    round_mult = g.state.get('round_mult', 1.0)
    g.state['round_mult'] = round_mult + 1.0
    g.touch()
    now = time.monotonic()
    with patch('time.monotonic', return_value=now):
        yield '09a-selected-ignite'
    with patch('time.monotonic', return_value=now + .7):
        yield '09b-selected-burn'
    g.state['round_mult'] = round_mult
    g.touch()
    app.reduced = True
    # 2026-12-07: 다시 던지기 검토 장면은 보유 점수 5점 이상이 필요하다.
    g.active()['carry'] = max(g.active().get('carry', 0), 20)
    g.toss('geol')
    yield '10-play-rethrow'
    yield from tutorial('10t-tutorial-rethrow', '10-play-rethrow')
    # 다시 던지기 단계에서 패를 누르면 바로 잠금이 풀린다(2026-12-06). 메뉴 단계가 없어 10a와 10b가 같은 상태다.
    app.open_card_menu(g.state['rolled'][0])
    yield '10a-play-unlock-menu'
    yield '10b-play-rethrow-ready'
    g.rethrow('geol')
    # 분기점에서 확정해 첫 걸음부터 다른 선택지가 나오게 한다.
    g.place(g.active(), '5')
    app.confirm_toss()
    routes = g.route_options()
    if len(routes) < 2:
        raise RuntimeError('MOVE 검토 장면에는 도착 선택지가 2개 이상 필요합니다.')
    yield '11-play-move'
    yield from tutorial('11t-tutorial-move', '11-play-move')
    app.pick_destination(routes[1])
    yield '11a-play-move-preview'
    app.key_route = None
    before_score = deepcopy(g.state)
    guard = next(b for b in g.state['guards'] if b['hp'] > 0)
    g.start_combat(g.active(), guard)
    # 2026-12-07: 전투 차례도 덱을 눌러 패를 채운다. 덱이 빛나는 첫 장면을 본 뒤 뽑는다.
    yield '11g-combat-draw'
    yield from tutorial('11u-tutorial-combat-draw', '11g-combat-draw')
    g.combat_draw()
    app.drawing_until = 0
    app.combat_dealing = False
    yield '11b-combat'
    yield from tutorial('11v-tutorial-combat', '11b-combat')
    for uid in g.state['hand'][:2]:
        g.select(uid)
    yield '11c-combat-selected'
    # 2026-12-07: 전투 중 2칸만 먼저 던지고 1칸 추가 선택한 부분 슬롯 투척 검토 장면.
    before_partial = deepcopy(g.state)
    g.toss('do')
    g.select(g.state['hand'][0])
    yield '11h-combat-partial-roll'
    g.state = before_partial
    g.touch()
    for uid in g.state['hand'][2:4]:
        g.select(uid)
    yield '11d-combat-lever-ready'
    g.active()['carry'] = max(g.active().get('carry', 0), 20)
    g.toss('geol')
    g.toggle_lock(0)
    g.rethrow('yut')
    yield '11e-combat-rethrow'
    app.confirm_toss()
    yield '11f-combat-choose'
    yield from tutorial('11w-tutorial-combat-choose', '11f-combat-choose')
    g.state = deepcopy(before_score)
    g.state['phase'] = 'RESOLVE'
    app.reduced = False
    app.action_fx = dict(type='score', start=time.monotonic() - .85, duration=2.4,
                         title='점수', value=dict(a_value=2.5, b_value=120, round_mult=2.5, add_score=120, gain=300,
                                               hands=[dict(name='트리플'), dict(name='잭팟')]))
    with patch('time.monotonic', return_value=app.action_fx['start'] + .85):
        yield '12-score-burn'
    app.action_fx = None
    app._v2_score_motion = None
    app.reduced = True
    g.state = before_score
    g.state['score'] = g.state['target']
    g.finish_turn(False)
    yield '13-reward'
    app.primary()
    yield '14-shop'
    offers = g.state['shop'][:]
    g.state['shop'] = [dict(kind='item', ref='potion', sold=False), *offers[1:]]
    yield '14a-shop-item'
    app.shop_detail = 0  # 첫 상품의 [자세히]를 펼친 상태(2026-12-07).
    yield '14b-shop-detail'
    app.shop_detail = None
    g.state['shop'] = offers
    for index in (1, 2):
        g.advance_round()
        app.choose_round(index)
        app.choose_risk('standard')
        app.continue_round()
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        app.primary()
    yield '15-demo-end'
    app.continue_infinite()
    g.advance_round()
    yield '16-infinite-round'
    app.choose_round(0)
    app.choose_risk('standard')
    app.continue_round()
    yield '17-infinite-play'
    g.state['tosses'] = 0
    g.finish_turn(False)
    yield '18-infinite-lose'


def traces(app):
    """실제 폰트로 측정한 그리기 정보. 사용자 테스트에서만 호출한다."""
    result = []
    for name in scenes(app):
        app.render()
        result.append((name, deepcopy(app.ui_v2_trace)))
    return result
