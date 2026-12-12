"""v6 웨이브: 이동 시계 · 증원 예고 · 신규 적 특성(길목 도깨비, 철갑 장승) · 관문 보스 탈문지기.

설계 근거: docs/review/moonshot-v6-2026-12-11.md §3, 연동 계약: docs/architecture/v6-contract.md.
- 이동 확정 1회 = 웨이브 시계 1칸. 전투 합·재투척은 시계를 움직이지 않는다(엔진 _complete_move에서만 센다).
- 증원은 빈 외곽 노드에 한 번에 최대 1기. 자리가 없으면 다음 이동 뒤 다시 시도한다.
- 의도 종류: attack, heavy, aoe, shield, summon, curse (+ 보스 숨 고르기 rest).
"""
from __future__ import annotations

import math

import units_v6
import procgen_v6 as procgen

INTENT_KINDS = ('attack', 'heavy', 'aoe', 'shield', 'summon', 'curse', 'rest')


def config(game):
    return game.data['wavesV6']


def enemy_def(game, enemy_id):
    return config(game)['enemies'][enemy_id]


def intent_icon(game, kind):
    row = config(game)['intents'].get(kind)
    return row and row.get('icon')


def round_id(game):
    return game.rounds[game.state['round']]['id']


# ── 라운드 시작·특성 부여 ─────────────────────────────────

def attach_enemy(game, guard, enemy_id):
    cfg = enemy_def(game, enemy_id)
    guard['name'] = cfg['name']
    guard['v6'] = dict(enemy=enemy_id, name=cfg['name'], armor=cfg.get('armor', 0), armor_max=cfg.get('armor', 0),
                       phase=1, flipped=False, phase_turn0=0, footprints=[],
                       pattern=list(cfg['pattern']), requires_mark='curse' in cfg['pattern'])
    rule = procgen.trait(game, 'ironToll')
    if rule and enemy_id == 'ironJangseung':
        guard['v6'].update(armor=rule['armor'], armor_max=rule['armor'])
    procgen.scale_guard_v6(game, guard, enemy_id)
    return guard


def start_round(game):
    """엔진 start_round 훅: 이번 라운드 적에게 v6 특성을 붙이고 웨이브 시계를 0으로 돌린다."""
    v6 = units_v6.v6_state(game)
    rule = config(game)['rounds'].get(round_id(game)) or {}
    used = set()
    for spec in rule.get('traits', []):
        guard = next((g for g in game.state['guards'] if g['kind'] == spec['kind'] and g['id'] not in used
                      and not g.get('v6') and g['hp'] > 0), None)
        if guard:
            used.add(guard['id'])
            attach_enemy(game, guard, spec['enemy'])
    reinforce = rule.get('reinforce')
    v6['wave'] = dict(clock=0, round=round_id(game), reinforce=dict(reinforce) if reinforce else None, spawned=0,
                      next_at=reinforce['firstAt'] if reinforce else None, next_node=None, warned=False,
                      extra=[], history=[])
    plan = procgen.active_round(game)
    if plan:
        wave = v6['wave']
        wave.update(queue=[], reserve={})
        for slot in plan['wave_slots']:
            if slot['at'] is None:
                wave['reserve'][slot['id']] = slot
            else:
                wave['queue'].append(dict(slot, node=slot['candidates'][0], warned_at=None))
        _sync_queue(wave)
    elif reinforce:
        v6['wave']['next_node'] = choose_node(game)
    game.update_enemy_intents()
    refresh_footprints(game)
    return v6['wave']


def outer_nodes(game):
    route = game.board['routes'].get('outer', [])
    walls = set(game.obstacles)
    return [pos for pos in route if pos not in ('0', 'J', 'G', 'END') and pos not in walls]


def free_node(game, pos):
    s = game.state
    return (pos is not None and not any(g['hp'] > 0 and game.same(g['pos'], pos) for g in s['guards'])
            and not any(game.same(g['pos'], pos) for g in game.living()))


def _sync_queue(wave):
    queue = wave['queue']
    queue.sort(key=lambda e: (e['at'], e['warned_at'] if e['warned_at'] is not None else float('inf'),
                              0 if e['id'] == 'phase-2' else 1 if e['id'].startswith('regular') else 2, e['id']))
    last = wave['clock']
    for e in queue:
        e['at'] = max(e['at'], last + 1)
        last = e['at']
    wave['extra'] = [e for e in queue if not e['id'].startswith('regular')]
    head = queue[0] if queue else None
    wave.update(next_at=head and head['at'], next_node=head and head['node'],
                warned=bool(head and head['warned_at'] is not None))


