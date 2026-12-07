"""Engine acceptance cases migrated to v4. Written for user execution; no SDL required."""
from copy import deepcopy
from math import ceil
from pathlib import Path
import json
from unittest.mock import patch
from itertools import chain, repeat
import unittest

from engine import Game
from tests.helpers import v4_baseline
from view_model import FrameViewModel


PLAIN = ('coin1', 'coin2', 'coin4', 'coin6')
PAIR = ('coin1', 'coin1', 'coin3', 'coin5')
FOUR = ('coin1',) * 4


class V3RulesTests(unittest.TestCase):
    def game(self, pieces=1):
        g = v4_baseline(Game(seed=37))
        g.rules['startingPieces'] = pieces
        g.start(practice=True)
        self.guard_template = deepcopy(g.state['guards'][0])
        g.state['guards'] = []
        g.state['target'] = 100000
        for plan in g.state['master']['plans']:
            plan['tiles'] = []
        g.place(g.active(), '1')
        return g

    @staticmethod
    def cards(g, kinds):
        return [g.add_item(kind) for kind in kinds]

    def enemy(self, g, *, pos='2', kind='scout', role='monster', hp=1000, attack=1):
        guard = deepcopy(self.guard_template)
        guard.update(id='test-' + str(len(g.state['guards'])), pos=pos, kind=kind, role=role,
                     hp=hp, baseHealth=hp, baseAttack=attack, weight=0,
                     healthCoeff=0, attackCoeff=0, healthFactor=1, attackFactor=1,
                     healthScale=1, attackScale=1, traits=[], gimmick='none', visionRange=30)
        g.state['guards'].append(guard)
        return guard

    def roll(self, g, kinds=PLAIN, hand='do', extra=()):
        items = self.cards(g, kinds)
        g.state.update(phase='SELECT', hand=items + self.cards(g, extra), selected=list(items),
                       rolled=[], roll_faces=[], pending=None, used=[])
        self.assertTrue(g.toss(hand))
        self.assertTrue(g.confirm_toss())
        return items

    def open_battle(self, g, kinds=PLAIN, **enemy_options):
        enemy = self.enemy(g, **enemy_options)
        g.state.update(hand=self.cards(g, kinds), draw=[], phase='SELECT')
        self.assertTrue(g.start_combat(g.active(), enemy))
        return enemy

    def test_combat_rethrow_cost_survives_move_resettlement(self):
        # 2026-12-07: 이동 정산 뒤 추격 전투에서 다시 던지기로 쓴 점수가 전투 후 재정산에서 되살아나지 않는다.
        g = self.game()
        group = g.active()
        group['carry'] = 3
        g.state['score'] = 20
        move = dict(kind='move', group_id=group['id'], before_carry=3, before_score=20)
        enemy = self.enemy(g)
        g.state.update(hand=self.cards(g, PLAIN), draw=[], phase='SELECT')
        self.assertTrue(g.start_combat(group, enemy, resume=dict(kind='enemy', reports=[{}], after=move)))
        self.assertTrue(g.spend_rethrow_score())
        after = g.state['combat']['resume']['after']
        self.assertEqual((group['carry'], g.state['score']), (0, 18))
        self.assertEqual((after['before_carry'], after['before_score']), (0, 18))

    def confirm_battle_roll(self, g, hand='gae'):
        for uid in g.auto_combat_pick():
            g.select(uid)
        self.assertTrue(g.toss(hand))
        self.assertTrue(g.confirm_toss())
        return g.combat_preview()

    def play(self, g, kind):
        self.confirm_battle_roll(g)
        return g.combat_action(kind)

    def test_data_copies_are_identical_and_keep_v2_keys(self):
        root = Path(__file__).resolve().parents[2]
        source = (root / 'docs/detailed-design/game-data.json').read_bytes()
        self.assertEqual(source, (root / 'run-test/game-data.json').read_bytes())
        self.assertTrue(source.startswith(b'\xef\xbb\xbf'))
        data = json.loads(source.decode('utf-8-sig'))
        scoring = data['rules']['scoringV4']
        self.assertEqual(scoring['numberComboB'], dict(pair=20, twoPair=40, three=60, straight=80, four=120))
        self.assertEqual(scoring['aWinX'], dict(scout=1.5, elite=2, boss=3))
        self.assertEqual(scoring['combatComboBonus'], dict(pair=3, twoPair=5, three=7, straight=9, four=14))
        combat = data['rules']['combatV3']
        self.assertEqual({k: v for k, v in combat.items() if not k.endswith('Comment')}, dict(
            drawOnStart=2, comboBonus=dict(pair=3, twoPair=5, three=7, straight=9, four=14),
            # 2026-12-07: 적은 매 합 공격한다(방어 의도 없음). 윷·모 ×2, 꽝이면 적 피해 ×2.
            intents=dict(scout=['attack'], elite=['attack'], boss=['attack', 'attack', 'heavy']),
            heavyX=2, bigOn=['yut', 'mo'], bigX=2, bustX=2))
        self.assertIn('bonusHands', data['rules']['scoring'])
        self.assertTrue(all('probBonus' in row for row in data['coinRules']['poker']))

    def test_additive_components_multiply_once_and_ignore_v2_bonuses(self):
        g = self.game()
        g.plan_now()['tiles'] = [dict(pos='2', type='fortune')]
        g.state['round_mult'] = 2.5
        pending = dict(hand=g.hands['geol'], items=self.cards(g, PAIR),
                       one_shot=True, streak=True)
        battle = dict(boss='scout', role='monster', win=True, reward=40)
        value = g.calculate(pending, size=3, steps=3, arrival='2', battle=battle)
        self.assertEqual((value['move_add'], value['combo_add'], value['special_add'], value['reward_add']),
                         (30, 20, .5, 40))
        self.assertEqual((value['add_score'], value['cell_value'], value['gain']), (90, 90, 270))
        self.assertEqual((value['round_mult'], value['yut_mult']), (3, 3))
        self.assertEqual([chip['id'] for chip in value['hands']], ['pair'])
        finish = g.calculate(pending, size=3, steps=1, arrival='END', earned_rewards=40)
        self.assertEqual((finish['finish_add'], finish['add_score'], finish['gain']), (300, 370, 925))
        loss = g.calculate(pending, size=3, steps=3, arrival='2', battle=dict(battle, win=False))
        self.assertEqual((loss['add_score'], loss['gain']), (0, 0))
        self.assertEqual(g._round_score(2.5), 3)
        self.assertEqual(g._round_score(-2.5), -3)

    def test_move_backdo_specials_and_finish_per_piece(self):
        for hand, origin, route, kinds, expected in (
                ('geol', '1', '4', PLAIN, 30),
                ('backdo', '2', 'back', ('marked', 'coin2', 'coin4', 'coin6'), 10)):
            with self.subTest(hand=hand):
                g = self.game()
                g.place(g.active(), origin)
                self.roll(g, kinds, hand)
                self.assertEqual(g.preview(route)['value']['gain'], expected)
        for tile, expected in (('fortune', 15), ('tax', 7)):
            with self.subTest(tile=tile):
                g = self.game()
                g.state['score'] = 200
                g.plan_now()['tiles'] = [dict(pos='2', type=tile)]
                self.roll(g)
                projection = g.preview('2')
                self.assertEqual(projection['value']['gain'], expected)
                self.assertEqual(projection['value']['carry'], expected)
                self.assertEqual(projection['state']['score'], 200)
        g = self.game(pieces=2)
        g.state['groups'] = [dict(id=0, ids=[0, 1], pos='J', route='outer', history=[])]
        self.roll(g)
        projection = g.preview('G')
        self.assertEqual((projection['value']['move_add'], projection['value']['finish_add']), (10, 200))
        self.assertEqual(projection['value']['gain'], 210)
        self.assertEqual(projection['value']['banked'], 210)
        self.assertEqual(projection['state']['score'], 210)
        self.assertIsNone(projection['state']['groups'][0]['pos'])

    def test_every_number_combo_adds_b_without_buff_or_probability(self):
        g = self.game()
        for kinds, cid, add in (
                (PAIR, 'pair', 20),
                (('coin1', 'coin1', 'coin2', 'coin2'), 'twoPair', 40),
                (('coin3', 'coin3', 'coin3', 'coin5'), 'three', 60),
                (('coin1', 'coin2', 'coin3', 'coin4'), 'straight', 80),
                (FOUR, 'four', 120)):
            with self.subTest(combo=cid):
                items = self.cards(g, kinds)
                g.state.update(phase='SELECT', selected=items, hand=items)
                preview = g.score_preview('do')
                self.assertEqual((preview['combo']['id'], preview['combo_add'], preview['combo_buff']), (cid, add, 0))
                self.assertEqual(preview['add_score'], 10 + add)
                self.assertEqual(preview['prob_bonus'], 0)
                self.assertEqual(g.combo_prob_bonus(items), 0)
                self.assertEqual(g.conditional_outcomes()['prob_bonus'], 0)
        four = self.cards(g, FOUR)
        self.assertAlmostEqual(g.display_distribution(four)['yut'], .5 ** 4)

    def test_noncombat_heals_group_and_caps_hp(self):
        g = self.game(pieces=2)
        g.state['groups'] = [dict(id=0, ids=[0, 1], pos='1', route='outer', history=[])]
        a, b = g.state['pieces']
        a['hp'] -= 10
        b['hp'] -= 1
        before = (a['hp'], b['hp'])
        self.roll(g, PAIR)
        g._move('2')
        regen = ceil(g.stats(a)['maxHp'] * .1)
        self.assertEqual((a['hp'], b['hp']), (before[0] + regen, before[1] + 1))
        self.assertEqual(g.state['roll_detail']['heal'], 0)
        self.assertFalse(any(e.get('type') == 'heal' for e in g.state['events']))
        self.assertFalse(any(e['metric'] == 'hp' for e in g.state['feedback']))

    def test_same_face_yut_mo_no_longer_award_jackpot(self):
        # v5: 잭팟은 하나씩 던져 코인 4개가 나올 때만 터진다(test_v5_rules). 같은 숫자로 던진 윷·모는 A 배율을 쌓지 않는다.
        for hand in ('yut', 'mo'):
            for kinds in (PLAIN, FOUR):
                with self.subTest(hand=hand, kinds=kinds):
                    g = self.game()
                    items = self.cards(g, kinds)
                    g.state.update(phase='SELECT', hand=items, selected=list(items), round_mult=1.5)
                    self.assertTrue(g.toss(hand))
                    self.assertEqual(g.score_preview()['round_mult'], 1.5)
                    self.assertIsNone(g.score_preview()['jackpot'])
                    self.assertTrue(g.confirm_toss())
                    self.assertEqual(g.state['round_mult'], 1.5)
                    self.assertIsNone(g.state['pending']['jackpot'])
                    self.assertFalse(g.confirm_toss())
        g = self.game()
        self.roll(g, FOUR, 'geol')
        self.assertIsNone(g.state['turn_jackpot'])
        self.assertEqual(g.state['round_mult'], 1)

    def test_fast_finish_and_next_round_reset(self):
        g = self.game()
        g.state.update(score=500, target=500, tosses=3, round_mult=4.5, turn_power=5, turn_add=99, turn_jackpot='grand')
        g.active()['carry'] = 125
        g.finish_turn(False)
        self.assertEqual(g.state['score'], 650)
        self.assertEqual(g.state['reward']['fast_finish_mult'], 1.3)
        g.finish_turn(False)
        self.assertEqual(g.state['score'], 650)
        g.claim_reward('shop')
        g.advance_round()
        g.set_risk('standard')
        self.assertTrue(g.start_round())
        self.assertEqual((g.state['round_mult'], g.state['turn_add'], g.state['turn_power']), (1, 0, 0))
        self.assertEqual(g.active()['carry'], 0)
        self.assertIsNone(g.state['turn_jackpot'])
        self.assertIsNone(g.state['combat'])

    def test_combat_start_draws_two_above_hand_limit_without_toss(self):
        g = self.game()
        enemy = self.enemy(g)
        g.state['hand'] = self.cards(g, ('coin1',) * 8)
        g.state['draw'] = self.cards(g, ('coin6',) * 3)
        g.state['selected'] = g.state['hand'][:4]
        before = (g.state['tosses'], g.state['turn'], g.state['rng'])
        combat = g.start_combat(g.active(), enemy)
        self.assertEqual((len(g.state['hand']), len(g.state['draw'])), (10, 1))
        self.assertEqual((g.state['tosses'], g.state['turn'], g.state['rng']), before)
        self.assertEqual(g.state['selected'], [])
        self.assertEqual(g.state['phase'], 'COMBAT')
        self.assertTrue(g.in_combat_stage('select'))
        json.dumps(combat)
        self.assertFalse(g.start_combat(g.active(), enemy))
        for uid in g.state['hand']:
            g.select(uid)
        self.assertEqual(len(g.state['selected']), 4)
        first = g.state['selected'][0]
        g.select(first)
        self.assertNotIn(first, g.state['selected'])

    def test_tiers_intent_cycles_heavy_and_half_hp_gimmick(self):
        g = self.game()
        for kind, role, tier, pattern in (
                ('scout', 'extra', 'scout', ['attack']),
                ('trailScout', 'monster', 'elite', ['attack']),
                ('goblin', 'monster', 'elite', ['attack']),
                ('tiger', 'gatekeeper', 'boss', ['attack', 'attack', 'heavy']),
                ('reaper', 'monster', 'boss', ['attack', 'attack', 'heavy']),
                ('shortcutKeeper', 'shortcut', 'boss', ['attack', 'attack', 'heavy'])):
            with self.subTest(kind=kind, role=role):
                enemy = self.enemy(g, kind=kind, role=role, hp=100, attack=10)
                self.assertEqual(g.combat_tier(enemy), tier)
                for turn in range(6):
                    intent = g._combat_intent(enemy, turn)
                    expected = pattern[turn % len(pattern)]
                    self.assertEqual(intent, dict(kind=expected, value=20 if expected == 'heavy' else 10))
        enemy.update(gimmick='gateArmor', hp=50)
        self.assertEqual(g._combat_intent(enemy, 2), dict(kind='heavy', value=30))
        enemy['gimmick'] = 'lastStand'
        self.assertEqual(g._combat_intent(enemy, 0)['value'], 15)

    def test_attack_sums_living_group_and_includes_power_and_carry(self):
        g = self.game(pieces=2)
        g.state['groups'] = [dict(id=0, ids=[0, 1], pos='1', route='outer', history=[], carry=100)]
        g.state['turn_power'] = 5
        enemy = self.open_battle(g, kinds=('coin2', 'coin2', 'coin6', 'coin1'), hp=1000, attack=1)
        attack = sum(g.stats(p)['attack'] for p in g.state['pieces'])
        preview = self.confirm_battle_roll(g)
        self.assertEqual((preview['points'], preview['combo_bonus'], preview['group_attack'], preview['buff']), (5, 3, attack, 7))
        # 2026-12-07: 공격 피해 = (공격력 + 보너스) × 윷 점수 ÷ combatDamageDiv(반올림, 2026-12-07 10→8로 약간 올림).
        damage = int((attack + 7) * 5 / g.rules['scoringV4']['combatDamageDiv'] + .5)
        self.assertEqual((preview['attack_damage'], preview['defend_block']), (damage, 10))
        self.assertTrue(g.combat_action('attack'))
        self.assertEqual(enemy['hp'], 1000 - damage)
        self.assertEqual(g.state['combat']['buff'], 5)
        g.state['pieces'][1]['hp'] = 0
        self.assertEqual(g.combat_preview()['group_attack'], g.stats(g.state['pieces'][0])['attack'])

    def test_combat_rejects_invalid_actions_without_spending_cards(self):
        g = self.game()
        self.open_battle(g, kinds=('coin1',) * 5)
        before = deepcopy(g.state)
        self.assertFalse(g.combat_action('attack'))
        self.assertFalse(g.combat_action('invalid'))
        self.assertEqual(g.state, before)
        for picks in (g.state['hand'], [g.state['hand'][0]] * 2, [999999]):
            g.state['selected'] = list(picks)
            self.assertFalse(g.toss('do'))
            self.assertFalse(g.combat_action('attack'))
            self.assertEqual(g.state['hand'], before['hand'])
        g.state.update(phase='SELECT', selected=g.state['hand'][:1])
        self.assertFalse(g.combat_action('attack'))

    def test_combat_joker_uses_poker_bonus_and_rolled_movement(self):
        g = self.game()
        for kinds, cid, bonus, replacements in (
                (('coin1', 'coin2', 'coin5', 'joker'), 'pair', 3, [1]),
                (('coin1', 'coin1', 'coin2', 'joker'), 'three', 7, [1]),
                (('coin1', 'coin1', 'coin1', 'joker'), 'four', 14, [1]),
                (('coin2', 'coin2', 'coin3', 'joker'), 'three', 7, [2]),
                (('coin2', 'coin3', 'coin4', 'joker'), 'straight', 9, [1]),
                (('joker',) * 4, 'four', 14, [1, 1, 1, 1])):
            with self.subTest(kinds=kinds):
                value = g.combat_roll(self.cards(g, kinds), ['flat', 'flat', 'back', 'back'])
                self.assertEqual((value['steps'], value['points'], value['combo_bonus']), (2, 2 + bonus, bonus))
                self.assertEqual(value['combo']['id'], cid)
                self.assertEqual(value['combo']['jokerRanks'], replacements)

    # 적 윷: 0.9 → 뒤(X), 0.1 → 앞(O). 뒤따르는 난수(패 섞기)는 0.5로 채운다. 개(OOXX 섞임)는 보통, 윷(OOOO)은 ×2.
    ENEMY_GAE = [.1, .1, .9, .9]
    ENEMY_YUT = [.1, .1, .1, .1]

    def test_defend_block_absorbs_enemy_attack_then_shield_expires(self):
        g = self.game()
        self.open_battle(g, kinds=('coin6', 'coin6', 'coin1', 'coin2'),
                         kind='tiger', role='gatekeeper', hp=1000, attack=20)
        before = g.state['pieces'][0]['hp']
        self.confirm_battle_roll(g)
        with patch.object(g, 'random', side_effect=chain(self.ENEMY_GAE, repeat(.5))):
            action = g.combat_action('defend')
        self.assertEqual(action['enemy_action']['kind'], 'attack')
        self.assertEqual(g.state['pieces'][0]['hp'], before - (20 - action['player_block']))
        self.assertEqual(g.state['combat']['player_block'], 0)
        self.assertEqual(g.state['combat']['intent'], dict(kind='attack', value=20))

    def test_enemy_attacks_every_exchange_and_yut_doubles_its_damage(self):
        g = self.game()
        enemy = self.open_battle(g, kinds=('coin6', 'coin6', 'coin1', 'coin2'), hp=1000, attack=5)
        self.confirm_battle_roll(g)
        with patch.object(g, 'random', side_effect=chain(self.ENEMY_YUT, repeat(.5))):
            action = g.combat_action('attack')
        self.assertTrue(action['enemy_action']['big'])
        self.assertEqual(action['enemy_action']['faces'], ['flat'] * 4)
        self.assertEqual(action['taken'], 10)
        self.assertEqual([e['side'] for e in g.state['combat']['events']], ['player', 'enemy'])
        self.assertLess(enemy['hp'], 1000)

    def test_player_yut_doubles_damage_and_takes_another_turn(self):
        g = self.game()
        enemy = self.open_battle(g, kinds=('coin6', 'coin6', 'coin1', 'coin2'), hp=1000, attack=5)
        normal = self.confirm_battle_roll(g, 'geol')['attack_damage']
        g.state['combat'].update(stage='rethrow', roll=None)
        preview = self.confirm_battle_roll_again(g, 'yut')
        self.assertTrue(preview['big'])
        hp = g.state['pieces'][0]['hp']
        action = g.combat_action('attack')
        self.assertTrue(action['extra_turn'])
        self.assertIsNone(action['enemy_action'])
        self.assertEqual(g.state['pieces'][0]['hp'], hp)
        self.assertEqual(enemy['hp'], 1000 - preview['attack_damage'])
        self.assertGreater(preview['attack_damage'], normal)
        self.assertEqual(g.state['combat']['turn'], 0)

    def confirm_battle_roll_again(self, g, hand):
        """이미 던진 윷을 다른 결과로 바꿔 확정한다(같은 패로 족보만 바꿔 비교)."""
        g.state['roll_faces'] = g._forced_faces(g.state['rolled'], hand)
        self.assertTrue(g.confirm_toss())
        return g.combat_preview()

    def test_bust_face_voids_my_action_and_doubles_enemy_damage(self):
        g = self.game()
        enemy = self.open_battle(g, kinds=('coin6', 'coin6', 'coin1', 'coin2'), hp=1000, attack=5)
        for uid in g.auto_combat_pick():
            g.select(uid)
        self.assertTrue(g.toss('gae'))
        g.state['roll_faces'][0] = 'bust'
        self.assertTrue(g.confirm_toss())
        preview = g.combat_preview()
        self.assertTrue(preview['bust'])
        self.assertEqual((preview['attack_damage'], preview['defend_block']), (0, 0))
        with patch.object(g, 'random', side_effect=chain(self.ENEMY_GAE, repeat(.5))):
            action = g.combat_action('attack')
        self.assertEqual((action['kind'], action['player_damage']), ('bust', 0))
        self.assertEqual(enemy['hp'], 1000)
        self.assertEqual(action['taken'], 10)

    def test_enemy_first_combat_opens_with_strike_and_player_first_does_not(self):
        g = self.game()
        enemy = self.enemy(g, hp=1000, attack=5)
        g.state.update(hand=self.cards(g, PLAIN), draw=[], phase='SELECT')
        hp = g.state['pieces'][0]['hp']
        with patch.object(g, 'random', side_effect=chain(self.ENEMY_GAE, repeat(.5))):
            combat = g.start_combat(g.active(), enemy, True)
        self.assertEqual(combat['opening']['taken'], 5)
        self.assertEqual(g.state['pieces'][0]['hp'], hp - 5)
        self.assertEqual(combat['turn'], 1)
        g = self.game()
        enemy = self.enemy(g, hp=1000, attack=5)
        g.state.update(hand=self.cards(g, PLAIN), draw=[], phase='SELECT')
        hp = g.state['pieces'][0]['hp']
        combat = g.start_combat(g.active(), enemy, False)
        self.assertNotIn('opening', combat)
        self.assertEqual((g.state['pieces'][0]['hp'], combat['events']), (hp, []))

    def test_enemy_opening_strike_never_knocks_out(self):
        g = self.game()
        enemy = self.enemy(g, hp=1000, attack=500)
        g.state.update(hand=self.cards(g, PLAIN), draw=[], phase='SELECT')
        with patch.object(g, 'random', side_effect=chain(self.ENEMY_YUT, repeat(.5))):
            g.start_combat(g.active(), enemy, True)
        self.assertEqual(sum(g.state['pieces'][i]['hp'] for i in g.active()['ids']), 1)
        self.assertEqual(g.state['phase'], 'COMBAT')

    def test_deferred_combat_end_holds_hp_zero_until_finish(self):
        # 화면은 HP 0 장면을 보여 준 뒤 닫는다: defer_combat_end면 stage='over'로 멈춘다(2026-12-07).
        g = self.game()
        g.defer_combat_end = True
        enemy = self.open_battle(g, kinds=('coin6', 'coin6', 'coin1', 'coin2'), hp=1, attack=1)
        self.confirm_battle_roll(g)
        action = g.combat_action('attack')
        self.assertEqual(action['ending'], 'win')
        self.assertEqual((g.state['phase'], g.state['combat']['stage'], enemy['hp']), ('COMBAT', 'over', 0))
        self.assertFalse(g.combat_action('attack'))
        result = g.finish_combat()
        self.assertTrue(result['win'])
        self.assertIsNone(g.state['combat'])

    def test_one_by_one_toss_is_allowed_in_combat(self):
        g = self.game()
        self.open_battle(g, kinds=('coin6', 'coin6', 'coin1', 'coin2'), hp=1000)
        for uid in g.auto_combat_pick():
            g.select(uid)
        with patch.object(g, 'random', return_value=0.0):
            self.assertTrue(g.toss(mode='one'))
        self.assertEqual(g.state['throw_mode'], 'one')
        # 하나씩 던지기는 2번째 윷부터 꽝이 나올 수 있다(첫 윷은 코인까지만).
        self.assertEqual(g.state['roll_faces'], ['coin', 'bust', 'bust', 'bust'])
        self.assertTrue(g.in_combat_stage('rethrow'))

    def test_victory_immediately_multiplies_same_turn_and_returns_cards(self):
        for kind, role, factor in (('scout', 'monster', 1.5), ('trailScout', 'monster', 2), ('tiger', 'gatekeeper', 3)):
            with self.subTest(kind=kind):
                g = self.game()
                enemy = self.enemy(g, kind=kind, role=role, hp=1)
                self.roll(g, PAIR, extra=('coin6',) * 4)
                tosses = g.state['tosses']
                events = list(g.move_steps('2'))
                self.assertEqual(events[-1]['type'], 'combatStart')
                self.assertEqual(g.state['phase'], 'COMBAT')
                self.assertEqual(g.state['combat']['buff'], 0)
                self.assertEqual(g.state['score'], 0)
                result = self.play(g, 'attack')
                expected_add = 10 + 20 + g.enemy_reward(enemy)
                self.assertTrue(result['win'])
                self.assertEqual(g.state['round_mult'], factor)
                self.assertEqual(g.state['turn_add'], expected_add)
                self.assertEqual(g.active()['carry'], g._round_score(expected_add * factor))
                self.assertEqual(g.state['score'], 0)
                self.assertEqual(g.state['tosses'], tosses)
                self.assertEqual(g.state['phase'], 'DRAW')
                self.assertEqual(g.state['used'], [])
                self.assertFalse(any(e.get('type') == 'heal' for e in g.state['events']))

    def test_resume_origin_and_multiple_path_combats_is_serializable(self):
        g = self.game()
        first = self.enemy(g, pos='1', hp=1)
        second = self.enemy(g, pos='2', hp=1)
        self.roll(g, hand='gae', extra=('coin6',) * 8)
        list(g.move_steps('3'))
        self.assertEqual(g.state['combat']['boss_id'], first['id'])
        self.assertEqual(g.state['combat']['resume']['moved_steps'], 0)
        g.state['combat']['resume'] = json.loads(json.dumps(g.state['combat']['resume']))
        self.play(g, 'attack')
        self.assertEqual(g.state['phase'], 'COMBAT')
        self.assertEqual(g.state['combat']['boss_id'], second['id'])
        self.play(g, 'attack')
        self.assertEqual(g.state['phase'], 'DRAW')
        self.assertEqual([step['pos'] for step in g.state['roll_detail']['result']['path']], ['2', '3'])
        self.assertEqual(g.state['turn_add'], 20 + 80)
        self.assertEqual(g.state['round_mult'], 2.25)
        self.assertEqual(g.active()['carry'], 225)
        self.assertEqual(g.state['score'], 0)

    def test_loss_catches_full_hp_and_cancels_whole_turn_add(self):
        g = self.game()
        self.enemy(g, hp=1000, attack=999)
        g.state.update(score=70, round_mult=2)
        g.active()['carry'] = 150
        g.state['pieces'][0]['hp'] = 1
        self.roll(g, FOUR, extra=('coin1',) * 4)
        list(g.move_steps('2'))
        result = self.play(g, 'attack')
        self.assertEqual((result['win'], result['caught'], result['reward']), (False, True, 0))
        self.assertEqual((g.state['score'], g.state['turn_add']), (70, 0))
        self.assertEqual(g.state['round_mult'], 2)
        self.assertEqual(g.active()['carry'], 0)
        self.assertIsNone(g.active()['pos'])
        self.assertEqual(g.active()['history'], [])
        self.assertEqual(g.state['pieces'][0]['hp'], g.stats(g.state['pieces'][0])['maxHp'])
        self.assertEqual(g.state['phase'], 'DRAW')
        self.assertFalse(g.state['pieces'][0]['dead'])
        self.assertEqual(g.state['roll_detail']['heal'], 0)

    def test_scout_pause_resumes_remaining_scout_master_and_finish_after_loss(self):
        g = self.game()
        attacker = self.enemy(g, pos='3', hp=1000, attack=999)
        follower = self.enemy(g, pos='5', hp=1000)
        g.state['score'] = 80
        g.state['turn'] = 2
        g.data['gameMaster']['eventsV4']['weights'] = {'tile': 1}
        g.state['pieces'][0]['hp'] = 1
        self.roll(g, PAIR, extra=('coin1',) * 4)
        list(g.move_steps('2'))
        self.assertEqual(g.state['phase'], 'COMBAT')
        self.assertTrue(g.state['combat']['boss_first'])
        self.assertEqual(g.state['combat']['boss_id'], attacker['id'])
        self.assertEqual(g.state['combat']['resume']['remaining_enemy_ids'], [follower['id']])
        g.state['combat']['resume'] = json.loads(json.dumps(g.state['combat']['resume']))
        self.play(g, 'attack')
        self.assertEqual((g.state['score'], g.state['turn_add']), (80, 0))
        self.assertEqual(g.state['phase'], 'DRAW')
        self.assertEqual(len(g.state['enemies']), 2)
        self.assertEqual(g.state['turn'], 3)
        self.assertEqual(len(g.plan_now()['tiles']), 1)
        self.assertEqual(g.state['used'], [])

    def test_empty_hand_draws_recycles_and_exhaustion_is_defeat(self):
        g = self.game()
        self.open_battle(g, hp=1000)
        uids = list(g.state['hand'])
        self.play(g, 'attack')
        self.assertCountEqual(g.state['hand'], uids)
        self.assertEqual(g.state['combat']['discard'], [])
        self.assertEqual(g.state['draw'], [])
        g.state['hand'] = []
        self.assertTrue(g.auto_resolve_combat())
        result = g.state['events'][-1]
        self.assertEqual((result['win'], result['caught'], result['reason']), (False, True, 'cards_exhausted'))
        self.assertIsNone(g.state['combat'])
        self.assertIsNone(g.active()['pos'])

    def test_scout_victory_updates_turn_carry_and_heals(self):
        g = self.game()
        self.enemy(g, pos='3', hp=1)
        piece = g.state['pieces'][0]
        full_hp = g.stats(piece)['maxHp']
        piece['hp'] = 1
        self.roll(g, PAIR, extra=('coin6',) * 4)
        list(g.move_steps('2'))
        self.assertTrue(g.state['combat']['boss_first'])
        result = self.play(g, 'attack')
        self.assertEqual((g.state['turn_add'], g.state['round_mult'], g.state['score']), (70, 1.5, 0))
        self.assertEqual(g.active()['carry'], 105)
        self.assertEqual(result['player_after'], 1 + ceil(full_hp * .3))
        self.assertEqual(piece['hp'], result['player_after'] + ceil(full_hp * .1))
        self.assertEqual(g.state['roll_detail']['heal'], 0)
        self.assertEqual(g.state['phase'], 'DRAW')

    def test_standalone_enemy_phase_resumes_without_stuck_resolve(self):
        g = self.game()
        self.enemy(g, pos='2', hp=1)
        g.state.update(hand=self.cards(g, PLAIN), draw=[])
        list(g.enemy_steps())
        self.assertEqual(g.state['phase'], 'COMBAT')
        self.play(g, 'attack')
        self.assertEqual(g.state['phase'], 'DRAW')
        self.assertTrue(g.state['enemies'][0]['battle']['win'])

    def test_victory_restores_zero_hp_rider_and_applies_win_heal(self):
        g = self.game(pieces=2)
        g.state['groups'] = [dict(id=0, ids=[0, 1], pos='1', route='outer', history=[])]
        g.state['pieces'][1]['hp'] = 0
        self.open_battle(g, hp=1)
        self.play(g, 'attack')
        rider = g.state['pieces'][1]
        self.assertEqual(rider['hp'], 1 + ceil(g.stats(rider)['maxHp'] * .3))

    def test_auto_pick_uses_four_highest_ranks_and_preview_is_read_only(self):
        g = self.game()
        self.open_battle(g, kinds=('coin1', 'coin1', 'coin2', 'coin6', 'joker'), hp=100)
        before = deepcopy(g.state)
        picks = g.auto_combat_pick()
        hand = g.state['hand']
        self.assertEqual(picks, [hand[3], hand[4], hand[2], hand[0]])
        self.assertFalse(g.combat_preview()['ready'])
        self.assertEqual(picks, g.auto_combat_pick())
        self.assertEqual(g.state, before)
        g.auto_resolve_combat()
        self.assertNotEqual(g.state['phase'], 'COMBAT')
        g = self.game()
        self.enemy(g, hp=1)
        self.roll(g, extra=('coin6',) * 4)
        before = deepcopy(g.state)
        first, second = g.preview('2'), g.preview('2')
        self.assertEqual(first, second)
        self.assertEqual(g.state, before)
        self.assertIsNone(first['state']['combat'])

    def test_view_model_invalidates_for_multiplier_and_combat_fields(self):
        g = self.game()
        vm = FrameViewModel()
        before = vm._state_key(g)
        g.state['round_mult'] = 2
        self.assertNotEqual(before, vm._state_key(g))
        self.open_battle(g)
        before = vm._state_key(g)
        self.confirm_battle_roll(g)
        self.assertNotEqual(before, vm._state_key(g))
        for key, value in (('turn', 1), ('enemy_block', 9), ('player_block', 3)):
            before = vm._state_key(g)
            g.state['combat'][key] = value
            self.assertNotEqual(before, vm._state_key(g))

    def test_auto_resolve_limit_preserves_unfinished_combat(self):
        g = self.game()
        self.open_battle(g, hp=1000)
        self.assertFalse(g.auto_resolve_combat(max_turns=1))
        self.assertEqual(g.state['phase'], 'COMBAT')
        self.assertEqual(g.state['combat']['turn'], 1)
        self.assertEqual(g.state['events'], [])

    def test_buy_piece_uses_shop_prices_next_round_and_maximum_four(self):
        g = self.game()
        self.assertEqual(len(g.state['templates']), 1)
        self.assertFalse(g.buy_piece())
        g.state.update(phase='SHOP', coins=100)
        g.state['deck_traits'] = []
        for count, cost in ((2, 5), (3, 8), (4, 12)):
            before = g.state['coins']
            self.assertEqual(g.next_piece_cost(), cost)
            self.assertTrue(g.buy_piece())
            self.assertEqual(g.state['coins'], before - cost)
            self.assertEqual(len(g.state['templates']), count)
            self.assertEqual(len(g.state['pieces']), 1)
        self.assertIsNone(g.next_piece_cost())
        self.assertFalse(g.buy_piece())
        g.advance_round()
        g.set_risk('standard')
        self.assertTrue(g.start_round())
        self.assertEqual(len(g.state['pieces']), 4)
        self.assertTrue(all(group['pos'] is None for group in g.state['groups']))
        g = self.game()
        g.state.update(phase='SHOP', coins=0)
        self.assertFalse(g.buy_piece())

    def test_combat_partial_toss_and_rethrow_score_cost(self):
        # 2026-12-07: 전투에서도 슬롯 일부(1~3칸)만 채워 투척 가능, 다시 던지기는 점수 5점 소모.
        g = self.game()
        g.active()['carry'] = 8
        self.open_battle(g, kinds=('coin1', 'coin2', 'coin3', 'coin4', 'coin5', 'coin6'), hp=1000)
        hand = list(g.state['hand'])
        g.select(hand[0])
        with patch.object(g, 'random', return_value=0.0):
            self.assertTrue(g.toss())
        self.assertTrue(g.in_combat_stage('select'))
        self.assertEqual(g.state['rolled'], [hand[0]])
        self.assertEqual(g.state['roll_faces'], ['coin'])

        for uid in hand[1:4]:
            g.select(uid)
        with patch.object(g, 'random', return_value=0.5):
            self.assertTrue(g.toss())
        self.assertTrue(g.in_combat_stage('rethrow'))
        self.assertEqual(len(g.state['rolled']), 4)

        self.assertTrue(g.toggle_lock(1))
        self.assertTrue(g.can_rethrow())
        with patch.object(g, 'random', return_value=0.5):
            self.assertTrue(g.rethrow())
        self.assertEqual((g.active()['carry'], g.state['score'], g.state['rethrows_left']), (3, 0, 1))

        # 보유+확정 3점(< 5점)이므로 전투에서도 추가 다시 던지기 불가.
        self.assertTrue(g.toggle_lock(1))
        self.assertFalse(g.can_rethrow())
        self.assertFalse(g.rethrow())
        self.assertEqual((g.active()['carry'], g.state['rethrows_left']), (3, 1))


if __name__ == '__main__':
    unittest.main()
