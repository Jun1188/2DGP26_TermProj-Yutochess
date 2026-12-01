"""Pure Python rules. Importing this module does not open pico2d or SDL."""
from __future__ import annotations
from copy import deepcopy
from collections import deque
from pathlib import Path
import json
import math
from itertools import combinations, product
from maps import load_map
from master_search import choose as search_master

ROOT = Path(__file__).resolve().parent

SHARED = ROOT.parent / 'docs' / 'detailed-design'

def load_data(path=None):
    from editor_data import validate_data
    data = json.loads(Path(path or SHARED / 'game-data.json').read_text(encoding='utf-8-sig'))
    validate_data(data)
    return data

class Game:
    def __init__(self, data=None, seed=20261109, maps_dir=None):
        self.data = data if data is not None else load_data()
        self._maps_dir = maps_dir
        self._maps = {}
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
            collection=[], deck=[], hand=[], draw=[], selected=[], rolled=[], roll_faces=[], locked=[],
            rethrows_left=0, rethrows_used=0, used=[], pending=None, last_roll=None, roll_detail=None,
            feedback=[], enemies=[], events=[], log=[], master=None, master_next=None, deck_traits=[], charms=[], hints_off=False,
            templates=[], reward=None, shop=[], remove_offers=[], rerolls=0, active=0, serial=0, last_draw=[],
            select_rounds=False, completed_rounds=[], demo_cycle=0, round_conditions={}, round_refill_bought=False,
            round_rerolls=self.round_selection['initialRerolls'] if self.round_selection else 0)

    def difficulty(self):
        base = dict(enemyHpScale=1.0, enemyAttackScale=1.0, targetScale=1.0, rewardScale=1.0)
        base.update(self.data.get('difficulty') or {})
        cycle = (getattr(self, 'state', None) or {}).get('demo_cycle', 0)
        if cycle:
            inf = self.demo_config.get('infinite', {})
            base = dict(base,
                        targetScale=base['targetScale'] * inf.get('targetX', 1.5) ** cycle,
                        rewardScale=base['rewardScale'] * inf.get('rewardX', 1.2) ** cycle,
                        enemyHpScale=base['enemyHpScale'] * inf.get('enemyX', 1.25) ** cycle,
                        enemyAttackScale=base['enemyAttackScale'] * inf.get('enemyX', 1.25) ** cycle)
        return base

    @property
    def demo_config(self):
        return self.data.get('demo') or {}

    def is_demo_last_round(self):
        last = self.demo_config.get('lastRound')
        return bool(last) and self.rounds[self.state['round']]['id'] == last

    def continue_infinite(self):
        """데모 종료 화면에서 '계속하기': 1막 맵을 다시 도는 무한 모드로 넘어간다(상점을 거쳐 1-1부터)."""
        s = self.state
        if s['phase'] != 'DEMO_END':
            return False
        s['demo_cycle'] = s.get('demo_cycle', 0) + 1
        s['completed_rounds'] = []
        s['phase'] = 'CHOICE'
        self.enter_shop()
        self.log(f"무한 모드 {s['demo_cycle']}회차 시작")
        return True

    def set_difficulty(self, **patch):
        diff = self.difficulty()
        for key in ('enemyHpScale', 'enemyAttackScale', 'targetScale', 'rewardScale'):
            if key in patch and patch[key] is not None:
                val = float(patch[key])
                if math.isfinite(val):
                    diff[key] = round(min(3.0, max(0.5, val)), 2)
        self.data['difficulty'] = diff
        s = self.state
        for unit in s.get('guards', []):
            old_max = self.stats(unit)['maxHp']
            unit.setdefault('baseHealthFactor', unit['healthFactor'])
            unit.setdefault('baseAttackFactor', unit['attackFactor'])
            unit['healthFactor'] = unit['baseHealthFactor'] * diff['enemyHpScale']
            unit['attackFactor'] = unit['baseAttackFactor'] * diff['enemyAttackScale']
            self.grow(unit, 0, old_max)
        if 0 <= s['round'] < len(self.rounds):
            risk_x = (s.get('risk') or {}).get('targetX', 1)
            s['target'] = max(100, math.floor(self.row['target'] * risk_x + .5))
        self.touch()
        return dict(diff)

    @property
    def row(self):
        index = self.state['round']
        base = self.rounds[index]
        condition = self.round_condition(index)
        diff = self.difficulty()
        target_x = (condition['targetX'] if condition else 1) * diff['targetScale']
        reward_x = (condition['rewardX'] if condition else 1) * diff['rewardScale']
        if target_x == 1 and reward_x == 1:
            return base
        return dict(base, target=max(100, math.floor(base['target'] * target_x + .5)),
                    baseReward=max(1, math.floor(base['baseReward'] * reward_x + .5)))

    def round_condition(self, index):
        if self.round_selection:
            return self.round_selection['conditions'][self.state['round_conditions'].get(index, 0)]

    def map_for(self, round_id=None):
        rid = round_id if round_id is not None else self.rounds[self.state['round']]['id']
        if rid not in self._maps:
            self._maps[rid] = load_map(rid, self._maps_dir)
        return self._maps[rid]

    @property
    def board(self):
        return self.map_for()

    @property
    def is_grid(self): return False

    @property
    def obstacles(self):
        return list(self.board.get('obstacles', []))

    @property
    def loss_nodes(self):
        valid = {n['id'] for n in self.board['nodes'] if 'aliasOf' not in n} - set(self.obstacles)
        raw = self.row.get('lossNodes', self.data['normalTiles']['lossNodes'])
        return [pos for pos in raw if pos in valid]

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
        self.update_enemy_intents()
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

    def make_template(self, idx):
        c = self.config
        return dict(id=idx, level=0, baseWeight=c['pieceBaseWeight'], baseHealth=c['pieceBaseHealth'],
                    baseAttack=c['pieceBaseAttack'], healthCoeff=c['pieceHealthWeightCoeff'],
                    attackCoeff=c['pieceAttackWeightCoeff'], healthScale=1, attackScale=1,
                    moveSpeed=c['pieceMoveSpeed'], moveLimit=self.move_range['default'], traits=[])

    def start(self, seed=None, round_index=0, risk='standard', starter='woodcutter', practice=False, prepare=False, select_rounds=False):
        self.reset(self.state['seed'] if seed is None else seed)
        s = self.state; s['round'] = round_index; s['practice'] = practice
        deck = next(d for d in self.data['starterDecks'] if d['id'] == starter)
        s['coins'], s['capacity'] = deck['coins'], self.rules['startingDeckMax']
        s['deck_traits'] = [dict(id=deck['trait'], level=1)]
        for kind, count in deck['sticks'].items():
            for _ in range(count): s['deck'].append(self.add_item(kind))
        max_p = self.rules.get('maxPieces', self.rules.get('piecesPerPlayer', 4))
        start_p = max(1, min(max_p, self.rules.get('startingPieces', 1)))
        s['templates'] = [self.make_template(i) for i in range(start_p)]
        s['select_rounds'] = bool(select_rounds and prepare and self.round_selection)
        s.update(phase='ROUND' if s['select_rounds'] else 'TRAIT', target=self.row['target'])
        if not s['select_rounds']:
            self.offer_risks()
        if not prepare and self.set_risk(risk):
            self.start_round()

    def round_cards(self, round_index=None):
        s = self.state
        if round_index is None:
            round_index = s['round']
        if not self.round_selection or not isinstance(round_index, int) or not 0 <= round_index < len(self.rounds):
            return []
        act = self.rounds[round_index]['act']
        contenders = [(i, row) for i, row in enumerate(self.rounds) if row['act'] == act]
        completed = s['completed_rounds']
        open_boss = all(i in completed for i, row in contenders if row['type'] != 'boss')
        cards = []
        diff = self.difficulty()
        for i, row in contenders:
            condition = self.round_condition(i)
            done = i in completed
            unlock = ''
            if row['id'] != '1-1' and 0 not in completed:
                unlock = '1-1 완료 후 열림'
            elif row['type'] == 'boss' and not open_boss:
                unlock = '일반·정예 완료 후 열림'
            round_map = self.map_for(row['id'])
            obstacles = list(round_map.get('obstacles', []))
            pulse = row.get('pulseDamage', 0)
            units = round_map.get('units', [])
            monsters = sum(1 for u in units if u['role'] == 'monster')
            extra_bosses = sum(1 for u in units if u['role'] != 'monster')
            threat_parts = []
            if obstacles:
                threat_parts.append(f"벽 {len(obstacles)}칸")
            if extra_bosses:
                threat_parts.append(f"보스·수문장 {extra_bosses}")
            if monsters:
                threat_parts.append(f"적 {monsters}")
            cards.append(dict(index=i, id=row['id'], type=row['type'], condition=condition['name'],
                              map_name=round_map.get('name') or row.get('mapName', '기본 윷판'), obstacles=obstacles,
                              pulse_damage=pulse, threat=' · '.join(threat_parts) or '기본 윷판 교전',
                              target=max(100, math.floor(row['target'] * condition['targetX'] * diff['targetScale'] + .5)),
                              reward=max(1, math.floor(row['baseReward'] * condition['rewardX'] * diff['rewardScale'] + .5)),
                              done=done, unlock=unlock, available=not done and not unlock))
        return cards

    def reset_round_selection(self):
        s = self.state
        if s['phase'] != 'ROUND' or not s['select_rounds'] or not self.round_selection or not self.rounds:
            return False
        if any(card['available'] for card in self.round_cards()):
            return False
        completed = s['completed_rounds']
        if all(i in completed for i in range(len(self.rounds))):
            if not isinstance(s['round'], int) or not 0 <= s['round'] < len(self.rounds):
                s['round'] = len(self.rounds) - 1
                s['target'] = self.row['target']
            s['phase'] = 'WIN'
            self.touch()
            return True
        for i in range(len(self.rounds)):
            if i in completed:
                continue
            card = next((card for card in self.round_cards(i) if card['index'] == i and card['available']), None)
            if card is None:
                continue
            s.update(round=i, target=card['target'])
            self.touch()
            return True
        return False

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
            rolled=[], roll_faces=[], locked=[], rethrows_left=0, rethrows_used=0, used=[], low_score_warned=False,
            feedback=[], enemies=[], events=[], last_draw=[], last_roll=None, roll_detail=None, reward=None,
            tosses=max(1, self.row.get('turnLimit', self.rules['tossesPerRound']) + delta + ('lucky' in s['charms'])),
            swaps=self.rules['swapsPerRound'], master=None, master_next=None)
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
        s['groups'] = [dict(id=i, ids=[i], pos=None, route='outer', history=[]) for i in range(len(s['pieces']))]
        board = self.board
        walls = set(self.obstacles)
        valid_nodes = {n['id'] for n in board['nodes'] if 'aliasOf' not in n} - walls
        placements = [dict(u) for u in board.get('units', [])]
        extra_count = 0 if s['round'] == 0 else self.row.get('extraBosses', 0)  # 규칙 v2: 리스크는 목표·보상 배율만
        extra_posts = [p for p in self.row.get('extraBossPosts', []) if p in valid_nodes and p not in {'0', 'J', 'G', 'END'}]
        for fallback_post in ('5', '10', '15', 'C'):
            if fallback_post in valid_nodes and fallback_post not in extra_posts:
                extra_posts.append(fallback_post)
        added = 0
        for pos in extra_posts:
            if added >= extra_count:
                break
            if not any(u['post'] == pos for u in placements):
                kind = self.row['extraBossKinds'][added % len(self.row['extraBossKinds'])]
                placements.append(dict(role='extra', id=kind, post=pos))
                added += 1
        s['guards'] = []; risk = self.row['baseRisk']; calm = 1
        diff = self.difficulty()
        for i, placement in enumerate(placements):
            b = next(b for b in self.data['guardians'] if b['id'] == placement['id'])
            base_hf = b['healthX'] * (1 + risk * c['riskHealthStep'])
            base_af = b['attackX'] * (1 + risk * c['riskAttackStep'])
            unit = dict(id='boss-' + str(i), kind=b['id'], role=placement['role'], name=b['name'], gimmick=b['gimmick'], pickGimmick='none', pos=placement['post'], next=None, weight=math.floor(b['weight'] * self.row['bossScale'] + .5), baseHealth=c['bossBaseHealth'], baseAttack=c['bossBaseAttack'], healthCoeff=c['bossHealthWeightCoeff'], attackCoeff=c['bossAttackWeightCoeff'], healthScale=1, attackScale=1, baseHealthFactor=base_hf, baseAttackFactor=base_af, healthFactor=1, attackFactor=1, hp=1, traits=[], visionRange=self.rules['guardianCombat']['visionRange'], targetPieceId=None, history=[], lastRoll=None)
            if b['kind'] == 'monster':
                m_scale = max(0.0, self.row.get('bossScale', 1) - 1)
                unit.update(baseHealth=b['baseHealth'], baseAttack=b['baseAttack'], healthCoeff=0, attackCoeff=0,
                            baseHealthFactor=1 + m_scale * 0.55, baseAttackFactor=1 + m_scale * 0.45, visionRange=b['visionRange'])
            unit['healthFactor'] = unit['baseHealthFactor'] * diff['enemyHpScale']
            unit['attackFactor'] = unit['baseAttackFactor'] * diff['enemyAttackScale']
            unit['hp'] = self.stats(unit)['maxHp']; s['guards'].append(unit)
        base_specials = [dict(pos=t['pos'], type=t['type']) for t in board.get('specials', []) if t['pos'] not in walls]
        plans = [dict(tiles=deepcopy(base_specials), roundTraitId='calm')
                 for _ in range(self.data['gameMaster']['planCount'])]
        s['master'] = dict(index=0, cycle=self.data['gameMaster']['cycleTurns'], plans=plans)
        s['master_next'] = None
        self.update_enemy_intents()
        self.touch(); self.log(self.row['id'] + ' 출전')
        return True

    def draw_hand(self):
        s = self.state
        if s['phase'] != 'DRAW': return
        target = min(len(s['deck']), self.rules['handSize'])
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
        elif len(s['selected']) < self.rules['sticksPerToss']: s['selected'].append(uid)
        self.touch()

    def swap(self):
        s = self.state
        if s['phase'] != 'SELECT' or not s['selected'] or s['swaps'] <= 0 or s.get('rolled'): return
        out = list(s['selected']); s['hand'] = [i for i in s['hand'] if i not in out]
        s['draw'] = self.shuffle(s['draw'] + out); s.update(selected=[], last_draw=[], phase='DRAW', swaps=s['swaps'] - 1); self.touch()

    def front_probability(self, uid, bonus=0.0):
        if uid is None:
            return min(1.0, max(0.0, .5 + bonus))
        item = self.item(uid)
        base = self.sticks[item['type']].get('pFlat', .5)
        return min(1.0, max(0.0, base + self.sum_trait('pFlatDelta') + bonus))

    def combo_prob_bonus(self, items):
        real = [uid for uid in items if uid is not None]
        if not real:
            return 0.0
        combo = self.poker(real, partial=True)
        return float(combo.get('probBonus', 0.0)) if combo else 0.0

    def _face_branches(self, items, fixed_faces=None, prob_bonus=0.0):
        if fixed_faces is None:
            fixed = {}
        elif isinstance(fixed_faces, dict):
            fixed = fixed_faces
        else:
            fixed = dict(enumerate(fixed_faces))
        free_indices = [i for i in range(len(items)) if i not in fixed]
        chances = [self.front_probability(items[i], prob_bonus) for i in free_indices]
        for tail in product(('back', 'flat'), repeat=len(chances)):
            probability = math.prod(chance if face == 'flat' else 1 - chance
                                    for face, chance in zip(tail, chances))
            if probability > 0:
                faces = [None] * len(items)
                for idx, face in fixed.items():
                    faces[idx] = face
                for idx, face in zip(free_indices, tail):
                    faces[idx] = face
                yield faces, probability

    def hand_for(self, items, faces):
        count = faces.count('flat')
        uid = items[faces.index('flat')] if count == 1 else None
        back = uid is not None and self.sticks[self.item(uid)['type']].get('marked', False)
        return self.hands['backdo'] if back else next(h for h in self.hands.values() if h['flats'] == count and not h.get('markedOnly'))

    def combo_table(self):
        rules = self.data['coinRules']
        return [dict(row, probBonus=float(row.get('probBonus', 0.0))) for row in rules['poker']
                if not rules.get('matchCountOnly') or row['id'] in ('four', 'three', 'pair')]

    def toggle_hints(self):
        self.state['hints_off'] = not self.state.get('hints_off', False)
        self.touch()

    def poker(self, items, partial=False):
        rules = self.data['coinRules']
        ranks = [self.sticks[self.item(uid)['type']]['rank'] for uid in items]
        if not ranks or len(ranks) > 4 or (not partial and len(ranks) != 4):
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
            elif len(values) == 4 and not matches_only and max(values) - min(values) == 3: key = 'straight'
            else: continue
            priority = order.get(key, len(order))
            if priority < best:
                best, joker_ranks = priority, replacements
        return dict(rules['poker'][best], jokerRanks=list(joker_ranks)) if best < len(order) else None

    def hand_synergy(self):
        s = self.state
        rules = self.data['coinRules']
        poker_rows = rules['poker']
        order = {row['id']: i for i, row in enumerate(poker_rows)}
        matches_only = rules.get('matchCountOnly', False)
        capacity = self.rules['sticksPerToss']
        chosen = list(s.get('rolled', [])) + list(s.get('selected', []))
        unselected = [uid for uid in s['hand'] if uid not in s['selected']]
        rank_of = lambda uid: self.sticks[self.item(uid)['type']]['rank']
        counts, jokers = {}, 0
        for uid in chosen:
            r = rank_of(uid)
            if r is None:
                jokers += 1
            else:
                counts[r] = counts.get(r, 0) + 1
        best_count = max(counts.values(), default=0)
        match_count = min(4, best_count + jokers) if chosen else 0
        combo = self.poker(chosen, partial=True)
        tier_map = {'four': 4, 'straight': 3, 'three': 3, 'twoPair': 2, 'pair': 2}
        tier = tier_map.get(combo['id'], 1 if chosen else 0) if combo else (1 if chosen else 0)
        lead_ranks = []
        if best_count > 0:
            lead_ranks = [r for r, c in counts.items() if c == best_count]
        elif jokers > 0:
            h_counts = {}
            for uid in unselected:
                r = rank_of(uid)
                if r is not None:
                    h_counts[r] = h_counts.get(r, 0) + 1
            top = max(h_counts.values(), default=0)
            lead_ranks = [r for r, c in h_counts.items() if c == top]
        matched_uids = set()
        if combo:
            if combo['id'] in ('straight', 'twoPair'):
                matched_uids.update(s['selected'])
            elif match_count >= 2:
                for uid in s['selected']:
                    r = rank_of(uid)
                    if r is None or r in lead_ranks:
                        matched_uids.add(uid)
        rem = max(0, capacity - len(chosen))
        best_reach = None
        alt_no_joker = None
        reach_by_uid = {}
        if rem > 0 and len(unselected) >= rem:
            need_cnt = {'four': 4, 'three': 3, 'pair': 2}
            for extra in combinations(unselected, rem):
                all_uids = chosen + list(extra)
                cand = self.poker(all_uids)
                if not cand:
                    continue
                prio = order.get(cand['id'], len(order))
                uses_joker = any(rank_of(uid) is None for uid in extra)
                entry = dict(combo=cand, prio=prio, extra=extra, uses_joker=uses_joker)
                if best_reach is None or prio < best_reach['prio'] or (prio == best_reach['prio'] and not uses_joker and best_reach['uses_joker']):
                    best_reach = entry
                if not uses_joker and (alt_no_joker is None or prio < alt_no_joker['prio']):
                    alt_no_joker = entry
                if cand['id'] in need_cnt:
                    all_ranks = [rank_of(uid) for uid in all_uids]
                    replacements = iter(cand['jokerRanks'])
                    resolved = [next(replacements) if r is None else r for r in all_ranks]
                    core_ranks = {r for r in resolved if resolved.count(r) >= need_cnt[cand['id']]}
                    contrib = [uid for uid in extra if rank_of(uid) is None or rank_of(uid) in core_ranks]
                else:
                    contrib = list(extra)
                for uid in contrib:
                    prev = reach_by_uid.get(uid)
                    if prev is None or prio < prev['prio'] or (prio == prev['prio'] and not uses_joker and prev['uses_joker']):
                        reach_by_uid[uid] = entry
        recommended = {}
        cur_prio = order.get(combo['id'], len(order)) if combo else len(order)
        if 1 <= len(chosen) < capacity:
            for uid in unselected:
                r = rank_of(uid)
                immediate = self.poker(chosen + [uid], partial=True)
                nxt = tier_map.get(immediate['id'], 1) if immediate else 1
                re = reach_by_uid.get(uid)
                r_combo = re['combo'] if re else None
                r_prio = re['prio'] if re else len(order)
                if r is None:
                    if r_combo and r_prio < cur_prio:
                        r_name = r_combo['name']
                        lbl = f'조커·{r_name}!' if (rem == 1 or r_combo['id'] in ('four', 'three', 'straight', 'twoPair')) else f'조커→{r_name}'
                        recommended[uid] = dict(kind='joker', next=max(nxt, tier_map.get(r_combo['id'], 2)),
                                                reach_id=r_combo['id'], reach_name=r_name, uses_joker=True, label=lbl)
                    else:
                        recommended[uid] = dict(kind='joker', next=nxt, reach_id=immediate['id'],
                                                reach_name=immediate['name'], uses_joker=True,
                                                label=f"조커·{immediate['name']}!")
                elif r in lead_ranks:
                    imm = immediate['name']
                    if r_combo and r_prio < order.get(immediate['id'], len(order)):
                        lbl = f'{r} {imm}→{r_combo["name"]}'
                    else:
                        lbl = f'{r} {imm}'
                    recommended[uid] = dict(kind='match', rank=r, next=nxt,
                                            reach_id=r_combo['id'] if r_combo else None,
                                            reach_name=r_combo['name'] if r_combo else imm,
                                            uses_joker=bool(re and re['uses_joker']), label=lbl)
                elif r_combo and r_prio < cur_prio and (not matches_only or r_combo['id'] in ('four', 'three', 'pair')):
                    is_step_up = best_reach is not None and r_prio <= best_reach['prio']
                    if is_step_up:
                        lbl = f'{r}→{r_combo["name"]}'
                        recommended[uid] = dict(kind='reach', rank=r, next=tier_map.get(r_combo['id'], 2),
                                                reach_id=r_combo['id'], reach_name=r_combo['name'],
                                                uses_joker=bool(re and re['uses_joker']), label=lbl)
        opening_hint = None
        if not chosen and s['hand']:
            if best_reach:
                cid = best_reach['combo']['id']
                b_ranks = [rank_of(uid) for uid in best_reach['extra'] if rank_of(uid) is not None]
                top_r = max(set(b_ranks), key=lambda x: (b_ranks.count(x), x)) if b_ranks else None
                if cid in ('four', 'three', 'pair') and top_r is not None:
                    b_uids = {uid for uid in best_reach['extra'] if rank_of(uid) == top_r or rank_of(uid) is None}
                else:
                    b_uids = set(best_reach['extra'])
                opening_hint = dict(
                    rank=top_r, count=len(b_uids), uids=b_uids,
                    combo_id=cid, combo_name=best_reach['combo']['name'],
                    uses_joker=best_reach['uses_joker'],
                    alt_name=alt_no_joker['combo']['name'] if (best_reach['uses_joker'] and alt_no_joker) else None,
                )
            else:
                h_counts, h_jokers = {}, 0
                for uid in s['hand']:
                    r = rank_of(uid)
                    if r is None:
                        h_jokers += 1
                    else:
                        h_counts[r] = h_counts.get(r, 0) + 1
                top_rank, top_c = None, 0
                for r, c in h_counts.items():
                    if c > top_c or (c == top_c and (top_rank is None or r > top_rank)):
                        top_rank, top_c = r, c
                if top_rank is not None and top_c + h_jokers >= 2:
                    uids = {uid for uid in s['hand'] if rank_of(uid) == top_rank or (top_c < 2 and rank_of(uid) is None)}
                    candidate = self.poker(list(uids)[:capacity], partial=True)
                    opening_hint = dict(rank=top_rank, count=min(4, top_c + h_jokers), uids=uids,
                                        combo_id=candidate['id'], combo_name=candidate['name'], uses_joker=top_c < 2, alt_name=None)
        guide = ''
        if len(chosen) < capacity and best_reach:
            rc = best_reach['combo']
            cur_name = combo['name'] if combo else '단일'
            if best_reach['uses_joker']:
                if alt_no_joker:
                    ac = alt_no_joker['combo']
                    guide = f"{cur_name} → 조커 사용 시 {rc['name']} · 없이 {ac['name']} 가능"
                else:
                    guide = f"{cur_name} → 조커 포함 시 {rc['name']} 완성 가능"
            elif combo and best_reach['prio'] < cur_prio:
                guide = f"{cur_name} → {rc['name']} 승격 가능"
            elif not chosen:
                guide = f"도달 가능 최고 족보: {rc['name']}"
            else:
                guide = f"현재 {cur_name} 유지 · {rc['name']} 완성 가능"
        has_marked = any(self.sticks[self.item(uid)['type']].get('marked', False) for uid in chosen)
        if s.get('hints_off'):
            recommended, opening_hint, guide = {}, None, ''
        return dict(chosen=chosen, total=len(chosen), match_count=match_count, tier=tier, lead_ranks=lead_ranks,
                    matched_uids=matched_uids, recommended=recommended, opening_hint=opening_hint, combo=combo,
                    has_marked=has_marked, best_reach=best_reach, alt_no_joker=alt_no_joker, guide=guide)

    @staticmethod
    def _round_score(value):
        return math.floor(value + 0.5) if value >= 0 else -math.floor(-value + 0.5)

    def yut_multipliers(self, hand, one_shot=False, streak=False, stacked=False, shortcut=False):
        bonus = self.rules['scoring']['bonusHands']
        applied = [dict(id=hand['id'], name=hand['name'], mult=float(hand['mult']))]
        for flag, key in ((one_shot, 'oneShot'), (streak, 'streak'), (stacked, 'piggyback'), (shortcut, 'shortcut')):
            if flag:
                entry = bonus[key]
                applied.append(dict(id=key, name=entry['name'], mult=float(entry['mult'])))
        total_mult = math.prod(entry['mult'] for entry in applied)
        return dict(hands=applied, mult=round(total_mult, 4))

    def enemy_reward(self, guard):
        scoring = self.rules['scoring']
        definition = next((b for b in self.data['guardians'] if b['id'] == guard['kind']), None)
        if definition and 'scoreReward' in definition:
            return int(definition['scoreReward'])
        rewards = scoring.get('enemyRewards', {})
        if guard['kind'] in rewards:
            return int(rewards[guard['kind']])
        return int(scoring.get('defaultEnemyReward', 40) if guard.get('role') == 'monster' else scoring.get('defaultBossReward', 100))

    def is_shortcut_entry(self, origin, arrival):
        if arrival is None or arrival == 'END' or origin == arrival:
            return False
        phys_arr = self.physical(arrival)
        branch_nodes = set(self.board.get('branchOnStop', {}).keys())
        if arrival in branch_nodes or phys_arr in branch_nodes:
            return True
        node = next((n for n in self.board['nodes'] if n['id'] == arrival), None)
        if node and node.get('tag') in ('center', 'shortcut'):
            return True
        is_diag = lambda pos: bool(pos) and (str(pos).startswith(('a', 'b')) or pos == 'C')
        return not is_diag(origin) and is_diag(arrival)

    def cell_result(self, arrival, steps=0, battle=None):
        scoring = self.rules['scoring']
        if battle is not None:
            if not battle.get('win'):
                return dict(kind='enemy', label=f"{battle['boss']} 패배", value=0)
            kind = 'enemy' if battle.get('role') == 'monster' else 'boss'
            return dict(kind=kind, label=battle['boss'], value=int(battle['reward']))
        if arrival == 'END':
            return dict(kind='finish', label='완주', value=int(scoring['finishReward']))
        if steps <= 0:
            return dict(kind='none', label='이동 없음', value=0)
        if arrival is not None:
            tile = next((t for t in self.plan_now()['tiles'] if self.same(t['pos'], arrival)), None)
            if tile:
                effect = next(t for t in self.data['specialTiles'] if t['id'] == tile['type'])
                return dict(kind='special', label=effect['name'], value=int(effect.get('scoreValue', 0)), tile=effect)
        per_step = int(scoring['normalPerStep'])
        return dict(kind='normal', label=f'일반 칸 ({steps}칸)', value=steps * per_step)

    def calculate(self, pending, piece=None, size=1, steps=0, arrival=None, origin=None, battle=None):
        hand = pending['hand']
        one_shot = bool(pending.get('one_shot', pending.get('rethrows_used', 0) == 0))
        streak = bool(pending.get('streak', False))
        stacked = size >= 2
        shortcut = self.is_shortcut_entry(origin, arrival)
        ym = self.yut_multipliers(hand, one_shot=one_shot, streak=streak, stacked=stacked, shortcut=shortcut)
        cell = self.cell_result(arrival, steps=steps, battle=battle)
        gain = self._round_score(ym['mult'] * cell['value'])
        return dict(
            yut_mult=ym['mult'],
            hands=ym['hands'],
            cell_value=cell['value'],
            cell_kind=cell['kind'],
            cell_label=cell['label'],
            gain=gain,
        )

    def score_preview(self, hand_id=None):
        s = self.state
        pending = s.get('pending')
        phase = s['phase']
        g = self.active()
        size = len(g['ids']) if g else 1
        if pending and pending.get('hand'):
            hand = pending['hand']
            items = list(pending['items'])
            one_shot = bool(pending.get('one_shot', pending.get('rethrows_used', 0) == 0))
            streak = bool(pending.get('streak', False))
        elif phase == 'RETHROW' and s.get('rolled'):
            items = list(s['rolled'])
            hand = self.hand_for(items, s['roll_faces'])
            one_shot = s.get('rethrows_used', 0) == 0
            streak = s.get('last_roll') is not None and s.get('last_roll') == hand['id']
        else:
            syn = self.hand_synergy()
            items = list(syn['chosen'])
            hid = hand_id or 'geol'
            hand = self.hands.get(hid) or self.hands.get('geol') or next(iter(self.hands.values()))
            one_shot = True
            streak = s.get('last_roll') is not None and s.get('last_roll') == hand['id']
        combo = self.poker(items, partial=True) if items else None
        prob_bonus = self.combo_prob_bonus(items)
        ym = self.yut_multipliers(hand, one_shot=one_shot, streak=streak, stacked=size >= 2, shortcut=False)
        steps = abs(hand['move'])
        per_step = int(self.rules['scoring']['normalPerStep'])
        cell_value = steps * per_step
        cell_label = f'일반 {steps}칸'
        gain = self._round_score(ym['mult'] * cell_value)
        remain = max(1, (s.get('target') or 1) - (s.get('score') or 0))
        target_ratio = gain / remain if s.get('target', 0) > 0 else 0.0
        tier = 4 if combo and combo['id'] == 'four' else 3 if combo and combo['id'] in ('three', 'straight') else 2 if combo else (1 if items else 0)
        return dict(
            hand=hand, combo=combo, prob_bonus=prob_bonus, items=items,
            yut_mult=ym['mult'], hands=ym['hands'],
            cell_value=cell_value, cell_label=cell_label,
            gain=gain, target_ratio=target_ratio, tier=tier,
        )

    def _forced_faces(self, items, forced):
        count = len(items)
        if forced == 'backdo' and not any(self.sticks[self.item(uid)['type']].get('marked') for uid in items):
            raise ValueError('빽도 고정에는 표시 코인이 필요합니다.')
        faces = ['back'] * count
        order = sorted(range(count), key=lambda i: bool(self.sticks[self.item(items[i])['type']].get('marked')))
        if forced == 'backdo':
            faces[order[-1]] = 'flat'
        else:
            for i in order[:self.hands[forced]['flats']]:
                faces[i] = 'flat'
        return faces

    def toss(self, forced=None):
        s = self.state
        items = [uid for uid in s['hand'] if uid in s['selected']]
        count = self.rules['sticksPerToss']
        if s['phase'] != 'SELECT' or len(items) != count or s['tosses'] <= 0:
            return False
        bonus = self.combo_prob_bonus(items)
        faces = self._forced_faces(items, forced) if forced else [
            'flat' if self.random() < self.front_probability(uid, bonus) else 'back' for uid in items
        ]
        s['hand'] = [uid for uid in s['hand'] if uid not in items]
        s['rolled'] = list(items)
        s['roll_faces'] = list(faces)
        s['locked'] = [False] * count
        s['rethrows_left'] = max(0, int(self.rules.get('rethrowsPerTurn', 2)))
        s['rethrows_used'] = 0
        s['used'].extend(items)
        s.update(selected=[], last_draw=[], roll_batch=dict(items=list(items), faces=list(faces)), phase='RETHROW')
        self.touch()
        return True

    def toggle_lock(self, index):
        s = self.state
        if s['phase'] != 'RETHROW' or not (0 <= index < len(s.get('rolled', []))):
            return False
        s['locked'][index] = not s['locked'][index]
        self.touch()
        return True

    def rethrow(self, forced=None):
        s = self.state
        if s['phase'] != 'RETHROW' or s.get('rethrows_left', 0) <= 0:
            return False
        rolled = s.get('rolled', [])
        locked = s.get('locked', [])
        unlocked = [i for i in range(len(rolled)) if not locked[i]]
        if not unlocked:
            return False
        bonus = self.combo_prob_bonus(rolled)
        if forced:
            forced_faces = self._forced_faces(rolled, forced)
            for i in unlocked:
                s['roll_faces'][i] = forced_faces[i]
        else:
            for i in unlocked:
                s['roll_faces'][i] = 'flat' if self.random() < self.front_probability(rolled[i], bonus) else 'back'
        s['rethrows_left'] -= 1
        s['rethrows_used'] += 1
        s['roll_batch'] = dict(items=[rolled[i] for i in unlocked], faces=[s['roll_faces'][i] for i in unlocked])
        self.touch()
        return True

    def confirm_toss(self):
        s = self.state
        count = self.rules['sticksPerToss']
        if s['phase'] != 'RETHROW' or len(s.get('rolled', [])) != count:
            return False
        items, faces = s['rolled'][:], s['roll_faces'][:]
        hand = self.hand_for(items, faces)
        prev_roll = s.get('last_roll')
        one_shot = s.get('rethrows_used', 0) == 0
        streak = prev_roll is not None and prev_roll == hand['id']
        s.update(turn=s['turn'] + 1, tosses=s['tosses'] - 1, feedback=[], enemies=[], events=[])
        s['pending'] = dict(items=items, faces=faces, hand=hand, route=None,
                            rethrows_used=s.get('rethrows_used', 0), one_shot=one_shot, streak=streak)
        s['last_roll'] = hand['id']
        s['roll_detail'] = dict(turn=s['turn'], items=items, faces=faces, rethrows_used=s.get('rethrows_used', 0))
        if hand['id'] in self.rules['extraTossOn']:
            s['tosses'] += 1
        can_back = lambda g: g is not None and g['pos'] is not None and bool(g['history'])
        if hand['move'] < 0 and not can_back(self.active()):
            fallback = sorted(filter(can_back, self.living()), key=lambda g: (-self.weight(g), g['id']))
            if fallback: s['active'] = fallback[0]['id']
        if hand['move'] < 0 and not can_back(self.active()):
            s['roll_detail'].update(skipped='돌아갈 말 없음')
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

        walls = set(self.obstacles)
        for route in self.board['routes'].values():
            for a, b in zip(route, route[1:]):
                if 'END' not in (a, b) and a != b and a not in walls and b not in walls:
                    join(a, b)
        if player:
            for pos in list(edges['0']):
                edges[pos].remove('0')
            edges['J'] = ['G'] if 'J' not in walls and 'G' not in walls else []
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
        """Pieces never die in rules v2 §7; keep dead flags cleared."""
        for p in self.state['pieces']:
            p['dead'] = False

    def _catch_group(self, group):
        """Return a defeated group to off-board waiting state with full HP (rules v2 §7 잡힘)."""
        s = self.state
        group.update(pos=None, route='outer', history=[])
        for i in group['ids']:
            p = s['pieces'][i]
            p['dead'] = False
            p['attackFactor'] = 1
            p['healthFactor'] = 1
            p['hp'] = self.stats(p)['maxHp']

    def damage(self, group, amount):
        for i in sorted(group['ids'], key=lambda i: (self.state['pieces'][i]['weight'], i)):
            p = self.state['pieces'][i]; hit = min(p['hp'], amount); p['hp'] -= hit; amount -= hit
            if amount <= 0: break

    def apply_tile(self, group):
        if not group['ids'] or group['pos'] is None:
            return None
        s = self.state
        tile = next((t for t in self.plan_now()['tiles'] if self.same(t['pos'], group['pos'])), None)
        if not tile:
            return None
        effect = next(t for t in self.data['specialTiles'] if t['id'] == tile['type'])
        p = s['pieces'][self.carrier(group)]
        hp_before, speed_before = p['hp'], p['moveBonus']
        p['hp'] = max(1, min(self.stats(p)['maxHp'], p['hp'] + effect.get('heal', 0) - effect.get('damage', 0)))
        p['moveBonus'] = min(3, p['moveBonus'] + effect.get('speed', 0))
        self.log('특수칸 ' + effect['name'])
        return dict(
            tile=effect,
            scoreValue=int(effect.get('scoreValue', 0)),
            hpBefore=hp_before,
            hpAfter=p['hp'],
            maxHp=self.stats(p)['maxHp'],
            speedChanged=p['moveBonus'] != speed_before,
            positive=int(effect.get('scoreValue', 0)) > 0 or p['hp'] > hp_before or p['moveBonus'] > speed_before,
        )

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
        before_hp, before_b = hp(), boss['hp']

        def player_attack():
            standing = [i for i in group['ids'] if s['pieces'][i]['hp'] > 0]
            attack = sum(self.stats(dict(s['pieces'][i], weight=math.floor(s['pieces'][i]['weight'] * rules['pressure'])))['attack']
                         for i in standing)
            if boss['gimmick'] == 'supportResonance':
                attack = math.floor(attack * (1.25 if len(group['ids']) >= 2 else c['shortcutSoloDamageX']))
            if boss['gimmick'] == 'gateArmor':
                attack = math.floor(attack * c['gateDamageX'])
            if boss['gimmick'] == 'chipShield':
                attack -= 10
            return max(1, attack)

        def enemy_attack():
            damage = self.stats(boss)['attack']
            if boss['gimmick'] in ('lastStand', 'gateArmor') and boss['hp'] <= self.stats(boss)['maxHp'] / 2:
                damage = math.floor(damage * 1.5)
            return max(1, damage)

        player_max_hp = sum(self.stats(s['pieces'][i])['maxHp'] for i in group['ids'])
        boss_max_hp = self.stats(boss)['maxHp']
        yield dict(type='telegraph', title=boss['name'], detail='적 선공' if boss_first else '전투 돌입',
                   pos=boss['pos'])
        player_turn = not boss_first
        while hp() > 0 and boss['hp'] > 0:
            if player_turn:
                old = boss['hp']
                damage = min(old, max(1, math.floor(player_attack())))
                boss['hp'] -= damage
                event = dict(type='strike', side='player', damage=damage, before=old, after=boss['hp'], maxHp=boss_max_hp, pos=boss['pos'], id=boss['id'], sprite=boss['kind'])
            else:
                old = hp()
                damage = min(old, enemy_attack())
                self.damage(group, damage)
                event = dict(type='strike', side='enemy', damage=damage, before=old, after=hp(), maxHp=player_max_hp, pos=boss['pos'], id=group['id'], defeated=list(group['ids']) if hp() <= 0 else [])
            events.append(event)
            yield event
            player_turn = not player_turn
        won = boss['hp'] == 0 and hp() > 0
        caught = not won
        reward = self.enemy_reward(boss) if won else 0
        player_after = hp()
        if won:
            for i in group['ids']:
                if s['pieces'][i]['hp'] <= 0:
                    s['pieces'][i]['hp'] = 1
            player_after = hp()
            s['tosses'] += self.rules['captureExtraToss']
        else:
            self._catch_group(group)
        result = dict(group=group_name, survivors=self.name(group), boss=boss['name'], boss_first=boss_first,
                      player_before=before_hp, player_after=player_after, boss_before=before_b, boss_after=boss['hp'],
                      win=won, caught=caught, reward=reward, events=events)
        s['events'].append(result)
        yield dict(type='battleEnd', title=boss['name'], pos=boss['pos'], delta=reward, win=won, caught=caught)
        return result

    def _scout_plan(self, enemy):
        """Return (target_group, shortest_path) for a live scout avoiding walls/0/J/G, or (None, None)."""
        if enemy.get('kind') != 'scout' or enemy.get('hp', 0) <= 0:
            return None, None
        s = self.state
        targets = [g for g in self.living() if g['pos'] not in (None, '0', 'J', 'G', 'END')]
        if not targets:
            return None, None
        blocked = ({'0', 'J', 'G', 'END'} | set(self.obstacles)
                   | {b['pos'] for b in s['guards'] if b is not enemy and b['hp'] > 0})
        visible = []
        for g in targets:
            path = self.board_path(enemy['pos'], g['pos'], blocked)
            if path and len(path) - 1 <= enemy['visionRange']:
                visible.append((len(path), g['id'], path, g))
        if not visible:
            return None, None
        _, _, path, target = min(visible, key=lambda v: v[:2])
        return target, path

    def update_enemy_intents(self):
        for guard in self.state.get('guards', []):
            if guard.get('kind') != 'scout' or guard.get('hp', 0) <= 0:
                guard['next'] = None
                continue
            _, path = self._scout_plan(guard)
            guard['next'] = path[1] if path and len(path) > 1 else None

    def enemy_phase(self):
        return self.finish_steps(self.enemy_steps())

    def enemy_steps(self):
        s, reports = self.state, []
        for enemy in [b for b in s['guards'] if b['kind'] == 'scout' and b['hp'] > 0]:
            target, path = self._scout_plan(enemy)
            report = dict(name=enemy['name'], origin=enemy['pos'], arrival=enemy['pos'], hand=None,
                          path=[], battle=None, target=None)
            enemy['targetPieceId'] = None
            if target is not None and path:
                enemy['targetPieceId'] = target['ids'][0]
                report['target'] = enemy['targetPieceId']
                if len(path) > 1:
                    start, enemy['pos'] = enemy['pos'], path[1]
                    report.update(arrival=enemy['pos'], path=[enemy['pos']])
                    yield dict(type='step', id=enemy['id'], origin=start, pos=enemy['pos'], enemy=True,
                               title=f"{enemy['name']} · 말 {self.name(target)} 추적")
                contact = next((g for g in self.living() if g['pos'] == enemy['pos']), None)
                if contact is not None:
                    report['battle'] = yield from self.fight_steps(contact, enemy, True)
            reports.append(report)
        s['enemies'] = reports
        self.update_enemy_intents()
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
            blocked = set(self.obstacles)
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

    def _plan_master_change(self, target_turn):
        s = self.state
        all_kinds = [t['id'] for t in self.data['specialTiles']]
        pool = [k for k in self.row.get('tileKinds', []) if k in all_kinds]
        if len(pool) < 2:
            pool = all_kinds
        tiles = self.plan_now()['tiles']
        if tiles:
            tile = tiles[int(self.random() * len(tiles))]
            pos, old_type = tile['pos'], tile['type']
            choices = [k for k in pool if k != old_type] or pool
            new_type = choices[int(self.random() * len(choices))]
        else:
            walls = set(self.obstacles)
            guard_posts = {b['pos'] for b in s['guards'] if b['hp'] > 0}
            forbidden = {'0', 'J', 'G', 'END'} | walls | guard_posts
            candidates = [n['id'] for n in self.board['nodes'] if 'aliasOf' not in n and n['id'] not in forbidden]
            if not candidates:
                return None
            pos, old_type = candidates[int(self.random() * len(candidates))], None
            new_type = pool[int(self.random() * len(pool))]
        name = next(t['name'] for t in self.data['specialTiles'] if t['id'] == new_type)
        return dict(turn=target_turn, pos=pos, type=new_type, old_type=old_type, name=name)

    def master_phase(self):
        s = self.state
        master = s.get('master')
        if not master:
            return None
        cycle = max(1, int(master.get('cycle', 3)))
        turn = s['turn']
        if turn > 0 and turn % cycle == 0:
            planned = s.get('master_next')
            change = planned if (planned and planned.get('turn') == turn) else self._plan_master_change(turn)
            s['master_next'] = None
            if not change:
                return None
            tiles = self.plan_now()['tiles']
            existing = next((t for t in tiles if t['pos'] == change['pos']), None)
            if existing is not None:
                existing['type'] = change['type']
            else:
                tiles.append(dict(pos=change['pos'], type=change['type']))
            self.log(f"마스터: {change['pos']} → {change['name']}")
            return dict(kind='apply', change=change)
        if cycle >= 2 and (turn + 1) % cycle == 0:
            change = self._plan_master_change(turn + 1)
            s['master_next'] = change
            if change:
                self.log(f"마스터 예고({change['turn']}턴): {change['pos']} → {change['name']}")
                return dict(kind='announce', change=change)
        return None

    def preview(self, route=None):
        if self.state['phase'] != 'MOVE': return None
        clone = Game(self.data, self.state['seed'], maps_dir=self._maps_dir)
        clone._maps = self._maps
        clone.state = deepcopy(self.state)
        result = clone._move(route)
        return dict(revision=self.state['revision'], state=clone.state, **result)

    def _move(self, route=None):
        return self.finish_steps(self.move_steps(route))

    def move_steps(self, route=None):
        s, g = self.state, self.active()
        if s['phase'] != 'MOVE' or g is None:
            return None
        s['phase'] = 'RESOLVE'
        origin_start = g['pos']
        initial_size = len(g['ids'])
        before, before_score, group_name = self.weight(g), s['score'], self.name(g)
        detail = s['roll_detail']
        planned = [] if detail.get('skipped') else self.movement(g, route)
        path = []
        landing_battle = None
        if detail.get('skipped'):
            value = self.calculate(s['pending'], size=initial_size, steps=0, arrival=g['pos'], origin=origin_start)
            self.change('이동 없음', 0, detail['skipped'], 'settled')
            yield dict(type='score', title=detail['skipped'], value=value, delta=0)
        else:
            p = s['pieces'][self.carrier(g)]
            old_max = self.stats(p)['maxHp']
            p['attackFactor'], p['healthFactor'] = s['pending']['hand']['attackX'], s['pending']['hand']['healthX']
            self.grow(p, 0, old_max)
            boss = self.boss_at(g['pos'])
            caught = False
            if boss:
                res = yield from self.fight_steps(g, boss)
                landing_battle = dict(boss=boss['name'], role=boss['role'], win=res['win'], reward=res['reward'], caught=res.get('caught', False))
                caught = not res['win']
            for step in planned:
                if caught or not g['ids'] or step['pos'] == 'END':
                    break
                origin = g['pos']
                if s['pending']['hand']['move'] < 0:
                    g['history'].pop()
                else:
                    g['history'].append(dict(pos=g['pos'], route=g['route']))
                g.update(step); path.append(step)
                landing_battle = None
                yield dict(type='step', id=g['id'], origin=origin, pos=g['pos'], enemy=False)
                boss = self.boss_at(g['pos'])
                if boss:
                    res = yield from self.fight_steps(g, boss)
                    landing_battle = dict(boss=boss['name'], role=boss['role'], win=res['win'], reward=res['reward'], caught=res.get('caught', False))
                    if not res['win']:
                        caught = True
                        break
            partner = next((x for x in s['groups'] if x is not g and g['pos'] not in (None, 'END')
                            and self.same(x['pos'], g['pos'])), None) if g['ids'] and path else None
            if partner:
                g['ids'] = sorted(g['ids'] + partner['ids'])
                s['groups'].remove(partner)
                self.log('업기 ' + self.name(g))
            if g['ids'] and g['pos'] == 'G' and not self.boss_at('G'):
                yield dict(type='step', id=g['id'], origin='G', pos='END', enemy=False)
                g['pos'] = 'END'
                path.append(dict(pos='END', route=g['route']))
            if path and g['ids'] and g['pos'] != 'END' and landing_battle is None:
                tile_info = self.apply_tile(g)
                if tile_info and (tile_info['hpAfter'] != tile_info['hpBefore'] or tile_info['speedChanged']):
                    yield dict(type='tile', title=tile_info['tile']['name'], delta=0, detail=tile_info['tile']['effect'],
                               positive=tile_info['positive'], pos=g['pos'],
                               hpBefore=tile_info['hpBefore'], hpAfter=tile_info['hpAfter'], maxHp=tile_info['maxHp'])
            stacked_size = max(initial_size, len(g['ids']))
            moved_steps = len([st for st in path if st['pos'] != 'END'])
            value = self.calculate(
                s['pending'],
                piece=s['pieces'][self.carrier(g)] if g['ids'] else None,
                size=stacked_size,
                steps=moved_steps,
                arrival=g['pos'],
                origin=origin_start,
                battle=landing_battle,
            )
            delta = value['gain']
            s['score'] = max(0, s['score'] + delta)
            self.change(value['cell_label'], delta, s['pending']['hand']['name'], 'settled')
            yield dict(type='score', title=f"{s['pending']['hand']['name']} × {value['cell_label']}",
                       value=value, delta=delta, pos=g['pos'])
        arrival = g['pos']
        if not detail.get('skipped') and g['pos'] == 'END' and g['ids']:
            if s['score'] >= s['target']:
                for i in g['ids']:
                    s['pieces'][i]['settled'] = True
            else:
                g.update(pos=None, route='outer', history=[])
        detail.update(arrival=arrival, group=group_name, value=value, steps=len(path),
                      stationary_fight=not path and any(not e['boss_first'] for e in s['events']))
        if s['score'] < s['target']:
            yield from self.enemy_steps()
            decision = self.master_phase()
            if decision and decision['kind'] == 'apply':
                ch = decision['change']
                yield dict(type='tile', title='게임마스터', detail=f"{ch['pos']} → {ch['name']}", pos=ch['pos'], delta=0)
        alerts = self.data['presentation'].get('alerts')
        if (alerts and not s.get('low_score_warned') and s['target'] > 0 and 0 < s['tosses'] <= alerts['lateTosses']
                and s['score'] <= s['target'] * alerts['lowScoreRatio'] and self.living()):
            s['low_score_warned'] = True
            yield dict(type='alert', title='목표 점수 부족',
                       detail=f"{s['score']:,} / {s['target']:,}점 · 남은 투척 {s['tosses']}회")
        self.finish_turn(run_enemies=False)
        return dict(path=path, arrival=arrival, before=before, after=self.weight(g),
                    score_gain=s['score'] - before_score, group=group_name, value=value)

    def commit(self, projection):
        if not projection or self.state['phase'] != 'MOVE' or projection['revision'] != self.state['revision']: return False
        self.state = deepcopy(projection['state']); self.touch(); return True

    def finish_turn(self, run_enemies=True):
        s = self.state
        if s['phase'] == 'REWARD':
            return
        if run_enemies and s['score'] < s['target']:
            self.enemy_phase(); self.master_phase()
        if s.get('used'):
            s['draw'] = self.shuffle(s['draw'] + s['used'])
        s.update(selected=[], pending=None, rolled=[], roll_faces=[], locked=[], rethrows_left=0, rethrows_used=0, used=[])
        if s['score'] >= s['target']:
            scoring = self.rules['scoring']
            base_score = s['score']
            rem_tosses = max(0, s.get('tosses', 0))
            fast_mult = 1.0 + float(scoring.get('fastFinishPerToss', 0.1)) * rem_tosses
            final_score = self._round_score(base_score * fast_mult)
            s['score'] = final_score
            e = self.data['economy']; base = max(1, math.floor(self.row['baseReward'] * s['risk']['rewardX'] + .5)); overflow = max(0, s['score'] - s['target'])
            remaining = math.floor(rem_tosses * e['perRemainingToss'])
            interest = self.interest()
            bonus = overflow // self.config['overflowStep'] * self.config['overflowCoins']
            s['reward'] = dict(base=base, remaining=remaining, interest=interest, bonus=bonus,
                               total=base + remaining + interest + bonus, overflow=overflow,
                               base_score=base_score, fast_finish_mult=round(fast_mult, 2),
                               fast_finish_bonus=final_score - base_score, remaining_tosses=rem_tosses)
            s['phase'] = 'REWARD'
        else: s['phase'] = 'LOSE' if s['tosses'] <= 0 else 'DRAW'
        self.update_enemy_intents()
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
        if self.is_demo_last_round():
            if not s.get('demo_cycle'):
                s['phase'] = 'DEMO_END'  # 데모(1막 3라운드) 끝: 계속하기 → 무한 모드
                self.touch()
                return
            # 무한 모드: 1막 끝에서 회차를 올리고 1-1부터 다시
            s['demo_cycle'] += 1
            s['completed_rounds'] = []
            finished = False
        s['phase'] = 'WIN' if finished else 'CHOICE'
        self.touch()
        if not finished and destination == 'shop':
            self.enter_shop()
        elif not finished and destination == 'skip':
            self.advance_round(skip_shop=True)

    def deal_remove_offers(self):
        self.state['remove_offers'] = self.shuffle([i['uid'] for i in self.state['collection']])[:4]

    def enter_shop(self):
        if self.state['phase'] != 'CHOICE': return
        self.state.update(phase='SHOP', rerolls=0, round_refill_bought=False); self.roll_shop(opening=True); self.deal_remove_offers(); self.touch()

    def reroll_remove_offers(self):
        s = self.state
        if s['phase'] != 'SHOP' or len(s['collection']) <= self.rules['minDeckSize']:
            return False
        cost = self.price(self.data['economy'].get('removeRerollCost', 2))
        if s['coins'] < cost:
            return False
        s['coins'] -= cost
        self.deal_remove_offers()
        self.log(f'삭제 후보 4장 다시 뽑기 -{cost}냥')
        self.touch()
        return True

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

    def next_round_index(self):
        s = self.state
        if not s['select_rounds']:
            next_index = s['round'] + 1
            return next_index if next_index < len(self.rounds) else None
        act = self.row['act']
        return next((i for i, row in enumerate(self.rounds)
                     if row['act'] >= act and i not in s['completed_rounds']), None)

    def advance_round(self, skip_shop=False):
        s = self.state
        if s['phase'] != ('CHOICE' if skip_shop else 'SHOP'): return
        if not self.ready_for_next_round():
            return
        next_index = self.next_round_index()
        if next_index is None:
            return
        if skip_shop: s['coins'] += self.interest()
        s['round'] = next_index
        s.update(phase='ROUND' if s['select_rounds'] else 'TRAIT', risk=None, target=self.row['target'], score=0,
                 pieces=[], groups=[], guards=[], master=None, master_next=None, hand=[], draw=[], selected=[], rolled=[], roll_faces=[],
                 locked=[], rethrows_left=0, rethrows_used=0, used=[], pending=None,
                 feedback=[], enemies=[], events=[], last_roll=None, roll_detail=None)
        if not s['select_rounds']:
            self.offer_risks()
        self.touch()

    def toggle_deck(self, uid):
        s = self.state
        if s['phase'] != 'SHOP': return False
        if uid in s['deck']:
            if len(s['deck']) <= self.rules['minDeckSize']:
                return False
            s['deck'].remove(uid)
            self.touch()
            return True
        if len(s['deck']) >= s['capacity']:
            return False
        cost = self.price(self.data['economy'].get('equipDeckCost', 1))
        if s['coins'] < cost:
            return False
        s['coins'] -= cost
        s['deck'].append(uid)
        self.touch()
        return True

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
        if s['phase'] != 'SHOP' or len(s['collection']) <= self.rules['minDeckSize']: return False
        if not sell and s.get('remove_offers') and uid not in s['remove_offers']:
            return False
        cost = 0 if sell else self.price(self.data['economy']['removeStickCost'])
        if s['coins'] < cost: return False
        item = next((entry for entry in s['collection'] if entry['uid'] == uid), None)
        if item is None:
            return False
        s['coins'] += self.sale_refund(uid) if sell else -cost
        s['collection'].remove(item)
        s['deck'] = [i for i in s['deck'] if i != uid]
        s['remove_offers'] = [i for i in s.get('remove_offers', []) if i != uid]
        while len(s['deck']) < self.rules['minDeckSize']:
            reserve = next((entry['uid'] for entry in s['collection'] if entry['uid'] not in s['deck']), None)
            if reserve is None:
                break
            s['deck'].append(reserve)
        self.touch()
        return True

    def place(self, group, pos, route='outer'):
        if pos is not None and pos in set(self.obstacles):
            raise ValueError('벽 칸에는 배치할 수 없습니다.')
        if pos is not None and pos not in self.board['routes'][route]:
            raise ValueError('경로에 없는 칸입니다.')
        group.update(pos=pos, route=route, history=[])
        if pos is not None:
            group['history'] = [dict(pos=None if p == '0' else p, route=route) for p in self.board['routes'][route][:self.board['routes'][route].index(pos)]]
        self.update_enemy_intents()
        self.touch()

    def outcomes(self, items):
        bonus = self.combo_prob_bonus(items)
        rows = {key: dict(probability=0.0, mult=float(hand['mult'])) for key, hand in self.hands.items()}
        for faces, probability in self._face_branches(items, prob_bonus=bonus):
            hand = self.hand_for(items, faces)
            rows[hand['id']]['probability'] += probability
        return rows

    def display_distribution(self, items=None):
        """Five UI buckets; backdo is merged into do."""
        if items is None:
            probs = self.conditional_outcomes()['probs']
        else:
            bonus = self.combo_prob_bonus(items)
            probs = dict.fromkeys(self.hands, 0.0)
            for faces, weight in self._face_branches(items, prob_bonus=bonus):
                probs[self.hand_for(items, faces)['id']] += weight
        return {key: probs[key] + (probs.get('backdo', 0.0) if key == 'do' else 0.0)
                for key in ('do', 'gae', 'geol', 'yut', 'mo')}

    def conditional_outcomes(self):
        """Exact yut-hand probabilities with number-combo bonus and locked sticks."""
        s = self.state
        capacity = self.rules['sticksPerToss']
        pending = s.get('pending')
        if pending and pending.get('hand'):
            hid = pending['hand']['id']
            probs = {key: (1.0 if key == hid else 0.0) for key in self.hands}
            has_marked = any(self.sticks[self.item(uid)['type']].get('marked', False) for uid in pending['items'])
            bonus = self.combo_prob_bonus(pending['items'])
            return dict(
                probs=probs,
                prob_bonus=bonus,
                show_backdo=has_marked or hid == 'backdo',
                condition=f"확정 · {pending['hand']['name']}",
                is_exact=True,
                filled=len(pending['items']),
                selected=0,
                assumed=0,
            )
        if s['phase'] == 'RETHROW' and s.get('rolled'):
            rolled = list(s['rolled'])
            roll_faces = list(s['roll_faces'])[:len(rolled)]
            locked = list(s.get('locked', [False] * len(rolled)))
            bonus = self.combo_prob_bonus(rolled)
            if s.get('rethrows_left', 0) <= 0 or all(locked):
                fixed = dict(enumerate(roll_faces))
                cond = '확정 대기'
            else:
                fixed = {i: roll_faces[i] for i, is_locked in enumerate(locked) if is_locked}
                cond = f"고정 {len(fixed)}장 · 다시 던지기 {s['rethrows_left']}회"
            probs = dict.fromkeys(self.hands, 0.0)
            for faces, weight in self._face_branches(rolled, fixed, prob_bonus=bonus):
                probs[self.hand_for(rolled, faces)['id']] += weight
            return dict(
                probs=probs,
                prob_bonus=bonus,
                show_backdo=probs.get('backdo', 0.0) > 0.0,
                condition=cond,
                is_exact=True,
                filled=len(rolled),
                selected=0,
                assumed=0,
            )
        selected = list(s.get('selected', []))
        assumed = capacity - len(selected)
        bonus = self.combo_prob_bonus(selected)
        probs = dict.fromkeys(self.hands, 0.0)
        slots = selected + [None] * assumed
        for faces, weight in self._face_branches(slots, prob_bonus=bonus):
            probs[self.hand_for(slots, faces)['id']] += weight
        parts = []
        if selected:
            parts.append(f'선택 {len(selected)}장')
        if bonus > 0:
            parts.append(f'앞면 +{round(bonus * 100)}%p')
        if assumed:
            parts.append(f'빈 {assumed}칸')
        return dict(
            probs=probs,
            prob_bonus=bonus,
            show_backdo=probs.get('backdo', 0.0) > 0.0,
            condition=' · '.join(parts),
            is_exact=(assumed == 0),
            filled=0,
            selected=len(selected),
            assumed=assumed,
        )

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

    def piggyback_plan(self):
        units = self.living()
        deployed = sorted((g for g in units if g['pos'] is not None), key=lambda g: (-self.weight(g), g['id']))
        reserves = sorted((g for g in units if g['pos'] is None), key=lambda g: g['id'])
        if not deployed or not reserves:
            return None
        mult = float(self.rules['scoring']['bonusHands']['piggyback']['mult'])
        return dict(lead=deployed[0], reserve=reserves[0], bonus_mult=mult)

    def next_piece_cost(self):
        max_p = self.rules.get('maxPieces', self.rules.get('piecesPerPlayer', 4))
        count = len(self.state['templates'])
        if count >= max_p:
            return None
        costs = self.config.get('pieceUnlockCosts', [5, 8, 12])
        return self.price(costs[min(len(costs) - 1, max(0, count - 1))])

    def buy_piece(self):
        s = self.state
        cost = self.next_piece_cost()
        if s['phase'] != 'SHOP' or cost is None or s['coins'] < cost:
            return False
        idx = len(s['templates'])
        s['coins'] -= cost
        s['templates'].append(self.make_template(idx))
        self.log(f"새 말 {'ABCD'[idx]} 영입 -{cost}냥")
        self.touch()
        return True

    def stick_fuse_chance(self, target_uid, material_uid):
        if target_uid == material_uid:
            return 0.0
        target = next((e for e in self.state['collection'] if e['uid'] == target_uid), None)
        material = next((e for e in self.state['collection'] if e['uid'] == material_uid), None)
        max_lv = len(self.data['stickUpgrade']['levels'])
        if not target or not material or target['level'] >= max_lv:
            return 0.0
        bases = (0.75, 0.60, 0.45, 0.35, 0.25)
        base = bases[target['level']] if target['level'] < len(bases) else 0.25
        tb, mb = self.sticks[target['type']], self.sticks[material['type']]
        same_bonus = 0.20 if (tb['rank'] == mb['rank'] or tb['rank'] is None or mb['rank'] is None) else 0.0
        lv_bonus = material['level'] * 0.05
        return round(min(0.95, max(0.15, base + same_bonus + lv_bonus)), 2)

    def fuse_sticks(self, target_uid, material_uid):
        s = self.state
        cost = self.price(self.config.get('fuseStickCost', 2))
        max_lv = len(self.data['stickUpgrade']['levels'])
        target = next((e for e in s['collection'] if e['uid'] == target_uid), None)
        material = next((e for e in s['collection'] if e['uid'] == material_uid), None)
        if (s['phase'] != 'SHOP' or not target or not material or target_uid == material_uid
                or target['level'] >= max_lv or len(s['collection']) <= self.rules['minDeckSize'] or s['coins'] < cost):
            return None
        chance = self.stick_fuse_chance(target_uid, material_uid)
        s['coins'] -= cost
        s['collection'].remove(material)
        s['deck'] = [i for i in s['deck'] if i != material_uid]
        s['remove_offers'] = [i for i in s.get('remove_offers', []) if i != material_uid]
        while len(s['deck']) < self.rules['minDeckSize']:
            reserve = next((entry['uid'] for entry in s['collection'] if entry['uid'] not in s['deck']), None)
            if reserve is None:
                break
            s['deck'].append(reserve)
        ok = self.random() < chance
        name = self.sticks[target['type']]['name']
        if ok:
            target['level'] += 1
            self.log(f"윷 합성 성공 ({round(chance * 100)}%) · {name} +{target['level']}")
        else:
            self.log(f"윷 합성 실패 ({round(chance * 100)}%) · 재료 소모, 대상 +{target['level']} 유지")
        self.touch()
        return dict(ok=ok, chance=chance, level=target['level'], name=name)

    def piece_fuse_chance(self, target_id, material_id):
        templates = self.state['templates']
        if target_id == material_id or not (0 <= target_id < len(templates)) or not (0 <= material_id < len(templates)):
            return 0.0
        target, material = templates[target_id], templates[material_id]
        if target['level'] >= 6:
            return 0.0
        base = max(0.25, 0.70 - target['level'] * 0.10)
        return round(min(0.95, max(0.25, base + material['level'] * 0.15)), 2)

    def fuse_pieces(self, target_id, material_id):
        s = self.state
        templates = s['templates']
        cost = self.price(self.config.get('fusePieceCost', 3))
        if (s['phase'] != 'SHOP' or len(templates) < 2 or target_id == material_id
                or not (0 <= target_id < len(templates)) or not (0 <= material_id < len(templates)) or s['coins'] < cost):
            return None
        target, material = templates[target_id], templates[material_id]
        if target['level'] >= 6:
            return None
        chance = self.piece_fuse_chance(target_id, material_id)
        s['coins'] -= cost
        ok = self.random() < chance
        if ok:
            target['level'] = min(6, target['level'] + 1)
            target['baseWeight'] += 45
            target['baseHealth'] += 20
            target['baseAttack'] += 8
            target['healthCoeff'] += 0.02
            target['attackCoeff'] += 0.02
            if target['level'] % 3 == 0:
                target['moveSpeed'] += 1
            for tr in material['traits']:
                if len(target['traits']) < self.rules['pieceTraitSlots'] and tr not in target['traits']:
                    target['traits'].append(tr)
                    break
            self.log(f"말 합성 성공 ({round(chance * 100)}%) · Lv.{target['level']} 대폭 성장")
        else:
            target['baseWeight'] += 12
            target['baseHealth'] += 6
            self.log(f"말 합성 실패 ({round(chance * 100)}%) · 재료 소모, 대상 소폭 보전(+12W/+6HP)")
        templates.remove(material)
        for idx, entry in enumerate(templates):
            entry['id'] = idx
        self.touch()
        return dict(ok=ok, chance=chance, target_id=target['id'], level=target['level'])

    def remove_piece_trait(self, target, index):
        if self.state['phase'] == 'SHOP':
            self.state['templates'][target]['traits'].pop(index); self.touch()
