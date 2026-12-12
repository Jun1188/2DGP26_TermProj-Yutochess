"""v6 루팅: 보드 칸 드롭템 · 가방 2칸 · 윷 족보 × 기술 조합 발동.

설계 근거: docs/review/moonshot-v6-2026-12-11.md §2, 연동 계약: docs/architecture/v6-contract.md.
한 합 처리 순서: 꽝 방지(엔진) → 윷·숫자 확정(엔진) → 공격/방어 선택 → 주인 대표·습득 기술
→ 업힌 동료 지원 → 적 의도(waves_v6). 조합 족보는 기술 하나를 1회만 강화하고, 같은 기술의
재발동·복사 연쇄는 없다. 확정 꽝에는 어떤 기술도 붙지 않는다(꽝은 도로 처리되지만 '도' 기술 미발동).
"""
from __future__ import annotations

from copy import deepcopy
import units_v6
import procgen_v6 as procgen

NUMERIC = ('damage', 'block', 'shield', 'allyShield', 'heal', 'mark', 'detonate', 'armorBreak')
FLAGS = ('cancelHeavy', 'cleanse', 'stagger', 'echo')


def config(game):
    return game.data['lootTablesV6']


def skills_config(game):
    return game.data['skillsV6']


def skill_defs(game):
    return {row['id']: row for row in skills_config(game)['skills']}


def attribute_defs(game):
    return {row['id']: row for row in skills_config(game)['attributes']}


# ── 드롭 배치·방문 ────────────────────────────────────────

def place_drops(game):
    """라운드 시작 시 드롭 노드를 배치한다(엔진 start_round 훅). 샘=방울 계열, 가시 보물=은가락지·공격 기술 계열.
    기본품과 희귀도는 지도를 열 때부터 공개하고, 추가 속성(attr)은 착지 때만 밝힌다."""
    v6, cfg = units_v6.v6_state(game), config(game)
    rid = game.rounds[game.state['round']]['id']
    plan = procgen.active_round(game)
    if plan:
        v6['drops'] = deepcopy(plan['drops'])
        return v6['drops']
    walls = set(game.obstacles)
    valid = {n['id'] for n in game.board['nodes'] if 'aliasOf' not in n} - walls - {'0', 'J', 'G', 'END'}
    specs = [dict(s) for s in cfg.get('rounds', {}).get(rid, [])]
    for tile in game.plan_now()['tiles']:
        if tile['type'] in cfg['autoFromTiles']:
            specs.append(dict(pos=tile['pos'], source=tile['type']))
    drops, seen = [], set()
    for spec in specs:
        if spec['pos'] not in valid or spec['pos'] in seen:
            continue
        seen.add(spec['pos'])
        source = cfg['sources'][spec['source']]
        rarity = spec.get('rarity') or units_v6._pick(game, source['rarityOdds'])
        drops.append(_make_drop(game, len(drops), spec['pos'], spec['source'], rarity))
    v6['drops'] = drops
    return drops


def _make_drop(game, index, pos, source_id, rarity):
    cfg = config(game)
    pool = cfg['sources'][source_id]['pool'][rarity]
    ref = pool[int(units_v6.rng(game) * len(pool))]
    kind = 'skill' if ref in skill_defs(game) else 'item'
    attr = None
    if kind == 'skill' and units_v6.rng(game) < cfg['attrChance'].get(rarity, 0):
        attrs = skills_config(game)['attributes']
        attr = attrs[int(units_v6.rng(game) * len(attrs))]['id']
    name = skill_defs(game)[ref]['name'] if kind == 'skill' else units_v6.item_defs(game)[ref]['name']
    return dict(id=f'drop-{index}', pos=pos, source=source_id, rarity=rarity, kind=kind, ref=ref, name=name,
                attr=attr, revealed=False, consumed=False, icon=cfg['icons'][rarity],
                beam=cfg['icons']['legendaryBeam'] if rarity == 'legendary' else None)


def drops_view(game):
    """화면용 드롭 목록: 착지 전에는 추가 속성을 숨긴다(attr=None, attr_hidden=True)."""
    v6 = units_v6.v6_state(game)
    out = []
    for drop in (v6['drops'] if v6 else []):
        row = dict(drop)
        if not drop['revealed']:
            row.update(attr=None, attr_hidden=drop['attr'] is not None)
        out.append(row)
    return out