def close_round(game):
    wave = units_v6.v6_state(game)['wave']
    if wave and 'queue' in wave:
        wave['queue'].clear()
        wave['reserve'].clear()
        _sync_queue(wave)


def _vacant(game, wave, entry, node):
    return (free_node(game, node)
            and not any(d['pos'] == node and not d['consumed'] for d in units_v6.v6_state(game)['drops'])
            and not any(e is not entry and e['node'] == node for e in wave['queue']))


def _tick_queue(game, wave):
    events = []
    queue, now = wave['queue'], wave['clock']
    if game.state['score'] >= game.state['target'] or game.state['tosses'] <= 0:
        close_round(game)
        return events
    if queue and queue[0]['at'] <= now:
        e = queue[0]
        if e['warned_at'] is not None and _vacant(game, wave, e, e['node']):
            queue.pop(0)
            events.append(_spawn_event(game, e['enemy'], e['node'], not e['id'].startswith('regular')))
        else:
            e.update(at=now+1, warned_at=None, node=None)
    _sync_queue(wave)
    if queue and queue[0]['at'] == now + 1:
        e = queue[0]
        node = next((n for n in e['candidates'] if _vacant(game, wave, e, n)), None)
        e.update(node=node, warned_at=now if node else None)
        if node:
            events.append(units_v6.emit(game, dict(type='wave_warning', node=node, enemy=e['enemy'],
                                                   name=enemy_def(game, e['enemy'])['name'], remaining=1)))
        else:
            e['at'] += 1
        _sync_queue(wave)
    refresh_footprints(game)
    return events


def choose_node(game, exclude=()):
    nodes = [pos for pos in outer_nodes(game) if free_node(game, pos) and pos not in exclude]
    if not nodes:
        return None
    return nodes[int(units_v6.rng(game) * len(nodes))]


def spawn(game, enemy_id, pos):
    cfg = enemy_def(game, enemy_id)
    base = next(b for b in game.data['guardians'] if b['id'] == cfg['base'])
    role = 'monster' if base['kind'] == 'monster' else 'gatekeeper'
    guard = game._make_guard(len(game.state['guards']), dict(role=role, id=cfg['base'], post=pos))
    attach_enemy(game, guard, enemy_id)
    guard['v6']['reinforcement'] = True
    game.state['guards'].append(guard)
    game.update_enemy_intents()
    refresh_footprints(game)
    return guard


def _cap_left(game):
    wave = units_v6.v6_state(game)['wave']
    return config(game)['maxPerRound'] - wave['spawned']


def tick(game):
    """이동 확정 1회마다 1칸(엔진 _complete_move 훅). 반환: 이번 이동에서 생긴 웨이브 사건 목록."""
    v6 = units_v6.v6_state(game)
    wave = v6 and v6.get('wave')
    if not wave:
        return []
    cfg = config(game)
    wave['clock'] += cfg['clockPerMove']
    if 'queue' in wave:
        return _tick_queue(game, wave)
    events = []
    rule = wave['reinforce']
    # 예약 증원(보스 단계 전환·summon 의도): 다음 이동 뒤 진입.
    for extra in list(wave['extra']):
        if wave['clock'] < extra['at']:
            continue
        if _cap_left(game) <= 0:
            wave['extra'].remove(extra)
            continue
        pos = extra['node'] if free_node(game, extra['node']) else choose_node(game)
        if pos is None:
            continue
        wave['extra'].remove(extra)
        events.append(_spawn_event(game, extra['enemy'], pos, extra=True))
    if rule and wave['next_at'] is not None and _cap_left(game) > 0:
        remaining = wave['next_at'] - wave['clock']
        if 0 < remaining <= cfg['warnAhead'] and not wave['warned']:
            if not free_node(game, wave['next_node']):
                wave['next_node'] = choose_node(game)
            wave['warned'] = True
            events.append(units_v6.emit(game, dict(type='wave_warning', node=wave['next_node'], enemy=rule['enemy'],
                                                   name=enemy_def(game, rule['enemy'])['name'], remaining=remaining)))
        elif remaining <= 0:
            pos = wave['next_node'] if free_node(game, wave['next_node']) else choose_node(game)
            if pos is not None:
                events.append(_spawn_event(game, rule['enemy'], pos))
                count = sum(1 for h in wave['history'] if h['enemy'] == rule['enemy'] and not h.get('extra'))
                if rule.get('every') and count < rule.get('max', 1):
                    wave.update(next_at=wave['clock'] + rule['every'], next_node=choose_node(game), warned=False)
                else:
                    wave.update(next_at=None, next_node=None)
    refresh_footprints(game)
    return events


