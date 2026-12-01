"""Screen decisions and input transitions without SDL or a game window."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from app import App


class ScreenFlowTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.splash = None
        self.app.p = SimpleNamespace(SDLK_RETURN=13, SDLK_SPACE=32, SDLK_ESCAPE=27,
                                     SDLK_TAB=9, SDLK_m=109, SDLK_r=114)
        self.drawn = []
        def text(x, y, value, *args, **kwargs):
            self.drawn.append((x, y, str(value), kwargs))
        for name in ('text', 'text_center', 'text_right'):
            setattr(self.app, name, text)
        self.app.text_in_box = lambda x, y, w, h, value, *args, **kwargs: text(x, y, value, *args, **kwargs)
        self.app._text_size = lambda value, *args, **kwargs: (len(str(value)) * 9, 18)
        for name in ('box', 'panel_box', 'sprite_frame'):
            setattr(self.app, name, Mock())
        self.app.draw_ui_img = Mock(return_value=True)
        self.app.game.start(prepare=True, select_rounds=True)

    def strings(self):
        return '\n'.join(row[2] for row in self.drawn)

    def clear_round(self, index):
        g = self.app.game
        self.assertTrue(g.choose_round(index))
        self.assertTrue(g.set_risk('standard'))
        self.assertTrue(g.start_round())
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        self.assertEqual(g.state['phase'], 'REWARD')

    def test_act_one_rewards_always_open_shop_before_next_round(self):
        g = self.app.game
        for index, round_id in enumerate(('1-1', '1-2', '1-3')):
            self.assertEqual(g.row['id'], round_id)
            self.clear_round(index)
            coins, reward = g.state['coins'], g.state['reward']['total']
            self.app.reward_actions()[0][1]()
            self.assertEqual(g.state['phase'], 'SHOP')
            self.assertEqual(g.state['coins'], coins + reward)
            self.app.primary()
            self.assertEqual(g.state['coins'], coins + reward)
            self.assertEqual(g.state['phase'], 'SHOP')
            self.app.shop_exit_action('다음 라운드')[1]()
            self.assertEqual(g.state['phase'], 'ROUND')
        self.assertEqual(g.row['act'], 2)

    def test_unfocused_confirm_never_exits_shop_in_either_view(self):
        self.clear_round(0)
        self.app.primary()
        for developer in (False, True):
            for panel in ('', 'shop-tree', 'shop-item'):
                for key in (13, 32, 13, 32):
                    with self.subTest(developer=developer, panel=panel, key=key):
                        self.app.developer = developer
                        self.app.play_pane = panel
                        self.app.key_focus = None
                        self.app.handle_key(key)
                        self.assertEqual(self.app.game.state['phase'], 'SHOP')

    def test_explicit_keyboard_focus_can_activate_shop_exit(self):
        self.clear_round(0)
        self.app.primary()
        self.app.buttons = [(0, 0, 100, 40, self.app.game.advance_round)]
        self.app.key_focus = 0
        self.app.handle_key(13)
        self.assertEqual(self.app.game.state['phase'], 'ROUND')
        self.assertEqual(self.app.game.row['id'], '1-2')

    def test_locked_rounds_keep_goals_rewards_conditions_and_threat(self):
        cards = self.app.game.round_cards()
        self.app.round_picker()
        for card in cards:
            self.assertIn(f"완주 목표 {card['target']:,}점", self.strings())
            self.assertIn(f"기본 보상 +{card['reward']}냥", self.strings())
            self.assertIn(card['condition'], self.strings())
            self.assertIn('위험 · ' + card['threat'], ' '.join(self.strings().split()))
        self.assertEqual(sum(row[2].startswith('목표 ×') for row in self.drawn), 3)

    def test_shop_preview_is_visible_without_hover_and_shows_shortage(self):
        self.clear_round(0)
        self.app.primary()
        self.app.mouse = (0, 0)
        self.app.compact_shop()
        self.assertIn('구매 후 잔액', self.strings())
        self.assertIn('대상:', self.strings())
        self.assertIn('다음 라운드', self.strings())
        self.assertIn('출전 편입', self.strings())
        self.drawn.clear()
        self.app.game.state['coins'] = 0
        self.app.compact_shop()
        self.assertIn('냥 부족', self.strings())
        self.assertFalse(any('→-' in row[2] for row in self.drawn))
        self.assertFalse(any(' [Space]' in row[2] for row in self.drawn))

    def test_risk_distinguishes_standard_safe_and_caps_detail_above_buttons(self):
        self.app.game.choose_round(0)
        self.app.game.state['risk_offers'] = ['standard', 'safe', 'rush']
        for risk in self.app.game.data['riskChoices']:
            risk['effect'] = '상세 설명이 길어도 선택 버튼을 가리지 않아야 합니다. ' * 20
        self.app.play_pane = 'risk-detail'
        self.app.compact_risk()
        self.assertIn('기본 선택 [1]', self.strings())
        self.assertIn('안전 선택 [2]', self.strings())
        self.assertIn('대비 -75점 (-10%)', self.strings())
        self.assertIn('대비 -1냥 (-50%)', self.strings())
        detail_rows = [row for row in self.drawn if '상세 설명' in row[2]]
        self.assertTrue(detail_rows)
        self.assertTrue(all(row[1] >= 327 for row in detail_rows))

    def test_purchase_receipt_keeps_actual_target_and_balance_after_later_spending(self):
        self.clear_round(0)
        self.app.primary()
        g = self.app.game
        g.state['coins'] = 50
        self.app.compact_buy(0)
        after_purchase = g.state['coins']
        uid = g.state['shop'][0]['uid']
        g.state['coins'] -= 2
        self.app.compact_shop()
        self.assertIn(f'대상: 윷 #{uid}', self.strings())
        self.assertIn(f'구매 직후 잔액 {after_purchase}냥', self.strings())
        self.assertTrue(g.toggle_deck(uid))
        self.assertIn('출전 편입 완료', self.app._shop_offer_status(g.state['shop'][0])[3])

    def test_merchant_shows_immediate_effect_and_keeps_original_purchase_price(self):
        self.clear_round(0)
        self.app.primary()
        g = self.app.game
        g.state['shop'][1].update(kind='deckTrait', ref='merchant', sold=False)
        g.state['deck_traits'] = []
        g.state['coins'] = 50
        offer = g.state['shop'][1]
        before_price = g.price(g.product(offer)['price'])
        self.app.compact_buy(1)
        self.assertTrue(offer['sold'])
        status = self.app._shop_offer_status(offer)
        self.assertIn('지금 적용', status[3])
        self.assertEqual(status[4], before_price)
        self.assertLess(g.price(g.product(offer)['price']), before_price)

    def test_risk_delta_uses_rounded_reward_amount(self):
        self.clear_round(0)
        self.app.primary()
        self.app.game.advance_round()
        self.app.game.choose_round(1)
        self.app.game.state['risk_offers'] = ['safe']
        self.app.compact_risk()
        self.assertIn('보상 +2냥 · 기본 +3 대비 -1냥 (-33%)', self.strings())

    def test_act_complete_and_one_notice_per_new_act(self):
        g = self.app.game
        for index in range(3):
            self.clear_round(index)
            if index == 2:
                self.app.between_rounds()
                self.assertIn('1막 완료 · 다음: 2막', self.strings())
            self.app.primary()
            g.advance_round()
        self.app.announce = Mock()
        self.app.round_picker()
        self.app.round_picker()
        self.app.announce.assert_called_once()
        self.assertIn('2막 시작', self.app.announce.call_args.args[0])
        self.app.pick_starter(g.data['starterDecks'][0]['id'])
        self.assertEqual(self.app.seen_acts, {1})

    def test_hud_keeps_score_goal_and_tosses_in_same_positions(self):
        self.clear_round(0)
        positions = []
        for phase in ('SELECT', 'REWARD', 'SHOP'):
            self.app.game.state['phase'] = phase
            self.drawn.clear()
            self.app.metrics()
            positions.append({row[2]: row[:2] for row in self.drawn
                              if row[2] in ('완주 점수 / 목표', '보유점수', '남은 투척 / 교체')})
        self.assertEqual(len(positions[0]), 3)
        self.assertEqual(positions[0], positions[1])
        self.assertEqual(positions[1], positions[2])


    def test_hud_draws_before_round_starts(self):
        # 라운드 시작 전(투척·교체 값이 없는 상태)에도 HUD가 예외 없이 그려져야 한다.
        state = self.app.game.state
        for key in ('tosses', 'swaps'):
            state.pop(key, None)
        for phase in ('ROUND', 'TRAIT', 'PREP', 'SHOP'):
            state['phase'] = phase
            self.drawn.clear()
            self.app.metrics()
            self.assertIn('- / -', self.strings())

if __name__ == '__main__':
    unittest.main()
