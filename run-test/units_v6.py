"""v6 유닛: 점수 소비 슬롯 소환 · 상점 육성 4종 · 길잡이(목표 칸 베팅) 확률 조작.

설계 근거: docs/review/moonshot-v6-2026-12-11.md §1, 연동 계약: docs/architecture/v6-contract.md.
- 원형(archetype_id)과 개체(uid)를 분리한다. 합성·제물 뒤에도 기술 주인은 uid로 찾는다.
- 모든 상태는 game.state['v6']에 둔다. engine.Game(v6=True) 또는 game.enable_v6()일 때만 쓰인다.
- 소환·드롭 난수는 별도 난수열(state['v6']['rng'])을 써서 지도·전투 난수열을 흔들지 않는다.
  길잡이 보정 투척만 투척 난수열(game.random)을 쓴다(투척의 일부이므로).
"""
from __future__ import annotations

import math
from itertools import product
import procgen_v6 as procgen

RNG_SALT = 0x5EED6


# ── 상태·조회 ─────────────────────────────────────────────

def config(game):
    return game.data['unitsV6']


def archetypes(game):
    return {row['id']: row for row in config(game)['archetypes']}


def archetype(game, archetype_id):
    return archetypes(game)[archetype_id]


def item_defs(game):
    return {row['id']: row for row in config(game)['items']}


def augment_defs(game):
    return {row['id']: row for row in config(game)['augments']}


def v6_state(game):
    return game.state.get('v6')


def init_state(game):
    seed = game.state.get('seed', 0)
    game.state['v6'] = dict(
        rng=(seed ^ RNG_SALT) & 0xffffffff, serial=0, units=[], field=[], bench=[],
        bag=[], pending_loot=None, items=[], augment_tokens=[], augment_offer=[],
        summon=dict(free_used=False, paid=0, budget=0, codex=None, misses=0, lock=None, history=[]),
        bet=None, bet_stats=dict(tries=0, hits=0), round_free_used=False,
        drops=[], wave=None, events=[], seq=0)
    return game.state['v6']


def rng(game):
    """v6 전용 난수열(LCG, 엔진과 같은 상수). 소환·드롭 배치에 쓴다."""
    v6 = v6_state(game)
    v6['rng'] = (v6['rng'] * 1664525 + 1013904223) & 0xffffffff
    return v6['rng'] / 4294967296


def emit(game, event):
    """화면(스레드 2)이 읽는 v6 사건. seq가 단조 증가하므로 화면은 마지막으로 본 seq 이후만 처리한다."""
    v6 = v6_state(game)
    v6['seq'] += 1
    event = dict(event, seq=v6['seq'])
    v6['events'].append(event)
    del v6['events'][:-40]
    return event


def unit(game, uid):
    return next((u for u in v6_state(game)['units'] if u['uid'] == uid), None)


def field_units(game):
    return [unit(game, uid) for uid in v6_state(game)['field']]


def bench_units(game):
    return [unit(game, uid) for uid in v6_state(game)['bench']]


def unit_for_piece(game, piece):
    uid = piece.get('unit_uid') if piece else None
    return unit(game, uid) if uid is not None and v6_state(game) else None


def capacity(game):
    cfg = config(game)
    return cfg['fieldSlots'] + cfg['benchSlots']


def _new_unit(game, archetype_id):
    v6 = v6_state(game)
    v6['serial'] += 1
    arch = archetype(game, archetype_id)
    row = dict(uid=v6['serial'], archetype_id=archetype_id, name=arch['name'], family=arch['family'],
               rarity=arch['rarity'], star=1, mastery={arch['skill']: 0}, signature=arch['skill'],
               learned=None, augment=None, promoted_from=None)
    v6['units'].append(row)
    return row


def _place(game, row):
    """빈 출전 칸 → 빈 대기 칸 순으로 넣는다. 자리가 없으면 False."""
    v6, cfg = v6_state(game), config(game)
    if len(v6['field']) < cfg['fieldSlots']:
        v6['field'].append(row['uid'])
        return 'field'
    if len(v6['bench']) < cfg['benchSlots']:
        v6['bench'].append(row['uid'])
        return 'bench'
    return None


def _remove(game, uid):
    v6 = v6_state(game)
    v6['units'] = [u for u in v6['units'] if u['uid'] != uid]
    v6['field'] = [i for i in v6['field'] if i != uid]
    v6['bench'] = [i for i in v6['bench'] if i != uid]


