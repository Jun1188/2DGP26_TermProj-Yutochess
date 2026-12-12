"""v6 전투 스킬 덱(슬레이 더 스파이어/하스스톤식 카드 선택 + 상점 편집·구매·삭제) 테스트(2026-12-12)."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app import App
from engine import Game
from ui_v2 import View
import skill_deck_v6
import units_v6
import loot_skills


class _Keys(SimpleNamespace):
    pass


class SkillDeckV6Tests(unittest.TestCase):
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
        a.load_ui_asset = Mock(return_value=None)
        a.game.v6 = True
        a.game.start(101, prepare=True, select_rounds=True)
        a.choose_round(0)
        a.choose_risk('standard')
        a.continue_round()
        a.game.draw_hand()
        a.game.reveal_hand()
        self.g = a.game

    def _view(self, method):
        a = self.app
        a.buttons, a.overlay_buttons = [], []
        v = View(a, time.monotonic())
        v.frame = v.stretch = v.text = v.pulse_outline = Mock()
        v.image = Mock(return_value=True)
        getattr(v, method)()
        return v

    def test_combat_deals_3_skill_cards_with_equip_and_inventory_items_and_plays(self):
        a, g = self.app, self.g
        # 장착 기술 + 소지품 탕약을 넣은 상태에서 전투 시작
        uid = g.state['v6']['field'][0]
        units_v6.unit(g, uid)['learned'] = dict(skill='thorn_strike', name='가시 타격', rarity='common', attr=None)
        g.state['inventory'] = ['potion']
        boss = g.state['guards'][0]
        boss['hp'] = 200
        g.start_combat(g.active(), boss)
        g.combat_draw()
        combat = g.state['combat']
        sources = {c['source'] for c in combat['skill_draw']}
        self.assertIn('deck', sources)
        self.assertIn('equip', sources)
        self.assertIn('item', sources)

        # 윷 던진 뒤 확정하면 스킬 카드 3장이 제시된다.
        for cid in g.state['hand'][:4]:
            g.select(cid)
        g.toss(forced='do')
        g.confirm_toss()
        self.assertEqual(combat['stage'], 'choose')
        self.assertEqual(len(combat['skill_hand']), 3)

        # 전투 UI가 [공격][방어] 대신 3장 스킬 카드 영역(combat-cards)을 그린다.
        v = self._view('combat')
        card_btns = [b for b in v.trace['buttons'] if b['region'] == 'combat-cards']
        self.assertEqual(len(card_btns), 3)

        # 소지품 카드가 손패에 있을 때 사용하면 HP 회복 + 소지품 1회 소모된다.
        combat['skill_hand'][0] = skill_deck_v6.make_card(g, 'item:potion', source='item')
        p = g.state['pieces'][0]
        p['hp'] = max(1, p['hp'] - 25)
        hp_before = p['hp']
        res = g.play_combat_card(0)
        self.assertTrue(res)
        self.assertNotIn('potion', g.state['inventory'])
        self.assertGreater(p['hp'] + res.get('enemy_damage', 0), hp_before)

    def test_yut_roll_synergy_boosts_card_preview_and_triggers_glow(self):
        g = self.g
        boss = g.state['guards'][0]
        g.start_combat(g.active(), boss)
        g.combat_draw()
        for cid in g.state['hand'][:4]:
            g.select(cid)
        g.toss(forced='do')
        g.confirm_toss()
        card = skill_deck_v6.make_card(g, 'tactical_breath', source='deck')  # 도/개 공명
        pv_match = skill_deck_v6.card_preview(g, card)
        self.assertTrue(pv_match['synergy'])
        other_roll = dict(g.state['combat']['roll'], hand=g.hands['yut'])
        pv_nomatch = skill_deck_v6.card_preview(g, card, roll=other_roll)
        self.assertFalse(pv_nomatch['synergy'])
        self.assertGreater(pv_match['heal'], pv_nomatch['heal'])

    def test_shop_skill_deck_buy_upgrade_remove_and_bag_import(self):
        a, g = self.app, self.g
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        a.primary()
        self.assertEqual(g.state['phase'], 'SHOP')
        g.state['coins'] = 30
        deck = skill_deck_v6.ensure_deck(g)
        n0 = len(deck)
        offers = g.state['v6']['skill_shop']
        self.assertEqual(len(offers), 3)

        # 구매
        a.v6_buy_skill_card(0)
        self.assertEqual(len(deck), n0 + 1)
        self.assertTrue(offers[0]['sold'])

        # 선택 + 강화
        target_cid = deck[-1]['cid']
        a.v6_pick_skill_card(target_cid)
        a.v6_upgrade_skill_card()
        self.assertEqual(deck[-1]['level'], 1)

        # 삭제
        a.v6_remove_skill_card()
        self.assertEqual(len(deck), n0)
        self.assertIsNone(a.v6_ui.get('skill_cid'))

        # 가방 기술 -> 스킬 덱 편입
        gear = loot_skills.gear_from_drop(g, loot_skills._make_drop(g, 71, '3', 'well', 'common'))
        g.state['v6']['bag'] = [gear]
        a.v6_bag_to_skill_deck(0)
        self.assertEqual(len(deck), n0 + 1)
        self.assertEqual(g.state['v6']['bag'], [])

        # 상점 [스킬 덱] 탭 렌더링 확인
        a.v6_tab('skills')
        v = self._view('shop')
        regions = set(v.trace['regions'])
        self.assertTrue({'skill-offers', 'skill-deck-list', 'skill-ops'} <= regions)

    def test_legacy_v6_false_combat_unaffected(self):
        legacy = Game(v6=False)
        legacy.start(101)
        legacy.choose_round(0)
        legacy.set_risk('standard')
        legacy.start_round()
        legacy.draw_hand()
        legacy.reveal_hand()
        boss = legacy.state['guards'][0]
        legacy.start_combat(legacy.active(), boss)
        self.assertNotIn('skill_draw', legacy.state['combat'])


if __name__ == '__main__':
    unittest.main()
