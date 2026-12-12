"""v6 전투 손맛(combat_juice) 검사: HP 잔상 스플라인·연타·회복·방어·처치·히트스탑 상한. SDL 없이 돈다."""
import math
import unittest

import combat_juice as cj
from combat_juice import CombatJuice, Hitstop, HpTrail, trail_progress

SAMPLES = [k / 400 for k in range(401)]


class SplineTests(unittest.TestCase):
    def test_boundaries_and_nodes(self):
        self.assertEqual(trail_progress(0), 0)
        self.assertEqual(trail_progress(1), 1)
        self.assertEqual(trail_progress(-3), 0)
        self.assertEqual(trail_progress(7), 1)
        for u in cj.NODES:
            self.assertAlmostEqual(trail_progress(u), math.log1p(7 * u) / math.log(8), places=12)

    def test_half_time_is_about_72_percent(self):
        self.assertAlmostEqual(trail_progress(.5), .7233, places=3)

    def test_monotone_without_overshoot(self):
        values = [trail_progress(u) for u in SAMPLES]
        for a, b in zip(values, values[1:]):
            self.assertLessEqual(a, b + 1e-12)
        self.assertTrue(all(0 <= v <= 1 for v in values))

    def test_end_slopes_are_zero_and_front_loaded(self):
        self.assertEqual(cj.SPLINE.m[0], 0)
        self.assertEqual(cj.SPLINE.m[-1], 0)
        # 초반 빠른 낙하: 앞 절반에 전체의 70% 이상이 끝난다.
        self.assertGreater(trail_progress(.5), .7)

    def test_bake_matches_spline(self):
        table = cj.SPLINE.bake(9)
        self.assertEqual(len(table), 9)
        self.assertEqual(table[0], 0)
        self.assertAlmostEqual(table[-1], 1)


class TrailTests(unittest.TestCase):
    def test_hit_cuts_bar_and_holds_then_decays(self):
        bar = HpTrail(80)
        bar.hit(52, 10.0)
        self.assertEqual(bar.hp, 52)
        self.assertEqual(bar.trail(10.0), 80)
        self.assertEqual(bar.trail(10.0 + cj.HOLD_SEC - 1e-6), 80)
        half = bar.trail(10.0 + cj.HOLD_SEC + cj.DECAY_SEC / 2)
        self.assertAlmostEqual(half, 80 - 28 * trail_progress(.5))
        self.assertEqual(bar.trail(10.0 + cj.HOLD_SEC + cj.DECAY_SEC), 52)

    def test_trail_never_reverses_or_undershoots(self):
        bar = HpTrail(80)
        bar.hit(52, 0.0)
        values = [bar.trail(t / 1000) for t in range(0, 400)]
        for a, b in zip(values, values[1:]):
            self.assertGreaterEqual(a, b - 1e-9)
        self.assertTrue(all(52 <= v <= 80 for v in values))

    def test_multi_hit_continues_from_current_trail(self):
        bar = HpTrail(100)
        bar.hit(70, 0.0)
        mid = bar.trail(.2)
        self.assertTrue(70 < mid < 100)
        bar.hit(50, .2)
        self.assertAlmostEqual(bar.trail_start, mid)
        self.assertEqual(bar.trail(.2 + cj.HOLD_SEC / 2), mid)  # 유지 시간을 다시 센다
        self.assertEqual(bar.trail(.2 + cj.HOLD_SEC + cj.DECAY_SEC), 50)

    def test_heal_cuts_trail_and_glows(self):
        bar = HpTrail(80)
        bar.hit(40, 0.0)
        bar.heal(60, .1)
        state = bar.state(.1)
        self.assertEqual(state['trail'], 60)
        self.assertEqual(state['hp'], 60)
        self.assertEqual(state['heal_from'], 40)
        self.assertGreater(state['heal'], 0)
        self.assertEqual(bar.state(.1 + cj.HEAL_GLOW_SEC)['heal'], 0)

    def test_full_block_only_pulses_shield(self):
        juice = CombatJuice()
        juice.strike('k', 'player', 30, 30, 1.0, blocked=True)
        state = juice.sync('k', 'player', 30, 1.05)
        self.assertEqual((state['hp'], state['trail']), (30, 30))
        self.assertGreater(state['shield'], 0)
        self.assertEqual(juice.hitstop.windows, [])

    def test_kill_reaches_zero_first_and_settles_inside_outro(self):
        from app import App
        juice = CombatJuice()
        juice.strike('k', 'enemy', 40, 0, 2.0)
        state = juice.sync('k', 'enemy', 0, 2.0)
        self.assertEqual(state['hp'], 0)
        self.assertEqual(state['trail'], 40)
        self.assertLess(juice.settle_time('enemy') - 2.0, App.COMBAT_OUTRO)
        self.assertEqual(juice.sync('k', 'enemy', 0, 2.0 + App.COMBAT_OUTRO)['trail'], 0)

    def test_hp_waits_for_impact_frame(self):
        juice = CombatJuice()
        juice.strike('k', 'enemy', 50, 30, 5.0)
        self.assertEqual(juice.sync('k', 'enemy', 30, 4.9)['hp'], 50)
        self.assertEqual(juice.sync('k', 'enemy', 30, 5.0)['hp'], 30)

    def test_unscheduled_change_is_followed(self):
        juice = CombatJuice()
        juice.sync('k', 'enemy', 50, 0.0)
        state = juice.sync('k', 'enemy', 35, 1.0)
        self.assertEqual((state['hp'], state['trail']), (35, 50))
        self.assertGreater(juice.sync('k', 'enemy', 45, 2.0)['heal'], 0)

    def test_new_combat_resets(self):
        juice = CombatJuice()
        juice.strike('a', 'enemy', 50, 20, 0.0)
        state = juice.sync('b', 'enemy', 70, .01)
        self.assertEqual((state['hp'], state['trail']), (70, 70))