def unit_stats(game, row):
    arch, ws = archetype(game, row['archetype_id']), config(game)['workshop']
    star_up = row['star'] - 1
    return dict(baseHealth=math.floor(arch['baseHealth'] * ws['starHealthX'] ** star_up + .5),
                baseAttack=math.floor(arch['baseAttack'] * ws['starAttackX'] ** star_up + .5))


def sync_templates(game):
    """출전 유닛을 엔진 말 템플릿에 대응시킨다. 레벨·특성·이동 한도 같은 기존 템플릿 값은 자리 순서대로 유지한다."""
    s, v6 = game.state, v6_state(game)
    if not v6['field']:
        return
    templates = []
    for index, uid in enumerate(v6['field']):
        row = unit(game, uid)
        base = s['templates'][index] if index < len(s['templates']) else game.make_template(index)
        base = dict(base, id=index, unit_uid=uid, unit_name=row['name'], **unit_stats(game, row))
        templates.append(base)
    s['templates'] = templates


def attach(game):
    """새 판(start) 직후 v6 상태를 만들고, 등급 없는 시작 말을 무료 일반 유닛으로 대응시킨다."""
    init_state(game)
    starter = config(game)['starters'][0]
    for template in game.state['templates'][:config(game)['fieldSlots']]:
        row = _new_unit(game, starter)
        _place(game, row)
        template['unit_uid'] = row['uid']
    sync_templates(game)
    import skill_deck_v6
    skill_deck_v6.ensure_deck(game)


def starter_open(game):
    """무료 시작 유닛을 고를 수 있는가: 첫 판 출전 전(완료 판·무한 회차 없음), 첫 출전 유닛이 1성·숙련 0."""
    s, v6 = game.state, v6_state(game)
    if not v6 or s.get('demo_cycle') or s.get('completed_rounds') or s['phase'] not in ('TRAIT', 'ROUND', 'PREP'):
        return False
    first = unit(game, v6['field'][0]) if v6['field'] else None
    return bool(first and first['star'] == 1 and not any(first['mastery'].values()))


def choose_starter(game, archetype_id):
    """첫 유닛 무료 선택(시작 화면, 라운드 시작 전). 첫 출전 유닛의 원형만 바꾼다."""
    if procgen.match(game) and (game.state['demo_cycle'] or game.state['completed_rounds']):
        return False
    if archetype_id not in config(game)['starters'] or game.state['phase'] not in ('TRAIT', 'ROUND', 'PREP'):
        return False
    v6 = v6_state(game)
    first = unit(game, v6['field'][0]) if v6['field'] else None
    if first is None or first['star'] != 1 or any(first['mastery'].values()):
        return False
    arch = archetype(game, archetype_id)
    first.update(archetype_id=archetype_id, name=arch['name'], family=arch['family'], rarity=arch['rarity'],
                 signature=arch['skill'], mastery={arch['skill']: 0})
    sync_templates(game)
    game.touch()
    return True


def swap_slot(game, uid):
    """출전 ↔ 대기 이동. 마지막 출전 유닛은 대기로 보낼 수 없다. 대기 → 출전은 빈 칸이 있어야 한다."""
    v6, cfg = v6_state(game), config(game)
    if game.state['phase'] != 'SHOP':
        return False
    if uid in v6['field']:
        if len(v6['field']) <= 1 or len(v6['bench']) >= cfg['benchSlots']:
            return False
        v6['field'].remove(uid)
        v6['bench'].append(uid)
    elif uid in v6['bench']:
        if len(v6['field']) >= cfg['fieldSlots']:
            return False
        v6['bench'].remove(uid)
        v6['field'].append(uid)
    else:
        return False
    sync_templates(game)
    game.touch()
    return True


# ── 상점 열기·소환 ────────────────────────────────────────

def open_shop(game):
    """상점 진입 시 이번 정산의 목표 초과점을 소환 예산으로 연다(엔진 enter_shop 훅)."""
    s, v6 = game.state, v6_state(game)
    reward = s.get('reward') or {}
    v6['summon'].update(budget=max(0, int(reward.get('overflow', 0))), paid=0)


def summon_cost(game):
    summon, cfg = v6_state(game)['summon'], config(game)['summon']
    if cfg.get('freeFirst') and not summon['free_used']:
        return dict(cost=0, free=True, closed=False, budget=summon['budget'])
    costs = cfg['costs']
    if summon['paid'] >= len(costs):
        return dict(cost=None, free=False, closed=True, budget=summon['budget'])
    price = costs[summon['paid']]
    if summon['paid'] == 0 and summon.get('discount') is not None:
        price = summon['discount']
    return dict(cost=price, free=False, closed=False, budget=summon['budget'])


