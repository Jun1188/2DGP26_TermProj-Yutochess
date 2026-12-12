"""v6 슬레이 더 스파이어·하스스톤식 전투 스킬 덱 모듈(2026-12-12).

- 윷을 던져 확정(`stage == 'choose'`)하면 스킬 덱(기본 전술 + 장착 기술 + 전투 소모품)에서 3장을 뽑아 카드로 제시한다.
- 각 카드는 현재 윷 족보·조합·말 능력치·보유 점수에 맞춰 실시간 피해/방어/회복 수치를 계산하며,
  족보 조건이 맞으면 `⚡공명` 보너스를 발동한다.
- 상점 `[스킬 덱]` 탭에서 스킬 카드 구매(3/5/7냥), 강화(+1, 3냥), 삭제(2냥, 최소 4장), 가방 기술 덱 편입이 가능하다.
"""
from __future__ import annotations

import math

import units_v6
import loot_skills

MIN_DECK = 4
MAX_DECK = 12
HAND_SIZE = 3
REMOVE_COST = 2
UPGRADE_COST = 3

# 기본 전술 카드(skillsV6 외에 덱빌딩 기본 뼈대를 이루는 카드).
BASE_CARDS = {
    'basic_strike': dict(
        id='basic_strike', name='강타', action='attack', rarity='common',
        dmg_x=1.0, dmg_add=4, block_x=0.0, block_add=0, heal=0, armor_break=0,
        triggers=[], brief='기본 공격 · 피해 +4',
    ),
    'basic_guard': dict(
        id='basic_guard', name='굳히기', action='defend', rarity='common',
        dmg_x=0.0, dmg_add=0, block_x=1.0, block_add=6, heal=0, armor_break=0,
        triggers=[], brief='기본 방어 · 방어 +6',
    ),
    'tactical_breath': dict(
        id='tactical_breath', name='숨 고르기', action='defend', rarity='common',
        dmg_x=0.0, dmg_add=0, block_x=0.8, block_add=4, heal=6, armor_break=0,
        triggers=[{'hand': 'do', 'action': 'defend'}, {'hand': 'gae', 'action': 'defend'}],
        brief='방어 + 체력 6 회복 · 도/개 공명',
    ),
    'armor_smash': dict(
        id='armor_smash', name='파갑 일격', action='attack', rarity='rare',
        dmg_x=1.1, dmg_add=6, block_x=0.0, block_add=0, heal=0, armor_break=1,
        triggers=[{'hand': 'geol', 'action': 'attack'}, {'hand': 'yut', 'action': 'attack'}],
        brief='갑옷 1겹 파괴 · 걸/윷 공명',
    ),
    'counter_stance': dict(
        id='counter_stance', name='반격 태세', action='defend', rarity='rare',
        dmg_x=0.5, dmg_add=6, block_x=1.1, block_add=8, heal=0, armor_break=0,
        triggers=[{'hand': 'gae', 'action': 'defend'}, {'hand': 'geol', 'action': 'defend'}],
        brief='방어 + 반격 피해 · 개/걸 공명',
    ),
    'thunder_roll': dict(
        id='thunder_roll', name='벼락 윷판', action='attack', rarity='epic',
        dmg_x=1.35, dmg_add=10, block_x=0.0, block_add=0, heal=0, armor_break=1,
        triggers=[{'hand': 'yut', 'action': 'attack'}, {'hand': 'mo', 'action': 'attack'}],
        brief='강력한 일격 · 윷/모 공명',
    ),
}

# 소지품 전투 소모품을 전투 스킬 카드로 노출한다.
ITEM_CARDS = {
    'potion': dict(id='item:potion', item_id='potion', name='약초 탕약', action='defend', rarity='common',
                   heal=20, block_x=0.5, block_add=4, dmg_x=0.0, dmg_add=0, brief='소지품 · HP +20 + 방어'),
    'bigPotion': dict(id='item:bigPotion', item_id='bigPotion', name='큰 탕약', action='defend', rarity='rare',
                      heal=40, block_x=0.6, block_add=6, dmg_x=0.0, dmg_add=0, brief='소지품 · HP +40 + 방어'),
    'power': dict(id='item:power', item_id='power', name='힘의 부적', action='attack', rarity='common',
                  dmg_x=1.3, dmg_add=14, block_x=0.0, block_add=0, heal=0, brief='소지품 · 강화 공격 +14'),
    'guard': dict(id='item:guard', item_id='guard', name='방패 부적', action='defend', rarity='common',
                  block_x=1.35, block_add=16, dmg_x=0.0, dmg_add=0, heal=0, brief='소지품 · 강화 방어 +16'),
}

