"""Screen-independent flow checks without SDL or a game window."""
from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

from app import App
from sound import Sound, VOICE_GAIN
from ui_v2 import View


class _Keys(SimpleNamespace):
    def __getattr__(self, name):
        return -1


class ScreenFlowTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.splash = None
        self.app.reduced = True
        self.app.sound.enabled = False
        self.app.p = _Keys(SDLK_RETURN=13, SDLK_SPACE=32, SDLK_ESCAPE=27, SDLK_TAB=9, SDLK_m=109, SDLK_r=114)
        self.drawn = []
        def text(x, y, value, *args, **kwargs):
            self.drawn.append((x, y, str(value)))
        for name in ('text', 'text_center', 'text_right'):
            setattr(self.app, name, text)
        self.app.text_in_box = lambda x, y, w, h, value, *a, **k: text(x, y, value)
        self.app._text_size = lambda value, *a, **k: (len(str(value)) * 9, 18)
        for name in ('box', 'panel_box', 'sprite_frame'):
            setattr(self.app, name, Mock())
        self.app.draw_ui_img = Mock(return_value=True)
        self.app.game.start(prepare=True, select_rounds=True)

    def clear_round(self, index):
        g = self.app.game
        self.assertTrue(g.choose_round(index))
        self.assertTrue(g.set_risk('standard'))
        self.assertTrue(g.start_round())
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        self.assertEqual(g.state['phase'], 'REWARD')

    def test_act_one_rewards_open_shop_before_each_next_round(self):
        g = self.app.game
        for index, round_id in enumerate(('1-1', '1-2', '1-3')):
            self.assertEqual(g.row['id'], round_id)
            self.clear_round(index)
            self.app.primary()
            if round_id == '1-3':
                break
            self.assertEqual(g.state['phase'], 'SHOP')
            self.app.shop_exit_action('다음 라운드')[1]()
            self.assertEqual(g.state['phase'], 'ROUND')
        self.assertEqual(g.state['phase'], 'DEMO_END')  # 데모는 1-3에서 끝난다

    def test_unfocused_confirm_never_exits_shop(self):
        self.clear_round(0)
        self.app.primary()
        self.app.key_focus = None
        for key in (13, 32, 13, 32):
            self.app.handle_key(key)
            self.assertEqual(self.app.game.state['phase'], 'SHOP')

    def start_turn(self):
        a, g = self.app, self.app.game
        a.choose_round(0)
        a.choose_risk('standard')
        a.enter_and_draw()
        self.assertEqual(g.state['phase'], 'REVEAL')
        a.primary()
        self.assertEqual(g.state['phase'], 'SELECT')
        return g.state

    def test_draw_registers_deck_and_uses_outline_when_highlight_is_missing(self):
        a = self.app
        a.choose_round(0)
        a.choose_risk('standard')
        a.continue_round()
        a.draw_deck_cover = Mock()
        view = View(a, 1.0)
        view.image = Mock(return_value=False)
        view.hand()
        view.image.assert_called_once_with('v4-fx-deck-ready.png', 42, 86, 4, 0, scale=1)
        self.assertTrue(a.draw_deck_cover.call_args.kwargs['clickable'])
        self.assertEqual(a.box.call_count, 2)

    def test_slot_lever_uses_only_unlocked_sticks_and_confirm_opens_move(self):
        a, g = self.app, self.app.game
        s = self.start_turn()
        for index, uid in enumerate(s['hand'][:4]):
            a.open_card_menu(uid)
            a.card_menu_action(uid, 'select')
            # 2026-12-07: 1칸 이상 선택하면 레버로 부분 투척이 가능하다.
            self.assertTrue(a.lever_ready(), index)
        with patch.object(a, 'forced_hand', return_value='geol'):
            a.pull_lever()
        self.assertEqual(s['phase'], 'RETHROW')
        a.tick_motion(a.throw_until)
        self.assertEqual(s['locked'], [True] * 4)
        self.assertFalse(a.lever_ready())
        g.active()['carry'] = 10  # 2026-12-07: 다시 던지기는 보유/확정 점수 5점이 필요하다.
        uid = s['rolled'][-1]
        # 다시 던지기 단계에서 패를 누르면 메뉴 없이 바로 잠금이 풀린다(2026-12-06).
        a.open_card_menu(uid)
        self.assertIsNone(a.card_menu)
        self.assertFalse(s['locked'][-1])
        self.assertTrue(a.lever_ready())
        before_faces = s['roll_faces'][:-1]
        before_left = s['rethrows_left']
        with patch.object(g, 'random', return_value=.999999):
            a.pull_lever()
        self.assertEqual(s['roll_batch']['items'], [uid])
        self.assertEqual(s['roll_faces'][:-1], before_faces)
        self.assertEqual(s['locked'], [True] * 4)
        self.assertEqual(s['rethrows_left'], before_left - 1)
        a.tick_motion(a.throw_until)
        a.confirm_toss()
        self.assertEqual(s['phase'], 'MOVE')
        routes = g.route_options()
        self.assertGreaterEqual(len(routes), 2)
        route = routes[1]
        with patch.object(a, 'move') as move:
            a.pick_destination(route)
            self.assertEqual(a.key_route, route)
            move.assert_not_called()
            a.pick_destination(route)
            move.assert_called_once_with(route)
        a.toggle_map()
        a.toggle_map()
        self.assertTrue(a.map_overview)

    def test_combat_roll_has_to_be_confirmed(self):
        a, g = self.app, self.app.game
        s = self.start_turn()
        guard = next(guard for guard in s['guards'] if guard['hp'] > 0)
        self.assertTrue(g.start_combat(g.active(), guard))
        # 2026-12-07: 전투 차례는 덱을 눌러 패를 채우며 시작한다(카드가 덱에서 날아온다).
        self.assertTrue(g.in_combat_stage('draw'))
        a.combat_draw()
        self.assertTrue(g.in_combat_stage('select'))
        self.assertFalse(a.lever_ready())  # 카드가 날아오는 동안은 던질 수 없다
        a.tick_motion(a.drawing_until)
        for uid in s['hand'][:4]:
            a.open_card_menu(uid)
            a.card_menu_action(uid, 'select')
        self.assertTrue(g.in_combat_stage('select'))
        self.assertFalse(g.combat_preview()['ready'])
        with patch.object(a, 'forced_hand', return_value='geol'):
            a.pull_lever()
        a.tick_motion(a.throw_until)
        self.assertTrue(g.in_combat_stage('rethrow'))
        self.assertFalse(g.combat_preview()['ready'])
        uid = s['rolled'][0]
        g.active()['carry'] = 10  # 2026-12-07: 전투 다시 던지기도 5점이 필요하다.
        a.open_card_menu(uid)  # 누르면 바로 잠금/풀기가 바뀐다.
        with patch.object(g, 'random', return_value=0.5):  # 꽝(0.12)·코인(0.1) 없이 다시 던진다.
            a.pull_lever()
        a.tick_motion(a.throw_until)
        self.assertEqual(s['roll_batch']['items'], [uid])
        a.confirm_toss()
        self.assertTrue(g.in_combat_stage('choose'))
        preview = g.combat_preview()
        self.assertTrue(preview['ready'])
        self.assertEqual(preview['attack_damage'],
                         int((preview['group_attack'] + preview['buff']) * preview['points'] / g.rules['scoringV4']['combatDamageDiv'] + .5))
        self.assertEqual(preview['defend_block'], preview['points'] * 2)
        # 2026-12-07: 내 공격 뒤 적 차례. 양쪽 모두 떠오르는 수치가 나오고, 적 차례 동안 조작이 막힌다.
        guard['hp'] = 10 ** 6
        a.reduced = False  # 연출 시간을 실제로 두는 경우를 본다
        thrown = list(s['rolled'])
        a.combat_action('attack')
        self.assertTrue(a.enemy_turn_active())
        self.assertEqual({p['side'] for p in a.combat_popups}, {'enemy', 'player'})
        self.assertEqual(len(a.enemy_turn['faces']), 4)
        self.assertTrue(g.in_combat_stage('draw'))
        hand = list(s['hand'])
        a.combat_draw()  # 적 차례 중에는 뽑히지 않는다
        self.assertEqual(s['hand'], hand)
        a.enemy_turn['until'] = 0
        a.combat_draw()
        self.assertTrue(g.in_combat_stage('select'))
        self.assertEqual(len(s['hand']), g.rules['handSize'])
        self.assertTrue(s['last_draw'])
        self.assertFalse(set(thrown) & set(s['hand']))  # 던진 패는 덱이 남아 있는 동안 돌아오지 않는다

    def test_inventory_entry_and_item_use_through_click_callbacks(self):
        a = self.app
        s = self.start_turn()
        s['inventory'] = ['luck']
        view = View(a, 1.0)
        view.frame = view.text = Mock()
        view.image = Mock(return_value=True)
        view.play_actions()
        callbacks = dict(zip((b['text'] for b in view.trace['buttons']), (b[4] for b in a.buttons)))
        a.activate(callbacks['소지품 1'])
        self.assertTrue(a.inventory_open)
        view.inventory()
        item_rect = next(b['rect'] for b in view.trace['buttons'] if b['region'] == 'inventory' and b['text'] != '닫기')
        item = next(b[4] for b in a.overlay_buttons if b[:4] == (item_rect.x, item_rect.y, item_rect.w, item_rect.h))
        a.activate(item)
        self.assertEqual(s['inventory'], [])
        self.assertAlmostEqual(s['turn_luck'], a.game.items['luck']['luck'])
        self.assertFalse(a.inventory_open)

    def test_gm_voice_and_babble_lookup_order(self):
        sound = Sound(enabled=True)
        self.assertEqual(sound.bank, 'm')
        loaded = []
        played = []
        sound._play = lambda wav, gain: played.append((wav, gain))

        def load_only(available):
            def loader(rel):
                loaded.append(rel)
                return rel if rel in available else None
            return loader

        sound._load = load_only({'sfx/gm-laugh.wav', 'voice/gm-laugh-1.wav'})
        sound.voice('gm-laugh')
        self.assertEqual(loaded, ['sfx/gm-laugh.wav'])
        self.assertEqual(played, [('sfx/gm-laugh.wav', VOICE_GAIN)])

        loaded.clear()
        played.clear()
        sound._load = load_only({'voice/gm-babble-m-1.wav', 'voice/gm-babble-a-4.wav'})
        sound.babble(' ')
        sound.babble('.')
        self.assertEqual(loaded, [])
        sound.babble('가')
        sound.babble('나')
        self.assertEqual(loaded, ['voice/gm-babble-m-1.wav', 'voice/gm-babble-m-4.wav',
                                  'sfx/gm-babble-m-4.wav', 'voice/gm-babble-a-4.wav'])
        self.assertEqual(played, [('voice/gm-babble-m-1.wav', VOICE_GAIN),
                                  ('voice/gm-babble-a-4.wav', VOICE_GAIN)])

    def test_hud_draws_before_round_starts(self):
        # 라운드 시작 전(투척·교체 값이 없는 상태)에도 HUD가 예외 없이 그려져야 한다.
        state = self.app.game.state
        for key in ('tosses', 'swaps'):
            state.pop(key, None)
        for phase in ('ROUND', 'TRAIT', 'PREP', 'SHOP'):
            state['phase'] = phase
            self.app.metrics()

    def test_partial_slot_toss_renders_tray_and_requires_score_for_rethrow(self):
        # 2026-12-07: 부분 슬롯 투척 상태의 tray 렌더와 다시 던지기 점수 부족 시 레버 잠금 확인.
        a, g = self.app, self.app.game
        s = self.start_turn()
        a.open_card_menu(s['hand'][0])
        a.picked_action('select')
        self.assertTrue(a.lever_ready())
        a.pull_lever()
        a.tick_motion(a.throw_until)
        self.assertEqual(s['phase'], 'SELECT')
        self.assertEqual(len(s['rolled']), 1)

        a.open_card_menu(s['hand'][0])
        a.picked_action('select')
        self.assertTrue(a.lever_ready())
        view = View(a, 1.0)
        view.frame = view.text = Mock()
        view.image = Mock(return_value=True)
        view.tray()
        labels = [b['text'] for b in view.trace['buttons'] if b['region'] == 'controls']
        self.assertEqual(labels[2], '확정')

        for uid in [u for u in s['hand'] if u not in s['selected']][:2]:
            g.select(uid)
        a.pull_lever()
        a.tick_motion(a.throw_until)
        self.assertEqual(s['phase'], 'RETHROW')
        g.toggle_lock(0)
        self.assertFalse(a.lever_ready())  # 점수 0 < 5점이므로 레버 비활성
        g.state['score'] = 5
        self.assertTrue(a.lever_ready())

    def test_partial_slot_toss_still_lifts_picked_hand_cards(self):
        # 2026-12-12 버그: 일부만 먼저 던진 뒤(rolled 비어 있지 않음) 남은 패를 집어도 PICK_LIFT가 0으로 덮여 올라가지 않았다.
        from layout import PICK_LIFT
        a, g = self.app, self.app.game
        a.reduced = True
        s = self.start_turn()
        a.open_card_menu(s['hand'][0])
        a.picked_action('select')
        a.pull_lever()
        a.tick_motion(a.throw_until)
        self.assertEqual(s['phase'], 'SELECT')
        self.assertEqual(len(s['rolled']), 1)

        picked_uid = s['hand'][0]
        other_uid = s['hand'][1]
        a.open_card_menu(picked_uid)
        self.assertIn(picked_uid, a.picked)
        rolled = {uid: (s['roll_faces'][i], s['locked'][i]) for i, uid in enumerate(s['rolled'])}
        uids = list(s['rolled']) + list(s['hand'])
        a.card_hitboxes = []
        a.buttons = []
        a.load_ui_asset = Mock(return_value=None)
        for fn in ('box', 'text_in_box', 'text_center', 'sprite_frame', 'draw_ui_img', 'draw_frame9', 'draw_pixel_sprite'):
            setattr(a, fn, Mock(return_value=False))
        a.hand_cards(1.0, selecting=True, dealing=False, uids=uids, rolled=rolled)
        by_uid = {uid: y for _, y, _, _, uid in a.card_hitboxes}
        base_y = dict((uid, y) for _, uid, _, y, _, _ in a.hand_layout(uids))
        self.assertEqual(by_uid[picked_uid], base_y[picked_uid] + PICK_LIFT)
        self.assertEqual(by_uid[other_uid], base_y[other_uid])

        # selecting=False(RETHROW 등)일 때는 남은 손패가 들리지 않는다.
        a.card_hitboxes = []
        a.hand_cards(1.0, selecting=False, dealing=False, uids=uids, rolled=rolled)
        by_uid_idle = {uid: y for _, y, _, _, uid in a.card_hitboxes}
        self.assertEqual(by_uid_idle[picked_uid], base_y[picked_uid])

    def test_move_phase_destination_double_click_moves_without_inspector_hijack(self):
        # 2026-12-12 버그: MOVE 단계에서 v6_bet_targets가 routes보다 먼저 등록돼 도착 칸 더블클릭이
        # 이동 대신 칸 설명(inspected_tile)으로 가로채여 이동할 수 없었다.
        a, g = self.app, self.app.game
        a.reduced = True
        s = self.start_turn()
        for uid in s['hand'][:4]:
            g.select(uid)
        g.toss(forced='gae')
        g.confirm_toss()
        self.assertEqual(s['phase'], 'MOVE')
        route = a.vm.route_options(g)[0]
        tx, ty = a.xy(route)
        for _ in range(2):
            a.buttons = []
            a.overlay_buttons = []
            view = View(a, 1.0)
            view.frame = view.text = view.pulse_outline = Mock()
            view.image = Mock(return_value=True)
            view.board()
            hit = next((b for b in a.buttons if b[0] <= tx <= b[0] + b[2] and b[1] <= ty <= b[1] + b[3]), None)
            self.assertIsNotNone(hit)
            a.activate(hit[4])
        self.assertIsNone(a.inspected_tile)
        self.assertNotEqual(s['phase'], 'MOVE')


if __name__ == '__main__':
    unittest.main()
