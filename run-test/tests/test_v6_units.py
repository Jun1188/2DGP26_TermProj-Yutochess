"""v6 유닛 코어(units_v6): 소환 슬롯·상점 육성 4종·길잡이 확률 조작·하위 호환."""
import unittest
from copy import deepcopy

from engine import Game
import units_v6


def shop_game(overflow=200, coins=20, seed=11):
    """v6 판을 상점 단계로 바로 옮긴다(정산 초과점 overflow를 소환 예산으로)."""
    g = Game(seed=seed, v6=True)
    g.start()
    s = g.state
    s['reward'] = dict(overflow=overflow)
    s['total'] = 1000
    s['coins'] = coins
    s['phase'] = 'CHOICE'
    g.enter_shop()
    return g


def add_unit(g, archetype_id, star=1, slot=None):
    row = units_v6._new_unit(g, archetype_id)
    row['star'] = star
    v6 = g.state['v6']
    if slot:
        v6[slot].append(row['uid'])
    else:
        units_v6._place(g, row)
    units_v6.sync_templates(g)
    return row


def select_game(seed=5, hand=('coin1', 'coin2', 'coin3', 'coin4')):
    """SELECT 단계에서 손패 앞 4장을 정해 둔 v6 판(첫 라운드 1-1)."""
    g = Game(seed=seed, v6=True)
    g.start()
    g.draw_hand(); g.reveal_hand()
    return g


class V6CompatTest(unittest.TestCase):
    def test_v6_is_off_by_default_and_has_no_state(self):
        g = Game()
        g.start()
        self.assertFalse(g.v6)
        self.assertNotIn('v6', g.state)

    def test_v6_keeps_map_and_toss_random_stream_unchanged(self):
        # 소환·드롭·웨이브는 별도 난수열을 쓰므로, 베팅이 없으면 같은 시드의 투척 결과가 v6 끄기와 같다.
        results = []
        for flag in (False, True):
            g = Game(seed=77, v6=flag)
            g.start()
            g.draw_hand(); g.reveal_hand()
            for uid in g.state['hand'][:4]:
                g.select(uid)
            g.toss(mode='one')
            results.append((list(g.state['roll_faces']), g.state['rng'], list(g.state['hand'])))
        self.assertEqual(results[0], results[1])

    def test_spend_score_keeps_rethrow_log_and_order(self):
        g = Game(v6=True)
        g.start()
        group = g.active()
        group['carry'] = 7
        g.state['score'] = 10
        self.assertTrue(g.spend_rethrow_score())
        self.assertEqual((group['carry'], g.state['score']), (2, 10))
        self.assertTrue(g.spend_score(5, '길잡이'))
        self.assertEqual((group['carry'], g.state['score']), (0, 7))
        self.assertEqual(g.state['log'][-2:], ['다시 던지기 -5점', '길잡이 -5점'])
        self.assertFalse(g.spend_score(50, '길잡이'))


class V6UnitIdentityTest(unittest.TestCase):
    def test_starting_piece_maps_to_free_common_unit_with_separate_ids(self):
        g = Game(v6=True)
        g.start()
        v6 = g.state['v6']
        self.assertEqual(len(v6['units']), 1)
        row = v6['units'][0]
        self.assertEqual((row['archetype_id'], row['rarity'], row['star']), ('jangdan_kkun', 'common', 1))
        self.assertIsInstance(row['uid'], int)
        self.assertEqual(g.state['templates'][0]['unit_uid'], row['uid'])
        self.assertEqual(g.state['pieces'][0]['unit_uid'], row['uid'])

    def test_enable_v6_after_start_migrates_existing_templates(self):
        g = Game()
        g.start(prepare=True)
        g.enable_v6()
        self.assertEqual(g.state['templates'][0]['unit_uid'], g.state['v6']['units'][0]['uid'])

    def test_choose_starter_switches_archetype_before_round(self):
        g = Game(v6=True)
        g.start(prepare=True)
        self.assertTrue(units_v6.choose_starter(g, 'jangseung_jigi'))
        self.assertEqual(g.state['templates'][0]['baseHealth'], 48)
        self.assertFalse(units_v6.choose_starter(g, 'flame_shaman'))