def gear_from_drop(game, drop):
    if drop['kind'] == 'skill':
        return dict(kind='skill', skill=drop['ref'], name=drop['name'], rarity=drop['rarity'], attr=drop['attr'])
    return dict(kind='item', item=drop['ref'], name=drop['name'], rarity=drop['rarity'])


def visit_drop(game, group):
    """말이 드롭 칸에 멈추면 1회만 지급한다(엔진 _continue_move 훅). 반환: 화면 사건 dict 또는 None."""
    v6 = units_v6.v6_state(game)
    if not v6 or group is None or group['pos'] in (None, 'END'):
        return None
    if not any(game.state['pieces'][i]['hp'] > 0 for i in group['ids']):
        return None
    drop = next((d for d in v6['drops'] if not d['consumed'] and game.same(d['pos'], group['pos'])), None)
    if drop is None:
        return None
    drop.update(consumed=True, revealed=True)
    gear = gear_from_drop(game, drop)
    placed = stash(game, gear)
    rule = procgen.trait(game, 'marketPass')
    bonus = {}
    if rule and drop['source'] == 'thorns':
        v6['summon']['discount'] = rule['cost']
        bonus = dict(trait_id='marketPass', delta=rule['cost'] - game.data['unitsV6']['summon']['costs'][0],
                     uses_left=1)
    event = units_v6.emit(game, dict(type='loot', drop_id=drop['id'], pos=drop['pos'], source=drop['source'],
                                     rarity=drop['rarity'], gear=placed, where=placed['where'],
                                     icon=drop['icon'], beam=drop['beam'], **bonus))
    game.log(f"드롭 획득 {drop['name']}")
    return event


def stash(game, gear):
    """소모품(은가락지 등)은 소지품으로, 기술은 가방으로. 가방이 차면 pending_loot에 넣어 장착·교체·두고 가기를 고르게 한다."""
    v6 = units_v6.v6_state(game)
    gear = {k: v for k, v in gear.items() if k != 'where'}
    if gear['kind'] == 'item':
        v6['items'].append(gear['item'])
        return dict(gear, where='items')
    if len(v6['bag']) < config(game)['bagSlots']:
        v6['bag'].append(gear)
        return dict(gear, where='bag')
    if v6['pending_loot'] is not None:
        v6.setdefault('loot_queue', []).append(gear)
    else:
        v6['pending_loot'] = gear
    return dict(gear, where='pending')


def equip_from_bag(game, unit_uid, bag_index):
    """가방의 기술을 유닛 습득 칸에 장착한다. 원래 습득 기술은 그 가방 칸으로 맞바꾼다."""
    v6, row = units_v6.v6_state(game), units_v6.unit(game, unit_uid)
    if row is None or not 0 <= bag_index < len(v6['bag']):
        return False
    gear = v6['bag'].pop(bag_index)
    if row.get('learned'):
        v6['bag'].insert(bag_index, row['learned'])
    row['learned'] = gear
    row['mastery'].setdefault(gear['skill'], 0)
    game.touch()
    return True


def resolve_pending(game, action, unit_uid=None, bag_index=None):
    """가방이 찼을 때 착지 화면 선택: 'equip'(유닛에 바로 장착, 원래 습득 기술은 버림),
    'replace'(가방 칸 하나와 교체, 원래 것은 버림), 'leave'(두고 가기)."""
    v6 = units_v6.v6_state(game)
    gear = v6['pending_loot']
    if gear is None:
        return False
    if action == 'equip':
        row = units_v6.unit(game, unit_uid)
        if row is None:
            return False
        row['learned'] = gear
        row['mastery'].setdefault(gear['skill'], 0)
    elif action == 'replace':
        if bag_index is None or not 0 <= bag_index < len(v6['bag']):
            return False
        v6['bag'][bag_index] = gear
    elif action != 'leave':
        return False
    v6['pending_loot'] = v6['loot_queue'].pop(0) if v6.get('loot_queue') else None
    game.touch()
    return True


