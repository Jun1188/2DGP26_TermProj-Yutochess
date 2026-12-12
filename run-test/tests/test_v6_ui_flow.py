"""v6 화면 흐름(2026-12-12): 판 시작 v6 켜기, 이동 사건 알림, 상점 소환·공방, 길잡이 베팅, 드롭 장착.

창 없이 App 콜백과 View가 등록한 클릭 영역만 쓴다(test_screen_flow와 같은 방식). 엔진 규칙 자체는
tests/test_v6_units.py·test_v6_loot_waves.py가 검사하고, 여기서는 화면 조작이 계약 함수에 바르게 닿는지 본다.
"""
from types import SimpleNamespace
from unittest.mock import Mock
import time
import unittest

from app import App
from layout import Rect
from ui_v2 import View, josa, v6_trigger_text
import loot_skills
import units_v6


class _Keys(SimpleNamespace):
    def __getattr__(self, name):
        return -1


class V6UiFlowTests(unittest.TestCase):
    def setUp(self):
        a = self.app = App()
        a.splash = None
        a.reduced = True
        a.sound.enabled = False
        a.p = _Keys(SDLK_RETURN=13, SDLK_SPACE=32, SDLK_ESCAPE=27, SDLK_TAB=9)
        a._text_size = lambda value, *args, **kwargs: (len(str(value)) * 9, 18)
        a._fit_text = lambda value, *args, **kwargs: str(value)
        for name in ('box', 'panel_box', 'sprite_frame', 'shade'):
            setattr(a, name, Mock())
        a.load_ui_asset = Mock(return_value=None)  # 창 없이: 그림은 없다고 보고 도형·글자로 그린다
        a.game.v6 = True
        a.game.start(prepare=True, select_rounds=True)
        self.g = a.game
        self.v6 = self.g.state['v6']

    # ── 도우미 ──────────────────────────────────────────
    def start_turn(self):
        a, g = self.app, self.g
        a.choose_round(0)
        a.choose_risk('standard')
        a.continue_round()
        g.draw_hand()
        g.reveal_hand()
        self.assertEqual(g.state['phase'], 'SELECT')

    def to_shop(self, budget=200, coins=20):
        a, g = self.app, self.g
        self.start_turn()
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        a.primary()
        self.assertEqual(g.state['phase'], 'SHOP')
        self.v6 = g.state['v6']
        self.v6['summon']['budget'] = budget
        g.state['coins'] = coins

    def view(self, method, *args):
        """View를 그리기 없이 실행해 trace 버튼과 실제 클릭 콜백을 짝짓는다."""
        a = self.app
        a.buttons, a.overlay_buttons = [], []
        v = View(a, time.monotonic())
        v.frame = v.stretch = Mock()
        v.text = Mock()
        v.image = Mock(return_value=True)
        v.pulse_outline = Mock()
        getattr(v, method)(*args)
        return v

    def click(self, v, label, region=None):
        a = self.app
        button = next(b for b in v.trace['buttons'] if b['text'] == label and (region is None or b['region'] == region))
        self.assertTrue(button['enabled'], label)
        r = button['rect']
        hit = next(b for b in a.overlay_buttons + a.buttons if b[:4] == (r.x, r.y, r.w, r.h))
        a.activate(hit[4])

    def labels(self, v, region=None):
        return [b['text'] for b in v.trace['buttons'] if region is None or b['region'] == region]

    # ── 켜기·사건 ────────────────────────────────────────
    def test_real_game_start_turns_v6_on_but_tests_and_scenes_stay_off(self):
        a = App()
        a.sound.enabled = False
        self.assertTrue(a.v6)
        a.loaded_art = {key: True for key in a.game.data['presentation']['sprites']['objects']}
        a.load_card_back = Mock()
        a.reduced = True
        a.pick_starter(a.game.data['starterDecks'][0]['id'])
        a.begin_loading()
        a.tick_loading(time.monotonic())
        self.assertIsNone(a.splash)
        self.assertIsNotNone(a.game.state.get('v6'))
        self.assertTrue(a.game.state['v6']['field'])
        off = App()
        off.game.start(prepare=True, select_rounds=True)
        self.assertNotIn('v6', off.game.state)  # 테스트·검토 장면이 직접 시작하면 v6 이전 규칙 그대로

    def test_move_generator_events_become_notices_once(self):
        a = self.app
        self.start_turn()
        frames = (dict(type='loot', title='씻김방울', delta=0, pos='3', seq=7, rarity='legendary', where='pending',
                       gear=dict(name='씻김방울')),
                  dict(type='wave_warning', title='철갑 장승', delta=0, pos='7', node='7', name='철갑 장승',
                       remaining=1, seq=8),
                  dict(type='wave_spawn', title='철갑 장승', delta=0, pos='7', node='7', name='철갑 장승', seq=9))
        a.action = (frame for frame in frames)
        a.advance_animation()
        self.assertIn('씻김방울', a.action_fx['title'])
        self.assertIn('전설', a.action_fx['title'])
        self.assertIn('가방이 가득', a.action_fx['title'])
        a.advance_animation()
        self.assertIn('증원 예고', a.action_fx['title'])
        a.advance_animation()
        self.assertIn('증원 등장', a.action_fx['title'])
        self.assertEqual(a.v6_seen_seq, 9)
        # 상태에 같은 seq가 남아 있어도 다시 알리지 않는다.
        self.v6['events'] = [dict(type='loot', seq=9, from_enemy='alleyDokkaebi', gear=dict(name='중복'))]
        a.notice_text = ''
        a.consume_v6_events()
        self.assertEqual(a.notice_text, '')

    def test_state_events_outside_moves_are_announced(self):
        a = self.app
        units_v6.emit(self.g, dict(type='augment_offer', options=['jeomji', 'eotbak']))
        a.consume_v6_events()
        self.assertIn('증강 선택지', a.notice_text)
        units_v6.emit(self.g, dict(type='guide_result', target='3', hit=True, hand='geol'))
        a.consume_v6_events()
        self.assertEqual(a.notice_text, '길잡이 적중!')

    # ── 상점 소환 ────────────────────────────────────────
    def test_workshop_tab_and_summon_through_clicks(self):
        a = self.app
        self.to_shop()
        shop = self.view('shop')
        self.assertIn('유닛 공방', self.labels(shop, 'menu-action'))
        self.click(shop, '유닛 공방')
        self.assertEqual(a.v6_ui['tab'], 'units')
        work = self.view('shop')
        self.assertEqual(work.trace['regions']['workshop'], Rect(304, 96, 960, 140))
        self.assertEqual(sum(b['primary'] for b in work.trace['buttons']), 1)  # 주 행동은 다음 라운드 하나
        before = len(self.v6['units'])
        self.click(work, '유닛 소환 · 무료')
        self.assertEqual(len(self.v6['units']), before + 1)
        self.assertTrue(self.v6['summon']['free_used'])
        self.assertIn('소환', a.notice_text)
        paid = self.view('shop')
        self.click(paid, '유닛 소환 · 40점')
        self.assertEqual(self.v6['summon']['budget'], 160)

    def test_codex_target_and_lever_items(self):
        a, g = self.app, self.g
        self.to_shop()
        a.v6_tab('units')
        a.v6_cycle_codex()
        target = self.v6['summon']['codex']
        self.assertIsNotNone(target)
        self.assertIn(units_v6.archetype(g, target)['name'], a.notice_text)
        coins = g.state['coins']
        a.v6_toggle_item('jangdanpae')  # 없으면 2냥에 사서 켠다
        self.assertEqual(g.state['coins'], coins - g.price(2))
        self.assertTrue(a.v6_ui['jangdanpae'])
        self.v6['summon']['free_used'] = True
        result = a.v6_summon()
        self.assertTrue(result['ok'])
        self.assertEqual(result['family'], 'jangdan')  # 장단패: 계열 고정
        self.assertNotIn('jangdanpae', self.v6['items'])
        self.assertFalse(a.v6_ui['jangdanpae'])
        self.v6['items'].append('silver_ring')
        a.v6_toggle_item('silver_ring')
        sidebar = self.view('v6_sidebar')
        texts = [c.args[2] for c in sidebar.text.call_args_list]
        self.assertIn('희귀 40% · 영웅 5%', texts)  # 은가락지 켬: 일반 15%p → 희귀

    def test_full_roster_summon_asks_for_replacement(self):
        a, g = self.app, self.g
        self.to_shop()
        a.v6_tab('units')
        while len(self.v6['units']) < units_v6.capacity(g):
            units_v6._place(g, units_v6._new_unit(g, 'jangseung_jigi'))
        result = a.v6_summon()
        self.assertEqual(result['reason'], 'need_replace')
        self.assertEqual(a.v6_ui['mode'], 'replace')
        card = self.view('v6_unit_card', 2, self.v6['bench'][0], '대기')
        self.assertIn('교체하기', self.labels(card))
        leaving = self.v6['bench'][0]
        self.click(card, '교체하기')
        self.assertIsNone(units_v6.unit(g, leaving))
        self.assertEqual(len(self.v6['units']), units_v6.capacity(g))
        self.assertIsNone(a.v6_ui['mode'])

    # ── 공방 4종·자리 교체 ─────────────────────────────────
    def test_sacrifice_needs_material_and_raises_mastery(self):
        a, g = self.app, self.g
        self.to_shop()
        a.v6_tab('units')
        owner = self.v6['field'][0]
        material = units_v6._new_unit(g, 'jangseung_jigi')
        units_v6._place(g, material)
        a.v6_pick_unit(owner)
        a.v6_workshop('sacrifice')
        ops = self.view('v6_operation_row')
        confirm = next(b for b in ops.trace['buttons'] if b['text'].startswith('제물 확정'))
        self.assertFalse(confirm['enabled'])  # 재료를 고르기 전에는 확정할 수 없다
        self.assertFalse(a.v6_material_ok(owner))
        a.v6_pick_unit(material['uid'])
        self.assertEqual(a.v6_ui['material'], material['uid'])
        coins = g.state['coins']
        a.v6_confirm()
        self.assertIsNone(units_v6.unit(g, material['uid']))
        self.assertEqual(units_v6.mastery_of(units_v6.unit(g, owner)), 1)
        self.assertEqual(g.state['coins'], coins - g.price(1))
        self.assertIsNone(a.v6_ui['mode'])

    def test_last_field_unit_is_never_a_sacrifice_material(self):
        a, g = self.app, self.g
        self.to_shop()
        a.v6_tab('units')
        self.v6['field'] = self.v6['field'][:1]
        bench = units_v6._new_unit(g, 'jangseung_jigi')
        self.v6['bench'].append(bench['uid'])
        a.v6_pick_unit(bench['uid'])
        a.v6_workshop('sacrifice')
        self.assertFalse(a.v6_material_ok(self.v6['field'][0]))

    def test_merge_then_promote_then_imprint_with_confirm(self):
        a, g = self.app, self.g
        self.to_shop()
        a.v6_tab('units')
        owner = self.v6['field'][0]
        twin = units_v6._new_unit(g, units_v6.unit(g, owner)['archetype_id'])
        self.v6['bench'].append(twin['uid'])
        a.v6_pick_unit(owner)
        a.v6_workshop('merge')
        self.assertTrue(a.v6_material_ok(twin['uid']))
        a.v6_pick_unit(twin['uid'])
        context = self.view('v6_context_row')
        chip = [c.args[2] for c in context.text.call_args_list]
        self.assertTrue(any('★2 승급' in t for t in chip))
        a.v6_confirm()
        self.assertEqual(units_v6.unit(g, owner)['star'], 2)
        # 2성이 되면 두 갈래 전직 버튼이 생긴다.
        a.v6_workshop('promote')
        self.assertEqual(a.v6_ui['mode'], 'promote')
        ops = self.view('v6_operation_row')
        branches = [b['text'] for b in ops.trace['buttons'] if b['text'].startswith('전직 · ')]
        self.assertEqual(len(branches), 2)
        self.click(ops, branches[0])
        self.assertIsNotNone(units_v6.unit(g, owner)['promoted_from'])
        # 증강 각인: 빈 칸이면 바로, 교체면 확인 단계를 거친다.
        defs = list(units_v6.augment_defs(g))
        self.v6['augment_tokens'] = [defs[0], defs[1]]
        a.v6_workshop('imprint')
        a.v6_imprint(defs[0])
        self.assertEqual(units_v6.unit(g, owner)['augment'], defs[0])
        a.v6_workshop('imprint')
        a.v6_imprint(defs[1])
        self.assertEqual(units_v6.unit(g, owner)['augment'], defs[0])  # 아직 안 바뀜
        self.assertEqual(a.v6_ui['confirm']['augment'], defs[1])
        ops = self.view('v6_operation_row')
        self.click(ops, f"바꾸기 확정 · {units_v6.augment_defs(g)[defs[1]]['name']}")
        self.assertEqual(units_v6.unit(g, owner)['augment'], defs[1])

    def test_promote_and_imprint_are_refused_until_ready(self):
        a = self.app
        self.to_shop()
        a.v6_tab('units')
        a.v6_workshop('promote')
        self.assertIsNone(a.v6_ui['mode'])
        self.assertIn('2성', a.notice_text)
        a.v6_workshop('imprint')
        self.assertIsNone(a.v6_ui['mode'])
        self.assertIn('증강권', a.notice_text)

    def test_swap_and_augment_offer_and_bag_equip(self):
        a, g = self.app, self.g
        self.to_shop()
        a.v6_tab('units')
        bench = units_v6._new_unit(g, 'jangseung_jigi')
        self.v6['bench'].append(bench['uid'])
        a.v6_pick_unit(bench['uid'])
        a.v6_workshop('swap')
        self.assertIn(bench['uid'], self.v6['field'])
        self.v6['augment_offer'] = units_v6.offer_augments(g)
        row = self.view('v6_bag_row')
        offer = [b['text'] for b in row.trace['buttons'] if b['text'].startswith('증강 받기')]
        self.assertEqual(len(offer), 2)
        self.click(row, offer[0])
        self.assertEqual(len(self.v6['augment_tokens']), 1)
        self.assertEqual(self.v6['augment_offer'], [])
        gear = loot_skills.gear_from_drop(g, loot_skills._make_drop(g, 50, '3', 'well', 'common'))
        self.v6['bag'] = [gear]
        row = self.view('v6_bag_row')
        self.click(row, f"가방1 · {gear['name']}")
        self.assertEqual(units_v6.unit(g, bench['uid'])['learned']['name'], gear['name'])
        self.assertEqual(self.v6['bag'], [])

    def test_unit_card_shows_skill_trigger_and_learned_skill(self):
        g = self.g
        sig = loot_skills.skill_defs(g)['return_path']
        self.assertEqual(v6_trigger_text(g, sig), '빽도 방어 · 모 공격')
        self.assertEqual(v6_trigger_text(g, loot_skills.skill_defs(g)['steady_beat']), '도·개 공격')
        self.assertEqual(v6_trigger_text(g, loot_skills.skill_defs(g)['flame_rite']), '걸 공격 · 삼연')
        self.assertEqual((josa('점지'), josa('엇박')), ('점지가', '엇박이'))
        self.to_shop()
        uid = self.v6['field'][0]
        units_v6.unit(g, uid)['learned'] = loot_skills.gear_from_drop(
            g, loot_skills._make_drop(g, 51, '3', 'thorns', 'epic'))
        card = self.view('v6_unit_card', 0, uid, '출전')
        texts = [c.args[2] for c in card.text.call_args_list]
        roles = [c.kwargs.get('role') for c in card.text.call_args_list]
        self.assertIn('도·개 공격', texts)
        self.assertIn('shop-intro', roles)
        self.assertTrue(any(t.startswith('범의 포효') for t in texts))

    # ── 드롭 대기 ────────────────────────────────────────
    def test_pending_loot_popup_blocks_and_resolves_by_click(self):
        a, g = self.app, self.g
        self.start_turn()
        self.v6['bag'] = [loot_skills.gear_from_drop(g, loot_skills._make_drop(g, 60 + k, '3', 'well', 'common'))
                          for k in range(2)]
        pending = loot_skills.gear_from_drop(g, loot_skills._make_drop(g, 62, '3', 'well', 'epic'))
        self.v6['pending_loot'] = pending
        popup = self.view('v6_loot_popup', Rect(784, 292, 472, 392))
        labels = self.labels(popup, 'inventory')
        self.assertEqual(labels[-1], '포기')
        self.assertTrue(any(t.startswith('장착 · ') for t in labels))
        self.assertEqual(sum(t.startswith('교체 · ') for t in labels), 2)
        self.assertEqual(a.overlay_buttons[-1][:4], (0, 0, 1280, 900))  # 고르기 전엔 다른 조작을 막는다
        self.click(popup, next(t for t in labels if t.startswith('교체 · ')), 'inventory')
        self.assertIsNone(self.v6['pending_loot'])
        self.assertEqual([g['name'] for g in self.v6['bag']].count(pending['name']), 1)
        self.assertEqual(len(self.v6['bag']), 2)
        self.v6['pending_loot'] = pending
        uid = self.v6['field'][0]
        a.v6_resolve_loot('equip', uid)
        self.assertEqual(units_v6.unit(g, uid)['learned']['name'], pending['name'])
        self.v6['pending_loot'] = pending
        a.v6_resolve_loot('leave')
        self.assertIsNone(self.v6['pending_loot'])

    # ── 길잡이 ──────────────────────────────────────────
    def test_guide_bet_by_board_click_preview_and_confirm(self):
        a, g = self.app, self.g
        self.start_turn()
        g.active()['carry'] = 25
        g.touch()
        board = self.view('v6_bet_targets')
        self.assertTrue(a.buttons)  # 선택 단계: 보드 칸마다 44px 누름 영역
        target = next(n['id'] for n in g.board['nodes'] if not n.get('aliasOf') and n['id'] not in g.obstacles
                      and 0 < units_v6.bet_preview(g, n['id'])['before'] < 1)
        x, y = a.xy(target)
        hit = next(b for b in a.buttons if b[0] <= x <= b[0] + b[2] and b[1] <= y <= b[1] + b[3])
        a.activate(hit[4])
        self.assertEqual(a.v6_ui['bet_target'], target)
        preview = a.v6_bet_preview()
        self.assertGreater(preview['after'], preview['before'])
        bar = self.view('v6_guide_bar')
        self.assertEqual(self.labels(bar, 'guide'), ['베팅 · 10점', '취소'])
        texts = [c.args[2] for c in bar.text.call_args_list]
        self.assertTrue(any(f"{round(preview['before'] * 100)}% → {round(preview['after'] * 100)}%" in t for t in texts))
        pool = g.rethrow_pool()
        self.click(bar, '베팅 · 10점')
        self.assertEqual(self.v6['bet']['target'], target)
        self.assertEqual(g.rethrow_pool(), pool - 10)
        self.assertIsNone(a.v6_ui['bet_target'])
        self.assertFalse(a.v6_bet_open())  # 한 투척에 한 번만
        bar = self.view('v6_guide_bar')
        self.assertEqual(self.labels(bar, 'guide'), [])

    def test_guide_rejects_unreachable_and_unaffordable(self):
        a, g = self.app, self.g
        self.start_turn()
        g.active()['carry'] = 0
        g.touch()
        target = next(n['id'] for n in g.board['nodes'] if not n.get('aliasOf') and n['id'] not in g.obstacles
                      and units_v6.bet_preview(g, n['id'])['reachable'])
        a.v6_bet_pick(target)
        if g.rethrow_pool() < 10:
            bar = self.view('v6_guide_bar')
            bet = next(b for b in bar.trace['buttons'] if b['text'].startswith('베팅'))
            self.assertFalse(bet['enabled'])
        far = next((n['id'] for n in g.board['nodes'] if not n.get('aliasOf') and n['id'] not in g.obstacles
                    and not units_v6.bet_preview(g, n['id'])['reachable']), None)
        if far is not None:
            a.v6_bet_pick(far)
            self.assertFalse(a.v6_bet_preview()['reachable'])
            a.v6_bet_confirm()
            self.assertIsNone(self.v6['bet'])
        a.v6_bet_pick(a.v6_ui['bet_target'])  # 같은 칸을 다시 누르면 해제
        self.assertIsNone(a.v6_ui['bet_target'])

    def test_starter_choice_and_match_view_hud_in_seeded_match(self):
        # 2026-12-12: U01 시작 유닛 선택 + U02 match_view 라운드/상점/플레이 HUD + B07 예상 표기.
        import procgen_v6
        from engine import Game
        a = self.app
        a.game = Game(v6=True, seed=0x1234ABCD)
        g = a.game
        g.start(starter=g.data['starterDecks'][0]['id'], prepare=True, select_rounds=True, seeded_match=True)
        mv = procgen_v6.match_view(g)
        self.assertIsNotNone(mv)
        self.assertTrue(a.v6_choose_starter('jangseung_jigi'))
        cur_uid = g.state['v6']['field'][0]
        self.assertEqual(units_v6.unit(g, cur_uid)['archetype_id'], 'jangseung_jigi')
        rv = self.view('rounds')
        texts = [c.args[2] for c in rv.text.call_args_list]
        self.assertTrue(any(mv['seed_hex'] in t for t in texts))
        self.assertTrue(any(mv['rounds'][0]['badge'] in t for t in texts))
        a.choose_round(0)
        a.choose_risk('standard')
        a.continue_round()
        g.draw_hand()
        g.reveal_hand()
        a.v6_ui['trait_open'] = False
        tv = self.view('v6_trait_badge')
        self.assertTrue(any(mv['rounds'][0]['badge'] in b['text'] for b in tv.trace['buttons']))
        a.v6_toggle_trait()
        tv2 = self.view('v6_trait_badge')
        detail_texts = [c.args[2] for c in tv2.text.call_args_list]
        self.assertTrue(any(mv['rounds'][0]['name'] in t for t in detail_texts))
        g.active()['carry'] = 20
        g.touch()
        target = next(n['id'] for n in g.board['nodes'] if not n.get('aliasOf') and n['id'] not in g.obstacles
                      and units_v6.bet_preview(g, n['id']).get('estimated')
                      and units_v6.bet_preview(g, n['id']).get('reachable'))
        a.v6_bet_pick(target)
        bar = self.view('v6_guide_bar')
        bar_texts = [c.args[2] for c in bar.text.call_args_list]
        self.assertTrue(any('예상' in t for t in bar_texts))

    def test_workshop_and_pending_loot_block_background_number_keys(self):
        # 2026-12-12: B04 공방 탭 숫자키 결제 차단, B05 드롭 대기창 전용 포커스·배경 단축키 차단.
        a, g = self.app, self.g
        self.to_shop()
        coins_before = g.state['coins']
        a.v6_tab('units')
        a.handle_key(ord('1'))
        self.assertEqual(g.state['coins'], coins_before)
        a.v6_tab('goods')
        g.advance_round()
        a.choose_round(1)
        a.choose_risk('standard')
        a.continue_round()
        g.draw_hand()
        g.reveal_hand()
        g.state['v6']['pending_loot'] = loot_skills.gear_from_drop(
            g, loot_skills._make_drop(g, 99, '3', 'well', 'rare'))
        called = []
        a.buttons = [(0, 0, 10, 10, lambda: called.append('bg'))]
        a.loot_buttons = [(0, 0, 10, 10, lambda: called.append('loot'))]
        a.handle_key(ord('1'))
        a.handle_key(a.p.SDLK_TAB)
        a.handle_key(a.p.SDLK_RETURN)
        self.assertEqual(called, ['loot'])

    def test_unwarned_queue_wave_is_not_highlighted(self):
        # 2026-12-12: U03 warned=False 증원 후보는 강조하지 않고 warned=True만 강조한다.
        a, g = self.app, self.g
        self.start_turn()
        wave = g.state['v6']['wave']
        wave.clear()
        wave.update(clock=0, spawned=0, queue=[dict(node='5', enemy='ironJangseung', at=3, warned_at=None)],
                    extra=[], reinforce=None, next_at=None, next_node=None)
        ov = self.view('v6_board_marks', 32)
        self.assertFalse(any(c.args[0] == 'v6/intent-summon.png' for c in ov.image.call_args_list))
        wave['queue'][0]['warned_at'] = 0
        ov2 = self.view('v6_board_marks', 32)
        self.assertTrue(any(c.args[0] == 'v6/intent-summon.png' for c in ov2.image.call_args_list))

    def test_unified_inventory_opens_with_v6_bag_and_equips_and_escape_closes(self):
        # 2026-12-12: 소모품이 0개여도 v6 가방·패·유물이 있으면 소지품이 열리고 즉시 장착·ESC 닫기가 된다.
        a, g = self.app, self.g
        self.start_turn()
        g.state['inventory'] = []
        gear = loot_skills.gear_from_drop(g, loot_skills._make_drop(g, 81, '3', 'well', 'common'))
        self.v6['bag'] = [gear]
        self.v6['items'] = ['silver_ring']
        g.state['relics'] = ['brass_bell']
        act = self.view('play_actions')
        inv_btn = next(b for b in act.trace['buttons'] if b['text'].startswith('소지품'))
        self.assertEqual(inv_btn['text'], '소지품 3')
        self.assertTrue(inv_btn['enabled'])
        a.toggle_inventory()
        self.assertTrue(a.inventory_open)
        inv = self.view('inventory')
        equip_lbl = next(b['text'] for b in inv.trace['buttons'] if b['text'].startswith('장착 · '))
        self.click(inv, equip_lbl, 'inventory')
        uid = self.v6['field'][0]
        self.assertEqual(units_v6.unit(g, uid)['learned']['name'], gear['name'])
        self.assertEqual(self.v6['bag'], [])
        a.handle_key(a.p.SDLK_ESCAPE)
        self.assertFalse(a.inventory_open)

    def test_tile_inspector_and_gm_spotlight_overlay(self):
        # 2026-12-12: 칸 클릭 설명(메리트/디메리트)과 GM 오버레이 목표 칸 스포트라이트.
        a, g = self.app, self.g
        self.start_turn()
        tile = g.plan_now()['tiles'][0]
        a.v6_inspect_tile(tile['pos'])
        insp = self.view('v6_tile_inspector')
        texts = [c.args[2] for c in insp.text.call_args_list]
        self.assertTrue(any(('[메리트]' in t or '[디메리트]' in t) for t in texts))
        a.handle_key(a.p.SDLK_ESCAPE)
        self.assertIsNone(a.inspected_tile)
        a.action_fx = dict(type='master', line='길목을 바꾸겠소', pos=tile['pos'])
        a.gm_voice = dict(kind='event', event='change', line='길목을 바꾸겠소', start=0.0, spoken=0,
                          pos=tile['pos'], polarity='merit')
        gm = self.view('gm_overlay')
        self.assertEqual(len(gm.trace['spotlight']), 1)

    def test_combat_displays_equipped_skills_and_trigger_preview(self):
        # 2026-12-12: 전투 화면 하단 장착 기술 바와 족보 발동 미리보기(⚡) 표시.
        a, g = self.app, self.g
        self.start_turn()
        boss = g.state['guards'][0]
        g.start_combat(g.active(), boss)
        combat = g.state['combat']
        roll = dict(hand=g.hands['do'], combo=None, steps=1, combo_bonus=0, points=1,
                    items=list(g.state['hand'][:4]), faces=['flat', 'back', 'back', 'back'])
        combat.update(stage='choose', roll=roll)
        view = self.view('combat')
        texts = [c.args[2] for c in view.text.call_args_list]
        self.assertTrue(any('대표:' in t or '습득:' in t for t in texts))
        self.assertTrue(any('⚡' in t for t in texts))


if __name__ == '__main__':
    unittest.main()
