"""Combo parity, per-stick odds, settings and input checks without SDL."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import json
import math
import shutil
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import App
from engine import Game
from tests.helpers import scene
from view_model import FrameViewModel


class ComboProbabilityTests(unittest.TestCase):
    def setUp(self):
        self.game = scene()

    def hand(self, *types):
        g = self.game
        items = [g.add_item(kind) for kind in types]
        g.state.update(phase='SELECT', hand=items, selected=list(items), rolled=[], roll_faces=[], pending=None, tosses=5)
        return items

    def node(self, **request):
        self.assertIsNotNone(shutil.which('node'), 'Node is required for cross-runtime parity')
        result = subprocess.run(['node', str(Path(__file__).with_name('combo_parity.js'))],
                                input=json.dumps(request), text=True, encoding='utf-8',
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def check_parity(self, matches_only):
        g = Game()
        rules = g.data['coinRules']
        rules['matchCountOnly'] = matches_only
        ranks = [*range(rules['rankMin'], rules['rankMax'] + 1), None]
        tuples = list(product(ranks, repeat=4))
        expected = self.node(mode='parity', matchCountOnly=matches_only, tuples=tuples)
        items = [g.add_item('coin1') for _ in range(4)]
        types = {s['rank']: s['id'] for s in g.data['sticks'] if not s.get('marked')}
        self.assertEqual(len(expected), len(ranks) ** 4)
        for values, js in zip(tuples, expected):
            for uid, rank in zip(items, values):
                g.item(uid)['type'] = types[rank]
            combo = g.poker(items)
            py = [combo['id'], combo['jokerRanks']] if combo else None
            if py != js:
                self.fail(f'{values}: Python={py}, JS={js}')

    def test_all_2401_rank_tuples_and_joker_ranks_match_js(self):
        self.check_parity(False)

    def test_all_2401_rank_tuples_match_js_in_match_count_mode(self):
        self.check_parity(True)

    def test_straight_with_and_without_joker(self):
        for types, replacements in [(('coin1', 'coin2', 'coin3', 'coin4'), []),
                                    (('coin1', 'joker', 'coin3', 'coin4'), [2]),
                                    (('joker', 'joker', 'coin3', 'coin4'), [1, 2])]:
            with self.subTest(types=types):
                combo = self.game.poker(self.hand(*types))
                self.assertEqual((combo['id'], combo['jokerRanks']), ('straight', replacements))

    def test_two_pair(self):
        self.assertEqual(self.game.poker(self.hand('coin1', 'coin1', 'coin2', 'coin2'))['id'], 'twoPair')

    def test_preview_hints_and_prob_bonus_share_poker(self):
        g = self.game
        items = self.hand('coin1', 'coin2', 'coin3', 'coin4')
        with patch.object(g, 'poker', wraps=g.poker) as detector:
            preview = g.score_preview()
            self.assertEqual(preview['combo']['id'], 'straight')
            self.assertAlmostEqual(preview['prob_bonus'], .12)
            self.assertEqual(g.hand_synergy()['combo']['id'], 'straight')
            self.assertAlmostEqual(g.combo_prob_bonus(items), .12)
            self.assertAlmostEqual(g.conditional_outcomes()['prob_bonus'], .12)
            before_calc = detector.call_count
            self.assertGreaterEqual(before_calc, 4)
            # v2: number combos only raise front probability and are excluded from settlement.
            calc = g.calculate(dict(items=items, faces=['flat'] * 4, hand=g.hands['yut']), steps=4, arrival='4')
            self.assertEqual(detector.call_count, before_calc)
            self.assertNotIn('poker', calc)
        plain = [g.add_item(kind) for kind in ('coin1', 'coin2', 'coin4', 'coin6')]
        plain_calc = g.calculate(dict(items=plain, faces=['flat'] * 4, hand=g.hands['yut']), steps=4, arrival='4')
        self.assertEqual(calc, plain_calc)
        g.state['selected'] = items[:3]
        self.assertIn(items[3], g.hand_synergy()['recommended'])

    def test_preview_and_toss_read_identical_patched_probabilities(self):
        g = self.game
        items = self.hand('marked', 'coin2', 'coin3', 'coin4')
        chances = dict(zip(items, [.1, .3, .5, .7]))
        bonus = g.combo_prob_bonus(items)
        self.assertAlmostEqual(bonus, .12)
        expected_calls = [(uid, bonus) for uid in items]
        effective = [min(1.0, max(0.0, chances[uid] + bonus)) for uid in items]
        with patch.object(g, 'front_probability',
                          side_effect=lambda uid, b=0.0: min(1.0, max(0.0, chances[uid] + b))) as probability:
            raw = g.outcomes(items)
            conditional = g.conditional_outcomes()['probs']
            display = g.display_distribution(items)
            self.assertEqual([call.args for call in probability.call_args_list], expected_calls * 3)
            for hid, row in raw.items():
                self.assertAlmostEqual(row['probability'], conditional[hid])
            self.assertAlmostEqual(display['yut'], math.prod(effective))
            self.assertAlmostEqual(display['mo'], math.prod(1 - p for p in effective))
            probability.reset_mock()
            with patch.object(g, 'random', side_effect=[.3, .5, .6, .8]):
                self.assertTrue(g.toss())
            self.assertEqual([call.args for call in probability.call_args_list], expected_calls)
            self.assertEqual(g.state['roll_faces'], ['back', 'back', 'flat', 'flat'])
            self.assertTrue(g.toggle_lock(0))
            self.assertTrue(g.toggle_lock(1))
            probability.reset_mock()
            g.conditional_outcomes()
            self.assertEqual([call.args for call in probability.call_args_list], expected_calls[2:])
            probability.reset_mock()
            with patch.object(g, 'random', side_effect=[.7, .8]):
                self.assertTrue(g.rethrow())
            self.assertEqual([call.args for call in probability.call_args_list], expected_calls[2:])
            self.assertEqual(g.state['roll_faces'], ['back', 'back', 'back', 'flat'])

    def test_display_distribution_has_five_normalized_buckets(self):
        g = self.game
        items = self.hand('marked', 'coin2', 'lead', 'feather')
        before = deepcopy(g.state)
        detailed = g.outcomes(items)
        display = g.display_distribution(items)
        self.assertEqual(list(display), ['do', 'gae', 'geol', 'yut', 'mo'])
        self.assertAlmostEqual(sum(display.values()), 1)
        self.assertGreater(detailed['backdo']['probability'], 0)
        self.assertAlmostEqual(display['do'], detailed['do']['probability'] + detailed['backdo']['probability'])
        self.assertEqual(g.state, before)

    def test_partial_selection_assumes_empty_slots_and_rethrow_keeps_locked_faces(self):
        g = self.game
        items = self.hand('marked', 'lead', 'feather')
        chances = {items[0]: .6, items[1]: .2, items[2]: .8, None: .5}
        with patch.object(g, 'front_probability', side_effect=lambda uid, b=0.0: chances[uid] + b) as probability:
            info = g.conditional_outcomes()
            self.assertEqual([call.args for call in probability.call_args_list],
                             [(items[0], 0.0), (items[1], 0.0), (items[2], 0.0), (None, 0.0)])
            self.assertEqual(info['assumed'], 1)
            self.assertFalse(info['is_exact'])
            self.assertAlmostEqual(info['probs']['backdo'], .6 * .8 * .2 * .5)

        four = self.hand('marked', 'coin1', 'lead', 'feather')
        g.state.update(phase='RETHROW', rolled=four, roll_faces=['flat', 'back', 'flat', 'back'],
                       locked=[True, False, False, False], rethrows_left=2, selected=[], hand=[])
        chances4 = {four[0]: .6, four[1]: .2, four[2]: .8, four[3]: .5}
        with patch.object(g, 'front_probability', side_effect=lambda uid, b=0.0: chances4[uid] + b) as probability:
            info = g.conditional_outcomes()
            self.assertEqual([call.args for call in probability.call_args_list],
                             [(four[1], .05), (four[2], .05), (four[3], .05)])
            self.assertEqual(info['assumed'], 0)
            self.assertTrue(info['is_exact'])
            self.assertAlmostEqual(info['prob_bonus'], .05)
            self.assertAlmostEqual(info['probs']['backdo'], .75 * .15 * .45)

    def test_pending_backdo_displays_as_do_without_changing_scoring(self):
        g = self.game
        items = self.hand('marked', 'coin2', 'coin3', 'coin4')
        g.state['pending'] = dict(items=items, faces=['flat', 'back', 'back', 'back'], hand=g.hands['backdo'])
        self.assertEqual(g.display_distribution(), dict(do=1, gae=0, geol=0, yut=0, mo=0))
        self.assertEqual(g.conditional_outcomes()['probs']['backdo'], 1)
        self.assertEqual(g.state['pending']['hand']['id'], 'backdo')

    def test_probability_source_applies_combo_bonus_traits_and_clamps(self):
        g = self.game
        uid = self.hand('lead')[0]
        # v2: stick upgrades do not alter front probability; deck traits and combo bonus do.
        g.item(uid)['level'] = 1
        g.data['stickUpgrade']['levels'][0]['bonus']['pFlatDelta'] = .15
        with patch.object(g, 'sum_trait', return_value=.1):
            self.assertAlmostEqual(g.front_probability(uid), .4)
            self.assertAlmostEqual(g.front_probability(uid, .12), .52)
        with patch.object(g, 'sum_trait', return_value=10):
            self.assertEqual(g.front_probability(uid), 1)
        with patch.object(g, 'sum_trait', return_value=-10):
            self.assertEqual(g.front_probability(uid), 0)
        self.assertEqual(g.front_probability(None), .5)
        self.assertAlmostEqual(g.front_probability(None, .2), .7)
        self.assertEqual(g.front_probability(None, 1.0), 1)
        self.assertEqual(g.front_probability(None, -1.0), 0)

    def test_hints_off_hides_recommendations_and_invalidates_view_model(self):
        g = self.game
        items = self.hand('coin1', 'coin2', 'coin3', 'coin4')
        vm = FrameViewModel()
        g.state['selected'] = []
        self.assertIsNotNone(vm.hand_synergy(g)['opening_hint'])
        g.toggle_hints()
        self.assertIsNone(vm.hand_synergy(g)['opening_hint'])
        g.state['selected'] = items[:3]
        self.assertFalse(g.hand_synergy()['recommended'])
        self.assertEqual(g.hand_synergy()['guide'], '')
        g.toggle_hints()
        self.assertIn(items[3], g.hand_synergy()['recommended'])

    def test_combo_table_reads_conditions_and_prob_bonuses_from_data(self):
        g = self.game
        table = g.combo_table()
        self.assertEqual(len(table), len(g.data['coinRules']['poker']))
        for row, source in zip(table, g.data['coinRules']['poker']):
            self.assertEqual((row['id'], row['name'], row['condition'], row['probBonus']),
                             (source['id'], source['name'], source['condition'], float(source['probBonus'])))
            for removed in ('chips', 'mult', 'x'):
                self.assertNotIn(removed, row)
        g.data['coinRules']['poker'][0]['condition'] = 'custom condition'
        g.data['coinRules']['poker'][0]['probBonus'] = .25
        self.assertEqual(g.combo_table()[0]['condition'], 'custom condition')
        self.assertAlmostEqual(g.combo_table()[0]['probBonus'], .25)

    def test_pico2d_double_click_retains_selection_and_opens_detail(self):
        items = self.hand('coin1', 'coin2', 'coin3', 'coin4')
        app = App()
        app.game = self.game
        app.announce = Mock()
        now = [1.0]
        with patch('app.time.monotonic', side_effect=lambda: now[0]):
            self.game.state['selected'] = []
            app.click_hand_card(items[0])
            self.assertIn(items[0], self.game.state['selected'])
            now[0] += .34
            app.click_hand_card(items[0])
            self.assertIn(items[0], self.game.state['selected'])
            self.assertEqual(app.inspect_coin, items[0])
            app.inspect_coin = None
            now[0] += .4
            app.click_hand_card(items[0])
            self.assertNotIn(items[0], self.game.state['selected'])
            now[0] += .1
            app.click_hand_card(items[0])
            self.assertIn(items[0], self.game.state['selected'])
            self.assertEqual(app.inspect_coin, items[0])

    def test_pico2d_recommendation_hook_uses_session_state(self):
        app = App()
        app.game = self.game
        app.announce = Mock()
        app.toggle_recommendations()
        self.assertTrue(self.game.state['hints_off'])
        self.assertFalse(app.show_recommendations)

    def test_pico2d_help_and_hints_are_reachable_from_play_keys(self):
        app = App()
        app.game = self.game
        self.hand('coin1', 'coin2', 'coin3', 'coin4')
        app.splash = ''
        app.announce = Mock()
        app.p = SimpleNamespace(SDLK_RETURN=13, SDLK_SPACE=32, SDLK_m=ord('m'))
        app.handle_key(ord('j'))
        self.assertEqual(app.play_pane, 'hands')
        app.handle_key(ord('j'))
        self.assertEqual(app.play_pane, '')
        app.handle_key(ord('h'))
        self.assertTrue(self.game.state['hints_off'])
        app.handle_key(ord('g'))
        self.assertFalse(self.game.state['hints_off'])

    def test_pico2d_default_probability_table_uses_engine_display_accessor(self):
        app = App()
        app.game = self.game
        self.hand('marked', 'coin2', 'coin3', 'coin4')
        info = app.vm.hand_probabilities(self.game)
        with patch.object(self.game, 'display_distribution', wraps=self.game.display_distribution) as accessor:
            shown = {key: app.visible_hand_probability(info, key) for key in ('do', 'gae', 'geol', 'yut', 'mo')}
            self.assertEqual(accessor.call_count, 1)
        self.assertAlmostEqual(sum(shown.values()), 1)
        self.assertAlmostEqual(shown['do'], info['probs']['do'] + info['probs']['backdo'])

    def test_js_probability_settings_and_double_click_hooks(self):
        self.assertEqual(self.node(mode='rules')['checks'], 'passed')


if __name__ == '__main__':
    unittest.main()