def on_enemy_defeated(game, boss, tier):
    """처치 보상(엔진 _end_combat 훅): 길목 도깨비는 기술 드롭, 정예·보스는 증강 2개 중 1개 선택지를 연다."""
    events = []
    enemy = (boss.get('v6') or {}).get('enemy')
    rule = config(game).get('enemyDrops', {}).get(enemy)
    if rule:
        if procgen.match(game):
            drop = procgen.make_drop(game.data, procgen.runtime_key(game), game.row['id'], 0, boss['id'],
                                      boss['pos'], rule['source'], (rule['rarity'], None), enemy=boss['id'])
        else:
            drop = _make_drop(game, 100 + len(units_v6.v6_state(game)['drops']), boss['pos'], rule['source'], rule['rarity'])
        drop.update(consumed=True, revealed=True)
        placed = stash(game, gear_from_drop(game, drop))
        events.append(units_v6.emit(game, dict(type='loot', drop_id=drop['id'], pos=boss['pos'], source=rule['source'],
                                               rarity=rule['rarity'], gear=placed, where=placed['where'],
                                               icon=drop['icon'], beam=drop['beam'], from_enemy=enemy)))
    if tier in ('elite', 'boss'):
        offer = units_v6.offer_augments(game, boss['id'])
        events.append(units_v6.emit(game, dict(type='augment_offer', options=offer)))
    return events


# ── 전투: 족보 × 기술 ─────────────────────────────────────

def combat_state(game):
    combat = game.state['combat']
    return combat.setdefault('v6', dict(enemy_marks=0, player_marks=0, cleansed=0, echo=False,
                                        eotbak_ready=False, skill_events=[], armor=None, staggered=False))


def _merge(effect, extra, times=1):
    for key, value in (extra or {}).items():
        if key in NUMERIC:
            effect[key] = effect.get(key, 0) + value * times
        elif key in FLAGS:
            effect[key] = effect.get(key, False) or bool(value)
        elif key == 'cleansedBonus':
            effect[key] = dict(value)
    return effect


def _event(game, skill, source, owner_uid, effect, combo, hitstop):
    delta = {key: effect[key] for key in NUMERIC if effect.get(key)}
    delta.update({key: True for key in FLAGS if effect.get(key)})
    if effect.get('cleansedBonus'):
        delta['cleansedBonus'] = dict(effect['cleansedBonus'])
    return dict(skill_id=skill['id'] if skill else None, name=skill['name'] if skill else '동료 지원', source=source,
                owner_uid=owner_uid, vfx=skill['vfx'] if skill else None, hitstop_ms=hitstop,
                label=(skill['label'] if skill else '지원') + (' · ' + combo['name'] if combo else ''),
                combo=combo['id'] if combo else None, delta=delta)


