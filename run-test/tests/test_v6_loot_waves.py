"""v6 칸 드롭·족보×기술 전투(loot_skills)와 웨이브·신규 적(waves_v6)."""
import random
import unittest
from pathlib import Path

from engine import Game
import loot_skills
import units_v6
import waves_v6

ASSETS = Path(__file__).resolve().parents[2] / 'docs' / 'detailed-design' / 'assets' / 'pixel-v2'


def v6_game(round_index=0, seed=21):
    g = Game(seed=seed, v6=True)
    g.start(round_index=round_index)
    return g


def make_roll(g, hand_id, combo_id=None, bust=False):
    hand = g.hands[hand_id]
    flats = hand['flats']
    faces = ['flat'] * flats + ['back'] * (4 - flats)
    if bust:
        faces[-1] = 'bust'
    combo = next((dict(row) for row in g.data['coinRules']['poker'] if row['id'] == combo_id), None)
    steps = max(1, abs(hand['move']))
    return dict(hand=hand, combo=combo, steps=steps, combo_bonus=0, points=steps, items=[], faces=faces)


def open_fight(g, guard, hp=999, player_hp=999):
    """말을 적 옆에 두지 않고 바로 전투를 연다(내 선턴). HP를 넉넉히 둬 한 합에 끝나지 않게 한다."""
    group = g.active()
    guard['hp'] = hp
    for index in group['ids']:
        g.state['pieces'][index]['hp'] = player_hp
    g.start_combat(group, guard)
    return group


def act(g, kind, hand_id, combo_id=None, bust=False):
    combat = g.state['combat']
    combat['roll'] = make_roll(g, hand_id, combo_id, bust)
    combat['stage'] = 'choose'
    return g.combat_action(kind)


def set_unit(g, archetype_id, uid_index=0):
    row = g.state['v6']['units'][uid_index]
    arch = units_v6.archetype(g, archetype_id)
    row.update(archetype_id=archetype_id, name=arch['name'], signature=arch['skill'], mastery={arch['skill']: 0})
    return row


class V6DataIntegrityTest(unittest.TestCase):
    def test_v6_tables_reference_existing_skills_items_and_assets(self):
        g = Game()
        skills = loot_skills.skill_defs(g)
        items = units_v6.item_defs(g)
        arch = units_v6.archetypes(g)
        vfx = set(g.data['skillsV6']['vfx'])
        for row in arch.values():
            self.assertIn(row['skill'], skills)
            for branch in row['promotesTo']:
                self.assertIn(branch, arch)
            if row.get('sprite'):
                self.assertTrue((ASSETS / row['sprite']).exists(), row['sprite'])
        for skill in skills.values():
            self.assertIn(skill['vfx'], vfx)
            self.assertTrue((ASSETS / 'v6' / (skill['vfx'] + '.png')).exists())
            for trigger in skill['triggers']:
                self.assertIn(trigger['action'], ('attack', 'defend'))
        for source in g.data['lootTablesV6']['sources'].values():
            self.assertAlmostEqual(sum(source['rarityOdds'].values()), 1.0)
            for pool in source['pool'].values():
                for ref in pool:
                    self.assertTrue(ref in skills or ref in items, ref)
        for icon in g.data['lootTablesV6']['icons'].values():
            self.assertTrue((ASSETS / icon).exists(), icon)
        for kind in ('attack', 'heavy', 'aoe', 'shield', 'summon', 'curse'):
            icon = waves_v6.intent_icon(g, kind)
            self.assertTrue((ASSETS / icon).exists(), icon)

    def test_summon_pool_has_one_archetype_per_rarity_and_family(self):
        g = Game()
        for rarity in ('common', 'rare', 'epic'):
            for family in ('jangdan', 'suho'):
                self.assertEqual(len(units_v6.summon_pool(g, rarity, family)), 1)