RARITY_PRICE = {'common': 3, 'rare': 5, 'epic': 7, 'legendary': 9}
HAND_NAMES = {'backdo': '빽도', 'do': '도', 'gae': '개', 'geol': '걸', 'yut': '윷', 'mo': '모', 'any': '전체'}


def _skill_to_card_spec(game, skill_id):
    """skillsV6 항목을 전투 스킬 카드 사양으로 변환한다."""
    sdefs = loot_skills.skill_defs(game)
    spec = sdefs.get(skill_id)
    if not spec:
        return BASE_CARDS.get(skill_id)
    triggers = list(spec.get('triggers') or ())
    action = triggers[0].get('action', 'attack') if triggers else 'attack'
    eff = spec.get('effect') or {}
    dmg_add = eff.get('damage', 0) + eff.get('fixed', 0)
    block_add = eff.get('block', 0)
    heal = eff.get('heal', 0)
    armor_break = eff.get('armorBreak', 0)
    return dict(
        id=spec['id'],
        name=spec['name'],
        action=action,
        rarity=spec.get('rarity', 'common'),
        dmg_x=1.05 if action == 'attack' else 0.0,
        dmg_add=max(4, dmg_add) if action == 'attack' else dmg_add,
        block_x=1.05 if action == 'defend' else 0.0,
        block_add=max(6, block_add) if action == 'defend' else block_add,
        heal=heal,
        armor_break=armor_break,
        triggers=triggers,
        brief=spec.get('brief', ''),
        skill_ref=spec['id'],
    )


def card_spec(game, card_id):
    if card_id in BASE_CARDS:
        return BASE_CARDS[card_id]
    if card_id in ITEM_CARDS:
        return ITEM_CARDS[card_id]
    if card_id.startswith('item:'):
        return ITEM_CARDS.get(card_id.split(':', 1)[1])
    return _skill_to_card_spec(game, card_id)


def _next_cid(v6):
    v6['skill_serial'] = v6.get('skill_serial', 0) + 1
    return f"sc-{v6['skill_serial']}"


def make_card(game, card_id, level=0, source='deck'):
    v6 = units_v6.v6_state(game)
    spec = card_spec(game, card_id) or BASE_CARDS['basic_strike']
    return dict(
        cid=_next_cid(v6) if v6 is not None else f'sc-{card_id}',
        card_id=spec['id'],
        name=spec['name'],
        action=spec['action'],
        rarity=spec.get('rarity', 'common'),
        level=level,
        source=source,
        item_id=spec.get('item_id'),
    )


def ensure_deck(game):
    """v6 상태에 스킬 덱이 없으면 기본 6장 덱을 생성한다."""
    v6 = units_v6.v6_state(game)
    if v6 is None:
        return []
    if v6.get('skill_deck') is None:
        sig = None
        if v6.get('field'):
            u = units_v6.unit(game, v6['field'][0])
            sig = u.get('signature') if u else None
        starter = ['basic_strike', 'basic_strike', 'basic_guard', 'basic_guard', 'tactical_breath']
        starter.append(sig if (sig and card_spec(game, sig)) else 'armor_smash')
        v6['skill_deck'] = [make_card(game, cid, level=0, source='deck') for cid in starter]
    if v6.get('skill_shop') is None:
        v6['skill_shop'] = []
    return v6['skill_deck']


# ── 전투 중 스킬 덱 운영 ───────────────────────────────────

def start_combat(game):
    """전투 시작: 스킬 덱 + 출전 말 장착 기술 + 전투 소모품을 합쳐 뽑기 더미를 꾸린다."""
    combat = game.state.get('combat')
    if not combat or not getattr(game, 'v6', False):
        return []
    deck = [dict(c) for c in ensure_deck(game)]
    existing_ids = {c['card_id'] for c in deck}
    # 출전 말의 대표·습득 기술(장착품)을 전투 덱에 자동 편입(중복 제외).
    for row in loot_skills.active_unit_skills(game):
        if row['id'] not in existing_ids:
            deck.append(make_card(game, row['id'], level=0, source='equip'))
            existing_ids.add(row['id'])
    # 소지품의 전투용 소모품(탕약/부적)을 1회용 전술 카드로 포함(사용 시에만 소모).
    seen_items = set()
    for iid in game.state.get('inventory', ()):
        if iid in ITEM_CARDS and iid not in seen_items:
            seen_items.add(iid)
            deck.append(make_card(game, f'item:{iid}', level=0, source='item'))
    combat['skill_draw'] = game.shuffle(deck)
    combat['skill_discard'] = []
    combat['skill_hand'] = []
    return combat['skill_draw']