def resolve_skills(game, kind, roll, group, guarded=None):
    """이번 합의 기술 발동을 계산한다(상태는 바꾸지 않는다). 반환: dict(effect 합계, events=[skill_events])."""
    s = game.state
    total = dict(events=[])
    if roll is None or kind not in ('attack', 'defend') or game.coin_info(roll['faces'], guarded)['bust']:
        return total
    hand_id = roll['hand']['id']
    combo_row = game.combo_hand(hand_id, roll['combo']['id'] if roll.get('combo') else None)
    defs, attrs = skill_defs(game), attribute_defs(game)
    hit_cfg = skills_config(game)['hitstop']
    owner_index = game.carrier(group)
    owner = units_v6.unit_for_piece(game, s['pieces'][owner_index])
    fired = set()
    sources = []
    if owner:
        sources.append(('signature', owner['signature'], None))
        if owner.get('learned'):
            sources.append(('learned', owner['learned']['skill'], owner['learned'].get('attr')))
    for source, skill_id, attr in sources:
        skill = defs.get(skill_id)
        if skill is None or skill_id in fired:
            continue
        trigger = next((t for t in skill['triggers'] if t['action'] == kind and t['hand'] in (hand_id, 'any')), None)
        if trigger is None:
            continue
        fired.add(skill_id)
        effect = _merge({}, trigger['effect'])
        level = owner['mastery'].get(skill_id, 0)
        if level and skill.get('perMastery'):
            _merge(effect, {k: v for k, v in skill['perMastery'].items() if k in effect}, level)
        combo = combo_row if combo_row and skill.get('combo') == combo_row['id'] else None
        if combo:
            _merge(effect, skill.get('comboEffect'))
        if attr:
            _merge(effect, attrs[attr]['bonus'])
        hitstop = skill.get('comboHitstopMs', hit_cfg['heavy']) if combo else skill.get('hitstopMs', hit_cfg['normal'])
        _merge(total, effect)
        total['events'].append(_event(game, skill, source, owner['uid'], effect, combo, hitstop))
    # 엇박: 방어로 막은 뒤 첫 걸 공격이 적을 경직시킨다.
    # 전투 밖 미리보기에서도 부를 수 있게 전투 상태가 없으면 엇박을 건너뛴다.
    cv = (s.get('combat') or {}).get('v6', {})
    rule = procgen.trait(game, 'pairedRhythm')
    if rule and len(total['events']) == 2 and cv.get('pairs', 0) < rule['uses']:
        key = 'damage' if kind == 'attack' else 'block'
        total[key] = total.get(key, 0) + rule['bonus']
        total['paired'] = True
        total['events'][-1].update(trait_id='pairedRhythm', uses_left=rule['uses'] - cv.get('pairs', 0) - 1)
        delta = total['events'][-1]['delta']
        delta[key] = delta.get(key, 0) + rule['bonus']
    if owner and owner.get('augment') == 'eotbak' and cv and cv['eotbak_ready'] and kind == 'attack' and hand_id == 'geol':
        total['stagger'] = True
        total['eotbak'] = True
        total['events'].append(dict(skill_id='eotbak', name='엇박', source='augment', owner_uid=owner['uid'],
                                    vfx='vfx-gold-chain', hitstop_ms=hit_cfg['heavy'], label='엇박 · 경직',
                                    combo=None, delta=dict(stagger=True)))
    # 업힌 동료는 원형에 적힌 지원 효과만 낸다.
    for index in group['ids']:
        if index == owner_index:
            continue
        mate = units_v6.unit_for_piece(game, s['pieces'][index])
        if mate is None or s['pieces'][index]['hp'] <= 0:
            continue
        support = units_v6.archetype(game, mate['archetype_id']).get('support', {}).get(kind)
        if support:
            effect = _merge({}, support)
            _merge(total, effect)
            total['events'].append(_event(game, None, 'support', mate['uid'], effect, None, hit_cfg['normal']))
    _cap_hitstop(total['events'], hit_cfg['chainCap'])
    return total


def _cap_hitstop(events, cap):
    """연타 총 정지 상한: 한 합의 정지 시간 합이 cap(90ms)을 넘지 않게 뒤쪽부터 줄인다."""
    left = cap
    for event in events:
        event['hitstop_ms'] = max(0, min(event['hitstop_ms'], left))
        left -= event['hitstop_ms']


def apply_skills(game, mods, kind, attack_damage, group, boss):
    """resolve_skills 결과를 전투 상태에 적용한다. 반환: (새 공격 피해, 고정 피해, 사건 목록).
    방패류(block·shield·allyShield)는 player_block에 바로 더한다(다음 적 차례까지 유지)."""
    s, combat = game.state, game.state['combat']
    cv = combat_state(game)
    events = list(mods.get('events', []))
    cfg = skills_config(game)
    if mods.get('paired'):
        cv['pairs'] = cv.get('pairs', 0) + 1
    marks_before = cv['enemy_marks']
    fixed = 0
    if mods.get('detonate') and marks_before > 0:
        # 표식을 지워 표식당 고정 피해(갑옷 무시).
        fixed = mods['detonate'] * marks_before
        cv['enemy_marks'] = marks_before = 0
    if kind == 'attack':
        bonus = mods.get('damage', 0)
        # 이미 쌓인 표식은 공격마다 표식당 markDamage를 더한다. 이번 합에 새로 단 표식은 다음 공격부터.
        bonus += marks_before * cfg['markDamage']
        if mods.get('cleansedBonus') and cv['cleansed']:
            rule = mods['cleansedBonus']
            bonus += min(rule['max'], rule['per'] * cv['cleansed'])
            cv['cleansed'] = 0
        attack_damage += bonus
    if mods.get('mark'):
        cv['enemy_marks'] += mods['mark']
    shield = mods.get('block', 0) + mods.get('shield', 0)
    if mods.get('allyShield') and len(group['ids']) > 1:
        shield += mods['allyShield']
    combat['player_block'] += shield
    if mods.get('heal'):
        for index in group['ids']:
            piece = s['pieces'][index]
            piece['hp'] = min(game.stats(piece)['maxHp'], piece['hp'] + mods['heal'])
    if mods.get('cleanse') and cv['player_marks']:
        cv['cleansed'] += cv['player_marks']
        cv['player_marks'] = 0
    if mods.get('echo'):
        cv['echo'] = True
    import waves_v6
    if mods.get('cancelHeavy'):
        waves_v6.downgrade_heavy(game, 'skill')
    if mods.get('stagger'):
        combat['intent'] = dict(combat['intent'], kind='rest', value=0, staggered=True)
        cv['staggered'] = True
        cv['eotbak_ready'] = False
    cv['skill_events'] = events
    return attack_damage, fixed, events