def summon_pool(game, rarity, family):
    return [a for a in config(game)['archetypes'] if a['summon'] and a['rarity'] == rarity and a['family'] == family]


def summon_odds(game, codex_target=None, use_jangdanpae=False, use_silver_ring=False):
    """레버 전후 적중률 미리보기. 반환: rarity·family 확률표, 고정 계열, 목표 원형 적중률."""
    cfg, v6 = config(game)['summon'], v6_state(game)
    rarity = dict(cfg['rarityOdds'])
    if use_silver_ring:
        shift = item_defs(game)['silver_ring']['rarityShift']
        moved = min(rarity.get(shift['from'], 0), shift['amount'])
        rarity[shift['from']] = round(rarity[shift['from']] - moved, 6)
        rarity[shift['to']] = round(rarity.get(shift['to'], 0) + moved, 6)
    family = dict(cfg['familyOdds'])
    fixed = None
    cost = summon_cost(game)
    lock = v6['summon']['lock']
    if use_jangdanpae:
        fixed = item_defs(game)['jangdanpae']['fixFamily']
    elif lock and not cost['free']:
        fixed = lock
    if fixed:
        family = {key: (1.0 if key == fixed else 0.0) for key in family}
    target = codex_target if codex_target is not None else v6['summon']['codex']
    chance = None
    if target:
        arch = archetype(game, target)
        pool = summon_pool(game, arch['rarity'], arch['family'])
        chance = rarity.get(arch['rarity'], 0) * family.get(arch['family'], 0) / max(1, len(pool)) if arch['summon'] else 0.0
    return dict(rarity=rarity, family=family, fixed_family=fixed, target=target, target_chance=chance)


def set_codex_target(game, archetype_id):
    """도감 지정. 목표를 바꾸면 천장 누적이 초기화된다(선택 전에 화면이 알린다)."""
    summon = v6_state(game)['summon']
    if archetype_id is not None and not archetype(game, archetype_id)['summon']:
        return False
    if archetype_id != summon['codex']:
        summon.update(codex=archetype_id, misses=0, lock=None)
    game.touch()
    return True


def _pick(game, table):
    roll, total = rng(game), 0.0
    keys = [k for k, v in table.items() if v > 0]
    for key in keys:
        total += table[key]
        if roll < total:
            return key
    return keys[-1]


def has_item(game, item_id):
    return item_id in v6_state(game)['items']


def buy_jangdanpae(game):
    s = game.state
    price = game.price(item_defs(game)['jangdanpae']['price'])
    if s['phase'] != 'SHOP' or s['coins'] < price:
        return False
    s['coins'] -= price
    v6_state(game)['items'].append('jangdanpae')
    game.log(f'장단패 구매 -{price}냥')
    game.touch()
    return True