class V6LootTest(unittest.TestCase):
    def test_round_start_places_visible_drops_with_hidden_attribute(self):
        g = v6_game()
        drops = g.state['v6']['drops']
        self.assertEqual([d['pos'] for d in drops], ['3', '7'])
        self.assertEqual([d['source'] for d in drops], ['well', 'thorns'])
        drops[0]['attr'] = 'echo'
        view = loot_skills.drops_view(g)
        self.assertIsNone(view[0]['attr'])
        self.assertTrue(view[0]['attr_hidden'])
        self.assertIn(view[0]['rarity'], ('common', 'rare', 'epic', 'legendary'))

    def test_landing_on_drop_grants_once_and_reveals(self):
        g = v6_game()
        group = g.active()
        g.place(group, '3')
        first = loot_skills.visit_drop(g, group)
        self.assertEqual(first['type'], 'loot')
        self.assertTrue(g.state['v6']['drops'][0]['revealed'])
        self.assertIsNone(loot_skills.visit_drop(g, group))
        self.assertEqual(len(g.state['v6']['bag']) + len(g.state['v6']['items']), 1)

    def test_tile_drops_follow_well_and_thorns(self):
        g = v6_game(round_index=1)  # 1-2: a1 샘
        self.assertEqual([(d['pos'], d['source']) for d in g.state['v6']['drops']], [('a1', 'well')])

    def test_full_bag_asks_equip_replace_or_leave(self):
        g = v6_game()
        v6 = g.state['v6']
        gear = lambda sid: dict(kind='skill', skill=sid, name=sid, rarity='common', attr=None)
        for sid in ('thorn_strike', 'ember_bell'):
            self.assertEqual(loot_skills.stash(g, gear(sid))['where'], 'bag')
        self.assertEqual(loot_skills.stash(g, gear('iron_needle'))['where'], 'pending')
        self.assertTrue(loot_skills.resolve_pending(g, 'replace', bag_index=0))
        self.assertEqual([b['skill'] for b in v6['bag']], ['iron_needle', 'ember_bell'])
        loot_skills.stash(g, gear('tiger_roar'))
        self.assertTrue(loot_skills.resolve_pending(g, 'leave'))
        self.assertIsNone(v6['pending_loot'])
        uid = v6['units'][0]['uid']
        self.assertTrue(loot_skills.equip_from_bag(g, uid, 1))
        self.assertEqual(v6['units'][0]['learned']['skill'], 'ember_bell')
        self.assertTrue(loot_skills.equip_from_bag(g, uid, 0))
        self.assertEqual([b['skill'] for b in v6['bag']], ['ember_bell'])

    def test_move_onto_drop_yields_loot_event(self):
        g = v6_game()
        g.state['guards'][0]['hp'] = 0  # 2번 칸 길목 도깨비를 비켜 드롭 칸까지 걷게 한다
        g.draw_hand(); g.reveal_hand()
        for uid in g.state['hand'][:4]:
            g.select(uid)
        g.toss('geol'); g.confirm_toss()
        events = list(g.move_steps('3'))
        self.assertIn('loot', [e['type'] for e in events])