def deal_hand(game, count=HAND_SIZE):
    """윷 확정 직후 스킬 카드 3장을 뽑아 combat['skill_hand']에 제시한다."""
    combat = game.state.get('combat')
    if not combat or not getattr(game, 'v6', False):
        return []
    if 'skill_draw' not in combat:
        start_combat(game)
    # 이전 손패가 남아 있으면 버림 더미로 보낸다.
    if combat.get('skill_hand'):
        combat['skill_discard'].extend(c for c in combat['skill_hand'] if c.get('source') != 'item')
        combat['skill_hand'] = []
    draw, discard = combat['skill_draw'], combat['skill_discard']
    # 소지품에서 이미 소비된 아이템 카드는 제외한다.
    inv = game.state.get('inventory', [])
    hand = []
    while len(hand) < count:
        if not draw:
            if not discard:
                break
            draw.extend(game.shuffle(discard))
            discard.clear()
        card = draw.pop()
        if card.get('source') == 'item' and card.get('item_id') not in inv:
            continue
        hand.append(card)
    combat['skill_hand'] = hand
    return hand


def _matches_roll(card_sp, roll):
    if not roll or not card_sp.get('triggers'):
        return False
    hand_id = (roll.get('hand') or {}).get('id')
    combo_id = (roll.get('combo') or {}).get('id')
    if not hand_id:
        return False
    for trig in card_sp['triggers']:
        if trig.get('hand') not in (hand_id, 'any'):
            continue
        if trig.get('combo') and trig['combo'] != combo_id:
            continue
        return True
    return False


def trigger_label(card_sp):
    trigs = card_sp.get('triggers') or []
    if not trigs:
        return '소지품 전술' if card_sp.get('item_id') else '기본 전술'
    hands = []
    for t in trigs:
        h = HAND_NAMES.get(t.get('hand', ''), t.get('hand', ''))
        if h and h not in hands:
            hands.append(h)
    return '·'.join(hands[:2]) + ' 공명'


def card_preview(game, card, roll=None):
    """현재 윷 결과(roll)에 따라 이 스킬 카드를 냈을 때의 실시간 효과 미리보기를 계산한다."""
    combat = game.state.get('combat') or {}
    roll = roll or combat.get('roll')
    preview = game.combat_preview()
    spec = card_spec(game, card['card_id']) or BASE_CARDS['basic_strike']
    lv = int(card.get('level', 0))
    synergy = _matches_roll(spec, roll) and not preview.get('bust')
    syn_mult = 1.25 if synergy else 1.0
    base_atk = preview['attack_damage']
    base_def = preview['defend_block']
    dmg = 0
    if spec.get('dmg_x', 0) > 0 or spec.get('dmg_add', 0) > 0:
        if preview.get('bust'):
            dmg = 0
        else:
            raw = base_atk * spec.get('dmg_x', 0) + spec.get('dmg_add', 0) + lv * 5
            dmg = max(1, math.floor(raw * syn_mult + 0.5))
    blk = 0
    if spec.get('block_x', 0) > 0 or spec.get('block_add', 0) > 0:
        if preview.get('bust'):
            blk = 0
        else:
            raw = base_def * spec.get('block_x', 0) + spec.get('block_add', 0) + lv * 4
            blk = max(1, math.floor(raw * syn_mult + 0.5))
    heal = spec.get('heal', 0) + (lv * 3 if spec.get('heal', 0) else 0)
    if synergy and heal:
        heal += 3
    armor_break = spec.get('armor_break', 0) + (1 if synergy and spec.get('action') == 'attack' and spec.get('armor_break', 0) else 0)
    kind_tag = '소지품' if card.get('source') == 'item' else ('장착' if card.get('source') == 'equip' else ('공격' if spec['action'] == 'attack' else '방어'))
    title = card['name'] + (f'+{lv}' if lv else '')
    parts = []
    if dmg:
        parts.append(f'피해 {dmg}')
    if blk:
        parts.append(f'방어 +{blk}')
    if heal:
        parts.append(f'회복 +{heal}')
    if armor_break:
        parts.append(f'갑옷 -{armor_break}')
    summary = ' · '.join(parts) if parts else '효과 없음'
    return dict(
        cid=card['cid'],
        card_id=card['card_id'],
        title=title,
        action=spec['action'],
        kind_tag=kind_tag,
        synergy=synergy,
        damage=dmg,
        block=blk,
        heal=heal,
        armor_break=armor_break,
        summary=summary,
        trigger=trigger_label(spec),
        source=card.get('source', 'deck'),
        item_id=card.get('item_id'),
    )


def consume_hand(game, played_index):
    """선택한 카드를 손패에서 꺼내고 나머지는 버림 더미로 보낸다."""
    combat = game.state.get('combat') or {}
    hand = combat.get('skill_hand') or []
    if not 0 <= played_index < len(hand):
        return None
    played = hand[played_index]
    for i, c in enumerate(hand):
        if i == played_index and c.get('source') == 'item':
            continue  # 소모품 카드는 사용 시 소진
        combat.setdefault('skill_discard', []).append(c)
    combat['skill_hand'] = []
    return played