def summon_unit(game, replace_uid=None, codex_target=None, use_jangdanpae=False, use_silver_ring=False):
    """소환 레버. 등급 릴 → 계열 릴 → 원형 1종. 빈자리가 없으면 교체 대상(replace_uid)을 먼저 정해야 한다.
    반환: dict(ok, reason?, unit, rarity, family, cost, free, slot, replaced, pity, budget)."""
    s, v6 = game.state, v6_state(game)
    summon = v6['summon']
    if s['phase'] != 'SHOP':
        return dict(ok=False, reason='phase')
    cost = summon_cost(game)
    if cost['closed']:
        return dict(ok=False, reason='closed')
    if cost['cost'] > summon['budget']:
        return dict(ok=False, reason='budget', cost=cost['cost'], budget=summon['budget'])
    if use_jangdanpae and not has_item(game, 'jangdanpae'):
        return dict(ok=False, reason='no_jangdanpae')
    if use_silver_ring and not has_item(game, 'silver_ring'):
        return dict(ok=False, reason='no_silver_ring')
    full = len(v6['units']) >= capacity(game)
    if full:
        if replace_uid is None or unit(game, replace_uid) is None:
            return dict(ok=False, reason='need_replace')
        if replace_uid in v6['field'] and len(v6['field']) <= 1 and not v6['bench']:
            return dict(ok=False, reason='last_field')
    if codex_target is not None and not set_codex_target(game, codex_target):
        return dict(ok=False, reason='codex')
    odds = summon_odds(game, None, use_jangdanpae, use_silver_ring)
    if procgen.match(game):
        stream = procgen.Stream(procgen.runtime_key(game), game.row['id'], 'summon', obj=len(summon['history']))
        rarity = stream.weighted(odds['rarity'])
        family = stream.weighted(odds['family'])
        pool = sorted(summon_pool(game, rarity, family), key=lambda a: a['id'])
        arch = pool[stream.index(len(pool))]
    else:
        rarity = _pick(game, odds['rarity'])
        family = _pick(game, odds['family'])
        pool = summon_pool(game, rarity, family)
        arch = pool[int(rng(game) * len(pool))]
    # 지불: 무료 체험은 유료 횟수에서 제외. 소비한 초과점만 기록 점수에서 뺀다.
    if cost['free']:
        summon['free_used'] = True
    else:
        if summon.get('discount') is not None:
            summon['discount'] = None
        summon['paid'] += 1
        summon['budget'] -= cost['cost']
        s['total'] = max(0, s.get('total', 0) - cost['cost'])
        if odds['fixed_family'] and not use_jangdanpae and summon['lock']:
            summon['lock'] = None
    for item_id, used in (('jangdanpae', use_jangdanpae), ('silver_ring', use_silver_ring)):
        if used:
            v6['items'].remove(item_id)
    replaced = None
    slot_hint = None
    if full:
        slot_hint = 'field' if replace_uid in v6['field'] else 'bench'
        index = v6[slot_hint].index(replace_uid)
        replaced = unit(game, replace_uid)
        _return_gear(game, replaced)
        _remove(game, replace_uid)
    row = _new_unit(game, arch['id'])
    if slot_hint:
        v6[slot_hint].insert(index, row['uid'])
        slot = slot_hint
    else:
        slot = _place(game, row)
    # 천장: 같은 목표를 연속으로 놓치면 다음 유료 소환의 계열 고정권.
    pity = None
    target = summon['codex']
    if target:
        if arch['id'] == target:
            summon.update(misses=0, lock=None)
        else:
            summon['misses'] += 1
            if summon['misses'] >= config(game)['summon']['pityMisses']:
                summon.update(lock=archetype(game, target)['family'], misses=0)
                pity = summon['lock']
    summon['history'].append(arch['id'])
    sync_templates(game)
    game.log(f"소환 {arch['name']} ({'무료' if cost['free'] else '-' + str(cost['cost']) + '점'})")
    result = dict(ok=True, unit=dict(row), rarity=rarity, family=family, archetype_id=arch['id'], cost=cost['cost'],
                  free=cost['free'], slot=slot, replaced=dict(replaced) if replaced else None, pity=pity,
                  budget=summon['budget'], odds=odds)
    emit(game, dict(type='summon', uid=row['uid'], archetype_id=arch['id'], rarity=rarity, family=family,
                    free=cost['free'], cost=cost['cost'], pity=pity))
    game.touch()
    return result


# ── 상점 육성 4종 ─────────────────────────────────────────

def _return_gear(game, row):
    """재료 유닛의 습득 기술(장비)을 가방으로 돌려준다. 가방이 차면 pending_loot로 넘겨 화면이 고르게 한다."""
    if not row or not row.get('learned'):
        return []
    import loot_skills
    gear = row['learned']
    row['learned'] = None
    return [loot_skills.stash(game, gear)]


def mastery_of(row, skill_id=None):
    return row['mastery'].get(skill_id or row['signature'], 0)


def sacrifice_targets(game, owner_uid):
    v6 = v6_state(game)
    last_field = v6['field'][0] if len(v6['field']) == 1 else None
    return [u['uid'] for u in v6['units'] if u['uid'] != owner_uid and u['uid'] != last_field]


def sacrifice_unit(game, owner_uid, material_uid, skill_id=None):
    """제물 강화: 다른 유닛 1명 + 1냥 → 주인 지정 기술 숙련 +1(최대 2). 재료 장비는 가방으로."""
    s, ws = game.state, config(game)['workshop']
    owner, material = unit(game, owner_uid), unit(game, material_uid)
    cost = game.price(ws['sacrificeCost'])
    if s['phase'] != 'SHOP' or owner is None or material is None or owner_uid == material_uid:
        return dict(ok=False, reason='target')
    if material_uid not in sacrifice_targets(game, owner_uid):
        return dict(ok=False, reason='last_field')
    skill_id = skill_id or owner['signature']
    if skill_id not in (owner['signature'], (owner.get('learned') or {}).get('skill')):
        return dict(ok=False, reason='skill')
    if mastery_of(owner, skill_id) >= ws['maxMastery']:
        return dict(ok=False, reason='max_mastery')
    if s['coins'] < cost:
        return dict(ok=False, reason='coins')
    s['coins'] -= cost
    returned = _return_gear(game, material)
    _remove(game, material_uid)
    owner['mastery'][skill_id] = mastery_of(owner, skill_id) + 1
    sync_templates(game)
    game.log(f"제물 강화 {owner['name']} 숙련 {owner['mastery'][skill_id]} -{cost}냥")
    emit(game, dict(type='workshop', op='sacrifice', uid=owner_uid, material=material_uid, skill_id=skill_id,
                    mastery=owner['mastery'][skill_id]))
    game.touch()
    return dict(ok=True, owner=dict(owner), skill_id=skill_id, mastery=owner['mastery'][skill_id],
                returned=returned, cost=cost)