class HitstopTests(unittest.TestCase):
    def test_lengths(self):
        stop = Hitstop()
        self.assertAlmostEqual(stop.add('normal', 0.0), .035)
        stop = Hitstop()
        self.assertAlmostEqual(stop.add('heavy', 0.0), .065)

    def test_chain_total_capped_at_90ms(self):
        stop = Hitstop()
        total = sum(stop.add('heavy', t) for t in (0.0, .1, .2, .3))
        self.assertAlmostEqual(total, cj.HITSTOP_CHAIN_CAP)
        self.assertAlmostEqual(stop.frozen_between(-1, 5), cj.HITSTOP_CHAIN_CAP)

    def test_separate_chains_reset_budget(self):
        stop = Hitstop()
        stop.add('heavy', 0.0)
        stop.add('heavy', .1)
        self.assertAlmostEqual(stop.add('heavy', 3.0), .065)

    def test_pose_freezes_but_trail_keeps_real_time(self):
        juice = CombatJuice()
        juice.strike('k', 'enemy', 80, 52, 1.0, heavy=True)
        self.assertEqual(juice.hitstop.pose_now(1.03), 1.0)
        self.assertAlmostEqual(juice.hitstop.pose_age(.9, 1.2), .3 - .065)
        # 잔상은 정지와 상관없이 실제 시각으로 진행한다.
        late = 1.0 + cj.HOLD_SEC + cj.DECAY_SEC
        self.assertEqual(juice.sync('k', 'enemy', 52, late)['trail'], 52)

    def test_skill_event_hitstop_respects_cap(self):
        juice = CombatJuice()
        events = [dict(skill_id='flame', vfx='vfx-flame-burst', hitstop_ms=65),
                  dict(skill_id='x', vfx='vfx-gold-chain', hitstop_ms=65)]
        self.assertEqual(juice.skill_events(events, 'enemy', 0.0), ['vfx-flame-burst', 'vfx-gold-chain'])
        juice.strike('k', 'enemy', 50, 20, .3, heavy=True)
        self.assertLessEqual(juice.hitstop.frozen_between(-1, 5), cj.HITSTOP_CHAIN_CAP + 1e-9)


class AssetNameTests(unittest.TestCase):
    def test_vfx_names(self):
        self.assertEqual(cj.vfx_name(dict(vfx='vfx-jade-pierce')), 'vfx-jade-pierce')
        self.assertEqual(cj.vfx_name(dict(vfx='v6/vfx-gold-chain.png')), 'vfx-gold-chain')
        self.assertEqual(cj.vfx_name(dict(skill_id='crimson_cleave')), 'vfx-crimson-cleave')
        self.assertIsNone(cj.vfx_name(dict(skill_id='nothing')))
        self.assertIsNone(cj.vfx_name('bad'))

    def test_intent_drop_hero_fallbacks(self):
        self.assertEqual(cj.intent_asset('aoe'), ('v6/intent-aoe.png', 2))
        self.assertEqual(cj.intent_asset('attack'), ('intent-attack.png', 3))
        self.assertEqual(cj.intent_asset('mystery'), ('intent-attack.png', 3))
        self.assertEqual(cj.intent_label('mystery'), '행동')
        self.assertEqual(cj.drop_asset('legendary'), 'v6/drop-legendary.png')
        self.assertEqual(cj.drop_asset(None), 'v6/drop-common.png')
        self.assertEqual(cj.hero_asset(dict(archetype_id='jade_tiger')), 'v6/unit-jade-tiger.png')
        self.assertIsNone(cj.hero_asset(dict(hp=3)))

    def test_v6_files_exist(self):
        root = cj_root()
        names = [*(n + '.png' for n in cj.SKILL_VFX), *(cj.drop_asset(r)[3:] for r in cj.DROP_RARITIES),
                 *(f'intent-{k}.png' for k in cj.V6_INTENTS), *(p[3:] for p in cj.HERO_UNITS.values()),
                 cj.LOOT_BEAM[3:], cj.SUMMON_SLOT_FRAME[3:]]
        missing = [n for n in names if not (root / n).is_file()]
        self.assertEqual(missing, [])


def cj_root():
    from engine import SHARED
    return SHARED / 'assets' / 'pixel-v2' / 'v6'


if __name__ == '__main__':
    unittest.main()