def _spawn_event(game, enemy_id, pos, extra=False):
    wave = units_v6.v6_state(game)['wave']
    guard = spawn(game, enemy_id, pos)
    wave['spawned'] += 1
    wave['history'].append(dict(enemy=enemy_id, node=pos, clock=wave['clock'], guard_id=guard['id'], extra=extra))
    game.log(f"증원 {guard['name']} · {pos}")
    return units_v6.emit(game, dict(type='wave_spawn', node=pos, enemy=enemy_id, name=guard['name'], guard_id=guard['id']))


def schedule_extra(game, enemy_id, node=None, delay=1, slot_id='summon-1'):
    wave = units_v6.v6_state(game)['wave']
    if wave and 'queue' in wave:
        slot = wave['reserve'].get(slot_id)
        if not slot or slot['enemy'] != enemy_id:
            return None
        wave['reserve'].pop(slot_id)
        entry = dict(slot, node=None, warned_at=None, at=wave['clock'] + max(2, delay + 1))
        entry['node'] = next((n for n in slot['candidates'] if _vacant(game, wave, entry, n)), None)
        wave['queue'].append(entry)
        _sync_queue(wave)
        return entry
    if wave is None or _cap_left(game) - len(wave['extra']) <= 0:
        return None
    node = node or choose_node(game)
    entry = dict(enemy=enemy_id, node=node, at=wave['clock'] + delay)
    wave['extra'].append(entry)
    return entry


def wave_view(game):
    """화면용 예고: 다음 등장 노드와 남은 이동 턴(보드 테두리에 표시)."""
    v6 = units_v6.v6_state(game)
    wave = v6 and v6.get('wave')
    if not wave:
        return None
    if 'queue' in wave:
        upcoming = [dict(node=e['node'], enemy=e['enemy'], name=enemy_def(game, e['enemy'])['name'],
                         remaining=e['at'] - wave['clock'], warned=e['warned_at'] is not None)
                    for e in wave['queue']]
        return dict(clock=wave['clock'], upcoming=upcoming, next=upcoming[0] if upcoming else None,
                    spawned=wave['spawned'])
    upcoming = [dict(node=e['node'], enemy=e['enemy'], name=enemy_def(game, e['enemy'])['name'],
                     remaining=max(0, e['at'] - wave['clock'])) for e in wave['extra']]
    rule = wave['reinforce']
    if rule and wave['next_at'] is not None:
        upcoming.append(dict(node=wave['next_node'], enemy=rule['enemy'], name=enemy_def(game, rule['enemy'])['name'],
                             remaining=max(0, wave['next_at'] - wave['clock'])))
    upcoming.sort(key=lambda e: e['remaining'])
    return dict(clock=wave['clock'], upcoming=upcoming, next=upcoming[0] if upcoming else None,
                spawned=wave['spawned'])


def refresh_footprints(game):
    """길목 도깨비: 추적 경로의 다음 칸 n개를 발자국으로 예고한다."""
    for guard in game.state.get('guards', []):
        info = guard.get('v6')
        if not info:
            continue
        n = enemy_def(game, info['enemy']).get('footprints', 0)
        if not n or guard['hp'] <= 0:
            info['footprints'] = []
            continue
        _, path = game._scout_plan(guard)
        info['footprints'] = list(path[1:1 + n]) if path else []


# ── 전투 의도 ─────────────────────────────────────────────