def merge_preview(game, keep_uid, other_uid, augment_from=None):
    """합성 확정 직전 소멸 목록. augment_from: 남길 특성을 가진 쪽 uid(기본 keep_uid)."""
    keep, other = unit(game, keep_uid), unit(game, other_uid)
    if keep is None or other is None or keep_uid == other_uid:
        return None
    augment_from = augment_from or keep_uid
    chosen = keep if augment_from == keep_uid else other
    lost = [u['augment'] for u in (keep, other) if u['augment'] and u is not chosen]
    return dict(valid=keep['archetype_id'] == other['archetype_id'] and keep['star'] == other['star']
                and keep['star'] < config(game)['workshop']['maxStar'],
                star_after=keep['star'] + 1, augment=chosen['augment'], lost_augments=lost,
                returned=[other['learned']] if other.get('learned') else [])


def merge_units(game, keep_uid, other_uid, augment_from=None):
    """합성: 동일 원형·동일 성급 2명 + 2냥 → 확정 승급. 남길 귀속 특성 하나를 고르고 나머지는 소멸."""
    s, ws = game.state, config(game)['workshop']
    preview = merge_preview(game, keep_uid, other_uid, augment_from)
    cost = game.price(ws['mergeCost'])
    if s['phase'] != 'SHOP' or preview is None or not preview['valid']:
        return dict(ok=False, reason='target')
    if s['coins'] < cost:
        return dict(ok=False, reason='coins')
    keep, other = unit(game, keep_uid), unit(game, other_uid)
    s['coins'] -= cost
    returned = _return_gear(game, other)
    for skill_id, level in other['mastery'].items():
        keep['mastery'][skill_id] = max(keep['mastery'].get(skill_id, 0), level)
    keep['augment'] = preview['augment']
    keep['star'] += 1
    v6 = v6_state(game)
    if other_uid in v6['field'] and keep_uid in v6['bench']:
        # 출전 자리를 잃지 않게 남는 유닛이 재료의 출전 칸을 이어받는다.
        v6['field'][v6['field'].index(other_uid)] = keep_uid
        v6['bench'].remove(keep_uid)
        v6['units'] = [u for u in v6['units'] if u['uid'] != other_uid]
    else:
        _remove(game, other_uid)
    sync_templates(game)
    game.log(f"합성 {keep['name']} {keep['star']}성 -{cost}냥")
    emit(game, dict(type='workshop', op='merge', uid=keep_uid, material=other_uid, star=keep['star'],
                    lost_augments=preview['lost_augments']))
    game.touch()
    return dict(ok=True, unit=dict(keep), star=keep['star'], lost_augments=preview['lost_augments'],
                returned=returned, cost=cost)


def promote_options(game, uid):
    row = unit(game, uid)
    if row is None:
        return []
    arch = archetype(game, row['archetype_id'])
    ready = row['star'] >= 2 or any(level >= config(game)['workshop']['maxMastery'] for level in row['mastery'].values())
    return list(arch['promotesTo']) if ready else []


def promote_unit(game, uid, branch_id):
    """분기 전직: 2성 또는 숙련 2 도달 시 두 직업 중 하나를 무료 선택. 주인·장비·숙련 유지, 대표 기술만 교체."""
    s, row = game.state, unit(game, uid)
    if s['phase'] != 'SHOP' or row is None:
        return dict(ok=False, reason='target')
    options = promote_options(game, uid)
    if not options:
        return dict(ok=False, reason='not_ready' if archetype(game, row['archetype_id'])['promotesTo'] else 'no_branch')
    if branch_id not in options:
        return dict(ok=False, reason='branch')
    cost = game.price(config(game)['workshop']['promoteCost']) if config(game)['workshop']['promoteCost'] else 0
    if s['coins'] < cost:
        return dict(ok=False, reason='coins')
    s['coins'] -= cost
    new = archetype(game, branch_id)
    old_skill = row['signature']
    level = row['mastery'].pop(old_skill, 0)
    row['mastery'][new['skill']] = max(row['mastery'].get(new['skill'], 0), level)
    row.update(promoted_from=row['archetype_id'], archetype_id=branch_id, name=new['name'], signature=new['skill'])
    sync_templates(game)
    game.log(f"전직 {new['name']}")
    emit(game, dict(type='workshop', op='promote', uid=uid, archetype_id=branch_id, old_skill=old_skill,
                    new_skill=new['skill']))
    game.touch()
    return dict(ok=True, unit=dict(row), old_skill=old_skill, new_skill=new['skill'], cost=cost)