def apply_fixed(game, boss, fixed):
    """표식 폭발 같은 고정 피해(갑옷 무시)."""
    if fixed <= 0 or boss['hp'] <= 0:
        return 0
    before = boss['hp']
    boss['hp'] = max(0, boss['hp'] - fixed)
    game.state['combat']['events'].append(dict(type='strike', side='player', damage=before - boss['hp'], before=before,
                                               after=boss['hp'], pos=boss['pos'], skill=True))
    return before - boss['hp']


def after_enemy_turn(game, group, result):
    """적 차례 뒤(엔진 _enemy_turn 훅): 되울림 회복과 엇박 준비."""
    s, combat = game.state, game.state['combat']
    cv = combat_state(game)
    # 공격·강공·광역이 실제로 막힌 양(엔진·waves_v6가 기록). 적이 방패를 세운 차례는 0이라 발동하지 않는다.
    blocked = max(0, result.get('blocked', 0) or 0)
    if cv['echo'] and blocked > 0:
        for index in group['ids']:
            piece = s['pieces'][index]
            if 0 < piece['hp'] < game.stats(piece)['maxHp']:
                piece['hp'] += 1
        cv['echo'] = False
        units_v6.emit(game, dict(type='skill', skill_id='echo', label='되울림 · HP +1'))
    last = combat.get('last_action') or {}
    owner = units_v6.unit_for_piece(game, s['pieces'][game.carrier(group)]) if group['ids'] else None
    if owner and owner.get('augment') == 'eotbak' and last.get('kind') == 'defend' and blocked > 0:
        cv['eotbak_ready'] = True


def active_unit_skills(game):
    """전투 화면 표시용: 현재 싸우는 말(없으면 활성 말)의 대표·습득 스킬 요약."""
    s = game.state
    if not units_v6.v6_state(game):
        return []
    combat = s.get('combat')
    group = (next((g for g in s.get('groups', ()) if g['id'] == combat['group_id']), None)
             if combat else game.active())
    if not group or not group.get('ids'):
        return []
    owner = units_v6.unit_for_piece(game, s['pieces'][game.carrier(group)])
    if not owner:
        return []
    defs = skill_defs(game)
    rows = []
    for slot, sid in (('signature', owner.get('signature')), ('learned', (owner.get('learned') or {}).get('skill'))):
        spec = defs.get(sid)
        if not spec:
            continue
        triggers = list(spec.get('triggers') or ())
        first = triggers[0] if triggers else {}
        rows.append(dict(slot=slot, id=spec['id'], name=spec['name'], triggers=triggers,
                         action=first.get('action'), hand=first.get('hand'), brief=spec.get('brief', '')))
    return rows


def preview_combat_skills(game, roll, action):
    """읽기 전용: 현재 족보(roll)로 공격/방어 시 발동 예정인 스킬 이름·효과 목록(상태 변경 없음)."""
    if not roll or not units_v6.v6_state(game) or not game.state.get('combat'):
        return []
    info = game.coin_info(roll.get('faces', ()))
    if info.get('bust'):
        return []
    hand_id = (roll.get('hand') or {}).get('id')
    if not hand_id:
        return []
    combo_id = (roll.get('combo') or {}).get('id')
    out = []
    for row in active_unit_skills(game):
        matched = False
        for trig in row.get('triggers') or ():
            if trig.get('action') != action:
                continue
            if trig.get('hand') not in (hand_id, 'any'):
                continue
            if trig.get('combo') and trig['combo'] != combo_id:
                continue
            matched = True
            break
        if matched:
            out.append(dict(id=row['id'], name=row['name'], slot=row['slot'], brief=row.get('brief', '')))
    return out
