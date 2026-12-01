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

    def test_preview_hints_and_settlement_share_poker(self):
        g = self.game
        items = self.hand('coin1', 'coin2', 'coin3', 'coin4')
        with patch.object(g, 'poker', wraps=g.poker) as detector:
            self.assertEqual(g.score_preview()['combo']['id'], 'straight')
            self.assertEqual(g.hand_synergy()['combo']['id'], 'straight')
            self.assertEqual(g.calculate(dict(items=items, faces=['flat'] * 4, hand=g.hands['yut']))['poker']['id'], 'straight')
            self.assertGreaterEqual(detector.call_count, 3)
        g.state['selected'] = items[:3]
        self.assertIn(items[3], g.hand_synergy()['recommended'])

    def test_preview_and_toss_read_identical_patched_probabilities(self):
        g = self.game
        items = self.hand('marked', 'coin2', 'coin3', 'coin4')
        chances = dict(zip(items, [.1, .3, .7, .9]))
        with patch.object(g, 'front_probability', side_effect=chances.__getitem__) as probability:
            raw = g.outcomes(items)
            conditional = g.conditional_outcomes()['probs']
            display = g.display_distribution(items)
            self.assertEqual([call.args[0] for call in probability.call_args_list], items * 3)
            for hid, row in raw.items():
                self.assertAlmostEqual(row['probability'], conditional[hid])
            self.assertAlmostEqual(display['yut'], math.prod(chances.values()))
            self.assertAlmostEqual(display['mo'], math.prod(1 - p for p in chances.values()))
            probability.reset_mock()
            with patch.object(g, 'random', side_effect=[.2, .4, .6, .8]):
                self.assertTrue(g.toss())
            self.assertEqual([call.args[0] for call in probability.call_args_list], items)
            self.assertEqual(g.state['roll_faces'], ['back', 'back', 'flat', 'flat'])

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

    def test_partial_toss_keeps_faces_and_only_assumes_empty_slots(self):
        g = self.game
        items = self.hand('marked', 'lead', 'feather')
        g.state.update(rolled=items[:1], roll_faces=['flat'], selected=items[1:], hand=items[1:])
        chances = {items[1]: .2, items[2]: .8, None: .5}
        with patch.object(g, 'front_probability', side_effect=chances.__getitem__) as probability:
            info = g.conditional_outcomes()
            self.assertEqual([call.args[0] for call in probability.call_args_list], [items[1], items[2], None])
            self.assertEqual(info['assumed'], 1)
            self.assertAlmostEqual(info['probs']['backdo'], .8 * .2 * .5)

    def test_pending_backdo_displays_as_do_without_changing_scoring(self):
        g = self.game
        items = self.hand('marked', 'coin2', 'coin3', 'coin4')
        g.state['pending'] = dict(items=items, faces=['flat', 'back', 'back', 'back'], hand=g.hands['backdo'])
        self.assertEqual(g.display_distribution(), dict(do=1, gae=0, geol=0, yut=0, mo=0))
        self.assertEqual(g.conditional_outcomes()['probs']['backdo'], 1)
        self.assertEqual(g.state['pending']['hand']['id'], 'backdo')

    def test_probability_source_applies_upgrades_traits_and_clamps(self):
        g = self.game
        uid = self.hand('lead')[0]
        g.item(uid)['level'] = 1
        g.data['stickUpgrade']['levels'][0]['bonus']['pFlatDelta'] = .15
        with patch.object(g, 'sum_trait', return_value=.1):
            self.assertAlmostEqual(g.front_probability(uid), .55)
        with patch.object(g, 'sum_trait', return_value=10):
            self.assertEqual(g.front_probability(uid), 1)
        with patch.object(g, 'sum_trait', return_value=-10):
            self.assertEqual(g.front_probability(uid), 0)
        self.assertEqual(g.front_probability(None), .5)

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

    def test_combo_table_reads_conditions_and_bonuses_from_data(self):
        g = self.game
        for row, source in zip(g.combo_table(), g.data['coinRules']['poker']):
            self.assertEqual((row['name'], row['condition'], row['chips'], row['mult'], row['x']),
                             (source['name'], source['condition'], source['n'], source['m'], source['x']))
        g.data['coinRules']['poker'][0]['condition'] = 'custom condition'
        self.assertEqual(g.combo_table()[0]['condition'], 'custom condition')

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