def offer_augments(game, reward_id=None):
    """정예·보스 처치 보상: 서로 다른 증강 2개를 보여 준다. 고른 것만 무료 각인권이 된다."""
    v6 = v6_state(game)
    pool = [a['id'] for a in config(game)['augments']]
    picks = []
    if procgen.match(game):
        stream = procgen.Stream(procgen.runtime_key(game), game.row['id'], 'augment', obj=reward_id)
        picks = stream.shuffle(pool)[:config(game)['augmentOffer']]
    while pool and len(picks) < config(game)['augmentOffer']:
        picks.append(pool.pop(int(rng(game) * len(pool))))
    if v6['augment_offer'] and reward_id is not None:
        v6.setdefault('augment_queue', []).append(picks)
    else:
        v6['augment_offer'] = picks
    return list(picks)


def pick_augment(game, augment_id):
    v6 = v6_state(game)
    if augment_id not in v6['augment_offer']:
        return False
    v6['augment_tokens'].append(augment_id)
    v6['augment_offer'] = v6['augment_queue'].pop(0) if v6.get('augment_queue') else []
    game.touch()
    return True


def imprint_augment(game, uid, augment_id, confirm=False):
    """증강특성 부여: 유닛당 1칸. 교체라면 confirm=False일 때 소멸 예고만 돌려준다."""
    s, v6, row = game.state, v6_state(game), unit(game, uid)
    if s['phase'] != 'SHOP' or row is None or augment_id not in augment_defs(game):
        return dict(ok=False, reason='target')
    if augment_id not in v6['augment_tokens']:
        return dict(ok=False, reason='no_token')
    if row['augment'] == augment_id:
        return dict(ok=False, reason='duplicate')
    lost = row['augment']
    if lost and not confirm:
        return dict(ok=False, reason='confirm', needs_confirm=True, lost=lost, lost_name=augment_defs(game)[lost]['name'])
    v6['augment_tokens'].remove(augment_id)
    row['augment'] = augment_id
    game.log(f"증강 각인 {row['name']} · {augment_defs(game)[augment_id]['name']}")
    emit(game, dict(type='workshop', op='imprint', uid=uid, augment=augment_id, lost=lost))
    game.touch()
    return dict(ok=True, unit=dict(row), augment=augment_id, lost=lost)


# ── 길잡이: 목표 칸 베팅 ──────────────────────────────────

def _moving_group(game):
    return game.active()


def effective_distance(game, group, hand):
    rule = procgen.trait(game, 'forkStride')
    distance = max(1, hand['move'])
    if (rule and group['pos'] == rule['origin'] and hand['id'] == rule['hand']
            and not procgen.match(game)['uses'].get('forkStride')):
        distance += rule['bonus']
    return distance


def hands_reaching(game, group, target):
    """목표 칸에 닿는 윷 결과 id 집합. 엔진 destinations와 같은 규칙(이동 칸수 이내 최단 경로, 이동 한도)."""
    if group is None or target is None or target in game.obstacles:
        return set()
    piece = game.state['pieces'][game.carrier(group)]
    limit = game.move_limit(piece)
    start = group['pos'] or '0'
    paths = game.map_paths(start, limit=limit, player=True)
    distance = next((len(p) - 1 for p in paths[1:] if p[-1] == target), None)
    hits = set()
    for hid, hand in game.hands.items():
        if hand['move'] < 0:
            if group['history'] and group['history'][-1]['pos'] == target:
                hits.add(hid)
        elif distance is not None and distance <= effective_distance(game, group, hand):
            hits.add(hid)
    return hits


def _guide_free(game, group):
    v6 = v6_state(game)
    if v6['round_free_used'] or group is None:
        return False
    owner = unit_for_piece(game, game.state['pieces'][game.carrier(group)])
    return bool(owner and owner.get('augment') == 'jeomji')