class V6SummonTest(unittest.TestCase):
    def test_first_summon_is_free_then_40_then_80_then_closed(self):
        g = shop_game(overflow=200)
        costs = []
        for _ in range(3):
            result = units_v6.summon_unit(g)
            self.assertTrue(result['ok'], result)
            costs.append((result['free'], result['cost']))
        self.assertEqual(costs, [(True, 0), (False, 40), (False, 80)])
        self.assertEqual(g.state['v6']['summon']['budget'], 80)
        # 소비한 초과점만 기록 점수에서 뺀다(무료분 제외).
        self.assertEqual(g.state['total'], 1000 - 120)
        self.assertEqual(units_v6.summon_unit(g, replace_uid=g.state['v6']['units'][-1]['uid'])['reason'], 'closed')

    def test_summon_needs_overflow_budget(self):
        g = shop_game(overflow=30)
        self.assertTrue(units_v6.summon_unit(g)['ok'])  # 무료 체험
        result = units_v6.summon_unit(g)
        self.assertEqual((result['ok'], result['reason']), (False, 'budget'))

    def test_full_roster_needs_replacement_and_keeps_slot(self):
        g = shop_game(overflow=500)
        for archetype_id in ('jangdan_kkun', 'jangseung_jigi', 'jade_tiger'):
            add_unit(g, archetype_id)
        v6 = g.state['v6']
        self.assertEqual((len(v6['field']), len(v6['bench'])), (2, 2))
        self.assertEqual(units_v6.summon_unit(g)['reason'], 'need_replace')
        target = v6['bench'][0]
        result = units_v6.summon_unit(g, replace_uid=target)
        self.assertTrue(result['ok'])
        self.assertIsNone(units_v6.unit(g, target))
        self.assertEqual(v6['bench'][0], result['unit']['uid'])
        self.assertEqual(result['replaced']['uid'], target)

    def test_odds_with_silver_ring_and_jangdanpae(self):
        g = shop_game()
        base = units_v6.summon_odds(g, 'flame_shaman')
        self.assertAlmostEqual(base['target_chance'], 0.125)
        ring = units_v6.summon_odds(g, 'flame_shaman', use_silver_ring=True)
        self.assertEqual(ring['rarity'], dict(common=0.55, rare=0.4, epic=0.05))
        both = units_v6.summon_odds(g, 'flame_shaman', use_jangdanpae=True, use_silver_ring=True)
        self.assertAlmostEqual(both['target_chance'], 0.40)
        self.assertEqual(both['fixed_family'], 'jangdan')

    def test_rarity_reel_follows_70_25_5(self):
        g = shop_game()
        counts = dict(common=0, rare=0, epic=0)
        table = g.data['unitsV6']['summon']['rarityOdds']
        for _ in range(4000):
            counts[units_v6._pick(g, table)] += 1
        self.assertAlmostEqual(counts['common'] / 4000, 0.70, delta=0.03)
        self.assertAlmostEqual(counts['rare'] / 4000, 0.25, delta=0.03)
        self.assertAlmostEqual(counts['epic'] / 4000, 0.05, delta=0.015)

    def test_jangdanpae_fixes_family_and_is_consumed(self):
        g = shop_game(coins=5)
        self.assertTrue(units_v6.buy_jangdanpae(g))
        self.assertEqual(g.state['coins'], 3)
        result = units_v6.summon_unit(g, use_jangdanpae=True)
        self.assertEqual(result['family'], 'jangdan')
        self.assertNotIn('jangdanpae', g.state['v6']['items'])

    def test_pity_grants_family_lock_after_two_misses_and_resets_on_target_change(self):
        g = shop_game(overflow=500)
        summon = g.state['v6']['summon']
        summon['free_used'] = True
        units_v6.set_codex_target(g, 'haetae_guard')  # 영웅 수호: 5% × 50%라 거의 놓친다
        summon['misses'] = 1
        g.state['v6']['rng'] = 1  # 영웅이 아닌 결과가 나오는 시드
        result = units_v6.summon_unit(g)
        self.assertNotEqual(result['archetype_id'], 'haetae_guard')
        self.assertEqual(result['pity'], 'suho')
        self.assertEqual(units_v6.summon_odds(g)['fixed_family'], 'suho')
        locked = units_v6.summon_unit(g)
        self.assertEqual(locked['family'], 'suho')
        units_v6.set_codex_target(g, 'jade_tiger')
        self.assertEqual((summon['misses'], summon['lock']), (0, None))


