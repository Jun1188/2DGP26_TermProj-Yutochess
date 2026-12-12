"""Astra 6.3 engine only. No window, SDL or application imports."""
from copy import deepcopy
from itertools import combinations
import unittest

from engine import Game, load_data
from maps import player_edges
import loot_skills as loot
import procgen_v6 as pg
import units_v6 as units
import waves_v6 as waves


def reachable(edges, start, blocked=()):
    seen, queue = {start}, [start]
    for node in queue:
        for dest in edges[node]:
            if dest not in seen and dest not in blocked:
                seen.add(dest)
                queue.append(dest)
    return seen


def select(game, count=4):
    game.draw_hand()
    game.reveal_hand()
    for uid in game.state['hand'][:count]:
        game.select(uid)


def win(game, destination='skip'):
    s = game.state
    s['score'] = s['target'] + 100
    game.finish_turn(False)
    game.claim_reward(destination)


def deploy(game):
    if game.state['phase'] == 'ROUND':
        game.choose_round(game.state['round'])
    game.set_risk('standard')
    game.start_round()


class ProcgenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()
        cls.plans = [pg.generate_match(seed, 0, cls.data) for seed in range(100)]

    def game(self, trait, role=None):
        for plan in self.plans:
            for row in plan['rounds']:
                if row['trait_id'] == trait and (role is None or row['role'] == role):
                    g = Game(self.data, seed=plan['match_seed'], v6=True)
                    g.start(round_index=row['role']-1, seeded_match=True)
                    return g
        self.fail(trait)

    def test_hash_replay_and_diversity(self):
        for seed in (0, 0x00A63F12, 0xffffffff):
            for act in range(3):
                p = pg.generate_match(seed, act, self.data)
                self.assertEqual(p, pg.generate_match(seed, act, self.data))
        self.assertGreater(len({str([r['cells'] for r in p['rounds']]) for p in self.plans}), 95)
        self.assertEqual({r['trait_id'] for p in self.plans for r in p['rounds']},
                         {t['id'] for t in self.data['roundTraitsV6']})
        self.assertFalse(any(p['fallback'] for p in self.plans))

    def test_100_seeds_no_softlocks(self):
        allowed = {r['id']: r['roles'] for r in self.data['roundTraitsV6']}
        for p in self.plans:
            with self.subTest(seed=p['match_seed']):
                rows, layers = p['rounds'], []
                self.assertEqual(len({r['trait_id'] for r in rows}), 3)
                for i, r in enumerate(rows):
                    self.assertIn(i+1, allowed[r['trait_id']])
                    b = pg.board_for(r)
                    edges = player_edges(b)
                    edges['G'] = []
                    rev = {n: [src for src in edges if n in edges[src]] for n in edges}
                    nodes = set(edges) - {'END'} - set(b['obstacles'])
                    self.assertEqual(reachable(edges, '0'), nodes)
                    self.assertEqual(reachable(rev, 'G'), nodes)
                    self.assertEqual(r['route_witness']['fork'], list('012345'))
                    guards = {u['post'] for u in b['units']}
                    special = {s['pos'] for s in b['specials']}
                    drops = {d['pos'] for d in r['drops']}
                    layers.append([special, set(b['obstacles']), drops, guards])
                    self.assertEqual((len(special), len(guards), len(b['obstacles'])), (i+2, i+1, i))
                    self.assertTrue(drops <= special)
                    self.assertFalse(guards & special)
                    if not i:
                        self.assertIn(r['drops'][0]['pos'], ['2', '3'])
                        self.assertEqual(r['drops'][0]['kind'], 'skill')
                        self.assertFalse(guards & set('123456'))
                    else:
                        self.assertIn(r['pressure'] - rows[i-1]['pressure'], range(4, 7))
                        self.assertLessEqual(r['distance'] - rows[i-1]['distance'], 5)
                        for key, exit_node, drop in zip(('inner', 'outer'), ('a1', '6'), r['drops']):
                            path = r['route_witness'][key]
                            self.assertEqual(path[:2], ['5', exit_node])
                            self.assertEqual(path[-1], 'J')
                            self.assertIn(drop['pos'], path)
                            self.assertEqual(len(path), len(set(path)))
                            self.assertTrue(all(y in edges[x] for x, y in zip(path, path[1:])))
                        self.assertNotIn(r['drops'][1]['pos'], r['route_witness']['safe'])
                    if i == 2:
                        self.assertNotIn('G', reachable(edges, '0', {'19'}))
                        self.assertLessEqual(len(guards.intersection(r['route_witness']['safe'])), 2)
                for a, b in combinations(layers, 2):
                    scores = [len(x & y)/len(x | y) for x, y in zip(a, b)]
                    self.assertLessEqual(max(scores), 1/3)
                    self.assertLessEqual(sum(scores), 1)
                self.assertNotIn(rows[1]['wave_slots'][0]['candidates'][0],
                                 [w['candidates'][0] for w in rows[2]['wave_slots'][:2]])

    def test_fallback_and_bad_catalog(self):
        data = deepcopy(self.data)
        data['procgenV6']['maxAttempts'] = 0
        p = pg.generate_match(5, 0, data)
        self.assertTrue(p['fallback'])
        self.assertEqual([r['pressure'] for r in p['rounds']], [2, 6, 11])
        self.assertEqual(p, pg.generate_match(5, 0, data))
        data['procgenV6']['maxDistance'][0] = 1
        with self.assertRaisesRegex(ValueError, 'spike'):
            pg.generate_match(5, 0, data)

    def test_legacy_and_direct_scenes(self):
        data = {k: v for k, v in self.data.items() if k not in ('roundTraitsV6', 'procgenV6')}
        a, b = Game(self.data, v6=False), Game(data)
        a.start(seeded_match=True)
        b.start()
        for g in (a, b):
            select(g)
            g.toss()
            g.confirm_toss()
            self.assertIsNone(pg.match_view(g))
            self.assertNotIn('v6', g.state)
        self.assertEqual(a.state, b.state)
        a.enable_v6()
        self.assertIsNone(pg.match(a))
        for kwargs in (dict(practice=True), dict(round_index=0), dict(round_index=3), dict(seeded_match=False)):
            g = Game(self.data, v6=True)
            g.start(**kwargs)
            self.assertIsNone(pg.match(g))

    def test_view_is_detached_and_condition_does_not_reroll(self):
        g = Game(self.data, seed=1, v6=True)
        g.start(prepare=True, select_rounds=True)
        state = deepcopy(g.state)
        v = pg.match_view(g)
        self.assertEqual(v['seed_hex'], '00000001')
        self.assertEqual(v['current_rid'], '1-1')
        self.assertNotIn('attr', v['rounds'][0]['drops'][0])
        v['rounds'][0]['routes']['safe'].clear()
        self.assertEqual(g.state, state)
        self.assertTrue(g.reroll_round(0))
        self.assertEqual(pg.match(g)['plan'], self.plans[1])
        deploy(g)
        select(g)
        g.toss(forced='geol')
        g.confirm_toss()
        state = deepcopy(g.state)
        pos = pg.active_round(g)['drops'][0]['pos']
        self.assertIn(pos, g.destinations())
        preview = g.preview(pos)
        self.assertEqual(g.state, state)
        self.assertTrue(g.commit(preview))
        self.assertTrue(g.state['v6']['drops'][0]['consumed'])
        self.assertEqual(pg.match(g)['plan'], self.plans[1])

    def test_infinite_cycles_and_summon_independence(self):
        for select_rounds in (True, False):
            g = Game(self.data, seed=0, v6=True)
            g.start(prepare=True, select_rounds=select_rounds)
            for cycle in (0, 1):
                for i in range(3):
                    deploy(g)
                    self.assertEqual(g.state['round'], i)
                    self.assertEqual(pg.active_round(g), pg.generate_match(0, cycle, self.data)['rounds'][i])
                    win(g, 'shop' if select_rounds else 'skip')
                    if not cycle and i == 2:
                        self.assertEqual(g.state['phase'], 'DEMO_END')
                        self.assertTrue(g.continue_infinite())
                        self.assertFalse(g.continue_infinite())
                    if g.state['phase'] == 'SHOP':
                        self.assertEqual(units.summon_cost(g)['budget'], g.state['reward']['overflow'])
                        if select_rounds and not cycle and not i:
                            for _ in range(2):
                                self.assertTrue(units.summon_unit(g)['ok'])
                        g.advance_round()
                self.assertEqual(g.state['round'], 0)
                self.assertEqual(pg.match(g)['plan'], pg.generate_match(0, cycle+1, self.data))
            g.start()
            self.assertEqual(pg.match(g)['plan'], self.plans[0])
            self.assertEqual(g.state['v6']['summon']['history'], [])

    def test_split_cost_only_on_successful_partial(self):
        g = self.game('splitBeat')
        select(g, 2)
        g.toss(forced='flat')
        select(g, 2)
        g.toss(forced='back')
        self.assertEqual(g.rethrow_cost(), 0)
        self.assertFalse(g.rethrow())
        g.toggle_lock(0)
        self.assertTrue(g.rethrow())
        self.assertEqual(g.rethrow_cost(), 5)
        self.assertEqual(g.state['rethrows_used'], 1)
        self.assertEqual(g.score_preview()['rethrow_penalty'], 0)
        g.start()
        select(g)
        g.toss(mode='one')
        self.assertEqual(g.rethrow_cost(), 5)

    def test_guide_star_and_stride(self):
        g = self.game('guideStar', 1)
        select(g)
        g.state['v6']['units'][0]['augment'] = 'jeomji'
        preview = units.bet_preview(g, '3')
        self.assertAlmostEqual(preview['after'], units.reweight(preview['before'], 3))
        self.assertFalse(units.bet_target_tile(g, '19')['ok'])
        self.assertTrue(units.bet_target_tile(g, '3')['free'])
        self.assertEqual(units.bet_preview(g, '3')['weight'], 2)
        self.assertFalse(units.bet_target_tile(g, '3')['ok'])
        g = self.game('forkStride')
        g.place(g.active(), '5')
        select(g)
        self.assertIn('gae', units.hands_reaching(g, g.active(), 'C'))
        g.toss(forced='gae')
        g.confirm_toss()
        self.assertIn('C', g.destinations())
        g.preview('a1')
        self.assertFalse(pg.match(g)['uses'])
        list(g.move_steps('a1'))
        self.assertTrue(pg.match(g)['uses']['forkStride'])

    def test_market_pass_and_pending_loot(self):
        g = self.game('marketPass')
        d = g.state['v6']['drops'][1]
        self.assertEqual((d['rarity'], d['ref']), ('rare', 'silver_ring'))
        g.place(g.active(), d['pos'])
        loot.visit_drop(g, g.active())
        self.assertIsNone(loot.visit_drop(g, g.active()))
        win(g, 'shop')
        self.assertTrue(units.summon_unit(g)['free'])
        s = g.state['v6']['summon']
        s['budget'] = 29
        self.assertFalse(units.summon_unit(g)['ok'])
        s['budget'] = 30
        total = g.state['total']
        self.assertEqual(units.summon_unit(g, use_silver_ring=True)['cost'], 30)
        self.assertEqual(g.state['total'], total - 30)
        self.assertEqual(units.summon_cost(g)['cost'], 80)
        for skill in ('thorn_strike', 'iron_needle', 'ember_bell', 'cleansing_bell'):
            loot.stash(g, dict(kind='skill', skill=skill))
        self.assertEqual(g.state['v6']['pending_loot']['skill'], 'ember_bell')
        loot.resolve_pending(g, 'leave')
        self.assertEqual(g.state['v6']['pending_loot']['skill'], 'cleansing_bell')

    def test_bell_and_pair_limits(self):
        for tid, hand, damage in [('bellSpring', 'geol', 4), ('pairedRhythm', 'gae', 9)]:
            g = self.game(tid)
            unit = g.state['v6']['units'][0]
            drop = g.state['v6']['drops'][0 if tid == 'bellSpring' else 1]
            self.assertEqual(drop['ref'], 'ember_bell' if tid == 'bellSpring' else 'thorn_strike')
            unit['learned'] = dict(skill=drop['ref'])
            boss = g.state['guards'][0]
            g.start_combat(g.active(), boss)
            roll = dict(hand=g.hands[hand], faces=['back'] * 4)
            for i in range(3):
                mods = loot.resolve_skills(g, 'attack', roll, g.active())
                expected = damage - (4 if i == 2 and tid == 'pairedRhythm' else 0)
                self.assertEqual(mods['damage'], expected)
                self.assertEqual(loot.apply_skills(g, mods, 'attack', 1, g.active(), boss)[0], expected + 1)

    def test_paired_defense_and_shop_expiry(self):
        g = self.game('pairedRhythm')
        owner = g.state['v6']['units'][0]
        owner.update(signature='stone_wall', learned=dict(skill='cleansing_bell'))
        g.start_combat(g.active(), g.state['guards'][0])
        roll = dict(hand=g.hands['gae'], faces=['flat', 'flat', 'back', 'back'])
        state = deepcopy(g.state)
        mods = loot.resolve_skills(g, 'defend', roll, g.active())
        self.assertEqual(g.state, state)
        self.assertEqual(mods['block'], 8)
        self.assertEqual(mods['heal'], 2)
        self.assertEqual(pg.match_view(g)['rounds'][g.state['round']]['pair']['action'], 'defend')
        g = self.game('marketPass')
        g.place(g.active(), g.state['v6']['drops'][1]['pos'])
        loot.visit_drop(g, g.active())
        win(g, 'skip')
        self.assertIsNone(g.state['v6']['summon']['discount'])

    def test_iron_toll_and_late_drum(self):
        g = self.game('ironToll')
        self.assertEqual(g.state['v6']['drops'][1]['ref'], 'iron_needle')
        for _ in range(4):
            waves.tick(g)
        guard = g.state['guards'][-1]
        self.assertEqual(guard['v6']['armor'], 3)
        roll = dict(hand=g.hands['geol'], combo=dict(id='three'))
        self.assertEqual(waves.apply_armor(g, guard, 10, roll, 1)[0], 4)
        self.assertEqual(guard['v6']['armor'], 0)
        g = self.game('lateDrum')
        events = [(i, e['type']) for i in range(1, 9) for e in waves.tick(g)]
        self.assertEqual(events, [(4, 'wave_warning'), (5, 'wave_spawn'), (7, 'wave_warning'), (8, 'wave_spawn')])

    def test_wave_closed_on_final_move_and_reward_once(self):
        g = self.game('ironToll')
        for _ in range(3):
            waves.tick(g)
        g.state['score'] = g.state['target']
        self.assertFalse(waves.tick(g))
        self.assertFalse(waves.wave_view(g)['upcoming'])
        g.finish_turn(False)
        g.claim_reward('shop')
        state = deepcopy(g.state)
        g.finish_turn(False)
        g.claim_reward('shop')
        self.assertEqual(g.state, state)

    def test_wave_collision_and_rewarning(self):
        g = self.game('maskReply')
        for _ in range(2):
            waves.tick(g)
        self.assertIsNone(waves.schedule_extra(g, 'alleyDokkaebi'))
        self.assertIsNotNone(waves.schedule_extra(g, 'alleyDokkaebi', slot_id='phase-2'))
        self.assertEqual(waves.tick(g)[0]['type'], 'wave_warning')
        node = waves.wave_view(g)['next']['node']
        g.place(g.active(), node)
        events = waves.tick(g)
        self.assertEqual([e['type'] for e in events], ['wave_warning'])
        self.assertNotEqual(events[0]['node'], node)
        for _ in range(7):
            self.assertLessEqual(sum(e['type'] == 'wave_spawn' for e in waves.tick(g)), 1)
        self.assertEqual(waves.wave_view(g)['spawned'], 3)

    def test_final_slot_coin_override_and_no_charge(self):
        g = self.game('guideStar', 1)
        select(g, 3)
        self.assertTrue(g.toss(forced='gae'))
        select(g, 1)
        g.active()['carry'] = 10
        state = deepcopy(g.state)
        result = units.bet_target_tile(g, '3')
        self.assertEqual(result['reason'], 'unreachable')
        self.assertEqual(g.state, state)
        self.assertAlmostEqual(units.bet_target_tile(g, '2')['after'], 1.0)
        self.assertTrue(g.toss())
        self.assertEqual(g.state['roll_faces'][-1], 'coin')
        g.confirm_toss()
        list(g.move_steps('1'))
        self.assertEqual(g.state['v6']['bet_stats']['hits'], 1)
        self.assertFalse(g.state['roll_detail']['guide_landed'])

    def test_opening_hint_and_guide_cancel(self):
        g = self.game('guideStar', 1)
        select(g)
        g.active()['carry'] = 20
        self.assertTrue(units.bet_target_tile(g, '2')['ok'])
        g.swap()
        self.assertFalse(g.state['v6']['bet']['active'])
        self.assertEqual(g.active()['carry'], 10)
        select(g)
        g.toss(forced='do')
        g.confirm_toss()
        list(g.move_steps('1'))
        self.assertEqual(pg.match_view(g)['opening_hint'][-1], pg.active_round(g)['drops'][0]['pos'])

    def test_mask_reply_once_per_marked_phase(self):
        g = self.game('maskReply')
        boss = next(u for u in g.state['guards'] if u['kind'] == 'finishKeeper')
        boss['hp'] = g.state['pieces'][0]['hp'] = 10000
        combat = g.start_combat(g.active(), boss)
        for phase, marked, expected in [(1, 0, 0), (1, 1, 5), (1, 1, 0), (2, 1, 5)]:
            boss['v6']['phase'] = phase
            loot.combat_state(g)['player_marks'] = marked
            roll = dict(hand=g.hands['geol'], combo=None, steps=3, combo_bonus=0, points=3,
                        items=[], faces=['flat']*3 + ['back'])
            combat.update(stage='choose', roll=roll, intent=dict(kind='heavy', value=10))
            action = g.combat_action('attack')
            self.assertEqual(action['enemy_action']['kind'], 'attack')
            self.assertEqual(action['enemy_action']['player_block'], expected)

    def test_gm_route_heuristic_and_non_duplicate_change(self):
        # 2026-12-12: GM 칸 변화는 극성/효과 설명을 포함하고 동일 칸 덮어쓰기를 피하며 경로 휴리스틱을 따른다.
        g = Game(v6=True)
        g.start(2026)
        g.choose_round(0)
        g.set_risk('standard')
        g.start_round()
        g.place(g.active(), '3')
        for t in range(3, 15):
            ev = g._plan_master_change(t)
            self.assertIsNotNone(ev)
            self.assertIn(ev['polarity'], ('merit', 'demerit'))
            self.assertTrue(ev['effect_text'])
            self.assertNotEqual(ev['old_type'], ev['type'])
        # 직접 경로(G 최단) 위 후보는 디메리트에서, 우회 칸은 메리트에서 더 자주 선택된다.
        direct_set = set(g.board_path('3', 'G') or ())
        cands = [n['id'] for n in g.board['nodes'] if 'aliasOf' not in n and n['id'] not in {'0', 'J', 'G', 'END'} | set(g.obstacles)]
        merit_off = sum(1 for _ in range(30) if g._gm_route_candidates(cands, 'merit') not in direct_set)
        demerit_on = sum(1 for _ in range(30) if g._gm_route_candidates(cands, 'demerit') in direct_set)
        self.assertGreater(merit_off, 12)
        self.assertGreater(demerit_on, 12)

    def test_per_enemy_adaptive_scaling_by_unit_situation_and_round_choice(self):
        # 2026-12-12: 말 능력치·플레이어 상황·라운드 조건/리스크 선택에 따라 적별 능력치가 적응형으로 달라진다.
        def build(cond_idx, risk_id, strong):
            g = Game(v6=True)
            g.start(42)
            s = g.state
            s['completed_rounds'] = [0, 1]
            s['total'] = 3000 if strong else 1100
            if strong:
                u = units.field_units(g)[0]
                u.update(archetype_id='dokkaebi_warlord', star=2, augment='gourd_echo',
                         learned=dict(skill='thorn_strike', rarity='rare', attr=None))
                u['mastery'][u['signature']] = 2
                units.sync_templates(g)
                s['relics'] = ['brass_bell', 'tiger_charm']
            s['phase'] = 'ROUND'
            s['round_conditions'][2] = cond_idx
            self.assertTrue(g.choose_round(2))
            self.assertTrue(g.set_risk(risk_id))
            self.assertTrue(g.start_round())
            return g

        weak_g = build(1, 'standard', False)   # 느긋한 길 + 정석 + 기본 말
        strong_g = build(2, 'feast', True)     # 도전의 길 + 잔칫날 + 2성 영웅
        w_boss = next(b for b in weak_g.state['guards'] if (b.get('v6') or {}).get('enemy') == 'talmunjigi')
        s_boss = next(b for b in strong_g.state['guards'] if (b.get('v6') or {}).get('enemy') == 'talmunjigi')
        self.assertGreater(s_boss['hp'], w_boss['hp'])
        self.assertGreater(strong_g.stats(s_boss)['attack'], weak_g.stats(w_boss)['attack'])
        self.assertGreaterEqual(s_boss['hp'], 220)
        # 공정 상한: 적 일반 공격이 건강한 아군 말 HP의 40%를 넘지 않는다.
        s_piece_hp = strong_g.stats(strong_g.state['pieces'][0])['maxHp']
        self.assertLessEqual(strong_g.stats(s_boss)['attack'], int(s_piece_hp * 0.40) + 1)
        # v6=False 레거시 모드는 영향받지 않는다.
        legacy = Game(v6=False)
        legacy.start(42)
        legacy.choose_round(0)
        legacy.set_risk('standard')
        legacy.start_round()
        self.assertEqual(legacy.state['target'], 450)
        self.assertTrue(all('v6_adaptive' not in b for b in legacy.state['guards']))


if __name__ == '__main__':
    unittest.main()