def guide_cost(game, group=None):
    group = group or _moving_group(game)
    return 0 if _guide_free(game, group) else int(config(game)['guide']['cost'])


def _hit_probability(game, hits):
    """현재 고른 패 묶음(던진 면은 조건, 빈 칸은 50%)에서 목표 결과가 나올 확률. 특수 면은 빼고 센다."""
    s, count = game.state, game.rules['sticksPerToss']
    rolled = list(s.get('rolled', ()))
    selected = [uid for uid in s['hand'] if uid in s.get('selected', ())]
    slots = rolled + selected + [None] * max(0, count - len(rolled) - len(selected))
    fixed = dict(enumerate(list(s.get('roll_faces', ()))[:len(rolled)]))
    total = 0.0
    for faces, weight in game._face_branches(slots, fixed):
        if game.hand_for(slots, faces)['id'] in hits:
            total += weight
    return total


def reweight(p, weight):
    return 0.0 if p <= 0 else weight * p / (weight * p + (1 - p))


def _guide_hit(game, slots, faces, hits, force_coin):
    if force_coin and 'coin' not in faces:
        faces = faces[:-1] + ['coin']
    return not game.coin_info(faces)['bust'] and game.hand_for(slots, faces)['id'] in hits


def _first_coin(game, mode, size, full):
    return (full and (mode == 'one' or size == 1) and not game.state.get('first_coin_seen')
            and game.data['onboarding'].get('hooksV5', {}).get('firstCoin'))


def _guide_odds(game, hits, weight, mode):
    s, count = game.state, game.rules['sticksPerToss']
    items = [u for u in s['hand'] if u in s['selected']]
    already = len(s['rolled'])
    slots = s['rolled'] + items
    full = len(slots) == count
    slots += [None] * (count - len(slots))
    partial = already > 0 or not full
    force = _first_coin(game, mode, len(items), full)
    options = []
    for k, uid in enumerate(items):
        bust = game.rules['scoringV5']['bustChance'] if already+k and (partial or mode == 'one') else 0
        coin = (1-bust) * game.coin_chance(uid) if mode == 'one' or len(items) == 1 else 0
        options.append([(f, p) for f, p in ((None, 1-bust-coin), ('bust', bust), ('coin', coin)) if p])
    before = after = 0.0
    for specials in product(*options):
        fixed = dict(enumerate(s['roll_faces']))
        fixed.update({already+k: face for k, (face, _) in enumerate(specials) if face})
        mass = math.prod(p for _, p in specials)
        p = sum(prob for faces, prob in game._face_branches(slots, fixed)
                if _guide_hit(game, slots, faces, hits, force))
        before += mass * p
        after += mass * reweight(p, weight)
    return before, after, not full


def bet_preview(game, target, mode='all'):
    """길잡이 미리보기: 비용, 조작 전후 적중률, 잔액. 불가능한 칸은 reachable=False(비용 없음)."""
    group = _moving_group(game)
    hits = hands_reaching(game, group, target)
    weight = config(game)['guide']['weight']
    rule = procgen.trait(game, 'guideStar')
    if rule and not procgen.match(game)['uses'].get('guideStar'):
        weight = rule['weight']
    if procgen.match(game):
        before, after, estimated = _guide_odds(game, hits, weight, mode)
    else:
        before = _hit_probability(game, hits) if hits else 0.0
        after, estimated = reweight(before, weight), True
    cost = guide_cost(game, group)
    pool = game.rethrow_pool()
    return dict(target=target, reachable=bool(hits and before > 0), hands=sorted(hits), before=before,
                after=after, weight=weight, estimated=estimated, cost=cost, free=cost == 0, pool=pool,
                pool_after=pool - cost if pool >= cost else pool, affordable=pool >= cost)