# ── 상점 [스킬 덱] 구매·강화·삭제·편입 ─────────────────────

def refresh_shop(game):
    """상점 진입 시 구매 가능한 스킬 카드 3장을 진열한다."""
    v6 = units_v6.v6_state(game)
    if v6 is None:
        return []
    ensure_deck(game)
    pool = ['armor_smash', 'counter_stance', 'tactical_breath', 'thunder_roll']
    for sk in game.data.get('skillsV6', {}).get('skills', ()):
        if sk['id'] not in pool:
            pool.append(sk['id'])
    picks = game.shuffle(pool)[:3]
    offers = []
    for cid in picks:
        sp = card_spec(game, cid) or BASE_CARDS['basic_strike']
        price = RARITY_PRICE.get(sp.get('rarity', 'common'), 4)
        offers.append(dict(card_id=sp['id'], name=sp['name'], action=sp['action'],
                           rarity=sp.get('rarity', 'common'), price=price,
                           brief=sp.get('brief', trigger_label(sp)), sold=False))
    v6['skill_shop'] = offers
    return offers


def buy_card(game, offer_index):
    v6 = units_v6.v6_state(game)
    if v6 is None or game.state['phase'] != 'SHOP':
        return dict(ok=False, reason='phase')
    deck = ensure_deck(game)
    offers = v6.get('skill_shop') or []
    if not 0 <= offer_index < len(offers):
        return dict(ok=False, reason='bad_index')
    offer = offers[offer_index]
    if offer.get('sold'):
        return dict(ok=False, reason='sold')
    if len(deck) >= MAX_DECK:
        return dict(ok=False, reason='deck_full')
    if game.state['coins'] < offer['price']:
        return dict(ok=False, reason='coins')
    game.state['coins'] -= offer['price']
    offer['sold'] = True
    card = make_card(game, offer['card_id'], level=0, source='deck')
    deck.append(card)
    game.log(f"스킬 카드 구매 · {card['name']} (-{offer['price']}냥)")
    game.touch()
    return dict(ok=True, card=card, cost=offer['price'])


def remove_card(game, cid):
    v6 = units_v6.v6_state(game)
    if v6 is None or game.state['phase'] != 'SHOP':
        return dict(ok=False, reason='phase')
    deck = ensure_deck(game)
    if len(deck) <= MIN_DECK:
        return dict(ok=False, reason='min_deck')
    target = next((c for c in deck if c['cid'] == cid), None)
    if target is None:
        return dict(ok=False, reason='missing')
    if game.state['coins'] < REMOVE_COST:
        return dict(ok=False, reason='coins')
    game.state['coins'] -= REMOVE_COST
    deck.remove(target)
    game.log(f"스킬 카드 삭제 · {target['name']} (-{REMOVE_COST}냥)")
    game.touch()
    return dict(ok=True, card=target, cost=REMOVE_COST)


def upgrade_card(game, cid):
    v6 = units_v6.v6_state(game)
    if v6 is None or game.state['phase'] != 'SHOP':
        return dict(ok=False, reason='phase')
    deck = ensure_deck(game)
    target = next((c for c in deck if c['cid'] == cid), None)
    if target is None:
        return dict(ok=False, reason='missing')
    if target.get('level', 0) >= 3:
        return dict(ok=False, reason='max_level')
    if game.state['coins'] < UPGRADE_COST:
        return dict(ok=False, reason='coins')
    game.state['coins'] -= UPGRADE_COST
    target['level'] = target.get('level', 0) + 1
    game.log(f"스킬 카드 강화 · {target['name']}+{target['level']} (-{UPGRADE_COST}냥)")
    game.touch()
    return dict(ok=True, card=target, cost=UPGRADE_COST)


def add_from_bag(game, bag_index):
    """가방에 보관 중인 드롭 기술을 스킬 덱에 영구 편입한다."""
    v6 = units_v6.v6_state(game)
    if v6 is None:
        return dict(ok=False, reason='phase')
    deck = ensure_deck(game)
    bag = v6.get('bag') or []
    if not 0 <= bag_index < len(bag):
        return dict(ok=False, reason='bad_index')
    if len(deck) >= MAX_DECK:
        return dict(ok=False, reason='deck_full')
    gear = bag.pop(bag_index)
    card = make_card(game, gear['skill'], level=0, source='deck')
    deck.append(card)
    game.log(f"가방 기술 덱 편입 · {card['name']}")
    game.touch()
    return dict(ok=True, card=card)
