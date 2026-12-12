"""화면 검토용 고정 장면. 강제 정산은 실제 완주 검증을 대신하지 않는다."""
import time
from copy import deepcopy
from unittest.mock import patch

from app import DEAL_FLIGHT, DEAL_STAGGER, REROLL_FLIGHT
import loot_skills
import units_v6
import waves_v6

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
    # 2026-12-11 v6: 보드 칸 드롭템 네 등급(전설은 빛기둥). 2026-12-12 계약(state['v6']['drops'] → drops_view)에 맞춘 고정 데이터.
    nodes = [n['id'] for n in g.board['nodes'] if not n.get('aliasOf') and n['id'] not in ('0', 'C', 'G', 'END')]
    drops = units_v6.init_state(g)['drops']
    drops += [loot_skills._make_drop(g, k, pos, 'well', rarity) for k, (pos, rarity) in
              enumerate(zip(nodes[1::4], ('common', 'rare', 'epic', 'legendary')))]
    VARIANT_OF['11k-board-loot-drops'] = '11a-play-move-preview'  # 같은 상태에 드롭템만 더한 파생 장면
    yield '11k-board-loot-drops'
    g.state.pop('v6', None)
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
    # 2026-12-11 v6 손맛: 적 HP 잔상이 따라오는 중간(유지 70ms 뒤 u≈0.3), 내 쪽 완전 방어 울림,
    # 화염 스킬 이펙트, v6 의도 아이콘(광역), 히어로 유닛 그림, 소환 슬롯 두 칸을 한 장면에서 본다.
    before_trail = deepcopy(g.state)
    combat = g.state['combat']
    boss = next(b for b in g.state['guards'] if b['id'] == combat['boss_id'])
    group = next(gr for gr in g.state['groups'] if gr['id'] == combat['group_id'])
    # 계약 키(2026-12-12): 전투 말 → unit_uid → v6 유닛 원형, 출전 슬롯은 state['v6']['field'].
    v6 = units_v6.init_state(g)
    for archetype in ('dokkaebi_warlord', 'jade_tiger'):
        v6['field'].append(units_v6._new_unit(g, archetype)['uid'])
    g.state['pieces'][group['ids'][g.carrier(group)]]['unit_uid'] = v6['field'][0]
    combat['intent'] = dict(combat['intent'], kind='aoe')
    hp = app.combat_hp()
    now = time.monotonic()
    app.reduced = False
    app.juice.reset(hp['key'])
    after = max(1, hp['enemy'] - max(1, hp['enemy'] * 2 // 5))
    app.juice.strike(hp['key'], 'enemy', hp['enemy'], after, now - .15, heavy=True)
    app.juice.strike(hp['key'], 'player', hp['player'], hp['player'], now - .1, blocked=True)
    app.juice.skill_events([dict(skill_id='flame_burst', vfx='vfx-flame-burst', hitstop_ms=65)], 'enemy', now - .2)
    boss['hp'] = after
    g.touch()
    with patch('time.monotonic', return_value=now):
        VARIANT_OF['11i-combat-damage-trail'] = '11f-combat-choose'  # 같은 차례에 손맛 연출만 더한 파생 장면
        yield '11i-combat-damage-trail'
    app.juice.reset()
    app.reduced = True
    g.state = before_trail
    g.touch()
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
    yield from v6_scenes(app)


def v6_scenes(app):
    """v6 판(2026-12-12): 길잡이 줄·드롭 대기 창·증원 예고판·철갑 전투·상점 유닛 공방.
    실제 판 시작처럼 Game.v6를 켜고 새로 시작한다. 고정 데이터는 장면 이름 옆 주석에 밝힌다."""
    g = app.game
    app.reduced = True
    g.v6 = True
    g.start(starter=app.starter, prepare=True, select_rounds=True)
    app.choose_round(0)
    app.choose_risk('standard')
    app.continue_round()
    g.draw_hand()
    g.reveal_hand()
    v6 = g.state['v6']
    yield '19-v6-guide-hint'
    # 길잡이: 이번 투척(빈 슬롯은 반반으로 계산)으로 닿는 첫 칸을 목표로 고른다(조작 전/후 적중률 미리보기).
    candidates = [n['id'] for n in g.board['nodes'] if not n.get('aliasOf') and n['id'] not in g.obstacles]
    target = next((pos for pos in candidates if .15 < units_v6.bet_preview(g, pos)['before'] < .85),
                  next(pos for pos in candidates if units_v6.bet_preview(g, pos)['reachable']))
    g.active()['carry'] = max(g.active().get('carry', 0), 20)  # 길잡이 비용 10점을 낼 보유 점수
    g.touch()
    app.v6_bet_pick(target)
    yield '19a-v6-guide-preview'
    app.v6_bet_confirm()
    # 증원 예고(고정): 다음 이동 뒤 철갑 장승이 들어올 칸. 경고 완료(warned=True) 상태로 강조를 검증한다.
    node_warn = waves_v6.choose_node(g)
    if 'queue' in v6['wave']:
        v6['wave']['queue'].append(dict(node=node_warn, enemy='ironJangseung', at=v6['wave']['clock'] + 1,
                                        warned_at=v6['wave']['clock']))
    else:
        v6['wave']['extra'].append(dict(node=node_warn, enemy='ironJangseung', at=v6['wave']['clock'] + 1))
    yield '19b-v6-guide-active'
    # 드롭 대기(고정): 가방 2칸이 찬 상태에서 희귀 기술을 주웠다.
    v6['bag'] = [loot_skills.gear_from_drop(g, loot_skills._make_drop(g, 90 + k, '3', 'well', 'common'))
                 for k in range(2)]
    v6['pending_loot'] = loot_skills.gear_from_drop(g, dict(loot_skills._make_drop(g, 92, '3', 'well', 'rare'),
                                                            attr='keen'))
    yield '19c-v6-pending-loot'
    app.v6_resolve_loot('replace', index=0)
    # 철갑 전투: 첫 적에 철갑 장승 특성을 붙이고 맞붙는다(갑옷 2겹 중 1겹이 깨진 상태).
    before_combat = deepcopy(g.state)
    guard = next(b for b in g.state['guards'] if b['hp'] > 0)
    waves_v6.attach_enemy(g, guard, 'ironJangseung')
    guard['v6']['armor'] = 1
    g.place(g.active(), '5')
    g.start_combat(g.active(), guard)
    g.combat_draw()
    app.drawing_until = 0
    app.combat_dealing = False
    yield '19d-v6-combat-armor'
    g.state = before_combat
    g.touch()
    v6 = g.state['v6']
    # 상점 유닛 공방: 라운드를 마치고 상점으로 가 초과점 예산으로 소환한다.
    g.state['score'] = g.state['target']
    g.finish_turn(False)
    app.primary()
    v6['summon']['budget'] = 120  # 고정: 정산 초과점 120점
    g.state['coins'] = max(g.state['coins'], 12)  # 고정: 합성(2냥)·장단패(2냥)를 볼 수 있는 잔액
    app.v6_tab('units')
    app.v6_summon()
    v6['augment_offer'] = units_v6.offer_augments(g)
    yield '19e-v6-shop-units'
    # 합성: 같은 원형 두 명(시작 장단꾼 + 고정으로 하나 더)을 고르고 재료를 정한 상태.
    owner = v6['field'][0]
    twin = units_v6._new_unit(g, units_v6.unit(g, owner)['archetype_id'])
    v6['bench'].append(twin['uid'])
    app.v6_pick_unit(owner)
    app.v6_workshop('merge')
    app.v6_pick_unit(twin['uid'])
    yield '19f-v6-shop-merge'
    app.v6_confirm()
    # 분기 전직: 2성이 된 유닛의 두 갈래.
    app.v6_workshop('promote')
    yield '19g-v6-shop-promote'
    app.v6_cancel()
    # 증강 각인 교체 확인: 이미 증강이 있는 유닛에 다른 증강권을 새기려 한다.
    defs = list(units_v6.augment_defs(g))
    units_v6.unit(g, owner)['augment'] = defs[0]
    v6['augment_tokens'] = [defs[1]]
    v6['augment_offer'] = []
    app.v6_workshop('imprint')
    app.v6_imprint(defs[1])
    app.notice_until = 0
    yield '19h-v6-shop-imprint-confirm'
    app.v6_cancel()
    # 빈자리 없음: 네 칸이 다 찬 상태에서 소환하면 교체 대상을 고른다.
    while len(v6['units']) < units_v6.capacity(g):
        row = units_v6._new_unit(g, 'jangseung_jigi')
        units_v6._place(g, row)
    app.v6_summon()
    app.notice_until = 0
    yield '19i-v6-shop-replace'
    app.v6_cancel()
    g.v6 = False


def traces(app):
    """실제 폰트로 측정한 그리기 정보. 사용자 테스트에서만 호출한다."""
    result = []
    for name in scenes(app):
        app.render()
        result.append((name, deepcopy(app.ui_v2_trace)))
    return result