def combat_intent(game, boss, turn):
    """v6 특성 적의 의도(엔진 _combat_intent 훅). 특성이 없으면 None(엔진 기본 규칙)."""
    info = boss.get('v6')
    if not info:
        return None
    pattern = info['pattern']
    kind = pattern[(turn - info.get('phase_turn0', 0)) % len(pattern)]
    if kind == 'summon' and procgen.match(game) and 'summon-1' not in game.state['v6']['wave']['reserve']:
        kind = 'attack'
    attack = game.stats(boss)['attack']
    intents = config(game)['intents']
    if kind == 'attack':
        value = attack
    elif kind == 'heavy':
        value = attack * game.rules['combatV3']['heavyX']
    elif kind in ('aoe', 'shield'):
        value = max(1, math.floor(attack * intents[kind].get('x', 1)))
    else:
        value = 0
    return dict(kind=kind, value=value, icon=intent_icon(game, kind), name=intents[kind]['name'], v6=True)


def downgrade_heavy(game, reason):
    """강공 차단: 다음 적 강공을 일반 공격으로 낮춘다."""
    combat = game.state['combat']
    intent = combat['intent']
    if intent.get('kind') != 'heavy':
        return False
    heavy_x = game.rules['combatV3']['heavyX']
    combat['intent'] = dict(intent, kind='attack', value=max(1, intent['value'] // heavy_x), cancelled=reason,
                            icon=intent_icon(game, 'attack'), name=config(game)['intents']['attack']['name'])
    combat['broken_event'] = units_v6.emit(game, dict(type='heavy_broken', reason=reason, boss_id=combat['boss_id']))
    return True


def player_action(game, kind, roll, boss, marked=False):
    """내 행동 뒤 적 의도 반응(기술 다음 순서): 방어는 북 표식을 지우고, 걸 공격은 탈문지기 강공을 끊는다."""
    info = boss.get('v6')
    if not info or roll is None:
        return []
    import loot_skills
    cv = loot_skills.combat_state(game)
    combat = game.state['combat']
    events = []
    if kind == 'defend' and cv['player_marks']:
        cv['cleansed'] += cv['player_marks']
        cv['player_marks'] = 0
        events.append(units_v6.emit(game, dict(type='mark_cleared', boss_id=boss['id'])))
        if info['requires_mark']:
            downgrade_heavy(game, 'defend')
    if (kind == 'attack' and roll['hand']['id'] == 'geol' and combat['intent'].get('kind') == 'heavy'
            and enemy_def(game, info['enemy']).get('geolBreaksHeavy')):
        downgrade_heavy(game, 'geol')
    rule = procgen.trait(game, 'maskReply')
    if (rule and marked and info['enemy'] == 'talmunjigi'
            and (kind == 'defend' or roll['hand']['id'] == 'geol')):
        if kind == 'defend' and combat['intent']['kind'] == 'heavy':
            downgrade_heavy(game, 'defend')
        uses = procgen.match(game)['uses'].setdefault(boss['id'], [])
        if combat['intent']['kind'] == 'attack' and info['phase'] not in uses and len(uses) < rule['uses']:
            uses.append(info['phase'])
            combat['player_block'] += rule['bonus']
            combat['broken_event'].update(trait_id='maskReply', delta=rule['bonus'], uses_left=rule['uses']-len(uses))
    return events


def prepare_enemy_intent(game, boss, intent):
    """적 차례 직전: 표식이 필요한 강공인데 표식이 없으면 일반 공격으로 낮춘다."""
    info = boss.get('v6')
    if not info or intent.get('kind') != 'heavy' or not info['requires_mark']:
        return intent
    import loot_skills
    if loot_skills.combat_state(game)['player_marks'] > 0:
        return intent
    heavy_x = game.rules['combatV3']['heavyX']
    return dict(intent, kind='attack', value=max(1, intent['value'] // heavy_x), cancelled='no_mark')


def enemy_action(game, group, boss, intent, result, mult):
    """엔진 기본(attack·heavy·그 밖은 방패)으로 처리하지 않는 v6 의도. 처리했으면 True."""
    import loot_skills
    s, combat = game.state, game.state['combat']
    cv = loot_skills.combat_state(game)
    kind = intent['kind']
    if kind == 'heavy':
        cv['player_marks'] = 0
        return False
    if kind == 'aoe':
        # 광역: 무리의 모든 말이 같은 피해를 받는다. 방어는 전체 피해에서 한 번 뺀다.
        before = sum(s['pieces'][i]['hp'] for i in group['ids'])
        alive = [i for i in group['ids'] if s['pieces'][i]['hp'] > 0]
        value = intent['value'] * mult * len(alive)
        taken = max(0, value - combat['player_block'])
        left = taken
        for index in alive:
            piece = s['pieces'][index]
            share = min(piece['hp'], math.ceil(taken / len(alive)), left)
            piece['hp'] -= share
            left -= share
        after = sum(s['pieces'][i]['hp'] for i in group['ids'])
        result.update(value=value, damage=before - after, taken=taken, blocked=min(value, combat['player_block']))
        combat['events'].append(dict(type='strike', side='enemy', damage=before - after, before=before, after=after,
                                     pos=boss['pos'], big=False, mult=mult, faces=result['faces'], aoe=True))
        return True
    if kind == 'shield':
        combat['enemy_block'] = intent['value']
        return True
    if kind == 'summon':
        rule = enemy_def(game, boss['v6']['enemy']).get('summons')
        entry = schedule_extra(game, rule) if rule else None
        result['summon'] = entry
        if entry and not procgen.match(game):
            units_v6.emit(game, dict(type='wave_warning', node=entry['node'], enemy=rule,
                                     name=enemy_def(game, rule)['name'], remaining=1, summoned_by=boss['id']))
        return True
    if kind == 'curse':
        cv['player_marks'] += 1
        result['mark'] = cv['player_marks']
        units_v6.emit(game, dict(type='mark', boss_id=boss['id'], marks=cv['player_marks']))
        return True
    if kind == 'rest':
        return True
    return False


# ── 갑옷·단계 전환 ────────────────────────────────────────

def apply_armor(game, boss, damage, roll, armor_break=0):
    """철갑: 공격마다 한 겹 파괴(삼연이면 한 겹 더). 갑옷이 남아 있으면 이번 피해에서 armorAbsorb만큼 막는다.
    반환: (갑옷 뒤 피해, 정보 dict 또는 None)."""
    info = boss.get('v6')
    if not info or info['armor'] <= 0:
        return damage, None
    cfg = enemy_def(game, info['enemy'])
    before = info['armor']
    info['armor'] = max(0, info['armor'] - armor_break)
    absorbed = 0
    if info['armor'] > 0 and damage > 0:
        absorbed = min(damage, cfg.get('armorAbsorb', 0))
        damage -= absorbed
        info['armor'] -= 1
        combo = game.combo_hand(roll['hand']['id'], roll['combo']['id'] if roll.get('combo') else None) if roll else None
        if combo and combo['id'] == 'triad':
            info['armor'] = max(0, info['armor'] - 1)
    out = dict(before=before, after=info['armor'], absorbed=absorbed, broken=before - info['armor'])
    units_v6.emit(game, dict(type='armor', boss_id=boss['id'], **out))
    return damage, out


def after_exchange(game, boss):
    """한 합이 끝난 뒤(엔진 _combat_next_turn 훅): 탈문지기 HP 절반 이하면 단 한 번 가면을 뒤집고 증원을 예고한다."""
    info = boss.get('v6')
    if not info or info['flipped'] or boss['hp'] <= 0:
        return None
    cfg = enemy_def(game, info['enemy'])
    if not cfg.get('phaseAt') or boss['hp'] > game.stats(boss)['maxHp'] * cfg['phaseAt']:
        return None
    combat = game.state['combat']
    info.update(flipped=True, phase=2, pattern=list(cfg['phase2Pattern']), phase_turn0=combat['turn'])
    info['requires_mark'] = 'curse' in info['pattern']
    combat['intent'] = combat_intent(game, boss, combat['turn'])
    if procgen.match(game):
        entry = schedule_extra(game, cfg['phase2Reinforce'], slot_id='phase-2')
        return units_v6.emit(game, dict(type='boss_phase', boss_id=boss['id'], phase=2,
                                        candidates=entry['candidates'][:2] if entry else [],
                                        node=entry and entry['node'], enemy=cfg['phase2Reinforce']))
    # 두 길 후보 중 한쪽에 증원 예고.
    first = choose_node(game)
    second = choose_node(game, exclude=(first,)) if first else None
    candidates = [n for n in (first, second) if n]
    chosen = candidates[int(units_v6.rng(game) * len(candidates))] if candidates else None
    entry = schedule_extra(game, cfg['phase2Reinforce'], chosen) if cfg.get('phase2Reinforce') and chosen else None
    return units_v6.emit(game, dict(type='boss_phase', boss_id=boss['id'], phase=2, candidates=candidates,
                                    node=entry and entry['node'], enemy=cfg.get('phase2Reinforce')))
