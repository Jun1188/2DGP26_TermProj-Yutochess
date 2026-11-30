"""Pure Python rules. Importing this module does not open pico2d or SDL."""
from __future__ import annotations
from copy import deepcopy
from collections import deque
from pathlib import Path
import json
import math
from itertools import product
from master_search import choose as search_master

ROOT = Path(__file__).resolve().parent

SHARED = ROOT.parent / 'docs' / 'detailed-design'

def load_data(path=None):
    from editor_data import validate_data
    data = json.loads(Path(path or SHARED / 'game-data.json').read_text(encoding='utf-8-sig'))
    validate_data(data)
    return data

class Game:
    def __init__(self, data=None, seed=20261109):
        self.data = data if data is not None else load_data()
        self.rules, self.config = self.data['rules'], self.data['boxing']
        self.round_selection = self.data['run'].get('roundSelection')
        self.move_range = self.config.get('moveRange', dict(default=5, max=8))
        self.rounds = [dict(r, act=a['act']) for a in self.data['run']['acts'] for r in a['rounds']]
        self.sticks = {x['id']: x for x in self.data['sticks']}
        self.hands = {x['id']: x for x in self.data['hands']}
        self.traits = {x['id']: x for x in self.data['deckTraits']}
        self.piece_traits = {x['id']: x for x in self.data['pieceTraits']}
        self.reset(seed)

    def reset(self, seed):
        self.state = dict(seed=seed & 0xffffffff, rng=seed & 0xffffffff, revision=0,
            round=0, phase='DRAW', turn=0, score=0, total=0, coins=0, pieces=[], groups=[], guards=[],
            collection=[], deck=[], hand=[], draw=[], selected=[], pending=None, last_roll=None, roll_detail=None,
            feedback=[], enemies=[], events=[], log=[], master=None, deck_traits=[], charms=[],
            templates=[], reward=None, shop=[], rerolls=0, active=0, serial=0, last_draw=[],
            select_rounds=False, completed_rounds=[], round_conditions={}, round_refill_bought=False,
            round_rerolls=self.round_selection['initialRerolls'] if self.round_selection else 0)

    @property
    def row(self):
        index = self.state['round']
        base = self.rounds[index]
        condition = self.round_condition(index)
        if not condition or condition is self.round_selection['conditions'][0]:
            return base
        return dict(base, target=math.floor(base['target'] * condition['targetX'] + .5),
                    baseReward=math.floor(base['baseReward'] * condition['rewardX'] + .5))

    def round_condition(self, index):
        if self.round_selection:
            return self.round_selection['conditions'][self.state['round_conditions'].get(index, 0)]

    @property
    def board(self):
        if self.is_grid:
            return self.data['gridBoard']
        return self.data['bigBoard' if self.row['type'] == 'boss' else 'board']

    @property
    def is_grid(self): return 'gridBoard' in self.data and 'obstacles' in self.row

    @property
    def loss_nodes(self): return self.row.get('lossNodes', self.data['normalTiles']['lossNodes'])

    def move_limit(self, piece): return piece.get('moveLimit', self.move_range['default'])

    def random(self):
        s = self.state
        s['rng'] = (s['rng'] * 1664525 + 1013904223) & 0xffffffff
        return s['rng'] / 4294967296

    def shuffle(self, values):
        values = list(values)
        for i in range(len(values) - 1, 0, -1):
            j = int(self.random() * (i + 1))
            values[i], values[j] = values[j], values[i]
        return values

    def touch(self): self.state['revision'] += 1
    def log(self, message): self.state['log'].append(message)
    def change(self, source, delta, label='', metric='live'): self.state['feedback'].append(dict(source=source, delta=delta, label=label, metric=metric))
    def sum_trait(self, key): return sum(self.traits[t['id']].get(key, 0) * t['level'] for t in self.state['deck_traits'])

    def plan_now(self):
        m = self.state['master']
        return m['plans'][m['index']] if m else dict(tiles=[], roundTraitId='calm')

    def field(self): return next(t for t in self.data['roundTraits'] if t['id'] == self.plan_now()['roundTraitId'])
    def factor(self, p, key): return math.prod(self.piece_traits[t].get(key, 1) for t in p['traits'])

    def stats(self, p):
        hp = (p['baseHealth'] + p['weight'] * p['healthCoeff']) * p.get('healthScale', 1) * p['healthFactor'] * self.factor(p, 'healthX')
        atk = (p['baseAttack'] + p['weight'] * p['attackCoeff']) * p.get('attackScale', 1) * p['attackFactor'] * self.factor(p, 'attackX') * self.field()['attackX']
        return dict(maxHp=max(1, math.floor(hp)), attack=max(1, math.floor(atk)))

    def grow(self, p, amount, old_max=None):
        old_max = self.stats(p)['maxHp'] if old_max is None else old_max
        p['weight'] = min(self.config['maxWeight'], max(0, p['weight'] + math.floor(amount)))
        p['hp'] = 0 if p['hp'] <= 0 else min(self.stats(p)['maxHp'], max(0, p['hp'] + self.stats(p)['maxHp'] - old_max))

    def edit_unit(self, unit, **changes):
        allowed = {'weight', 'baseHealth', 'baseAttack', 'healthScale', 'attackScale', 'visionRange'}
        if not changes.keys() <= allowed or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in changes.values()):
            raise ValueError('유효한 수치만 편집할 수 있습니다.')
        for key, value in changes.items():
            low, high = (0, 30) if key == 'visionRange' else (.1, 10) if key.endswith('Scale') else (0, self.config['maxWeight'])
            if not low <= value <= high or (key == 'visionRange' and value != int(value)): raise ValueError('수치 범위를 확인하세요.')
        old = self.stats(unit)['maxHp']; unit.update(changes); self.grow(unit, 0, old)
        if 'dead' in unit: self.cleanup()
        self.touch()

    def living(self): return [g for g in self.state['groups'] if g['ids'] and g['pos'] != 'END']
    def active(self):
        groups = self.living()
        default = min(groups, key=lambda g: (-self.weight(g), g['id']), default=None)
        return next((g for g in groups if g['id'] == self.state['active']), default)
    def weight(self, group): return sum(self.state['pieces'][i]['weight'] for i in group['ids'])
    def carrier(self, group): return min(group['ids'], key=lambda i: (-self.state['pieces'][i]['weight'], i))
    @staticmethod
    def name(group): return '+'.join('ABCD'[i] for i in group['ids'])
    def physical(self, pos):
        return next((n.get('aliasOf', pos) for n in self.board['nodes'] if n['id'] == pos), pos)
    def same(self, a, b): return a is not None and b is not None and self.physical(a) == self.physical(b)
    def item(self, uid): return next(i for i in self.state['collection'] if i['uid'] == uid)

    def add_item(self, kind):
        self.state['serial'] += 1
        uid = self.state['serial']; self.state['collection'].append(dict(uid=uid, type=kind, level=0))
        return uid

    def start(self, seed=None, round_index=0, risk='standard', starter='woodcutter', practice=False, prepare=False, select_rounds=False):
        self.reset(self.state['seed'] if seed is None else seed)
        s, c = self.state, self.config; s['round'] = round_index; s['practice'] = practice
        deck = next(d for d in self.data['starterDecks'] if d['id'] == starter)
        s['coins'], s['capacity'] = deck['coins'], self.rules['startingDeckMax']
        s['deck_traits'] = [dict(id=deck['trait'], level=1)]
        for kind, count in deck['sticks'].items():
            for _ in range(count): s['deck'].append(self.add_item(kind))
        s['templates'] = [dict(id=i, level=0, baseWeight=c['pieceBaseWeight'], baseHealth=c['pieceBaseHealth'], baseAttack=c['pieceBaseAttack'], healthCoeff=c['pieceHealthWeightCoeff'], attackCoeff=c['pieceAttackWeightCoeff'], healthScale=1, attackScale=1, moveSpeed=c['pieceMoveSpeed'], moveLimit=self.move_range['default'], traits=[]) for i in range(4)]
        s['select_rounds'] = bool(select_rounds and prepare and self.round_selection)
        s.update(phase='ROUND' if s['select_rounds'] else 'TRAIT', target=self.row['target'])
        if not s['select_rounds']:
            self.offer_risks()
        if not prepare and self.set_risk(risk):
            self.start_round()

    def round_cards(self):
        s = self.state
        contenders = [(i, row) for i, row in enumerate(self.rounds) if row['act'] == self.row['act']]
        completed = s['completed_rounds']
        open_boss = all(i in completed for i, row in contenders if row['type'] != 'boss')
        cards = []
        for i, row in contenders:
            condition = self.round_condition(i)
            done = i in completed
            unlock = ''
            if row['id'] != '1-1' and 0 not in completed:
                unlock = '1-1 완료 후 열림'
            elif row['type'] == 'boss' and not open_boss:
                unlock = '일반·정예 완료 후 열림'
            cards.append(dict(index=i, id=row['id'], type=row['type'], condition=condition['name'],
                              target=math.floor(row['target'] * condition['targetX'] + .5),
                              reward=math.floor(row['baseReward'] * condition['rewardX'] + .5),
                              done=done, unlock=unlock, available=not done and not unlock))
        return cards

    def choose_round(self, index):
        s = self.state
        if s['phase'] != 'ROUND' or not any(c['index'] == index and c['available'] for c in self.round_cards()):
            return False
        s.update(round=index, phase='TRAIT', risk=None)
        s['target'] = self.row['target']
        self.offer_risks()
        self.touch()
        return True

    def reroll_round(self, index):
        s = self.state
        if (s['phase'] != 'ROUND' or s['round_rerolls'] <= 0
                or not any(c['index'] == index and not c['done'] for c in self.round_cards())):
            return False
        current = s['round_conditions'].get(index, 0)
        count = len(self.round_selection['conditions'])
        s['round_conditions'][index] = (current + 1 + int(self.random() * (count - 1))) % count
        s['round_rerolls'] -= 1
        self.touch()
        return True

    def round_refill_cost(self):
        return self.price(self.round_selection['refillCost']) if self.round_selection else None

    def buy_round_refill(self):
        s = self.state
        cost = self.round_refill_cost()
        if s['phase'] != 'SHOP' or not s['select_rounds'] or s['round_refill_bought'] or s['coins'] < cost:
            return False
        s['coins'] -= cost
        s['round_rerolls'] += 1
        s['round_refill_bought'] = True
        self.log(f'라운드 초기화권 +1 · {cost}냥')
        self.touch()
        return True

    def offer_risks(self):
        allowed = ('standard', 'safe', 'rush') if self.state['round'] == 0 else (
            'standard', 'safe', 'shortcut', 'rush', 'fall', 'hunt', 'piggyback', 'feast', 'tightHand', 'allOrNothing')
        pool = [r for r in self.data['riskChoices'] if r['id'] in allowed]
        offers = self.shuffle(pool)[:3]
        if all(r['risk'] for r in offers):
            offers[0] = next(r for r in pool if r['id'] == 'standard')
        self.state['risk_offers'] = [r['id'] for r in offers]

    def set_risk(self, key):
        if self.state['phase'] != 'TRAIT':
            return False
        risk = next((entry for entry in self.data['riskChoices'] if entry['id'] == key), None)
        if risk is None:
            raise ValueError(f'리스크를 찾을 수 없습니다: {key}')
        self.state['risk'] = deepcopy(risk)
        self.state['target'] = math.floor(self.row['target'] * risk['targetX'] + .5)
        self.state['phase'] = 'PREP'
        self.touch()
        return True

    def start_round(self):
        s, c = self.state, self.config
        if s['phase'] != 'PREP':
            return False
        if not self.rules['minDeckSize'] <= len(s['deck']) <= s['capacity']: raise ValueError('출전 덱 개수를 확인하세요.')
        delta = sum(self.traits[t['id']].get('tossDelta', 0) for t in s['deck_traits'])
        s.update(phase='DRAW', turn=0, score=0, pending=None, selected=[], hand=[], active=0,
            rolled=[], roll_faces=[], used=[], low_score_warned=False,
            feedback=[], enemies=[], events=[], last_draw=[], last_roll=None, roll_detail=None, reward=None,
            tosses=max(1, self.row.get('turnLimit', self.rules['tossesPerRound']) + delta + ('lucky' in s['charms']) - (3 if s['risk']['id'] == 'lastStand' else 0)),
            swaps=0 if s['risk']['id'] == 'lastStand' else self.rules['swapsPerRound'], master=None)
        s['draw'] = self.shuffle(s['deck'])
        opening = self.data['onboarding'].get('opening', {})
        if s['round'] == 0 and not s.get('practice'):
            kinds = {uid: self.sticks[self.item(uid)['type']] for uid in s['draw']}
            joker = next((uid for uid in reversed(s['draw']) if self.item(uid)['type'] == 'joker'), None)
            if opening.get('markedAfterOpening'):
                s['draw'].sort(key=lambda uid: not kinds[uid].get('marked', False))
            if opening.get('firstHandJoker') and joker is not None:
                s['draw'].remove(joker)
                s['draw'].append(joker)
        s['pieces'] = []
        for t in s['templates']:
            p = dict(deepcopy(t), weight=t['baseWeight'] + self.sum_trait('initialWeight'), healthFactor=1, attackFactor=1, hp=1, dead=False, settled=False, moveBonus=0)
            p['hp'] = self.stats(p)['maxHp']; s['pieces'].append(p)
        s['groups'] = [dict(id=i, ids=[i], pos=None, route='outer', history=[]) for i in range(4)]
        placements = list(self.row['bosses']) + [dict(m, role='monster') for m in self.row.get('monsters', [])]
        count = 0 if s['round'] == 0 else min(len(self.row['extraBossPosts']), self.row['extraBosses'] + s['risk']['extraBosses'])
        for i in range(count):
            pos = self.row['extraBossPosts'][i]
            if not any(u['post'] == pos for u in placements):
                placements.append(dict(role='extra', id=self.row['extraBossKinds'][i % len(self.row['extraBossKinds'])], post=pos))
        s['guards'] = []; risk = self.row['baseRisk'] + s['risk']['risk']; calm = .9 if s['risk']['bossGimmick'] == 'calm' else 1
        for i, placement in enumerate(placements):
            b = next(b for b in self.data['guardians'] if b['id'] == placement['id'])
            unit = dict(id='boss-' + str(i), kind=b['id'], role=placement['role'], name=b['name'], gimmick=b['gimmick'], pickGimmick=s['risk']['bossGimmick'], pos=placement['post'], weight=math.floor(b['weight'] * self.row['bossScale'] + .5), baseHealth=c['bossBaseHealth'], baseAttack=c['bossBaseAttack'], healthCoeff=c['bossHealthWeightCoeff'], attackCoeff=c['bossAttackWeightCoeff'], healthScale=1, attackScale=1, healthFactor=b['healthX'] * (1 + risk * c['riskHealthStep']) * calm, attackFactor=b['attackX'] * (1 + risk * c['riskAttackStep']) * calm, hp=1, traits=[], visionRange=self.rules['guardianCombat']['visionRange'], targetPieceId=None, history=[], lastRoll=None)
            if b['kind'] == 'monster':
                unit.update(baseHealth=b['baseHealth'], baseAttack=b['baseAttack'], healthCoeff=0, attackCoeff=0,
                            healthFactor=1, attackFactor=1, visionRange=b['visionRange'])
            unit['hp'] = self.stats(unit)['maxHp']; s['guards'].append(unit)
        walls = set(self.row.get('obstacles', []))
        candidates = [n['id'] for n in self.board['nodes'] if 'aliasOf' not in n and n['id'] not in walls and n['id'] not in {'0', 'J', 'C', 'G', 'END'}]
        plans = []
        for index in range(self.data['gameMaster']['planCount']):
            pinned = deepcopy(self.row.get('tilePlacements', []))
            free = [pos for pos in candidates if not any(t['pos'] == pos for t in pinned)]
            positions = self.shuffle(free)[:self.row['tileCount'] - len(pinned)] if len(pinned) < self.row['tileCount'] else []
            tiles = pinned
            for pos in positions:
                kind = self.row['tileKinds'][int(self.random() * len(self.row['tileKinds']))]
                tiles.append(dict(pos=pos, type=kind))
            fields = [t for t in self.data['roundTraits'] if t['id'] in self.row['fieldTraits']]
            field = 'calm' if s['round'] == 0 else fields[int(self.random() * len(fields))]['id']
            plans.append(dict(tiles=tiles, roundTraitId=field))
        s['master'] = dict(index=0, cycle=self.data['gameMaster']['cycleTurns'], plans=plans)
        director = self.data['gameMaster'].get('director')
        if director and s['select_rounds'] and not s.get('practice'):
            s['master']['director'] = dict(budget=director['budget'], beat=0)
        self.touch(); self.log(self.row['id'] + ' 출전')
        return True

    def draw_hand(self):
        s = self.state
        if s['phase'] != 'DRAW': return
        target = min(len(s['deck']), 4 if s['risk']['id'] == 'tightHand' else self.rules['handSize'])
        s['selected'], s['last_draw'] = [], []
        while len(s['hand']) < target and s['draw']:
            uid = s['draw'].pop(); s['hand'].append(uid); s['last_draw'].append(uid)
        s['phase'] = 'REVEAL'; self.touch()

    def reveal_hand(self):
        if self.state['phase'] == 'REVEAL': self.state['phase'] = 'SELECT'; self.touch()

    def select(self, uid):
        s = self.state
        if s['phase'] != 'SELECT' or uid not in s['hand']: return
        if uid in s['selected']: s['selected'].remove(uid)
        elif len(s['selected']) + len(s.get('rolled', [])) < self.rules['sticksPerToss']: s['selected'].append(uid)
        self.touch()

    def swap(self):
        s = self.state
        if s['phase'] != 'SELECT' or not s['selected'] or s['swaps'] <= 0 or s.get('rolled'): return
        out = list(s['selected']); s['hand'] = [i for i in s['hand'] if i not in out]
        s['draw'] = self.shuffle(s['draw'] + out); s.update(selected=[], last_draw=[], phase='DRAW', swaps=s['swaps'] - 1); self.touch()

    def hand_for(self, items, faces):
        count = faces.count('flat')
        back = count == 1 and self.sticks[self.item(items[faces.index('flat')])['type']].get('marked', False)
        return self.hands['backdo'] if back else next(h for h in self.hands.values() if h['flats'] == count and not h.get('markedOnly'))

    def poker(self, items):
        rules = self.data['coinRules']
        ranks = [self.sticks[self.item(uid)['type']]['rank'] for uid in items]
        if len(ranks) != 4:
            return None
        order = {row['id']: i for i, row in enumerate(rules['poker'])}
        substitutions = range(rules['rankMin'], rules['rankMax'] + 1)
        best, joker_ranks = len(order), ()
        for replacements in product(substitutions, repeat=ranks.count(None)):
            choices = iter(replacements)
            values = [next(choices) if rank is None else rank for rank in ranks]
            counts = sorted((values.count(rank) for rank in set(values)), reverse=True)
            matches_only = rules.get('matchCountOnly', False)
            if counts[0] == 4: key = 'four'
            elif counts[0] == 3: key = 'three'
            elif counts == [2, 2]: key = 'pair' if matches_only else 'twoPair'
            elif counts[0] == 2: key = 'pair'
            elif not matches_only and max(values) - min(values) == 3: key = 'straight'
            else: continue
            priority = order.get(key, len(order))
            if priority < best:
                best, joker_ranks = priority, replacements
        return dict(rules['poker'][best], jokerRanks=list(joker_ranks)) if best < len(order) else None

    def calculate(self, pending, piece=None, size=1, finish=0):
        s = self.state; h = pending['hand']
        n = h['chips'] + finish * (self.rules['finishChipsPerPiece'] + (100 if 'tortoise' in s['charms'] else 0)) * (2 if s['risk']['id'] == 'rush' else 1)
        m, x = h['mult'] + self.sum_trait('addMultPerLevel'), 1
        lines = [(h['name'] + ' 기본', n, m, 1)]
        poker = self.poker(pending['items'])
        if poker:
            n += poker['n']; m += poker['m']; x *= poker['x']
            lines.append((poker.get('label', poker['name']), poker['n'], poker['m'], poker['x']))
        for uid, face in zip(pending['items'], pending['faces']):
            item = self.item(uid); stick = self.sticks[item['type']]
            before = (n, m, x)
            for level in self.data['stickUpgrade']['levels']:
                if level['level'] <= item['level']:
                    n += level['bonus'].get('chips', 0); m += level['bonus'].get('addMult', 0); x *= level['bonus'].get('xMult', 1)
            if stick['trigger'] in ('always', face): n += stick['chips']; m += stick['addMult']; x *= stick['xMult']
            if before != (n, m, x):
                lines.append((stick['name'], n - before[0], m - before[1], x / before[2]))
        for family in self.data['families']:
            count = sum(self.sticks[self.item(uid)['type']]['family'] == family['id'] for uid in pending['items'])
            tiers = [int(k) for k in family['bonus'] if int(k) <= count]
            if tiers:
                bonus = family['bonus'][str(max(tiers))]
                n += bonus.get('chips', 0); m += bonus.get('addMult', 0); x *= bonus.get('xMult', 1)
        if h['id'] == 'backdo': m += 4
        if 'magpie' in s['charms'] and h['id'] == 'gae': m += 3
        if s['risk']['id'] == 'feast': m += 2
        if s['risk']['id'] == 'backdoFest' and h['id'] == 'backdo': n *= 5
        if s['risk']['id'] == 'allOrNothing':
            if h['id'] in ('gae', 'geol'): n = 0
            elif h['id'] != 'backdo': x *= 2
        x *= 1 + self.sum_trait('growthPerLevel')
        if h['id'] in self.rules['extraTossOn']: x *= 1 + self.sum_trait('bigHandXPerLevel')
        x *= (1 + (self.rules['scoring']['stackSupportBonus'] + self.sum_trait('supportPerLevel') + (.25 if s['risk']['id'] == 'piggyback' else 0)) * (size - 1)) * (self.factor(piece, 'growthX') if piece else 1)
        return dict(n=n, m=m, x=x, poker=poker, lines=lines, gain=min(self.config['maxWeight'], math.floor(n * m * x)))

    def toss(self, forced=None):
        s = self.state
        items = [uid for uid in s['hand'] if uid in s['selected']]
        count = self.rules['sticksPerToss']
        if s['phase'] != 'SELECT' or not items or s['tosses'] <= 0 or len(items) + len(s['rolled']) > count:
            return False
        if forced and (s['rolled'] or len(items) != count):
            raise ValueError('고정 투척은 네 코인을 함께 선택하세요.')
        if forced == 'backdo' and not any(self.sticks[self.item(uid)['type']].get('marked') for uid in items):
            raise ValueError('빽도 고정에는 표시 코인이 필요합니다.')
        faces = ['flat' if self.random() < self.sticks[self.item(uid)['type']]['pFlat'] else 'back' for uid in items]
        if forced:
            faces = ['back'] * count
            order = sorted(range(count), key=lambda i: bool(self.sticks[self.item(items[i])['type']].get('marked')))
            if forced == 'backdo':
                faces[order[-1]] = 'flat'
            else:
                for i in order[:self.hands[forced]['flats']]:
                    faces[i] = 'flat'
        s['hand'] = [uid for uid in s['hand'] if uid not in items]
        s['rolled'].extend(items)
        s['roll_faces'].extend(faces)
        s['used'].extend(items)
        s.update(selected=[], last_draw=[], roll_batch=dict(items=items, faces=faces))
        if len(s['rolled']) < count:
            self.touch()
            return True
        items, faces = s['rolled'][:], s['roll_faces'][:]
        hand = self.hand_for(items, faces)
        s.update(turn=s['turn'] + 1, tosses=s['tosses'] - 1, feedback=[], enemies=[], events=[])
        s['pending'] = dict(items=items, faces=faces, hand=hand, route=None)
        s['last_roll'] = hand['id']
        s['roll_detail'] = dict(turn=s['turn'], items=items, faces=faces)
        fall = s['risk']['id'] == 'fall' and self.random() < .1
        if not fall and hand['id'] in self.rules['extraTossOn']:
            s['tosses'] += 1
        can_back = lambda g: g is not None and g['pos'] is not None and bool(g['history'])
        if hand['move'] < 0 and not can_back(self.active()):
            fallback = sorted(filter(can_back, self.living()), key=lambda g: (-self.weight(g), g['id']))
            if fallback: s['active'] = fallback[0]['id']
        if fall or (hand['move'] < 0 and not can_back(self.active())):
            reason = '낙 · 투척 무효' if fall else '돌아갈 말 없음'
            s['roll_detail'].update(skipped=reason, fall=fall)
        s['phase'] = 'MOVE'
        self.touch()
        return True

    def destinations(self, group=None):
        g = group or self.active()
        pending = self.state['pending']
        if g is None or pending is None:
            return {}
        hand = pending['hand']
        if hand['move'] < 0:
            return {'back': [g['history'][-1]] if g['history'] else []}
        p = self.state['pieces'][self.carrier(g)]
        distance = max(1, hand['move'] + p['moveSpeed'] - 1 + p['moveBonus'] + self.field()['speedBonus'])
        paths = self.map_paths(g['pos'] or '0', limit=min(distance, self.move_limit(p)), player=True)
        return {path[-1]: [dict(pos=pos, route=g['route']) for pos in path[1:]] for path in paths[1:]}

    def route_options(self, group=None):
        return list(self.destinations(group))

    def boss_at(self, pos): return next((b for b in self.state['guards'] if b['hp'] > 0 and self.same(b['pos'], pos)), None)

    def movement(self, g, route=None):
        options = self.destinations(g)
        if route in options:
            return deepcopy(options[route])
        return deepcopy(options[next(reversed(options))]) if options else []

    def map_edges(self, player):
        nodes = self.board['nodes']
        edges = {n['id']: [] for n in nodes}

        def join(a, b):
            if b not in edges[a]:
                edges[a].append(b)
                edges[b].append(a)

        if self.is_grid:
            walls = set(self.row['obstacles'])
            cells = {(n['x'], n['y']): n['id'] for n in nodes if n['id'] not in walls | {'G', 'END'}}
            for (x, y), pos in cells.items():
                for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 1)):
                    next_pos = cells.get((x + dx, y + dy))
                    if next_pos and (not dx or not dy or ((x + dx, y) in cells and (x, y + dy) in cells)):
                        join(pos, next_pos)
            join('J', 'G')
        else:
            for route in self.board['routes'].values():
                for a, b in zip(route, route[1:]):
                    if 'END' not in (a, b) and a != b:
                        join(a, b)
        if player:
            for pos in edges['0']:
                edges[pos].remove('0')
            if not self.is_grid:
                edges['J'] = ['G']
        return edges

    def map_paths(self, start, blocked=(), limit=math.inf, player=False, target=None):
        edges = self.map_edges(player)
        queue, seen = deque([[start]]), {start}
        paths = []
        while queue:
            path = queue.popleft()
            last = path[-1]
            if last == target:
                return path
            paths.append(path)
            if len(path) - 1 >= limit or (player and last == 'G'):
                continue
            for pos in edges.get(last, []):
                if pos in seen or pos in blocked:
                    continue
                seen.add(pos)
                queue.append(path + [pos])
        return paths if target is None else None

    def board_path(self, start, target, blocked=()):
        return self.map_paths(start, blocked, target=target)

    def cleanup(self):
        s = self.state
        for p in s['pieces']:
            if not p['settled'] and (p['hp'] <= 0 or p['weight'] <= 0): p.update(hp=0, weight=0, dead=True)
        for g in s['groups']: g['ids'] = [i for i in g['ids'] if not s['pieces'][i]['dead']]
        s['groups'] = [g for g in s['groups'] if g['ids']]

    def damage(self, group, amount):
        for i in sorted(group['ids'], key=lambda i: (self.state['pieces'][i]['weight'], i)):
            p = self.state['pieces'][i]; hit = min(p['hp'], amount); p['hp'] -= hit; amount -= hit
            if amount <= 0: break
        self.cleanup()

    def apply_tile(self, group):
        if not group['ids']: return
        s = self.state
        tile = next((t for t in self.plan_now()['tiles'] if self.same(t['pos'], group['pos'])), None)
        p = s['pieces'][self.carrier(group)]
        before, hp_before, speed_before = p['weight'], p['hp'], p['moveBonus']
        if tile:
            effect = next(t for t in self.data['specialTiles'] if t['id'] == tile['type']); source, label = '특수칸', effect['name']
        else:
            if group['pos'] in (None, '0', 'J', 'C', 'G', 'END') or self.boss_at(group['pos']): return
            conf = self.data['normalTiles']; effect = dict(weight=conf['loss'] if group['pos'] in self.loss_nodes else conf['gain']); source, label = '일반 칸', str(group['pos'])
        self.grow(p, effect.get('weight', 0))
        p['hp'] = max(0, min(self.stats(p)['maxHp'], p['hp'] + effect.get('heal', 0) - effect.get('damage', 0)))
        p['moveBonus'] = min(3, p['moveBonus'] + effect.get('speed', 0)); self.cleanup()
        self.change(source, p['weight'] - before, label)
        if tile:
            s['feedback'][-1]['detail'] = effect['effect']
            s['feedback'][-1].update(
                positive=p['weight'] > before or p['hp'] > hp_before or p['moveBonus'] > speed_before,
                hpBefore=hp_before, hpAfter=p['hp'], maxHp=self.stats(p)['maxHp'])
        self.log(source + ' ' + label)

    def finish_steps(self, steps):
        while True:
            try:
                next(steps)
            except StopIteration as finished:
                return finished.value

    def fight(self, group, boss, boss_first=False):
        return self.finish_steps(self.fight_steps(group, boss, boss_first))

    def fight_steps(self, group, boss, boss_first=False):
        s, c = self.state, self.config
        rules = self.data['coinRules']['battle']
        group_name, events = self.name(group), []
        hp = lambda: sum(s['pieces'][i]['hp'] for i in group['ids'])
        before_w, before_hp, before_b = self.weight(group), hp(), boss['hp']

        def player_attack():
            attack = sum(self.stats(dict(s['pieces'][i], weight=math.floor(s['pieces'][i]['weight'] * rules['pressure'])))['attack']
                         for i in group['ids'])
            if boss['gimmick'] == 'supportResonance':
                attack = math.floor(attack * (1.25 if len(group['ids']) >= 2 else c['shortcutSoloDamageX']))
            if boss['gimmick'] == 'gateArmor':
                attack = math.floor(attack * c['gateDamageX'])
            if boss['gimmick'] == 'chipShield':
                attack -= 10
            return max(1, attack)

        def enemy_attack():
            damage = self.stats(boss)['attack']
            if (boss['gimmick'] in ('lastStand', 'gateArmor') or boss['pickGimmick'] == 'lastStand') and boss['hp'] <= self.stats(boss)['maxHp'] / 2:
                damage = math.floor(damage * 1.5)
            if boss['pickGimmick'] == 'loneHunter' and len(group['ids']) == 1:
                damage = math.floor(damage * 1.25)
            return max(1, damage)

        player_max_hp = sum(self.stats(s['pieces'][i])['maxHp'] for i in group['ids'])
        boss_max_hp = self.stats(boss)['maxHp']
        yield dict(type='telegraph', title=boss['name'], detail='적 선공' if boss_first else '이동 중 강제 전투',
                   pos=boss['pos'])
        wager = None
        if s['hand']:
            combat_weight = sum(math.floor(s['pieces'][i]['weight'] * rules['pressure']) for i in group['ids'])
            wager = yield dict(type='wager', title=boss['name'], coins=s['hand'][:], pos=boss['pos'],
                               group=group_name, playerHp=hp(), enemyHp=boss['hp'], combatWeight=combat_weight,
                               attack=player_attack(), counter=enemy_attack(), bossFirst=boss_first)
        factor = 1
        if wager in s['hand']:
            s['hand'].remove(wager); s['used'].append(wager)
            front = self.random() < self.sticks[self.item(wager)['type']]['pFlat']
            factor = rules['front' if front else 'back']
            yield dict(type='wagerResult', title='앞면' if front else '뒷면', item=wager, face='flat' if front else 'back', factor=factor)
        player_turn = not boss_first
        while group['ids'] and boss['hp'] > 0:
            if player_turn:
                old = boss['hp']
                damage = min(old, max(1, math.floor(player_attack() * factor)))
                boss['hp'] -= damage; factor = 1
                event = dict(type='strike', side='player', damage=damage, before=old, after=boss['hp'], maxHp=boss_max_hp, pos=boss['pos'], id=boss['id'], sprite=boss['kind'])
            else:
                old, ids = hp(), group['ids'][:]
                damage = min(old, enemy_attack())
                self.damage(group, damage)
                event = dict(type='strike', side='enemy', damage=damage, before=old, after=hp(), maxHp=player_max_hp, pos=boss['pos'], id=group['id'], defeated=[i for i in ids if i not in group['ids']])
            events.append(event)
            yield event
            player_turn = not player_turn
        multiplier = None
        restored = self.weight(group)
        if boss['hp'] == 0 and group['ids']:
            s['tosses'] += self.rules['captureExtraToss']
            p = s['pieces'][self.carrier(group)]
            multiplier = rules['monsterVictory'] if boss['role'] == 'monster' else (
                c['bossVictoryX'] + (self.row['baseRisk'] + s['risk']['risk']) * c['bossVictoryRiskStep'] + (.5 if s['risk']['id'] == 'hunt' else 0))
            self.grow(p, math.floor(p['weight'] * (multiplier - 1)))
        delta = self.weight(group) - before_w
        if delta:
            self.change('전투', delta, boss['name'])
        result = dict(group=group_name, survivors=self.name(group), boss=boss['name'], boss_first=boss_first,
                      player_before=before_hp, player_after=hp(), boss_before=before_b, boss_after=boss['hp'], events=events)
        s['events'].append(result)
        yield dict(type='battleEnd', title=boss['name'], pos=boss['pos'], delta=delta, multiplier=multiplier,
                   restored=restored, win=boss['hp'] == 0)
        return result

    def enemy_phase(self):
        return self.finish_steps(self.enemy_steps())

    def enemy_steps(self):
        s, reports = self.state, []
        for enemy in [b for b in s['guards'] if b['role'] == 'monster' and b['hp'] > 0]:
            targets = [g for g in self.living() if g['pos'] not in (None, '0')]
            blocked = {'0'} | {b['pos'] for b in s['guards'] if b is not enemy and b['hp'] > 0}
            visible = []
            for g in targets:
                path = self.board_path(enemy['pos'], g['pos'], blocked)
                if path and len(path) - 1 <= enemy['visionRange']:
                    visible.append((len(path), g['id'], path, g))
            report = dict(name=enemy['name'], origin=enemy['pos'], arrival=enemy['pos'], hand=None,
                          path=[], battle=None, target=None)
            enemy['targetPieceId'] = None
            if visible:
                _, _, path, target = min(visible, key=lambda v: v[:2])
                enemy['targetPieceId'] = target['ids'][0]
                report['target'] = enemy['targetPieceId']
                if len(path) > 1:
                    start, enemy['pos'] = enemy['pos'], path[1]
                    report.update(arrival=enemy['pos'], path=[enemy['pos']])
                    yield dict(type='step', id=enemy['id'], origin=start, pos=enemy['pos'], enemy=True,
                               title=f"{enemy['name']} · 말 {self.name(target)} 추적")
                contact = next((g for g in targets if g['pos'] == enemy['pos']), None)
                if contact is not None:
                    report['battle'] = yield from self.fight_steps(contact, enemy, True)
            reports.append(report)
        s['enemies'] = reports
        return reports

    def direct_round(self, config):
        s = self.state
        master = s['master']
        director = master['director']
        groups = self.living()
        deployed = [group for group in groups if group['pos'] not in (None, '0')]
        if director['beat'] >= len(config['beats']) or not deployed:
            return None
        beat = config['beats'][director['beat']]
        units = [s['pieces'][i] for group in deployed for i in group['ids']]
        max_hp = sum(self.stats(p)['maxHp'] for p in units)
        health = sum(p['hp'] for p in units) / max_hp
        expected = min(1, (s['turn'] + 1) / max(1, s['turn'] + s['tosses']))
        pace = min(1.35, (s['score'] + .32 * sum(self.weight(g) for g in groups)) / max(1, s['target']))
        monsters = [guard for guard in s['guards'] if guard['role'] == 'monster' and guard['hp'] > 0]
        pressure = min(1, len(monsters) * .12)
        # First matching behavior-tree branch admits the search actions.
        branches = ((health < .48 or pace + .17 < expected, 'support'),
                    (health >= .68 and pace > expected + .20, 'pressure'), (True, beat['tone']))
        tone = next(tone for valid, tone in branches if valid)
        max_spend = min(beat['maxSpend'], director['budget'])
        actions = [dict(kind='hold', cost=0, bias=.12 if max_spend == 0 else 0)]
        if max_spend >= 1:
            injured = min(
                (p for p in units if p['hp'] < self.stats(p)['maxHp']),
                key=lambda p: (p['hp'] / self.stats(p)['maxHp'], p['id']), default=None)
            if injured and tone != 'pressure':
                heal = min(config['heal'], self.stats(injured)['maxHp'] - injured['hp'])
                actions.append(dict(kind='event', cost=1, target=injured['id'], heal=heal,
                                    health=heal/max_hp, pressure=-.06, bias=.18 if tone == 'support' else .04))
            for offset in range(1, min(3, len(master['plans']))):
                plan_index = (master['index'] + offset) % len(master['plans'])
                trait = next(t for t in self.data['roundTraits'] if t['id'] == master['plans'][plan_index]['roundTraitId'])
                harsh = trait['weightDrain'] > 0 or trait['attackX'] < 1
                if tone == 'support' and harsh:
                    continue
                actions.append(dict(kind='rule', cost=1, plan_index=plan_index,
                                    pace=-.06 if harsh else .06, pressure=.10 if harsh else -.05,
                                    bias=.14 if tone == 'tempo' else .11 if harsh else .09))
        if max_spend >= 1 and tone != 'support':
            nodes = self.board['nodes']
            blocked = set(self.row.get('obstacles', []))
            edges = self.map_edges(False)
            occupied = {g['pos'] for g in deployed} | {g['pos'] for g in s['guards'] if g['hp'] > 0}
            focus = next((g for g in deployed if g['id'] == s['active']), deployed[0])
            origin = next(n for n in nodes if n['id'] == focus['pos'])
            spots = []
            for node in nodes:
                pos = node['id']
                distance = abs(node['x'] - origin['x']) + abs(node['y'] - origin['y'])
                if (2 <= distance <= 5 and 'aliasOf' not in node and pos not in {'0', 'J', 'C', 'G', 'END'}
                        and pos not in blocked and pos not in occupied and edges[pos]):
                    spots.append((distance, pos))
            spots = [pos for _, pos in sorted(spots, key=lambda item: item[0])]
            movable = [guard for guard in s['guards'] if guard['hp'] > 0 and guard['role'] in ('monster', 'extra')]
            shift = next(((guard, pos) for guard in movable for pos in spots if pos in edges[guard['pos']]), None)
            if shift:
                guard, pos = shift
                actions.append(dict(kind='move', cost=1, guard=guard, pos=pos, pressure=.12, pace=-.03,
                                    bias=.16 if tone == 'pressure' else .06))
            template = next((guard for guard in s['guards'] if guard['role'] == 'monster'), None)
            if max_spend >= 2 and template and spots and len(monsters) < 3:
                actions.append(dict(kind='spawn', cost=2, template=template, pos=spots[0], pressure=.22,
                                    pace=-.04, bias=.25 if tone == 'pressure' else .10))
        seed = (s['seed'] ^ (s['round']+1)*2654435761 ^ s['turn']*73244475) & 0xffffffff
        action = search_master(actions, dict(health=health, pressure=pressure, pace=pace, expected=expected,
                                             budget=director['budget'], bias=0), config, seed)
        director['beat'] += 1
        director['budget'] -= action['cost']
        detail, movement = beat['line'], None
        if action['kind'] == 'rule':
            master['index'] = action['plan_index']
            trait = self.field()
            detail = f"판의 조건을 바꾸겠소. {trait['name']} · {trait['effect']}"
        elif action['kind'] == 'event':
            s['pieces'][action['target']]['hp'] += action['heal']
            detail = f"이 길에서는 숨을 고르시오. 말 {'ABCD'[action['target']]} HP +{action['heal']}"
        elif action['kind'] == 'move':
            guard = action['guard']
            movement = dict(type='step', id=guard['id'], origin=guard['pos'], pos=action['pos'], enemy=True)
            guard.update(pos=action['pos'], targetPieceId=None)
            detail = f"{guard['name']}의 길을 바꾸겠소. {action['pos']}번 칸으로 이동"
        elif action['kind'] == 'spawn':
            serial = max((int(guard['id'].split('-')[-1]) for guard in s['guards']), default=0) + 1
            guard = dict(deepcopy(action['template']), id=f'boss-{serial}', pos=action['pos'],
                         history=[], targetPieceId=None, lastRoll=None)
            guard['hp'] = self.stats(guard)['maxHp']
            s['guards'].append(guard)
            detail = f"다른 길도 살펴보시오. {action['pos']}번 칸에 {guard['name']} 등장"
        self.log(f"게임마스터 · {detail} · 남은 개입 {director['budget']}")
        return dict(popup=dict(type='master', title='게임마스터', detail=detail, budget=director['budget']), movement=movement)

    def master_phase(self):
        s = self.state; drain = self.field()['weightDrain']
        if drain:
            before = sum(p['weight'] for p in s['pieces'] if not p['settled'])
            for p in s['pieces'] + s['guards']:
                if p['hp'] > 0 and not p.get('settled'): self.grow(p, -drain)
                if p['weight'] == 0 and p.get('role') != 'monster': p['hp'] = 0
            self.cleanup(); self.change('판 전체', sum(p['weight'] for p in s['pieces'] if not p['settled']) - before, self.field()['name'])
        if s['turn'] and s['turn'] % s['master']['cycle'] == 0:
            config = self.data['gameMaster'].get('director')
            use_director = ('director' in s['master']
                            and s['turn'] >= config['tutorialFirstTurn' if s['round'] == 0 else 'firstTurn'])
            if self.row['pulseDamage']:
                before = sum(p['weight'] for p in s['pieces'])
                for g in self.living():
                    if g['pos'] is not None:
                        for i in g['ids']: s['pieces'][i]['hp'] = max(0, s['pieces'][i]['hp'] - self.row['pulseDamage'])
                self.cleanup(); self.change('빅 기믹', sum(p['weight'] for p in s['pieces']) - before, '갱신 충격 HP -' + str(self.row['pulseDamage']))
            if use_director:
                return self.direct_round(config)
            s['master']['index'] = (s['master']['index'] + 1) % len(s['master']['plans']); self.log('마스터 갱신: ' + self.field()['name'])

    def preview(self, route=None):
        if self.state['phase'] != 'MOVE': return None
        clone = Game(self.data, self.state['seed']); clone.state = deepcopy(self.state)
        result = clone._move(route)
        return dict(revision=self.state['revision'], state=clone.state, **result)

    def _move(self, route=None):
        return self.finish_steps(self.move_steps(route))

    def move_steps(self, route=None):
        s, g = self.state, self.active()
        if s['phase'] != 'MOVE' or g is None:
            return None
        s['phase'] = 'RESOLVE'
        before, before_score, group_name = self.weight(g), s['score'], self.name(g)
        detail = s['roll_detail']
        planned = [] if detail.get('skipped') else self.movement(g, route)
        value = None
        path = []
        if detail.get('skipped'):
            self.change('윷가락', 0, detail['skipped'])
            yield dict(type='score', title=detail['skipped'], delta=0)
        else:
            p = s['pieces'][self.carrier(g)]
            old_max, old = self.stats(p)['maxHp'], p['weight']
            p['attackFactor'], p['healthFactor'] = s['pending']['hand']['attackX'], s['pending']['hand']['healthX']
            value = self.calculate(s['pending'], p, len(g['ids']))
            self.grow(p, value['gain'], old_max)
            self.change('윷가락', p['weight'] - old, s['pending']['hand']['name'])
            yield dict(type='score', title=s['pending']['hand']['name'], value=value, delta=p['weight'] - old, pos=g['pos'])
            boss = self.boss_at(g['pos'])
            if boss:
                yield from self.fight_steps(g, boss)
            for step in planned:
                if not g['ids'] or step['pos'] == 'END':
                    break
                origin = g['pos']
                if s['pending']['hand']['move'] < 0:
                    g['history'].pop()
                else:
                    g['history'].append(dict(pos=g['pos'], route=g['route']))
                g.update(step); path.append(step)
                yield dict(type='step', id=g['id'], origin=origin, pos=g['pos'], enemy=False)
                boss = self.boss_at(g['pos'])
                if boss:
                    yield from self.fight_steps(g, boss)
                if g['ids'] and any(self.same(t['pos'], g['pos']) for t in self.plan_now()['tiles']):
                    offset = len(s['feedback'])
                    self.apply_tile(g)
                    for feedback in s['feedback'][offset:]:
                        yield dict(type='tile', title=feedback['label'], delta=feedback['delta'],
                                   detail=feedback.get('detail'), positive=feedback.get('positive', False), pos=g['pos'],
                                   hpBefore=feedback.get('hpBefore'), hpAfter=feedback.get('hpAfter'), maxHp=feedback.get('maxHp'))

            partner = next((x for x in s['groups'] if x is not g and g['pos'] not in (None, 'END')
                            and self.same(x['pos'], g['pos'])), None) if g['ids'] and path else None
            if partner:
                combined = g['ids'] + partner['ids']
                main = min(combined, key=lambda i: (-s['pieces'][i]['weight'], i))
                previous = len(g['ids'] if main in g['ids'] else partner['ids'])
                support = self.rules['scoring']['stackSupportBonus'] + self.sum_trait('supportPerLevel') + (.25 if s['risk']['id'] == 'piggyback' else 0)
                p = s['pieces'][main]; old = p['weight']
                self.grow(p, math.floor(old * support * (len(combined) - previous)))
                g['ids'] = sorted(combined); s['groups'].remove(partner)
                self.change('업기', p['weight'] - old, '지원 말 합류')
                yield dict(type='score', title='업기', delta=p['weight'] - old, pos=g['pos'])
            if path and g['ids'] and not any(self.same(t['pos'], g['pos']) for t in self.plan_now()['tiles']):
                offset = len(s['feedback'])
                self.apply_tile(g)
                for feedback in s['feedback'][offset:]:
                    yield dict(type='tile', title=feedback['source'], delta=feedback['delta'], detail=feedback.get('detail'), pos=g['pos'])
            if g['ids'] and g['pos'] == 'G' and not self.boss_at('G'):
                # Keep the runner's live weight on the HUD until the END movement finishes.
                yield dict(type='step', id=g['id'], origin='G', pos='END', enemy=False)
                g['pos'] = 'END'
                path.append(dict(pos='END', route=g['route']))
                p = s['pieces'][self.carrier(g)]
                base = self.calculate(s['pending'], p, len(g['ids']))
                finish = self.calculate(s['pending'], p, len(g['ids']), len(g['ids']))
                old = p['weight']; self.grow(p, finish['gain'] - base['gain'])
                self.change('완주', p['weight'] - old)
                settled = sum(s['pieces'][i]['weight'] for i in g['ids'] if not s['pieces'][i]['settled'])
                s['score'] += settled; self.change('완주 정산', settled, self.name(g) + ' 완주 확정', 'settled')
                for i in g['ids']:
                    s['pieces'][i]['settled'] = True
                yield dict(type='score', title='완주 정산', delta=settled, pos='END')
        arrival = g['pos']
        detail.update(arrival=arrival, group=group_name, value=value, steps=len(path),
                      stationary_fight=not path and any(not e['boss_first'] for e in s['events']))
        if s['score'] < s['target']:
            yield from self.enemy_steps()
            offset, old_plan = len(s['feedback']), s['master']['index']
            decision = self.master_phase()
            for feedback in s['feedback'][offset:]:
                yield dict(type='tile', title=feedback['source'], delta=feedback['delta'])
            if decision:
                yield decision['popup']
                if decision['movement']:
                    yield decision['movement']
            elif s['master']['index'] != old_plan:
                yield dict(type='tile', title='특수칸 재배치', detail=self.field()['name'], delta=0)
        alerts = self.data['presentation'].get('alerts')
        if (alerts and not s.get('low_score_warned') and s['target'] > 0 and 0 < s['tosses'] <= alerts['lateTosses']
                and s['score'] <= s['target'] * alerts['lowScoreRatio'] and self.living()):
            s['low_score_warned'] = True
            yield dict(type='alert', title='완주 확정점수 부족',
                       detail=f"{s['score']:,} / {s['target']:,}점 · 남은 투척 {s['tosses']}회")
        self.finish_turn(run_enemies=False)
        return dict(path=path, arrival=arrival, before=before, after=self.weight(g),
                    score_gain=s['score'] - before_score, group=group_name, value=value)

    def commit(self, projection):
        if not projection or self.state['phase'] != 'MOVE' or projection['revision'] != self.state['revision']: return False
        self.state = deepcopy(projection['state']); self.touch(); return True

    def finish_turn(self, run_enemies=True):
        s = self.state
        if run_enemies and s['score'] < s['target']:
            self.enemy_phase(); self.master_phase()
        if s.get('used'):
            s['draw'] = self.shuffle(s['draw'] + s['used'])
        s.update(selected=[], pending=None, rolled=[], roll_faces=[], used=[])
        if s['score'] >= s['target']:
            e = self.data['economy']; base = math.floor(self.row['baseReward'] * s['risk']['rewardX'] + .5); overflow = s['score'] - s['target']
            remaining = s['tosses'] * e['perRemainingToss']
            interest = self.interest()
            bonus = overflow // self.config['overflowStep'] * self.config['overflowCoins']
            s['reward'] = dict(base=base, remaining=remaining, interest=interest, bonus=bonus,
                               total=base + remaining + interest + bonus, overflow=overflow)
            s['phase'] = 'REWARD'
        else: s['phase'] = 'LOSE' if s['tosses'] <= 0 or not self.living() else 'DRAW'
        self.touch()

    def interest(self, coins=None):
        if coins is None:
            coins = self.state['coins']
        economy = self.data['economy']
        return min(economy['interestCap'] + self.sum_trait('interestCapPerLevel'), coins // economy['interestPer'])
    def price(self, value): return max(1, value - self.sum_trait('discountPerLevel'))

    def claim_reward(self, destination=None):
        s = self.state
        if s['phase'] != 'REWARD': return
        s['coins'] += s['reward']['total']; s['total'] += s['score']
        if s['select_rounds']:
            s['completed_rounds'].append(s['round'])
        finished = (len(s['completed_rounds']) == len(self.rounds) if s['select_rounds']
                    else s['round'] == len(self.rounds) - 1)
        s['phase'] = 'WIN' if finished else 'CHOICE'
        self.touch()
        if not finished and destination == 'shop':
            self.enter_shop()
        elif not finished and destination == 'skip':
            self.advance_round(skip_shop=True)

    def enter_shop(self):
        if self.state['phase'] != 'CHOICE': return
        self.state.update(phase='SHOP', rerolls=0, round_refill_bought=False); self.roll_shop(opening=True); self.touch()

    def roll_shop(self, opening=False):
        pools = self.data['shopPool']; third = 'pieceTrait' if self.random() < .5 else 'charm'
        kinds = [('stick', pools['sticks']), ('deckTrait', pools['deckTraits']), (third, pools['pieceTraits' if third == 'pieceTrait' else 'charms'])]
        self.state['shop'] = [dict(kind=kind, ref=pool[int(self.random() * len(pool))], sold=False) for kind, pool in kinds]
        if opening and self.state['round'] == 0 and self.data['economy'].get('firstShopJoker') and 'joker' in pools['sticks']:
            self.state['shop'][0]['ref'] = 'joker'

    def product(self, offer): return {'stick': self.sticks, 'deckTrait': self.traits, 'pieceTrait': self.piece_traits, 'charm': {x['id']: x for x in self.data['charms']}}[offer['kind']][offer['ref']]

    def buy(self, index, target=0):
        s = self.state
        if s['phase'] != 'SHOP': return False
        offer = s['shop'][index]; product = self.product(offer); cost = self.price(product['price'])
        if offer['sold'] or s['coins'] < cost: return False
        kind, key = offer['kind'], offer['ref']
        if kind == 'stick':
            if len(s['collection']) >= self.config['collectionMax']: return False
            offer['uid'] = self.add_item(key)
        elif kind == 'deckTrait':
            if len(s['deck_traits']) >= self.rules['deckTraitSlots'] or any(t['id'] == key for t in s['deck_traits']): return False
            s['deck_traits'].append(dict(id=key, level=1))
        elif kind == 'pieceTrait':
            traits = s['templates'][target]['traits']
            if len(traits) >= self.rules['pieceTraitSlots'] or key in traits: return False
            traits.append(key)
        else:
            if len(s['charms']) >= self.rules['charmSlots'] or key in s['charms']: return False
            s['charms'].append(key)
        s['coins'] -= cost; offer['sold'] = True; self.touch(); return True

    def ready_for_next_round(self):
        return self.rules['minDeckSize'] <= len(self.state['deck']) <= self.state['capacity']

    def advance_round(self, skip_shop=False):
        s = self.state
        if s['phase'] != ('CHOICE' if skip_shop else 'SHOP'): return
        if not self.ready_for_next_round():
            return
        if skip_shop: s['coins'] += self.interest()
        if s['select_rounds']:
            act = self.row['act']
            completed = s['completed_rounds']
            if not any(row['act'] == act and i not in completed for i, row in enumerate(self.rounds)):
                s['round'] = next(i for i, row in enumerate(self.rounds) if row['act'] != act and i not in completed)
        else:
            s['round'] += 1
        s.update(phase='ROUND' if s['select_rounds'] else 'TRAIT', risk=None, target=self.row['target'], score=0,
                 pieces=[], groups=[], guards=[], master=None, hand=[], draw=[], selected=[], pending=None,
                 feedback=[], enemies=[], events=[], last_roll=None, roll_detail=None)
        if not s['select_rounds']:
            self.offer_risks()
        self.touch()

    def toggle_deck(self, uid):
        s = self.state
        if s['phase'] != 'SHOP': return
        if uid in s['deck']: s['deck'].remove(uid)
        elif len(s['deck']) < s['capacity']: s['deck'].append(uid)
        self.touch()

    def set_move_limit(self, index, delta):
        s = self.state
        if s['phase'] != 'SHOP' or not 0 <= index < len(s['templates']) or delta not in (-1, 1):
            return False
        piece = s['templates'][index]
        value = self.move_limit(piece) + delta
        if not 1 <= value <= self.move_range['max']:
            return False
        piece['moveLimit'] = value
        self.touch()
        return True

    def upgrade_piece(self, index):
        s, c = self.state, self.config; p = s['templates'][index]; cost = self.price(c['pieceUpgradeCost'] * (p['level'] + 1))
        if s['phase'] != 'SHOP' or p['level'] >= 6 or s['coins'] < cost: return False
        s['coins'] -= cost; p['level'] += 1
        for key, conf in [('baseWeight', 'pieceUpgradeWeight'), ('baseHealth', 'pieceUpgradeHealth'), ('baseAttack', 'pieceUpgradeAttack')]: p[key] += c[conf]
        p['healthCoeff'] += .01; p['attackCoeff'] += .01
        if p['level'] % 3 == 0: p['moveSpeed'] += 1
        self.touch(); return True

    def upgrade_stick(self, uid):
        s = self.state
        item = next((entry for entry in s['collection'] if entry['uid'] == uid), None)
        if s['phase'] != 'SHOP' or item is None:
            return False
        level = next((x for x in self.data['stickUpgrade']['levels'] if x['level'] == item['level'] + 1), None)
        if level is None or s['coins'] < self.price(level['cost']): return False
        s['coins'] -= self.price(level['cost']); success = self.random() < level['success']
        if success: item['level'] += 1
        elif level['onFail'] != 'keep': item['level'] = max(0, item['level'] - 1)
        self.touch(); return success

    def sale_refund(self, uid):
        return math.floor(self.sticks[self.item(uid)['type']]['price'] * self.data['economy']['sellRatio'])

    def remove_stick(self, uid, sell=False):
        s = self.state
        if s['phase'] != 'SHOP' or len(s['collection']) <= self.rules['minDeckSize']: return
        cost = 0 if sell else self.price(self.data['economy']['removeStickCost'])
        if s['coins'] < cost: return
        item = next((entry for entry in s['collection'] if entry['uid'] == uid), None)
        if item is None:
            return
        s['coins'] += self.sale_refund(uid) if sell else -cost
        s['collection'].remove(item); s['deck'] = [i for i in s['deck'] if i != uid]; self.touch()

    def place(self, group, pos, route='outer'):
        if self.is_grid:
            valid = {n['id'] for n in self.board['nodes']} - set(self.row['obstacles'])
            if pos is not None and pos not in valid: raise ValueError('경로에 없는 칸입니다.')
            group.update(pos=pos, route=route, history=[])
            if pos is not None:
                steps = (self.board_path('0', pos) or [])[:-1]
                group['history'] = [dict(pos=None if p == '0' else p, route=route) for p in steps]
            self.touch()
            return
        if pos is not None and pos not in self.board['routes'][route]: raise ValueError('경로에 없는 칸입니다.')
        group.update(pos=pos, route=route, history=[])
        if pos is not None: group['history'] = [dict(pos=None if p == '0' else p, route=route) for p in self.board['routes'][route][:self.board['routes'][route].index(pos)]]
        self.touch()

    def outcomes(self, items):
        rows = {key: dict(probability=0.0, min=None, max=None) for key in self.hands}
        for mask in range(16):
            faces = ['flat' if mask & (1 << i) else 'back' for i in range(4)]
            probability = math.prod(self.sticks[self.item(uid)['type']]['pFlat'] if face == 'flat' else 1 - self.sticks[self.item(uid)['type']]['pFlat'] for uid, face in zip(items, faces))
            hand = self.hand_for(items, faces); gain = self.calculate(dict(items=items, faces=faces, hand=hand))['gain']
            row = rows[hand['id']]; row['probability'] += probability
            if probability:
                row['min'] = gain if row['min'] is None else min(row['min'], gain)
                row['max'] = gain if row['max'] is None else max(row['max'], gain)
        return rows

    def expand_capacity(self):
        s = self.state; cost = self.price(self.config['deckCapacityCost'])
        if s['phase'] != 'SHOP' or s['capacity'] >= self.config['deckCapacityMax'] or s['coins'] < cost: return False
        s['coins'] -= cost; s['capacity'] += 1; self.touch(); return True

    def upgrade_deck_trait(self, index):
        s = self.state; trait = s['deck_traits'][index]; cost = self.price(self.config['traitUpgradeCost'] * trait['level'])
        if s['phase'] != 'SHOP' or trait['level'] >= 3 or s['coins'] < cost: return False
        s['coins'] -= cost; trait['level'] += 1; self.touch(); return True

    def remove_deck_trait(self, index):
        if self.state['phase'] == 'SHOP':
            self.state['deck_traits'].pop(index); self.touch()

    def remove_piece_trait(self, target, index):
        if self.state['phase'] == 'SHOP':
            self.state['templates'][target]['traits'].pop(index); self.touch()