def bet_target_tile(game, target, mode='all'):
    """이동 전 길잡이 베팅. 이번 투척(부분 투척 포함 4칸 완성까지) 동안 목표 결과 가중치 ×2."""
    s, v6 = game.state, v6_state(game)
    if s['phase'] != 'SELECT' or s.get('combat') or v6['bet'] is not None:
        return dict(ok=False, reason='phase')
    if len(s.get('rolled', ())) >= game.rules['sticksPerToss']:
        return dict(ok=False, reason='phase')
    preview = bet_preview(game, target, mode)
    if not preview['reachable']:
        return dict(ok=False, reason='unreachable', **preview)
    if not preview['affordable']:
        return dict(ok=False, reason='score', **preview)
    group = _moving_group(game)
    if preview['cost'] and not game.spend_score(preview['cost'], '길잡이'):
        return dict(ok=False, reason='score', **preview)
    bonus = {}
    if preview['weight'] != config(game)['guide']['weight']:
        procgen.match(game)['uses']['guideStar'] = 1
        bonus = dict(trait_id='guideStar', delta=1, uses_left=0)
    v6['bet'] = dict(target=target, hands=preview['hands'], weight=preview['weight'],
                     cost=preview['cost'], free=preview['free'], group_id=group['id'], origin=group['pos'],
                     before=preview['before'], after=preview['after'], active=True, mode=mode,
                     estimated=preview['estimated'])
    if preview['free']:
        v6['round_free_used'] = True
    emit(game, dict(type='guide', target=target, cost=preview['cost'], free=preview['free'],
                    before=preview['before'], after=preview['after'], **bonus))
    game.touch()
    return dict(ok=True, **dict(preview, pool_after=game.rethrow_pool()))


def bet_matches(game, bet):
    """베팅한 말(group_id)이 베팅한 자리(origin)에서 그대로 움직이는가. 다르면 보정·적중을 주지 않는다."""
    group = _moving_group(game)
    return bool(group and group['id'] == bet.get('group_id') and group['pos'] == bet.get('origin'))


def end_bet(game, reason):
    """재투척·패 교체로 보정을 끝낸다. 비용은 돌려주지 않는다(불발도 비용을 쓴다)."""
    v6 = v6_state(game)
    bet = v6 and v6['bet']
    if bet and bet.get('active'):
        bet['active'] = False
        bet['ended'] = reason


def settle_bet(game, hand):
    """확정 시 적중 여부를 기록하고 베팅을 닫는다."""
    v6 = v6_state(game)
    bet = v6 and v6['bet']
    if not bet:
        return None
    pending = game.state.get('pending')
    hit = bet_matches(game, bet) and hand['id'] in bet['hands'] and not (pending or {}).get('bust')
    if pending is not None:
        pending['guide_target'] = bet['target']
    v6['bet_stats']['tries'] += 1
    v6['bet_stats']['hits'] += int(hit)
    v6['bet'] = None
    emit(game, dict(type='guide_result', target=bet['target'], hit=hit, hand=hand['id']))
    return hit


def biased_faces(game, items, already, coin_ok, bust_flags, mode='all'):
    """길잡이 보정 투척. 특수 면(꽝·코인)은 평소 확률로 먼저 정해 전체 확률을 고정하고,
    남은 일반 면만 '목표로 보정한 완성 결과 분포'에서 함께 뽑는다(빈 칸은 50%로 가정해 완성).
    보정할 베팅이 없으면 None(엔진은 평소 투척 경로를 쓴다)."""
    v6 = v6_state(game)
    bet = v6 and v6['bet']
    if not bet or not bet.get('active'):
        return None
    if not bet_matches(game, bet):
        end_bet(game, 'piece')  # 다른 말·다른 자리로 바뀌었으면 저장한 족보로 보정하지 않는다
        return None
    s, count = game.state, game.rules['sticksPerToss']
    bust_chance = float(game.rules['scoringV5'].get('bustChance', 0))
    specials = []
    for k, uid in enumerate(items):
        face = None
        if bust_flags[k] and game.random() < bust_chance:
            face = 'bust'
        elif coin_ok and game.random() < game.coin_chance(uid):
            face = 'coin'
        specials.append(face)
    rolled = list(s.get('rolled', ()))
    future = max(0, count - already - len(items))
    slots = rolled + list(items) + [None] * future
    fixed = dict(enumerate(list(s.get('roll_faces', ()))[:already]))
    for k, face in enumerate(specials):
        if face:
            fixed[already + k] = face
    hits, weight = set(bet['hands']), bet['weight']
    force = _first_coin(game, mode, len(items), not future)
    branches = [(faces, p * (weight if _guide_hit(game, slots, faces, hits, force) else 1))
                for faces, p in game._face_branches(slots, fixed)]
    total = sum(w for _, w in branches)
    roll, acc = game.random() * total, 0.0
    chosen = branches[-1][0]
    for faces, w in branches:
        acc += w
        if roll < acc:
            chosen = faces
            break
    return [chosen[already + k] for k in range(len(items))]


def round_start(game):
    v6 = v6_state(game)
    v6.update(bet=None, round_free_used=False)
    if procgen.match(game):
        v6.update(first_batch=0, split_used=False)