class V6WorkshopTest(unittest.TestCase):
    def test_sacrifice_raises_mastery_returns_gear_and_protects_last_field_unit(self):
        g = shop_game(coins=5)
        owner = g.state['v6']['units'][0]
        self.assertEqual(units_v6.sacrifice_unit(g, 99, owner['uid'])['reason'], 'target')
        material = add_unit(g, 'jangseung_jigi', slot='bench')
        material['learned'] = dict(kind='skill', skill='thorn_strike', name='가시 찌르기', rarity='common', attr=None)
        # 출전 유닛이 하나뿐이면 그 유닛은 재료가 될 수 없다.
        self.assertEqual(units_v6.sacrifice_unit(g, material['uid'], owner['uid'])['reason'], 'last_field')
        result = units_v6.sacrifice_unit(g, owner['uid'], material['uid'])
        self.assertTrue(result['ok'])
        self.assertEqual(result['mastery'], 1)
        self.assertEqual(g.state['coins'], 4)
        self.assertEqual(g.state['v6']['bag'][0]['skill'], 'thorn_strike')
        self.assertIsNone(units_v6.unit(g, material['uid']))
        add_unit(g, 'jangseung_jigi', slot='bench')
        self.assertTrue(units_v6.sacrifice_unit(g, owner['uid'], g.state['v6']['bench'][0])['ok'])
        add_unit(g, 'jangseung_jigi', slot='bench')
        self.assertEqual(units_v6.sacrifice_unit(g, owner['uid'], g.state['v6']['bench'][0])['reason'], 'max_mastery')

    def test_merge_needs_same_archetype_and_star_and_reports_lost_augment(self):
        g = shop_game(coins=5)
        keep = g.state['v6']['units'][0]
        other = add_unit(g, 'jangdan_kkun', slot='bench')
        wrong = add_unit(g, 'jangseung_jigi', slot='bench')
        self.assertFalse(units_v6.merge_units(g, keep['uid'], wrong['uid'])['ok'])
        keep['augment'], other['augment'] = 'jeomji', 'eotbak'
        preview = units_v6.merge_preview(g, keep['uid'], other['uid'], augment_from=other['uid'])
        self.assertEqual((preview['augment'], preview['lost_augments']), ('eotbak', ['jeomji']))
        result = units_v6.merge_units(g, keep['uid'], other['uid'], augment_from=other['uid'])
        self.assertTrue(result['ok'])
        self.assertEqual((result['star'], keep['augment'], g.state['coins']), (2, 'eotbak', 3))
        self.assertGreater(g.state['templates'][0]['baseHealth'], 40)
        third = add_unit(g, 'jangdan_kkun', star=2, slot='bench')
        self.assertFalse(units_v6.merge_units(g, keep['uid'], third['uid'])['ok'])  # 시제품 상한 2성

    def test_promote_branches_keep_uid_gear_and_mastery(self):
        g = shop_game()
        row = g.state['v6']['units'][0]
        self.assertEqual(units_v6.promote_unit(g, row['uid'], 'sangsoe')['reason'], 'not_ready')
        row['mastery']['steady_beat'] = 2
        row['learned'] = dict(kind='skill', skill='ember_bell', name='불씨방울', rarity='rare', attr=None)
        self.assertEqual(units_v6.promote_options(g, row['uid']), ['sogojabi', 'sangsoe'])
        result = units_v6.promote_unit(g, row['uid'], 'sangsoe')
        self.assertTrue(result['ok'])
        self.assertEqual((row['uid'], row['archetype_id'], row['signature']), (1, 'sangsoe', 'binding_tune'))
        self.assertEqual(row['mastery'], {'binding_tune': 2})
        self.assertEqual(row['learned']['skill'], 'ember_bell')
        hero = add_unit(g, 'dokkaebi_warlord', star=2, slot='bench')
        self.assertEqual(units_v6.promote_unit(g, hero['uid'], 'sangsoe')['reason'], 'no_branch')

    def test_imprint_needs_token_and_confirms_replacement(self):
        g = shop_game()
        row = g.state['v6']['units'][0]
        self.assertEqual(units_v6.imprint_augment(g, row['uid'], 'jeomji')['reason'], 'no_token')
        offer = units_v6.offer_augments(g)
        self.assertEqual(sorted(offer), ['eotbak', 'jeomji'])
        self.assertTrue(units_v6.pick_augment(g, 'jeomji'))
        self.assertTrue(units_v6.imprint_augment(g, row['uid'], 'jeomji')['ok'])
        g.state['v6']['augment_tokens'].append('eotbak')
        ask = units_v6.imprint_augment(g, row['uid'], 'eotbak')
        self.assertEqual((ask['ok'], ask['needs_confirm'], ask['lost']), (False, True, 'jeomji'))
        self.assertEqual(row['augment'], 'jeomji')
        self.assertTrue(units_v6.imprint_augment(g, row['uid'], 'eotbak', confirm=True)['ok'])
        self.assertEqual(row['augment'], 'eotbak')


