"""Astra 6.3. Pure three-round plans and detached HUD snapshots."""
from collections import deque
from copy import deepcopy
from hashlib import sha256
from itertools import combinations, product
import json
import unicodedata

from maps import build_board_from_toml, load_map, player_edges

RIDS = ('1-1', '1-2', '1-3')


def _digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return sha256(unicodedata.normalize('NFC', raw).encode()).digest()


class Stream:
    def __init__(self, key, rid, domain, attempt=0, obj=''):
        self.key = [*key, rid, domain, attempt, obj]
        self.counter = 0

    def index(self, n):
        if not n:
            raise ValueError('missing_ref')
        while True:
            x = int.from_bytes(_digest([*self.key, self.counter])[:8], 'big')
            self.counter += 1
            if x < (2**64 // n) * n:
                return x % n

    def pick(self, pool):
        return sorted(pool)[self.index(len(pool))]

    def shuffle(self, pool):
        out = sorted(pool)
        for i in range(len(out) - 1, 0, -1):
            j = self.index(i + 1)
            out[i], out[j] = out[j], out[i]
        return out

    def weighted(self, table):
        weights = {k: round(v * 10000) for k, v in table.items()}
        roll = self.index(sum(weights.values()))
        for k in sorted(weights):
            roll -= weights[k]
            if roll < 0:
                return k


def _canonical(value):
    # Basis points avoid platform-specific floating-point representations.
    if isinstance(value, float):
        return round(value * 10000)
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    return value


def _catalog(data, maps_dir):
    maps = {}
    for rid in RIDS:
        board = load_map(rid, maps_dir)
        if board['routes']['diagA'][0] != '5' or board['routes']['diagB'][0] != '10':
            raise ValueError('시드 매치에는 모서리에서 출발하는 6×6 윷판이 필요합니다.')
        maps[rid] = {k: board[k] for k in ('name', 'start', 'size', 'paths', 'routes', 'cells')}
    rows = data['run']['acts'][0]['rounds']
    if tuple(r['id'] for r in rows) != RIDS or any(r.get('extraBosses') for r in rows):
        raise ValueError('시드 매치 1막 구성 오류')
    cat = {k: data[k] for k in ('procgenV6', 'roundTraitsV6', 'guardians', 'skillsV6',
                                'unitsV6', 'lootTablesV6', 'wavesV6', 'specialTiles')}
    cat.update(maps=maps, rounds=rows, tosses=data['rules']['tossesPerRound'])
    guards = {g['id'] for g in data['guardians']}
    _require({'scout', 'finishKeeper', 'goblin', 'tiger', 'trailScout'} <= guards, 'missing_ref')
    refs = {s['id'] for s in data['skillsV6']['skills']} | {i['id'] for i in data['unitsV6']['items']}
    sources = data['lootTablesV6']['sources']
    for source in sources.values():
        for grade in source['rarityOdds']:
            pool = source['pool'].get(grade)
            _require(pool and set(pool) <= refs, 'missing_ref')
    for trait_row in data['roundTraitsV6']:
        for source, (grade, ref) in trait_row['requires'].items():
            _require(ref in sources.get(source, {}).get('pool', {}).get(grade, []), 'missing_ref')
    return cat


def board_for(row):
    return build_board_from_toml(dict(id=row['rid'], cell=deepcopy(row['cells']), **row['map']),
                                 source='procgen:' + row['rid'])


def _paths(edges, start, blocked=(), enemies=()):
    """0-1 BFS. With no enemies all edges cost one (ordinary BFS)."""
    paths, costs = {start: [start]}, {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for dest in edges[node]:
            cost = int(not enemies or dest in enemies)
            total = costs[node] + cost
            if dest in blocked or total >= costs.get(dest, float('inf')):
                continue
            costs[dest] = total
            paths[dest] = paths[node] + [dest]
            (queue.append if cost else queue.appendleft)(dest)
    return paths, costs


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate_board(board, role, cfg, vision=3):
    """Return route witnesses. 0 and J share a drawing position only."""
    edges = player_edges(board)
    edges['G'] = []
    nodes = set(edges) - set(board['obstacles']) - {'END'}
    rev = {n: [] for n in edges}
    for a, links in edges.items():
        for b in links:
            rev[b].append(a)
    paths, dist = _paths(edges, '0')
    _require(paths.keys() == nodes == _paths(rev, 'G')[0].keys(), 'disconnected')
    opening = list('012345')
    _require(paths['5'] == opening, 'fake_fork')
    enemies = {u['post'] for u in board['units']}
    tiles = {t['type']: t['pos'] for t in board['specials']}
    well = tiles.get('well')
    hazards = {t['pos'] for t in board['specials'] if t['type'] in ('tax', 'thorns')}
    _require(not (set(opening) & enemies) and well in nodes, 'dead_opening')
    _require(all(b not in edges[a] for a, b in combinations(sorted(enemies), 2)), 'spike')
    safe, fights = _paths(edges, '0', hazards, enemies)
    _require('G' in safe and dist['G'] <= cfg['maxDistance'][role-1], 'spike')
    result = dict(finish=paths['G'], safe=safe['G'], fights=fights['G'], fork=opening)
    if role == 1:
        _require(dist[well] in (2, 3) and not hazards and
                 all(dist[e] >= 7 and dist[e] > vision + 3 for e in enemies), 'dead_opening')
        result['well'] = paths[well]
    else:
        _require(well in _paths(edges, '5', enemies)[0], 'fake_fork')
        for name, first, reward, allowed in [('inner', 'a1', well, ('a1', 'a2')),
                                              ('outer', '6', tiles.get('thorns'), ('6', '7', '8'))]:
            _require(reward in allowed, 'fake_fork')
            prefix = _paths(edges, first, opening)[0].get(reward)
            _require(prefix, 'fake_fork')
            tail = _paths(edges, reward, opening + prefix[:-1])[0].get('J')
            _require(tail, 'fake_fork')
            result[name] = ['5'] + prefix[:-1] + tail
        result['well'] = result['inner'][:result['inner'].index(well) + 1]
    if role == 3:
        _require('G' not in _paths(edges, '0', {'19'})[0] and
                 any(u['post'] == '19' and u['id'] == 'finishKeeper' for u in board['units']), 'bypass')
        _require(fights['G'] <= cfg['maxSafeFights'], 'spike')
    return result


def _layers(board):
    pos = {n['id']: tuple(n['gridPos']) if 'gridPos' in n else n['id'] for n in board['nodes']}
    return [{pos[t['pos']] for t in board['specials']}, {pos[w] for w in board['obstacles']},
            {pos[t['pos']] for t in board['specials'] if t['type'] in ('well', 'thorns')},
            {pos[u['post']] for u in board['units']}]


def _compatible(prev, row, cfg):
    for other in prev:
        scores = [len(a & b) / len(a | b) if a or b else 1
                  for a, b in zip(other['_layers'], row['_layers'])]
        n, d = cfg['maxLayerSimilarity']
        mean, den = cfg['maxMeanSimilarity']
        _require(max(scores) * d <= n and sum(scores) * den <= mean * len(scores), 'overlap')
    if prev:
        lo, hi = cfg['pressureStep']
        _require(lo <= row['pressure'] - prev[-1]['pressure'] <= hi and
                 row['distance'] - prev[-1]['distance'] <= cfg['maxDistanceStep'], 'spike')


# Fixed set from §4.5. Same builder and validation as sampled candidates.
FALLBACK = [
    ('splitBeat', [], ['2', '9'], ['8'], ['12']),
    ('forkStride', ['12'], ['a1', '7', '16'], ['14', '10'], ['6']),
    ('maskReply', ['b3', 'b4'], ['a2', '8', '4', '17'], ['11', 'C', '19'], ['13', '16', '6']),
]


def _layout(key, role, attempt):
    if attempt < 0:
        return FALLBACK[role-1][1:4]
    rid = RIDS[role-1]
    used = set()

    def pick(domain, choices, obj):
        node = Stream(key, rid, domain, attempt, obj).pick(set(map(str, choices)) - used)
        used.add(node)
        return node

    walls = [pick('walls', range(11, 15), 'wall')] if role == 2 else (['b3', 'b4'] if role == 3 else [])
    guards = [pick('guards', [10, 15], 'tiger')] if role == 2 else (['C', '19'] if role == 3 else [])
    special = [pick('drop_pos', [2, 3] if role == 1 else ['a1', 'a2'], 'well')]
    if role > 1:
        special.append(pick('drop_pos', range(6, 9), 'thorns'))
    ranges = [[range(6, 16)], [range(14, 19)], [range(3, 5), range(15, 19)]]
    for i, choices in enumerate(ranges[role-1]):
        special.append(pick('specials', choices, str(i)))
    scout = pick('guards', [range(7, 16), range(8, 17), range(9, 15)][role-1], 'scout')
    return walls, special, [scout] + guards


def _candidate(cat, key, role, trait, attempt):
    cfg, rid = cat['procgenV6'], RIDS[role-1]
    spec = {k: cat['maps'][rid][k] for k in ('name', 'size', 'paths', 'start')}
    skeleton = build_board_from_toml(spec)
    pos = {n['id']: n.get('gridPos', n['id']) for n in skeleton['nodes']}
    walls, special, guards = _layout(key, role, attempt)
    types = ['well', 'fortune'] if role == 1 else ['well', 'thorns', 'fortune', 'fortune']
    kinds = ['scout', 'tiger'] if role == 2 else ['scout', 'goblin', 'finishKeeper']
    cells = [dict(kind='wall', pos=pos[w]) for w in walls]
    cells.extend(dict(kind='special', special=t, pos=pos[n]) for n, t in zip(special, types))
    cells.extend(dict(kind='gatekeeper' if g == 'finishKeeper' else 'boss' if g in ('goblin', 'tiger')
                      else 'enemy', enemy=g, pos=pos[n]) for n, g in zip(guards, kinds))
    row = dict(rid=rid, role=role, trait_id=trait['id'], map=spec, cells=cells, attempt=attempt)
    board = board_for(row)
    defs = {g['id']: g for g in cat['guardians']}
    _require(all(u['id'] in defs for u in board['units']), 'missing_ref')
    witness = validate_board(board, role, cfg, defs['scout']['visionRange'])
    distance = len(witness['finish']) - 1
    pressure = (len(guards) + sum(u['id'] != 'scout' for u in board['units']) + len(walls)
                + sum(t['type'] in ('thorns', 'tax') for t in board['specials'])
                + cfg['waveCaps'][role-1] + trait['pressure'])
    low, high = cfg['pressure'][role-1]
    _require(low <= pressure <= high and distance <= cat['rounds'][role-1].get('turnLimit', cat['tosses']) + 1, 'spike')
    row.update(route_witness=witness, distance=distance, pressure=pressure, _layers=_layers(board))
    return row


def make_drop(data, key, rid, attempt, index, pos, source, fixed=None, enemy=None):
    cfg = data['lootTablesV6']
    table = cfg['sources'][source]
    def stream(domain):
        return Stream(key, rid, 'enemy_loot' if enemy else domain, attempt,
                      [enemy, domain] if enemy else pos)

    grade = fixed[0] if fixed else stream('loot_grade').weighted(table['rarityOdds'])
    pool = table['pool'][grade]
    ref = fixed[1] if fixed and fixed[1] else stream('loot_ref').pick(pool)
    skills = {s['id']: s for s in data['skillsV6']['skills']}
    items = {s['id']: s for s in data['unitsV6']['items']}
    _require(ref in pool and (ref in skills or ref in items), 'missing_ref')
    kind = 'skill' if ref in skills else 'item'
    attr = None
    rng = stream('loot_attr')
    if attempt >= 0 and kind == 'skill' and rng.index(10000) < round(cfg['attrChance'][grade] * 10000):
        attr = rng.pick([a['id'] for a in data['skillsV6']['attributes']])
    return dict(id=f'drop-{index}', pos=pos, source=source, rarity=grade, kind=kind, ref=ref,
                name=(skills.get(ref) or items[ref])['name'], attr=attr, revealed=False, consumed=False,
                icon=cfg['icons'][grade], beam=cfg['icons']['legendaryBeam'] if grade == 'legendary' else None)


def _finalize(cat, key, rows, traits):
    result, first = [], set()
    for candidate in rows:
        row = {k: v for k, v in candidate.items() if k != '_layers'}
        board = board_for(row)
        role, rid, attempt = row['role'], row['rid'], row['attempt']
        trait = traits[row['trait_id']]
        drops = []
        for tile in board['specials']:
            source = tile['type']
            if source not in ('well', 'thorns'):
                continue
            fixed = trait['requires'].get(source)
            if attempt < 0:
                fixed = ('common', 'cleansing_bell' if source == 'well' else 'thorn_strike')
            drops.append(make_drop(cat, key, rid, attempt, len(drops), tile['pos'], source, fixed))
        _require(drops and drops[0]['kind'] == 'skill', 'dead_opening')
        rule = cat['wavesV6']['rounds'][rid]['reinforce']
        slots = []
        if rule:
            times = trait['params'].get('at', [rule['firstAt'] + i * rule['every'] for i in range(rule['max'])])
            slots.extend(dict(id=f'regular-{i}', at=t, enemy=rule['enemy']) for i, t in enumerate(times, 1))
        if role != 2:
            slots.append(dict(id='phase-2' if role == 3 else 'summon-1', at=None, enemy='alleyDokkaebi'))
        _require(len(slots) == cat['procgenV6']['waveCaps'][role-1], 'spike')
        busy = {u['post'] for u in board['units']} | {d['pos'] for d in drops}
        pool = [str(i) for i in range(1, 20) if str(i) not in board['obstacles']]
        reserved = set()
        for i, slot in enumerate(slots):
            _require(slot['enemy'] in cat['wavesV6']['enemies'], 'missing_ref')
            excluded = busy | reserved
            if slot['at'] is not None:
                excluded |= first
            if attempt < 0:
                order = pool[:]
                head = FALLBACK[role-1][4][i]
            else:
                order = Stream(key, rid, 'wave', attempt, slot['id']).shuffle(pool)
                head = next((p for p in order if p not in excluded), None)
            _require(head in order and head not in excluded, 'overlap')
            reserved.add(head)
            if slot['at'] is not None:
                first.add(head)
            slot['candidates'] = [head] + [p for p in order if p != head]
        row.update(drops=drops, wave_slots=slots)
        result.append(row)
    return result


def generate_match(match_seed, act_index=0, catalog=None, *, maps_dir=None):
    """catalog is game-data.json as a dict. No runtime state or RNG is consulted."""
    if type(match_seed) is not int or type(act_index) is not int or act_index < 0:
        raise ValueError('정수 시드와 0 이상 회차가 필요합니다.')
    if catalog is None:
        from engine import load_data
        catalog = load_data()
    cat = _catalog(catalog, maps_dir)
    cfg = cat['procgenV6']
    traits = {t['id']: t for t in cat['roundTraitsV6']}
    key = [cfg['version'], _digest(_canonical(cat)).hex(), match_seed & 0xffffffff, act_index]
    allowed = [[t for t in traits if role in traits[t]['roles']] for role in (1, 2, 3)]
    combos = Stream(key, 'arc', 'traits').shuffle(c for c in product(*allowed) if len(set(c)) == 3)
    rejected = {}
    cache = {}

    def find(ids, prev, attempts):
        if len(prev) == 3:
            return _finalize(cat, key, prev, traits)
        role = len(prev) + 1
        tid = ids[role-1]
        for attempt in attempts:
            token = (role, tid, attempt)
            try:
                if token not in cache:
                    try:
                        cache[token] = _candidate(cat, key, role, traits[tid], attempt)
                    except ValueError as exc:
                        cache[token] = str(exc)
                row = cache[token]
                if isinstance(row, str):
                    raise ValueError(row)
                _compatible(prev, row, cfg)
                success = find(ids, prev + [row], attempts)
                if success:
                    return success
            except ValueError as exc:
                reason = str(exc)
                rejected.setdefault(reason, dict(role=role, attempt=attempt, trait_id=tid, count=0))['count'] += 1
        return None

    rounds = None
    for ids in combos[:cfg['maxCombinations']]:
        rounds = find(ids, [], range(cfg['maxAttempts']))
        if rounds:
            break
    fallback = rounds is None
    if fallback:
        ids = [row[0] for row in FALLBACK]
        _require(all(t in pool for t, pool in zip(ids, allowed)), 'missing_ref')
        rounds = find(ids, [], [-1])
        _require(rounds, f'기본 배치 검증 실패 {rejected}')
    plan = dict(version=key[0], catalog_hash=key[1], match_seed=key[2], act_index=key[3], rounds=rounds)
    plan.update(plan_hash=_digest(plan).hex(), fallback=fallback, rejected=rejected)
    return plan


def match(game):
    return (game.state.get('v6') or {}).get('match') if game.v6 else None


def prepare(game, act_index):
    """상태를 바꾸지 않고 계획과 판 지도를 만든다. 실패하면 ValueError(호출자는 기존 상태를 그대로 둔다)."""
    plan = generate_match(game.state['seed'], act_index, game.data, maps_dir=game._maps_dir)
    maps = {(plan['plan_hash'], row['rid']): board_for(row) for row in plan['rounds']}
    return plan, maps


def install(game, prepared=None):
    s = game.state
    plan, maps = prepared or prepare(game, s['demo_cycle'])
    game._match_maps = maps
    s['v6'].update(match=dict(plan=plan, act_index=plan['act_index'], active=None, uses={}),
                   wave=None, drops=[], bet=None)


def active_round(game):
    m = match(game)
    if m and m['active'] is not None:
        return m['plan']['rounds'][m['active']]


def trait(game, tid):
    row = active_round(game)
    if row and row['trait_id'] == tid:
        return next(t['params'] for t in game.data['roundTraitsV6'] if t['id'] == tid)


def runtime_key(game):
    p = match(game)['plan']
    return [p['version'], p['catalog_hash'], p['match_seed'], p['act_index']]


def _pair(game):
    skills = {s['id']: s for s in game.data['skillsV6']['skills']}
    for u in game.state['v6']['units']:
        if not u.get('learned'):
            continue
        for a in skills[u['signature']]['triggers']:
            for b in skills[u['learned']['skill']]['triggers']:
                if a['action'] != b['action']:
                    continue
                for h in game.hands:
                    if a['hand'] in (h, 'any') and b['hand'] in (h, 'any'):
                        return dict(uid=u['uid'], action=a['action'], hand=h)


def player_power_index(game):
    """플레이어 성장도(유닛 성급/숙련/증강, 덱 강화, 유물, 직전 점수 비율, HP 비율)로 적응형 난이도 계수를 계산한다."""
    s = game.state
    bal = (game.data.get('balanceV6') or {})
    adm = bal.get('adaptive') or {'minScale': 0.88, 'maxScale': 1.25, 'strongThreshold': 1.12, 'weakThreshold': 0.92}
    score = 1.0
    v6 = s.get('v6') or {}
    units = v6.get('units') or ()
    if units:
        growth = sum((u.get('star', 1) - 1) * 0.14 + sum((u.get('mastery') or {}).values()) * 0.05
                     + (0.08 if u.get('augment') else 0.0) + (0.06 if u.get('learned') else 0.0)
                     + (0.08 if u.get('promoted_from') else 0.0) for u in units)
        score += min(0.32, growth)
    deck = s.get('deck') or ()
    if deck:
        avg_lv = sum((game.item(uid).get('level', 1) - 1) for uid in deck) / len(deck)
        score += min(0.14, avg_lv * 0.07)
    score += min(0.12, len(s.get('relics') or ()) * 0.04)
    pieces = s.get('pieces') or ()
    if pieces:
        hp_ratio = sum(max(0, p['hp']) for p in pieces) / max(1, sum(game.stats(p)['maxHp'] for p in pieces))
        if hp_ratio < 0.55:
            score -= (0.55 - hp_ratio) * 0.35
    if s.get('completed_rounds') and s.get('total', 0) > 0:
        expected = sum(r['target'] for i, r in enumerate(game.rounds) if i in s['completed_rounds'])
        if expected > 0:
            ratio = s['total'] / expected
            score += max(-0.12, min(0.18, (ratio - 1.0) * 0.12))
    idx = round(max(adm['minScale'], min(adm['maxScale'], score)), 2)
    if idx >= adm['strongThreshold']:
        label = '강세 · 도전 보상↑'
    elif idx <= adm['weakThreshold']:
        label = '지원 · 회복/안전↑'
    else:
        label = '균형'
    return idx, label


def scale_guard_v6(game, guard, enemy_id=None):
    """적별 프로필 + 아군 말 능력치 + 플레이어 상황 + 라운드/리스크 선택에 따라 v6 적 능력치를 적응형으로 산출한다."""
    if not getattr(game, 'v6', False):
        return guard
    bal = game.data.get('balanceV6') or {}
    cfg = bal.get('enemyAdaptive') or {}
    if '_v6_base_hf' not in guard:
        guard['_v6_base_hf'] = guard['healthFactor']
        guard['_v6_base_af'] = guard['attackFactor']
    s = game.state
    rid = game.row['id']
    round_hp = bal.get('enemyHpMult', {}).get(rid, 1.0)
    round_atk = bal.get('enemyAttackMult', {}).get(rid, 1.0)
    base_piece = cfg.get('baselinePiece') or {'hp': 75, 'attack': 33}
    living = [p for p in (s.get('pieces') or ()) if not p.get('dead') and p.get('hp', 1) > 0]
    roster = living or list(s.get('pieces') or ()) or list(s.get('templates') or ())
    if roster:
        st_list = [game.stats(p) if 'weight' in p else
                   dict(maxHp=p.get('baseHealth', base_piece['hp']), attack=p.get('baseAttack', base_piece['attack']))
                   for p in roster]
        avg_hp = sum(x['maxHp'] for x in st_list) / len(st_list)
        avg_atk = sum(x['attack'] for x in st_list) / len(st_list)
        max_atk = max(x['attack'] for x in st_list)
        eff_atk = 0.6 * max_atk + 0.4 * avg_atk
        cur_hp_ratio = (sum(max(0, p.get('hp', x['maxHp'])) for p, x in zip(roster, st_list))
                        / max(1.0, sum(x['maxHp'] for x in st_list)))
    else:
        avg_hp, eff_atk, cur_hp_ratio = float(base_piece['hp']), float(base_piece['attack']), 1.0
    unit_hp_ratio = max(0.7, min(2.2, avg_hp / max(1.0, float(base_piece['hp']))))
    unit_atk_ratio = max(0.7, min(2.4, eff_atk / max(1.0, float(base_piece['attack']))))
    power_idx, _ = player_power_index(game)
    hp_mercy = 1.0 - max(0.0, 0.65 - cur_hp_ratio) * 0.35
    cond = game.round_condition(s['round']) if hasattr(game, 'round_condition') else None
    cond_id = cond['id'] if cond else 'standard'
    cond_row = (cfg.get('roundCondition') or {}).get(cond_id) or {'hpX': 1.0, 'atkX': 1.0}
    risk = s.get('risk') or {}
    risk_id = risk.get('id', 'standard')
    risk_row = (cfg.get('riskChoice') or {}).get(risk_id) or {'hpX': 1.0, 'atkX': 1.0}
    key = enemy_id or (guard.get('v6') or {}).get('enemy') or guard.get('kind', 'scout')
    prof = (cfg.get('profiles') or {}).get(key) or dict(
        role='default', hpX=1.0, atkX=1.0, hpAtkTrack=0.4, atkHpTrack=0.3, maxAtkHpRatio=0.44)
    clamp = cfg.get('clamp') or {'hpMin': 0.82, 'hpMax': 1.85, 'atkMin': 0.8, 'atkMax': 1.55}
    unit_hp_adapt = 1.0 + (unit_atk_ratio - 1.0) * prof['hpAtkTrack']
    unit_atk_adapt = 1.0 + (unit_hp_ratio - 1.0) * prof['atkHpTrack']
    sit_hp_adapt = 1.0 + (power_idx - 1.0) * 0.65
    sit_atk_adapt = (1.0 + (power_idx - 1.0) * 0.45) * hp_mercy
    adapt_hp = max(clamp['hpMin'], min(clamp['hpMax'],
                                       prof['hpX'] * unit_hp_adapt * sit_hp_adapt * cond_row['hpX'] * risk_row['hpX']))
    adapt_atk = max(clamp['atkMin'], min(clamp['atkMax'],
                                         prof['atkX'] * unit_atk_adapt * sit_atk_adapt * cond_row['atkX'] * risk_row['atkX']))
    cycle_x = 1.0 + 0.12 * max(0, int(s.get('demo_cycle', 0) or 0))
    guard['healthFactor'] = guard['_v6_base_hf'] * round_hp * adapt_hp * cycle_x
    guard['attackFactor'] = guard['_v6_base_af'] * round_atk * adapt_atk * cycle_x
    # 단일 일반 타격이 건강한 아군 말을 즉사시키지 않게 공정 상한을 둔다.
    atk_now = game.stats(guard)['attack']
    atk_cap = max(10, int(avg_hp * prof.get('maxAtkHpRatio', 0.45)))
    if atk_now > atk_cap:
        guard['attackFactor'] *= atk_cap / atk_now
    guard['hp'] = game.stats(guard)['maxHp']
    info = guard.get('v6')
    if info and info.get('enemy') == 'ironJangseung' and prof.get('bonusArmorAt'):
        base_armor = info.get('base_armor', info.get('armor_max', 2))
        info['base_armor'] = base_armor
        bonus = 1 if adapt_hp >= prof['bonusArmorAt'] else 0
        new_armor = min(4, base_armor + bonus)
        info['armor'] = new_armor
        info['armor_max'] = new_armor
    guard['v6_adaptive'] = dict(profile=key, role=prof.get('role', 'default'),
                                hp_x=round(adapt_hp, 2), atk_x=round(adapt_atk, 2),
                                power=power_idx, cond=cond_id, risk=risk_id)
    return guard


def match_view(game):
    """Only public fields. The returned snapshot can be discarded or modified freely."""
    m = match(game)
    if not m:
        return None
    s, plan = game.state, m['plan']
    traits = {t['id']: t for t in game.data['roundTraitsV6']}
    current = m['active'] if m['active'] is not None else next(
        (i for i in range(3) if i not in s['completed_rounds']), None)
    rows = []
    tiles = {t['id']: t for t in game.data['specialTiles']}
    for i, r in enumerate(plan['rounds']):
        t = traits[r['trait_id']]
        drops = [{k: d[k] for k in ('pos', 'source', 'name', 'ref', 'rarity')} for d in r['drops']]
        for d in drops:
            d['damage'] = tiles[d['source']].get('damage', 0)
            d['heal'] = tiles[d['source']].get('heal', 0)
        uses = t['params'].get('uses')
        if i == m['active'] and uses is not None:
            if t['id'] == 'pairedRhythm':
                uses -= ((s.get('combat') or {}).get('v6') or {}).get('pairs', 0)
            elif t['id'] == 'maskReply':
                uses -= sum(len(phases) for phases in m['uses'].values())
            else:
                uses -= m['uses'].get(t['id'], 0)
        if t['id'] == 'marketPass' and i in s['completed_rounds']:
            uses = int(s['v6']['summon'].get('discount') is not None)
        rows.append(dict(rid=r['rid'], role=i+1, trait_id=t['id'], name=t['name'], badge=t['badge'],
                         effect=t['effect'], uses_left=uses, current=i == current, done=i in s['completed_rounds'],
                         locked=i != current and i not in s['completed_rounds'], drops=drops,
                         routes=deepcopy(r['route_witness']), pressure=r['pressure'],
                         pair=_pair(game) if t['id'] == 'pairedRhythm' else None))
    hint = None
    if m['active'] == 0 and s['turn'] == 1 and s.get('last_roll') == 'do' and s['phase'] in ('DRAW', 'REVEAL', 'SELECT'):
        group = game.active()
        if group and group['pos'] == '1':
            hint = rows[0]['routes']['well'][1:]
    power_idx, adaptive_label = player_power_index(game)
    return dict(opening_hint=hint, match_seed=plan['match_seed'], seed_hex=f"{plan['match_seed']:08X}",
                act_index=plan['act_index'], plan_hash=plan['plan_hash'], rounds=rows,
                current_rid=RIDS[current] if current is not None else None,
                power_index=power_idx, adaptive_label=adaptive_label)


def check_opening(game):
    """Inspect the exact next draw without consuming the deck or a random number."""
    import units_v6
    s = game.state
    target = active_round(game)['drops'][0]['pos']
    hits = units_v6.hands_reaching(game, game.active(), target)
    hand = [uid for uid in s['draw'][:-game.rules['handSize']-1:-1] if not game.is_sealed(uid)]
    for items in combinations(hand, game.rules['sticksPerToss']):
        if any(game.hand_for(items, faces)['id'] in hits for faces, _ in game._face_branches(items)):
            return
    raise ValueError('첫 손패로 샘에 닿을 수 없습니다. 기본 덱을 선택하세요.')