class V6SkillComboTest(unittest.TestCase):
    def test_signature_fires_on_matching_hand_and_returns_skill_event(self):
        g = v6_game()
        open_fight(g, g.state['guards'][0])
        action = act(g, 'attack', 'do')
        event = action['skill_events'][0]
        self.assertEqual((event['skill_id'], event['vfx'], event['hitstop_ms']), ('steady_beat', 'vfx-crimson-cleave', 35))
        self.assertEqual(event['delta'], dict(damage=3))
        self.assertEqual(set(event), {'skill_id', 'name', 'source', 'owner_uid', 'vfx', 'hitstop_ms', 'label', 'combo', 'delta'})

    def test_confirmed_bust_fires_no_skill(self):
        g = v6_game()
        open_fight(g, g.state['guards'][0])
        g.state['inventory'] = []
        action = act(g, 'attack', 'do', bust=True)
        self.assertEqual(action['skill_events'], [])

    def test_combo_enhances_skill_once(self):
        g = v6_game()
        set_unit(g, 'flame_shaman')
        group = open_fight(g, g.state['guards'][0])
        mods = loot_skills.resolve_skills(g, 'attack', make_roll(g, 'geol', 'three'), group)
        self.assertEqual(len(mods['events']), 1)
        self.assertEqual(mods['events'][0]['combo'], 'triad')
        self.assertEqual(mods['damage'], 12)
        self.assertEqual(mods['events'][0]['hitstop_ms'], 65)
        plain = loot_skills.resolve_skills(g, 'attack', make_roll(g, 'geol'), group)
        self.assertEqual(plain['damage'], 6)

    def test_same_skill_as_signature_and_learned_fires_once_and_mastery_adds(self):
        g = v6_game()
        row = g.state['v6']['units'][0]
        row['learned'] = dict(kind='skill', skill='steady_beat', name='장단', rarity='common', attr=None)
        row['mastery']['steady_beat'] = 2
        group = open_fight(g, g.state['guards'][0])
        mods = loot_skills.resolve_skills(g, 'attack', make_roll(g, 'do'), group)
        self.assertEqual(len(mods['events']), 1)
        self.assertEqual(mods['damage'], 3 + 2 * 2)

    def test_supporter_adds_only_support_effect_and_hitstop_is_capped(self):
        g = Game(seed=3, v6=True)
        g.rules['startingPieces'] = 2
        g.start()
        set_unit(g, 'dokkaebi_warlord', 0)
        v6 = g.state['v6']
        self.assertEqual(len(v6['field']), 2)
        group = g.state['groups'][0]
        mate = g.state['groups'][1]
        group['ids'] = [0, 1]
        g.state['groups'].remove(mate)
        g.state['pieces'][0]['weight'] = 500  # 0번이 업는 주인
        row = v6['units'][0]
        row['learned'] = dict(kind='skill', skill='tiger_roar', name='범의 포효', rarity='epic', attr='keen')
        mods = loot_skills.resolve_skills(g, 'attack', make_roll(g, 'yut', 'four'), group)
        sources = [e['source'] for e in mods['events']]
        self.assertEqual(sources, ['signature', 'learned', 'support'])
        self.assertEqual(mods['damage'], (8 + 8) + (8 + 1) + 1)
        self.assertLessEqual(sum(e['hitstop_ms'] for e in mods['events']), 90)

    def test_first_stroke_marks_then_detonates(self):
        g = v6_game()
        set_unit(g, 'sogojabi')
        guard = g.state['guards'][0]
        open_fight(g, guard)
        cv = loot_skills.combat_state(g)
        act(g, 'attack', 'do')
        self.assertEqual(cv['enemy_marks'], 1)
        before = guard['hp']
        action = act(g, 'attack', 'geol')
        expected = g.attack_damage(action['preview']['base'], 3) + 2
        self.assertEqual(action['player_damage'], expected)
        self.assertEqual(before - guard['hp'], expected)
        action = act(g, 'defend', 'gae')
        self.assertEqual(action['fixed_damage'], 3)
        self.assertEqual(cv['enemy_marks'], 0)

    def test_eotbak_staggers_after_blocked_defend(self):
        g = v6_game()
        g.state['v6']['units'][0]['augment'] = 'eotbak'
        open_fight(g, g.state['guards'][0])
        cv = loot_skills.combat_state(g)
        act(g, 'defend', 'yut')  # 윷: 한 번 더라 적 차례 없음
        self.assertFalse(cv['eotbak_ready'])
        act(g, 'defend', 'gae')
        self.assertTrue(cv['eotbak_ready'])
        action = act(g, 'attack', 'geol')
        self.assertIn('eotbak', [e['skill_id'] for e in action['skill_events']])
        self.assertEqual(action['enemy_action']['kind'], 'rest')
        self.assertEqual(action['enemy_damage'], 0)