class V6GuideBetTest(unittest.TestCase):
    def test_reweight_formula_matches_design_example(self):
        self.assertAlmostEqual(units_v6.reweight(0.25, 2), 0.40)
        self.assertEqual(units_v6.reweight(0.0, 2), 0.0)

    def test_unreachable_target_costs_nothing(self):
        g = select_game()
        g.active()['carry'] = 30
        result = units_v6.bet_target_tile(g, '15')
        self.assertEqual((result['ok'], result['reason']), (False, 'unreachable'))
        self.assertEqual(g.active()['carry'], 30)

    def test_bet_spends_10_from_carry_once_per_toss_and_reports_odds(self):
        g = select_game()
        group = g.active()
        group['carry'] = 25
        for uid in g.state['hand'][:4]:
            g.select(uid)
        preview = units_v6.bet_preview(g, '3')
        self.assertEqual(preview['hands'], ['geol', 'mo', 'yut'])
        self.assertAlmostEqual(preview['after'], units_v6.reweight(preview['before'], 2))
        result = units_v6.bet_target_tile(g, '3')
        self.assertTrue(result['ok'])
        self.assertEqual(group['carry'], 15)
        self.assertEqual(units_v6.bet_target_tile(g, '2')['reason'], 'phase')

    def test_score_shortage_blocks_bet(self):
        g = select_game()
        g.active()['carry'] = 9
        self.assertEqual(units_v6.bet_target_tile(g, '3')['reason'], 'score')

    def test_jeomji_makes_first_guide_of_round_free(self):
        g = select_game()
        g.state['v6']['units'][0]['augment'] = 'jeomji'
        g.active()['carry'] = 0
        first = units_v6.bet_target_tile(g, '3')
        self.assertTrue(first['ok'])
        self.assertTrue(first['free'])
        self.assertEqual(units_v6.guide_cost(g), 10)

    def test_biased_toss_hits_target_at_reweighted_rate(self):
        g = select_game(seed=9)
        g.active()['carry'] = 50
        for uid in g.state['hand'][:4]:
            g.select(uid)
        self.assertTrue(units_v6.bet_target_tile(g, '3')['ok'])
        expected = g.state['v6']['bet']['after']
        base = deepcopy(g.state)
        hits, trials = 0, 3000
        for i in range(trials):
            g.state = deepcopy(base)
            g.state['rng'] = (i * 2654435761 + 12345) & 0xffffffff
            self.assertTrue(g.toss())
            hand = g.hand_for(g.state['rolled'], g.state['roll_faces'])
            hits += hand['id'] in ('geol', 'yut', 'mo')
        self.assertAlmostEqual(hits / trials, expected, delta=0.035)
        self.assertGreater(expected, base['v6']['bet']['before'])

    def test_biased_partial_toss_keeps_bust_rate(self):
        # 꽝·잭팟 전체 확률은 고정: 2번째 슬롯 부분 투척의 꽝 비율은 베팅이 있어도 12% 근처다.
        g = select_game(seed=13)
        g.active()['carry'] = 50
        g.select(g.state['hand'][0])
        g.toss()
        self.assertTrue(units_v6.bet_target_tile(g, '3')['ok'])
        g.select(g.state['hand'][0])
        base = deepcopy(g.state)
        busts, trials = 0, 3000
        for i in range(trials):
            g.state = deepcopy(base)
            g.state['rng'] = (i * 2246822519 + 777) & 0xffffffff
            self.assertTrue(g.toss())
            busts += g.state['roll_faces'][1] == 'bust'
        self.assertAlmostEqual(busts / trials, 0.12, delta=0.025)

    def test_rethrow_ends_bet_and_confirm_records_result(self):
        g = select_game()
        g.active()['carry'] = 60
        for uid in g.state['hand'][:4]:
            g.select(uid)
        units_v6.bet_target_tile(g, '3')
        g.toss()
        g.toggle_lock(0)
        self.assertTrue(g.rethrow())
        self.assertFalse(g.state['v6']['bet']['active'])
        self.assertTrue(g.confirm_toss())
        self.assertIsNone(g.state['v6']['bet'])
        self.assertEqual(g.state['v6']['bet_stats']['tries'], 1)
        self.assertEqual(g.state['v6']['events'][-1]['type'], 'guide_result')


if __name__ == '__main__':
    unittest.main()