class V6EnemyTest(unittest.TestCase):
    def boss_game(self):
        g = v6_game(round_index=2)  # 1-3: 완주 수문장 → 탈문지기
        boss = next(b for b in g.state['guards'] if (b.get('v6') or {}).get('enemy') == 'talmunjigi')
        return g, boss

    def test_talmunjigi_drum_pattern_and_defend_clears_mark(self):
        g, boss = self.boss_game()
        open_fight(g, boss)
        combat = g.state['combat']
        cv = loot_skills.combat_state(g)
        self.assertEqual(combat['intent']['kind'], 'curse')
        act(g, 'attack', 'do')  # 적: 북 1타 표식
        self.assertEqual(cv['player_marks'], 1)
        self.assertEqual(combat['intent']['kind'], 'heavy')
        act(g, 'defend', 'gae')  # 방어로 표식 제거 → 강공이 일반 공격으로
        self.assertEqual(cv['player_marks'], 0)
        last = combat['last_action']['enemy_action']
        self.assertEqual((last['kind'], last.get('cancelled')), ('attack', 'defend'))
        self.assertEqual(combat['intent']['kind'], 'rest')
        rest = act(g, 'attack', 'do')
        self.assertEqual(rest['enemy_action']['kind'], 'rest')
        self.assertEqual(rest['enemy_damage'], 0)

    def test_geol_attack_breaks_heavy_and_unbroken_heavy_hits_double(self):
        g, boss = self.boss_game()
        open_fight(g, boss)
        act(g, 'attack', 'do')
        broken = act(g, 'attack', 'geol')
        self.assertEqual(broken['enemy_action']['cancelled'], 'geol')
        g2, boss2 = self.boss_game()
        open_fight(g2, boss2)
        act(g2, 'attack', 'do')
        heavy = act(g2, 'attack', 'gae')
        self.assertEqual(heavy['enemy_action']['kind'], 'heavy')
        self.assertEqual(heavy['enemy_action']['value'] % g2.rules['combatV3']['heavyX'], 0)

    def test_talmunjigi_flips_once_at_half_hp_and_warns_reinforcement(self):
        g, boss = self.boss_game()
        open_fight(g, boss)
        boss['hp'] = g.stats(boss)['maxHp'] // 2
        action = act(g, 'attack', 'do')
        self.assertEqual(action['boss_phase']['phase'], 2)
        self.assertEqual(boss['v6']['pattern'], ['aoe', 'curse', 'heavy', 'rest'])
        self.assertEqual(len(g.state['v6']['wave']['extra']), 1)
        again = act(g, 'attack', 'do')
        self.assertNotIn('boss_phase', again)
        self.assertEqual(len(g.state['v6']['wave']['extra']), 1)

    def test_iron_armor_absorbs_and_breaks_layers(self):
        g = v6_game(round_index=1)
        guard = waves_v6.spawn(g, 'ironJangseung', '2')
        open_fight(g, guard)
        info = guard['v6']
        self.assertEqual((info['armor'], guard['name']), (2, '철갑 장승'))
        damage, armor = waves_v6.apply_armor(g, guard, 10, make_roll(g, 'do'))
        self.assertEqual((damage, armor['absorbed'], info['armor']), (4, 6, 1))
        info['armor'] = 2
        damage, armor = waves_v6.apply_armor(g, guard, 10, make_roll(g, 'geol', 'three'))
        self.assertEqual((damage, info['armor']), (4, 0))
        damage, armor = waves_v6.apply_armor(g, guard, 10, make_roll(g, 'do'))
        self.assertEqual((damage, armor), (10, None))
        info['armor'] = 1
        damage, _ = waves_v6.apply_armor(g, guard, 10, make_roll(g, 'do'), armor_break=1)
        self.assertEqual((damage, info['armor']), (10, 0))

    def test_new_intent_kinds_resolve(self):
        g = v6_game(round_index=1)
        guard = waves_v6.spawn(g, 'ironJangseung', '2')
        group = open_fight(g, guard)
        combat = g.state['combat']
        cv = loot_skills.combat_state(g)
        for kind, check in (('shield', lambda r: combat['enemy_block'] > 0),
                            ('curse', lambda r: cv['player_marks'] == 1),
                            ('rest', lambda r: r['damage'] == 0),
                            ('aoe', lambda r: r['damage'] > 0)):
            intent = waves_v6.combat_intent(g, guard, 0)
            intent.update(kind=kind, value=5)
            combat['intent'] = intent
            result = g._enemy_turn(group, guard)
            self.assertTrue(check(result), kind)
        guard['v6']['enemy'] = 'alleyDokkaebi'
        combat['intent'] = dict(kind='summon', value=0)
        result = g._enemy_turn(group, guard)
        self.assertEqual(result['summon']['enemy'], 'alleyDokkaebi')

    def test_alley_dokkaebi_shows_footprints_and_drops_skill(self):
        g = v6_game()
        alley = g.state['guards'][0]
        self.assertEqual(alley['v6']['enemy'], 'alleyDokkaebi')
        group = g.active()
        g.place(group, '4')
        waves_v6.refresh_footprints(g)
        self.assertEqual(len(alley['v6']['footprints']), 2)
        open_fight(g, alley, hp=1)
        act(g, 'attack', 'do')
        self.assertIsNone(g.state['combat'])
        loot = [e for e in g.state['v6']['events'] if e['type'] == 'loot']
        self.assertEqual(loot[-1]['from_enemy'], 'alleyDokkaebi')
        self.assertEqual(loot[-1]['rarity'], 'rare')


class V6WaveTest(unittest.TestCase):
    def test_reinforcement_warns_at_third_move_and_spawns_after_fourth(self):
        g = v6_game(round_index=1)
        wave = g.state['v6']['wave']
        guards = len(g.state['guards'])
        types = [[e['type'] for e in waves_v6.tick(g)] for _ in range(4)]
        self.assertEqual(types, [[], [], ['wave_warning'], ['wave_spawn']])
        self.assertEqual(len(g.state['guards']), guards + 1)
        spawned = g.state['guards'][-1]
        self.assertEqual(spawned['v6']['enemy'], 'ironJangseung')
        self.assertIn(spawned['pos'], waves_v6.outer_nodes(g))
        self.assertIsNone(wave['next_at'])  # 1-2는 1기만
        self.assertIsNone(waves_v6.wave_view(g)['next'])

    def test_spawn_retries_when_no_outer_node_is_free(self):
        g = v6_game(round_index=1)
        wave = g.state['v6']['wave']
        wave['clock'] = 3
        wave['warned'] = True
        blockers = [waves_v6.spawn(g, 'ironJangseung', pos) for pos in waves_v6.outer_nodes(g)
                    if waves_v6.free_node(g, pos)]
        before = len(g.state['guards'])
        self.assertEqual(waves_v6.tick(g), [])
        self.assertEqual(len(g.state['guards']), before)
        blockers[0]['hp'] = 0
        self.assertEqual([e['type'] for e in waves_v6.tick(g)], ['wave_spawn'])

    def test_clock_counts_moves_not_rethrows_or_combat(self):
        g = v6_game(round_index=1)
        wave = g.state['v6']['wave']
        g.state['score'] = 0
        g.active()['carry'] = 100
        g.draw_hand(); g.reveal_hand()
        for uid in g.state['hand'][:4]:
            g.select(uid)
        g.toss('do')
        g.toggle_lock(0)
        self.assertTrue(g.rethrow())
        self.assertEqual(wave['clock'], 0)
        g.confirm_toss()
        list(g.move_steps())
        if g.state['phase'] == 'COMBAT':
            self.assertEqual(wave['clock'], 0)
            g.auto_resolve_combat()
        self.assertEqual(wave['clock'], 1)


class V6SoakTest(unittest.TestCase):
    def test_random_v6_rounds_finish_without_errors(self):
        for seed in range(4):
            rng = random.Random(seed)
            g = Game(seed=seed, v6=True)
            g.start(round_index=seed % 3)
            s = g.state
            for _ in range(300):
                ph = s['phase']
                if ph in ('REWARD', 'LOSE', 'WIN'):
                    break
                if ph == 'DRAW':
                    g.draw_hand(); g.reveal_hand()
                elif ph == 'SELECT':
                    if s['v6']['bet'] is None and not s.get('rolled'):
                        units_v6.bet_target_tile(g, rng.choice(['1', '2', '3', '5', 'a1']))
                    need = 4 - len(s.get('rolled', ()))
                    usable = [uid for uid in s['hand'] if not g.is_sealed(uid)]  # 게임마스터 봉인 패 제외
                    for uid in usable[:rng.randint(1, need)]:
                        g.select(uid)
                    if not g.toss():
                        # 남은 손패로 4칸을 못 채우는 부분 투척은 엔진이 막는다 → 남은 칸을 한 번에 채운다.
                        s['selected'] = []
                        for uid in usable[:need]:
                            g.select(uid)
                        self.assertTrue(g.toss())
                elif ph == 'RETHROW' or g.in_combat_stage('rethrow'):
                    self.assertTrue(g.confirm_toss())
                elif ph == 'COMBAT':
                    if g.in_combat_stage('choose'):
                        g.combat_action(rng.choice(['attack', 'defend']))
                    else:
                        g.auto_resolve_combat(max_turns=1)
                elif ph == 'MOVE':
                    options = g.route_options()
                    list(g.move_steps(rng.choice(options) if options else None))
                else:
                    self.fail('unexpected phase ' + ph)
            self.assertIn(s['phase'], ('REWARD', 'LOSE', 'WIN'))


if __name__ == '__main__':
    unittest.main()
