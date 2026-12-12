"""Pure Python rules. Importing this module does not open pico2d or SDL."""
from __future__ import annotations
from copy import deepcopy
from collections import deque
from pathlib import Path
import json
import math
from itertools import combinations, product
from maps import load_map
import procgen_v6 as procgen
from master_search import choose as search_master

ROOT = Path(__file__).resolve().parent

SHARED = ROOT.parent / 'docs' / 'detailed-design'

def load_data(path=None):
    from editor_data import validate_data
    data = json.loads(Path(path or SHARED / 'game-data.json').read_text(encoding='utf-8-sig'))
    validate_data(data)
    return data

class Game:
    def __init__(self, data=None, seed=20261109, maps_dir=None, v6=False):
        self.data = data if data is not None else load_data()
        # v6 코어(유닛·드롭·기술·웨이브, docs/architecture/v6-contract.md). 기본은 꺼짐이라 기존 규칙·테스트와 같다.
        self.v6 = bool(v6)
        self._maps_dir = maps_dir
        self._maps = {}
        self._match_maps = {}
        # 화면용: True면 전투가 HP 0으로 끝나도 바로 닫지 않고 stage='over'로 멈춘다.
        # 앱이 HP 0 장면을 충분히 보여 준 뒤 finish_combat()으로 닫는다(2026-12-07).
        self.defer_combat_end = False
        # 화면용: True면 전투 다음 차례에 stage='draw'로 멈춰 덱을 눌러 패를 뽑게 한다(2026-12-07).
        self.manual_combat_draw = False
        self.rules, self.config = self.data['rules'], self.data['boxing']
        self.round_selection = self.data['run'].get('roundSelection')
        self.move_range = self.config.get('moveRange', dict(default=5, max=8))
        self.rounds = [dict(r, act=a['act']) for a in self.data['run']['acts'] for r in a['rounds']]
        self.sticks = {x['id']: x for x in self.data['sticks']}
        self.hands = {x['id']: x for x in self.data['hands']}
        self.traits = {x['id']: x for x in self.data['deckTraits']}
        self.piece_traits = {x['id']: x for x in self.data['pieceTraits']}
        self.reset(seed)

    def enable_v6(self):
        """v6 코어를 켠다. 이미 판이 시작됐으면 시작 말을 무료 일반 유닛으로 대응시킨다."""
        import units_v6
        self.v6 = True
        if self.state.get('v6') is None and self.state.get('templates'):
            units_v6.attach(self)
        return self.state.get('v6')

    def reset(self, seed):
        self.state = dict(seed=seed & 0xffffffff, rng=seed & 0xffffffff, revision=0,
            round=0, phase='DRAW', turn=0, score=0, total=0, coins=0, pieces=[], groups=[], guards=[],
            collection=[], deck=[], hand=[], draw=[], selected=[], rolled=[], roll_faces=[], locked=[],
            rethrows_left=0, rethrows_used=0, used=[], pending=None, last_roll=None, roll_detail=None,
            round_mult=1.0, turn_add=0, turn_buff=0, turn_jackpot=None, combat=None,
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
        cycle = s.get('demo_cycle', 0) + 1
        # 다음 계획을 먼저 만든다. 실패(ValueError)하면 회차·완료 목록·단계를 바꾸지 않는다.
        prepared = procgen.prepare(self, cycle) if procgen.match(self) else None
        s['demo_cycle'] = cycle
        s['completed_rounds'] = []
        if prepared:
            s['round_conditions'] = {}
            procgen.install(self, prepared)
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
        m = procgen.match(self)
        if m and rid in procgen.RIDS:
            key = (m['plan']['plan_hash'], rid)
            if key not in self._match_maps:
                self._match_maps[key] = procgen.board_for(m['plan']['rounds'][procgen.RIDS.index(rid)])
            return self._match_maps[key]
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

    def start(self, seed=None, round_index=None, risk='standard', starter='woodcutter', practice=False,
              prepare=False, select_rounds=False, seeded_match=None):
        # An explicit round index requests a direct scene unless opted into the match.
        if seeded_match is None:
            seeded_match = round_index is None
        if round_index is None:
            round_index = 0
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
        if self.v6:
            import units_v6
            units_v6.attach(self)
            if (seeded_match and not practice and round_index in range(3)
                    and self.data.get('roundTraitsV6') and self.data.get('procgenV6')):
                procgen.install(self)
                s['completed_rounds'] = list(range(round_index))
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
            if self.v6:
                bal = self.data.get('balanceV6') or {}
                base_target = bal.get('roundTargets', {}).get(row['id'], row['target'])
                if procgen.match(self) and row['id'] != '1-1':
                    adm_scale, _ = procgen.player_power_index(self)
                    base_target = base_target * adm_scale
            else:
                base_target = row['target']
            cards.append(dict(index=i, id=row['id'], type=row['type'], condition=condition['name'],
                              map_name=round_map.get('name') or row.get('mapName', '기본 윷판'), obstacles=obstacles,
                              pulse_damage=pulse, threat=' · '.join(threat_parts) or '기본 윷판 교전',
                              target=max(100, math.floor(base_target * condition['targetX'] * diff['targetScale'] + .5)),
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
        # 규칙 v5 정리(2026-12-06): 리스크는 정석·질주·잔칫날 3종만 남긴다.
        pool = list(self.data['riskChoices'])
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
        base_target = self.row['target']
        if self.v6:
            bal = self.data.get('balanceV6') or {}
            base_target = bal.get('roundTargets', {}).get(self.row['id'], base_target)
            if procgen.match(self) and self.row['id'] != '1-1':
                base_target = base_target * procgen.player_power_index(self)[0]
        self.state['target'] = math.floor(base_target * risk['targetX'] + .5)
        self.state['phase'] = 'PREP'
        self.touch()
        return True

    def start_round(self):
        s, c = self.state, self.config
        if s['phase'] != 'PREP':
            return False
        if not self.rules['minDeckSize'] <= len(s['deck']) <= s['capacity']: raise ValueError('출전 덱 개수를 확인하세요.')
        before_opening = deepcopy(s) if procgen.match(self) and s['round'] == 0 else None
        delta = sum(self.traits[t['id']].get('tossDelta', 0) for t in s['deck_traits'])
        s.update(phase='DRAW', turn=0, score=0, pending=None, selected=[], hand=[], active=0,
            rolled=[], roll_faces=[], locked=[], rethrows_left=0, rethrows_used=0, used=[], low_score_warned=False,
            feedback=[], enemies=[], events=[], last_draw=[], last_roll=None, roll_detail=None, reward=None,
            tosses=max(1, self.row.get('turnLimit', self.rules['tossesPerRound']) + delta + ('lucky' in s['charms'])),
            swaps=self.rules['swapsPerRound'], master=None, master_next=None,
            round_mult=self.rules['scoringV4']['aStart'], round_b=0, throw_mode='all', turn_add=0, turn_buff=0, turn_jackpot=None, combat=None,
            turn_luck=0.0, turn_power=0, turn_guard=0, gm_ban=None, gm_seal=None, gm_luck=None, gm_last=None)
        s.setdefault('inventory', [])
        s.setdefault('relics', [])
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
            if self.data['onboarding'].get('hooksV5', {}).get('firstHandTriple'):
                # 초반 훅: 첫 손패에 같은 숫자 3장 + 조커가 들어와 숫자 상위 족보를 바로 만들 수 있다.
                by_rank = {}
                for uid in s['draw']:
                    rank = kinds[uid].get('rank')
                    if rank is not None and not kinds[uid].get('marked'):
                        by_rank.setdefault(rank, []).append(uid)
                triple = next((uids[:3] for _, uids in sorted(by_rank.items(), reverse=True) if len(uids) >= 3), None)
                if triple:
                    for uid in triple:
                        s['draw'].remove(uid)
                    # 손패는 덱 끝에서 뽑으므로 조커 바로 앞(끝 쪽)에 넣는다.
                    at = len(s['draw']) - 1 if s['draw'] and s['draw'][-1] == joker else len(s['draw'])
                    s['draw'][at:at] = triple
        s['pieces'] = []
        for t in s['templates']:
            p = dict(deepcopy(t), weight=t['baseWeight'] + self.sum_trait('initialWeight'), healthFactor=1, attackFactor=1, hp=1, dead=False, settled=False, moveBonus=0)
            p['hp'] = self.stats(p)['maxHp']; s['pieces'].append(p)
        s['groups'] = [dict(id=i, ids=[i], pos=None, route='outer', history=[], carry=0) for i in range(len(s['pieces']))]
        m = procgen.match(self)
        if m:
            m.update(active=s['round'], uses={})
            if s['round'] == 0:
                try:
                    procgen.check_opening(self)
                except ValueError:
                    s.clear()
                    s.update(before_opening)
                    raise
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
        s['guards'] = []
        for i, placement in enumerate(placements):
            s['guards'].append(self._make_guard(i, placement))
        base_specials = [dict(pos=t['pos'], type=t['type']) for t in board.get('specials', []) if t['pos'] not in walls]
        plans = [dict(tiles=deepcopy(base_specials), roundTraitId='calm')
                 for _ in range(self.data['gameMaster']['planCount'])]
        s['master'] = dict(index=0, cycle=self.data['gameMaster']['cycleTurns'], plans=plans)
        s['master_next'] = None
        self.update_enemy_intents()
        if self.v6:
            self._v6_round_start()
        self.touch(); self.log(self.row['id'] + ' 출전')
        return True

    def _v6_round_start(self):
        import units_v6, loot_skills, waves_v6
        if self.state.get('v6') is None:
            units_v6.attach(self)
        units_v6.round_start(self)
        loot_skills.place_drops(self)
        waves_v6.start_round(self)

    def _make_guard(self, i, placement):
        c, risk, diff = self.config, self.row['baseRisk'], self.difficulty()
        b = next(b for b in self.data['guardians'] if b['id'] == placement['id'])
        base_hf = b['healthX'] * (1 + risk * c['riskHealthStep'])
        base_af = b['attackX'] * (1 + risk * c['riskAttackStep'])
        unit = dict(id='boss-' + str(i), kind=b['id'], role=placement['role'], name=b['name'], gimmick=b['gimmick'], pickGimmick='none', pos=placement['post'], next=None, weight=math.floor(b['weight'] * self.row['bossScale'] + .5), baseHealth=c['bossBaseHealth'], baseAttack=c['bossBaseAttack'], healthCoeff=c['bossHealthWeightCoeff'], attackCoeff=c['bossAttackWeightCoeff'], healthScale=1, attackScale=1, baseHealthFactor=base_hf, baseAttackFactor=base_af, healthFactor=1, attackFactor=1, hp=1, traits=[], visionRange=self.rules['guardianCombat']['visionRange'], targetPieceId=None, history=[], lastRoll=None)
        if b['kind'] == 'monster':
            m_scale = max(0.0, self.row.get('bossScale', 1) - 1)
            unit.update(baseHealth=b['baseHealth'], baseAttack=b['baseAttack'], healthCoeff=0, attackCoeff=0,
                        baseHealthFactor=(1 + m_scale * 0.55) * self.row.get('monsterHpX', 1),
                        baseAttackFactor=1 + m_scale * 0.45, visionRange=b['visionRange'])
        unit['healthFactor'] = unit['baseHealthFactor'] * diff['enemyHpScale']
        unit['attackFactor'] = unit['baseAttackFactor'] * diff['enemyAttackScale']
        if self.v6:
            procgen.scale_guard_v6(self, unit)
        else:
            unit['hp'] = self.stats(unit)['maxHp']
        return unit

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
        if s['phase'] not in ('SELECT', 'COMBAT') or uid not in s['hand']: return
        if self.is_sealed(uid) and uid not in s['selected']: return
        if s['phase'] == 'COMBAT' and (s.get('combat') or {}).get('stage', 'select') != 'select': return
        if uid in s['selected']: s['selected'].remove(uid)
        elif len(s.get('rolled', ())) + len(s['selected']) < self.rules['sticksPerToss']: s['selected'].append(uid)
        self.touch()

    def swap(self):
        s = self.state
        if s['phase'] != 'SELECT' or not s['selected'] or s['swaps'] <= 0 or s.get('rolled'): return
        if self.v6:
            import units_v6
            units_v6.end_bet(self, 'swap')
        out = list(s['selected']); s['hand'] = [i for i in s['hand'] if i not in out]
        s['draw'] = self.shuffle(s['draw'] + out); s.update(selected=[], last_draw=[], phase='DRAW', swaps=s['swaps'] - 1); self.touch()

    def reroll_card(self, uid):
        """규칙 v4 §5: 패 한 장을 덱으로 돌려보내고 새 패를 같은 자리에 뽑는다."""
        pairs = self.reroll_cards([uid])
        return pairs[0][1] if pairs else None

    def reroll_cards(self, uids):
        """집은 패 여러 장을 한꺼번에 리롤한다. 장수와 관계없이 리롤 횟수는 1회만 쓴다(사용자 결정 2026-12-05).
        새 패를 모두 뽑은 뒤에 옛 패를 덱에 넣고 섞으므로 방금 버린 패가 곧바로 다시 나오지 않는다.
        돌려주는 값: [(옛 패, 새 패), ...]. 조건이 맞지 않으면 빈 목록."""
        s = self.state
        uids = list(dict.fromkeys(uids))
        if (s['phase'] != 'SELECT' or not uids or s['swaps'] <= 0 or len(s['draw']) < len(uids)
                or any(uid not in s['hand'] or uid in s['selected'] for uid in uids)):
            return []
        pairs = []
        for uid in uids:
            index = s['hand'].index(uid)
            new = s['draw'].pop()
            s['hand'][index] = new
            pairs.append((uid, new))
        s['draw'] = self.shuffle(s['draw'] + uids)
        s['swaps'] -= 1
        if self.v6:
            import units_v6
            units_v6.end_bet(self, 'reroll')
        s['last_draw'] = [new for _, new in pairs]
        s['last_reroll'] = dict(old=pairs[0][0], new=pairs[0][1], index=s['hand'].index(pairs[0][1]), pairs=pairs)
        self.touch()
        return pairs

    def is_sealed(self, uid):
        seal = self.state.get('gm_seal')
        return bool(seal and seal.get('uid') == uid)

    def banned_combo(self):
        ban = self.state.get('gm_ban')
        return ban['combo'] if ban else None

    def luck_bonus(self):
        s = self.state
        return s.get('turn_luck', 0.0) + ((s.get('gm_luck') or {}).get('delta', 0.0))

    def front_probability(self, uid, bonus=0.0):
        bonus += self.luck_bonus()
        if uid is None:
            return min(1.0, max(0.0, .5 + bonus))
        item = self.item(uid)
        base = self.sticks[item['type']].get('pFlat', .5)
        return min(1.0, max(0.0, base + self.sum_trait('pFlatDelta') + bonus))

    def combo_prob_bonus(self, items):
        # v2 probBonus stays in the data for legacy consumers; v3 never applies it.
        return 0.0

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

    # ── 규칙 v5 §2: 코인 ──
    def relic_count(self, rid):
        return list(self.state.get('relics', [])).count(rid)

    @property
    def relics(self):
        return {x['id']: x for x in self.data.get('relics', [])}

    def coin_chance(self, uid):
        v5 = self.rules['scoringV5']
        chance = float(v5['coinChance'])
        chance += sum(self.relics[r].get('coinChance', 0) for r in self.state.get('relics', []) if r in self.relics)
        if uid is not None:
            chance += float(self.sticks[self.item(uid)['type']].get('coinWeight', 0))
        return min(.9, max(0.0, chance))

    def roll_face(self, uid, coin_ok=False, bust_ok=False):
        """코인·꽝을 허용할 때만 난수를 한 번 더 쓴다(한번에 던지기는 예전 시드 결과와 같다).
        꽝(하회탈, 2026-12-07)은 일부만 풀어 다시 던질 때와 하나씩 던지기의 2번째 윷부터 나온다."""
        if bust_ok and self.random() < float(self.rules['scoringV5'].get('bustChance', 0)):
            return 'bust'
        if coin_ok and self.random() < self.coin_chance(uid):
            return 'coin'
        return 'flat' if self.random() < self.front_probability(uid) else 'back'

    def coin_info(self, faces, guarded=None):
        """코인 수와 꽝(하회탈) 면에 따른 결과: 잭팟·꽝·복주머니 방어를 정한다.
        2026-12-07: 코인 3개 벌칙을 없애고, 꽝 면이 벌칙을 맡는다. 복주머니는 꽝을 1회 막는다.
        guarded: 확정 때 복주머니를 이미 썼으면 True(소지품에서 빠진 뒤에도 방어가 유지된다)."""
        faces = list(faces or [])
        coins = faces.count('coin')
        masked = 'bust' in faces
        guard = masked and (bool(guarded) or 'luckPouch' in self.state.get('inventory', []))
        return dict(coins=coins, effective=coins, jackpot=coins == 4,
                    bust=masked and not guard, guarded=guard)

    def hand_for(self, items, faces):
        v5 = self.rules['scoringV5']
        info = self.coin_info(faces)
        if info['jackpot']:
            return self.hands[v5['jackpotHand']]
        if info['bust']:
            return self.hands[v5['bustHand']]
        if info['coins'] or 'bust' in faces:
            flats = max(1, faces.count('flat'))
            return next(h for h in self.hands.values() if h['flats'] == flats and not h.get('markedOnly'))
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
            if key == self.banned_combo():
                continue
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
        chosen = list(s.get('rolled', ())) + list(s.get('selected', ()))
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
        """Compatibility accessor: yut hands only move in v3."""
        return dict(hands=[], mult=self.state.get('round_mult', 1.0))

    def _score_chips(self, combo, jackpot=None):
        chips = []
        if combo:
            chips.append(dict(id=combo['id'], name=combo['name'],
                              add=self.rules['scoringV4']['numberComboB'].get(combo['id'], 0), mult=1.0))
        if jackpot:
            chips.append(dict(id=jackpot, name='잭팟', mult=self.rules['scoringV5']['jackpotX']))
        return chips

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

    def trait_hits(self, items, faces=None, rethrows=0, combo=None, mode=None, hand=None):
        """특성·특수 윷·조건 효과(규칙 v5 §4). aAdd·bAdd·bX·bonusX는 이번 턴, aX는 라운드 누적."""
        ranks = [self.sticks[self.item(uid)['type']]['rank'] for uid in items]
        cid = combo['id'] if combo else None
        faces = list(faces or [])
        checks = dict(allOdd=all(r is None or r % 2 for r in ranks),
                      allEven=all(r is None or r % 2 == 0 for r in ranks),
                      noRethrow=rethrows == 0, straight=cid == 'straight',
                      oneByOne=mode == 'one', anyCoin='coin' in faces)
        hits = []
        full = len(items) == self.rules['sticksPerToss']
        for slot in self.state['deck_traits']:
            trait = self.traits[slot['id']]
            cond = trait.get('condition')
            if cond and full and checks.get(cond):
                hits.append(dict(id=trait['id'], name=trait['name'], aAdd=trait.get('aAdd', 0), aX=trait.get('aX', 1),
                                 bAdd=trait.get('bAdd', 0), bX=trait.get('bX', 1), bonusX=trait.get('bonusX', 1)))
        upper = self.rules['scoringV5']['yutUpperX']
        for i, uid in enumerate(items):
            stick = self.sticks[self.item(uid)['type']]
            if stick.get('coinBonusX') and i < len(faces) and faces[i] == 'coin':
                hits.append(dict(id=stick['id'], name=stick['name'], aAdd=0, aX=1, bAdd=0, bX=1,
                                 bonusX=stick['coinBonusX']))
            if stick.get('upperXAdd') and hand is not None and hand['id'] in upper and full:
                hits.append(dict(id=stick['id'], name=stick['name'], aAdd=0, aX=1, bAdd=0, bX=1, bonusX=1,
                                 upperXAdd=stick['upperXAdd']))
        return hits

    def combo_hand(self, hand_id, cid):
        """조합 족보(윷 상위 + 숫자 상위)."""
        v5 = self.rules['scoringV5']
        if hand_id not in v5['yutUpperX'] or cid not in v5['numUpperX']:
            return None
        rows = v5['comboHands']
        return next((r for r in rows if r.get('yut') == hand_id and r.get('num') == cid),
                    next(r for r in rows if 'yut' not in r))

    def coin_bonus(self, info):
        v5 = self.rules['scoringV5']
        if info['jackpot']:
            return float(v5['jackpotX']) + sum(self.relics[r].get('jackpotXAdd', 0)
                                                        for r in self.state.get('relics', []) if r in self.relics)
        return 1.0

    def coin_add_b(self, info):
        """코인 1~3개는 곱이 아닌 B 합점수(2026-12-07). 꽝이면 없다."""
        if info['jackpot'] or info['bust'] or not info['coins']:
            return 0
        if info['coins'] == 2 and 'twinCoin' in self.state.get('relics', []):
            return int(self.relics['twinCoin']['coin2B'])
        return int(self.rules['scoringV5'].get('coinAddB', {}).get(str(info['coins']), 0))

    def score_parts(self, items, steps, rethrows=0, combo=None, arrival=None, reward=0, finish=0,
                    trait_a_add=0.0, special_a=None, caught=False, faces=None, hand=None, mode=None,
                    hits=None, prospective=False, guarded=None):
        """득점 = A(빨강) × B(파랑) × 보너스(금색). 미리보기와 정산이 함께 쓴다.

        prospective=True면 아직 확정 전이라 이번 하위 족보의 누적분을 미리 더해 보여 준다.
        ops는 연출 순서(윷 족보 → 숫자 족보 → 보너스)대로 연산 하나씩 담는다.
        """
        v4, v5 = self.rules['scoringV4'], self.rules['scoringV5']
        s = self.state
        cid = combo['id'] if combo else None
        info = self.coin_info(faces, guarded)
        hand_id = hand['id'] if hand else None
        hits = list(hits or [])
        yut_rule = None if info['jackpot'] else hand_id
        lower_add = float(v5['yutLowerAdd'].get(yut_rule, 0))
        upper_x = float(v5['yutUpperX'].get(yut_rule, 1))
        if upper_x != 1:
            upper_x += sum(h.get('upperXAdd', 0) for h in hits)
        round_mult = s.get('round_mult', 1.0)
        round_b = s.get('round_b', 0)
        num_round_b = int(v5['numLowerRoundB'].get(cid, 0))
        if prospective:
            round_mult = round_mult + lower_add
            for h in hits:
                round_mult *= h.get('aX', 1)
            round_b += num_round_b
        tile = None
        if special_a is None:
            special = next((t for t in self.plan_now()['tiles']
                            if steps and arrival not in (None, 'END') and self.same(t['pos'], arrival)), None)
            tile = next(t for t in self.data['specialTiles'] if t['id'] == special['type']) if special else None
            special_a = float(tile.get('aAdd', 0)) if tile else 0.0
        a_base = max(v4['aMinTurn'], round_mult + special_a + trait_a_add)
        a_value = a_base * upper_x
        # B
        combo_b = int(v5['numLowerB'].get(cid, 0))
        num_x = float(v5['numUpperX'].get(cid, 1))
        move_b = abs(steps) * v4['movePerStep']
        # 2026-12-07: 다시 던지기 비용은 보유·확정 점수에서 즉시 차감하므로 B에서 중복 감점하지 않는다.
        penalty = rethrows * v4['rethrowPenalty']
        if rethrows and procgen.trait(self, 'splitBeat') and self.state['v6'].get('split_used'):
            penalty -= v4['rethrowPenalty'] - procgen.trait(self, 'splitBeat')['cost']
        b_add = sum(h.get('bAdd', 0) for h in hits)
        b_x = math.prod(h.get('bX', 1) for h in hits)
        stake = float(v5['oneByOneStakeB']) if mode == 'one' else 1.0
        b_base = max(0, move_b + round_b + combo_b + b_add + reward + finish)
        jackpot_b = int(v5['jackpotB']) if info['jackpot'] else 0
        coin_b = self.coin_add_b(info)
        b_value = 0 if caught else self._round_score(b_base * num_x * b_x * stake) + jackpot_b + coin_b
        # 보너스
        combo_row = None if info['bust'] else self.combo_hand(yut_rule, cid)
        combo_x = float(combo_row['x']) if combo_row else 1.0
        coin_x = self.coin_bonus(info)
        trait_bonus = math.prod(h.get('bonusX', 1) for h in hits)
        bonus = combo_x * coin_x * trait_bonus
        gain = 0 if caught else self._round_score(a_value * b_value * bonus)
        # 연출용 연산 목록: 각 연산 전후의 예상 득점으로 코인 분출량을 정한다.
        ops = []
        # 확정 전후 모두 a_base·b_base에는 이번 하위 족보 누적분이 들어 있으므로 빼서 출발점을 만든다.
        a_run, b_run, x_run = a_base - lower_add, max(0, b_base - combo_b - num_round_b), 1.0

        def push(box, op, value, label, a=None, b=None, x=None):
            nonlocal a_run, b_run, x_run
            before = a_run * b_run * x_run
            a_run = a if a is not None else a_run
            b_run = b if b is not None else b_run
            x_run = x if x is not None else x_run
            after = a_run * b_run * x_run
            ops.append(dict(box=box, op=op, value=value, label=label,
                            before=self._round_score(before), after=self._round_score(after)))
        hand_name = hand['name'] if hand else ''
        if lower_add:
            push('a', '+', lower_add, hand_name, a=a_run + lower_add)
        if upper_x != 1:
            push('a', '×', upper_x, hand_name, a=a_run * upper_x)
        if combo_b or num_round_b:
            push('b', '+', combo_b + num_round_b, combo['name'], b=b_run + combo_b + num_round_b)
        if num_x != 1:
            push('b', '×', num_x, combo['name'], b=b_run * num_x)
        if combo_row:
            push('bonus', '×', combo_x, combo_row['name'], x=x_run * combo_x)
        if info['bust']:
            push('bonus', 'bust', 1, '꽝')
        elif info['jackpot']:
            push('bonus', '×', coin_x, '잭팟', x=x_run * coin_x, b=b_run + jackpot_b)
        elif coin_b:
            push('b', '+', coin_b, f"코인 {info['coins']}개", b=b_run + coin_b)
        for h in hits:
            if h.get('bonusX', 1) != 1:
                push('bonus', '×', h['bonusX'], h['name'], x=x_run * h['bonusX'])
            if h.get('bX', 1) != 1:
                push('b', '×', h['bX'], h['name'], b=b_run * h['bX'])
        return dict(a_value=round(a_value, 4), b_value=b_value, bonus=round(bonus, 4), move_b=move_b, combo_b=combo_b,
                    rethrow_penalty=penalty, special_a=special_a, trait_a_add=trait_a_add,
                    tile_name=tile['name'] if tile else None, gain=gain, a_base=round(a_base, 4),
                    yut_upper_x=upper_x, yut_lower_add=lower_add, num_upper_x=num_x, stake=stake,
                    combo_hand=combo_row, coin_x=coin_x, coin_b=coin_b, coins=info['coins'], bust=info['bust'],
                    coin_jackpot=info['jackpot'], coin_guarded=info['guarded'], round_b=round_b, ops=ops)

    def calculate(self, pending, piece=None, size=1, steps=0, arrival=None, origin=None,
                  battle=None, earned_rewards=None, caught=False, special_score=None):
        items = pending.get('items', [])
        combo = self.poker(items)
        reward = (battle.get('reward', 0) if battle and battle.get('win') else 0) if earned_rewards is None else earned_rewards
        finish = size * self.rules['scoringV4']['finishB'] if arrival == 'END' else 0
        caught = caught or bool(battle and not battle.get('win'))
        parts = self.score_parts(items, steps, pending.get('rethrows_used', 0), combo, arrival, reward, finish,
                                 pending.get('trait_a_add', 0.0), special_score, caught,
                                 faces=pending.get('faces'), hand=pending.get('hand'), mode=pending.get('mode'),
                                 hits=pending.get('trait_hits'), guarded=pending.get('coin_guarded'))
        cell = self.cell_result(arrival, steps=abs(steps), battle=None if arrival == 'END' else battle)
        jackpot = pending.get('jackpot')
        return dict(parts, add_score=parts['b_value'], cell_value=parts['b_value'], round_mult=parts['a_value'],
                    yut_mult=parts['a_value'], hands=self._score_chips(combo, jackpot), combo=combo,
                    combo_add=parts['combo_b'], combo_buff=0, jackpot=jackpot, prob_bonus=0.0,
                    move_add=parts['move_b'], special_add=parts['special_a'], reward_add=reward, finish_add=finish,
                    cell_kind=cell['kind'], cell_label=cell['label'], caught=caught,
                    trait_hits=pending.get('trait_hits', []))

    def score_preview(self, hand_id=None):
        s = self.state
        pending = s.get('pending')
        jackpot = None
        rethrows = 0
        trait_a_add = 0.0
        faces, mode, hits, prospective, guarded = None, None, None, True, None
        if pending and pending.get('hand'):
            hand, items = pending['hand'], list(pending['items'])
            jackpot = pending.get('jackpot')
            rethrows = pending.get('rethrows_used', 0)
            trait_a_add = pending.get('trait_a_add', 0.0)
            faces, mode, hits, prospective = pending.get('faces'), pending.get('mode'), pending.get('trait_hits'), False
            guarded = pending.get('coin_guarded')
        elif (s['phase'] in ('RETHROW', 'COMBAT') and len(s.get('rolled', ())) == self.rules['sticksPerToss']
              and s.get('roll_faces')):
            items = list(s['rolled'])
            faces, mode = list(s['roll_faces']), s.get('throw_mode')
            hand = self.hand_for(items, faces)
            rethrows = s.get('rethrows_used', 0)
        else:
            items = list(s.get('rolled', ())) + list(s['selected'])
            hand = self.hands.get(hand_id or 'geol') or self.hands['geol']
        combo = self.poker(items, partial=True) if items else None
        cid = combo['id'] if combo else None
        if hits is None and len(items) == self.rules['sticksPerToss']:
            hits = self.trait_hits(items, faces, rethrows=rethrows, combo=combo, mode=mode, hand=hand)
            trait_a_add = sum(h['aAdd'] for h in hits)
        steps = abs(hand['move'])
        if procgen.match(self) and hand['move'] > 0 and self.active() and s['phase'] != 'COMBAT':
            import units_v6
            distance = (pending or {}).get('distance') or units_v6.effective_distance(self, self.active(), hand)
            steps = min(distance, self.move_limit(s['pieces'][self.carrier(self.active())]))
        parts = self.score_parts(items, steps, rethrows, combo, special_a=0.0, trait_a_add=trait_a_add,
                                 faces=faces, hand=hand, mode=mode, hits=hits, prospective=prospective,
                                 guarded=guarded)
        remain = max(1, s.get('target', 1) - s['score'])
        tier = 4 if cid == 'four' else 3 if cid in ('three', 'straight') else 2 if combo else (1 if items else 0)
        return dict(parts, hand=hand, combo=combo, combo_add=parts['combo_b'], combo_buff=0,
                    jackpot=jackpot, prob_bonus=0.0, items=items, add_score=parts['b_value'], cell_value=parts['b_value'],
                    round_mult=parts['a_value'], yut_mult=parts['a_value'], hands=self._score_chips(combo, jackpot),
                    cell_label=f'이동 {steps}칸 + 숫자 족보',
                    target_ratio=parts['gain'] / remain if s.get('target', 0) > 0 else 0.0, tier=tier)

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

    def in_combat_stage(self, stage):
        combat = self.state.get('combat')
        return self.state['phase'] == 'COMBAT' and bool(combat) and combat.get('stage', 'select') == stage

    def toss(self, forced=None, mode='all'):
        """mode='all' 한번에 던지기(4칸 일괄은 코인/꽝 없음), 'one' 하나씩 던지기.
        2026-12-07: 전투·이동 모두 1~3칸만 채워 레버로 부분 투척 가능. 첫 슬롯은 꽝 없음, 2번째 슬롯부터 꽝 12%, 1개 투척은 코인 10%."""
        s = self.state
        count = self.rules['sticksPerToss']
        combat = self.in_combat_stage('select')
        already = len(s.get('rolled', ()))
        if not (s['phase'] == 'SELECT' or combat) or (not combat and s['tosses'] <= 0):
            return False
        selected = list(s.get('selected', ()))
        if not selected or len(set(selected)) != len(selected) or any(uid not in s['hand'] or self.is_sealed(uid) for uid in selected):
            return False
        items = [uid for uid in s['hand'] if uid in selected]
        if not (1 <= len(items) <= count - already):
            return False
        usable_rest = sum(1 for uid in s['hand'] if uid not in selected and not self.is_sealed(uid))
        if already + len(items) + usable_rest < count:
            return False
        partial = already > 0 or len(items) < count
        if already == 0:
            if not combat and procgen.match(self):
                s['v6'].update(first_batch=len(items), split_used=False)
            s['throw_mode'] = 'one' if (mode == 'one' or partial) else 'all'
        elif partial:
            s['throw_mode'] = 'one'
        if forced in ('flat', 'back', 'coin', 'bust'):
            faces = [forced] * len(items)
        elif forced:
            if already == 0 and len(items) == count:
                faces = self._forced_faces(items, forced)
            elif already + len(items) == count:
                faces = self._forced_faces(list(s.get('rolled', ())) + items, forced)[already:]
            else:
                flats = self.hands[forced]['flats']
                faces = ['flat' if k < flats else 'back' for k in range(len(items))]
        else:
            # 하나씩/부분 던지기는 2번째 슬롯(slot_idx >= 1)부터 꽝(하회탈)이 나올 수 있고, 1개 투척·하나씩은 코인 10%.
            coin_ok = (mode == 'one') or (partial and len(items) == 1)
            bust_flags = [(already + k > 0) and (mode == 'one' or partial) for k in range(len(items))]
            faces = None
            if self.v6 and not combat:
                import units_v6
                # 길잡이 보정: 특수 면 확률은 그대로, 일반 결과만 목표 칸 쪽으로 재배분(v6). 베팅이 없으면 None.
                faces = units_v6.biased_faces(self, items, already, coin_ok, bust_flags, mode)
            if faces is None:
                faces = [self.roll_face(uid, coin_ok=coin_ok, bust_ok=bust_flags[k]) for k, uid in enumerate(items)]
        all_faces = list(s.get('roll_faces', ())) + list(faces)
        if (s['throw_mode'] == 'one' and (mode == 'one' or len(items) == 1) and not forced and not combat
                and not s.get('first_coin_seen') and already + len(items) == count
                and self.data['onboarding'].get('hooksV5', {}).get('firstCoin')):
            # 초반 훅: 처음 하나씩 던지면 마지막 릴에 코인 1개를 보장한다.
            if 'coin' not in all_faces:
                faces[-1] = 'coin'
        if 'coin' in faces:
            s['first_coin_seen'] = True
        s['hand'] = [uid for uid in s['hand'] if uid not in items]
        s['rolled'] = list(s.get('rolled', ())) + list(items)
        s['roll_faces'] = list(s.get('roll_faces', ())) + list(faces)
        # 규칙 v4 §5: 던진 윷은 모두 잠긴 채 시작하고, 패에서 풀어 다시 던질 윷을 고른다.
        s['locked'] = [True] * len(s['rolled'])
        s.update(selected=[], last_draw=[], roll_batch=dict(items=list(items), faces=list(faces)))
        if not combat:
            s['used'].extend(items)
        if len(s['rolled']) == count:
            s['rethrows_left'] = max(0, int(self.rules.get('rethrowsPerTurn', 2)))
            s['rethrows_used'] = 0
            if combat:
                s['combat']['stage'] = 'rethrow'
            else:
                s['phase'] = 'RETHROW'
        else:
            s['rethrows_left'] = 0
            s['rethrows_used'] = 0
        self.touch()
        return True

    def _split_discount(self):
        rule = procgen.trait(self, 'splitBeat')
        if (rule and self.state['phase'] == 'RETHROW'
                and 0 < self.state['v6'].get('first_batch', 0) < self.rules['sticksPerToss']
                and not procgen.match(self)['uses'].get('splitBeat')):
            return rule

    def rethrow_cost(self):
        rule = self._split_discount()
        if rule:
            return rule['cost']
        return max(0, int(self.rules['scoringV4'].get('rethrowPenalty', 5)))

    def rethrow_pool(self):
        return sum(max(0, int(g.get('carry', 0))) for g in self.living()) + max(0, int(self.state.get('score', 0)))

    def can_rethrow(self, require_unlocked=True):
        s = self.state
        if not (s['phase'] == 'RETHROW' or self.in_combat_stage('rethrow')) or s.get('rethrows_left', 0) <= 0:
            return False
        if self.rethrow_pool() < self.rethrow_cost():
            return False
        if require_unlocked and (not s.get('rolled') or all(s.get('locked', ()))):
            return False
        return True

    def spend_rethrow_score(self):
        return self.spend_score(self.rethrow_cost(), '다시 던지기')

    def spend_score(self, cost, label):
        """보유 점수(현재·전투 말 → 다른 말) → 확정 점수 순으로 차감한다. 다시 던지기와 v6 길잡이가 같은 경계를 쓴다.
        전투 중이면 전투 뒤 이동 재정산 기준값(before_carry·before_score)도 함께 줄여 점수가 되살아나지 않는다."""
        if self.rethrow_pool() < cost:
            return False
        s = self.state
        combat = s.get('combat')
        primary = (next((g for g in self.living() if g['id'] == combat['group_id']), None)
                   if combat else self.active())
        groups = ([primary] if primary else []) + [g for g in self.living() if g is not primary]
        # 전투 뒤 이동을 다시 정산할 때 기준값이 차감 전 점수를 되살리지 않게 함께 줄인다(2026-12-07).
        resume = combat.get('resume') if combat else None
        move = None
        if resume and resume.get('kind') == 'move':
            move = resume
        elif resume and resume.get('kind') == 'enemy' and (resume.get('after') or {}).get('kind') == 'move':
            move = resume['after']
        rem = cost
        for g in groups:
            if rem <= 0:
                break
            carry = max(0, int(g.get('carry', 0)))
            take = min(rem, carry)
            if take:
                g['carry'] = carry - take
                rem -= take
                if move and move.get('group_id') == g['id'] and 'before_carry' in move:
                    move['before_carry'] -= take
        if rem > 0:
            s['score'] = max(0, int(s.get('score', 0)) - rem)
            if move and 'before_score' in move:
                move['before_score'] = max(0, move['before_score'] - rem)
        if cost > 0:
            self.log(f'{label} -{cost}점')
        return True

    def toggle_lock(self, index):
        s = self.state
        if not (s['phase'] == 'RETHROW' or self.in_combat_stage('rethrow')) or not (0 <= index < len(s.get('rolled', []))):
            return False
        s['locked'][index] = not s['locked'][index]
        self.touch()
        return True

    def rethrow(self, forced=None):
        s = self.state
        if not self.can_rethrow(require_unlocked=True):
            return False
        rolled = s.get('rolled', [])
        locked = s.get('locked', [])
        unlocked = [i for i in range(len(rolled)) if not locked[i]]
        if not self.spend_rethrow_score():
            return False
        if self.v6:
            import units_v6
            units_v6.end_bet(self, 'rethrow')
            if self._split_discount():
                procgen.match(self)['uses']['splitBeat'] = 1
                s['v6']['split_used'] = True
        if forced:
            forced_faces = self._forced_faces(rolled, forced)
            for i in unlocked:
                s['roll_faces'][i] = forced_faces[i]
        else:
            # 규칙 v5 §2: 윷을 1개만 풀어 던질 때만 코인이 나올 수 있다(2026-12-07 전투 포함).
            # 꽝(하회탈)은 일부만 풀어 다시 던질 때(턴의 2번째 던지기부터) 나올 수 있다.
            coin_ok = len(unlocked) == 1
            bust_ok = len(unlocked) < len(rolled)
            for i in unlocked:
                s['roll_faces'][i] = self.roll_face(rolled[i], coin_ok=coin_ok, bust_ok=bust_ok)
        s['locked'] = [True] * len(rolled)
        s['rethrows_left'] -= 1
        s['rethrows_used'] += 1
        s['roll_batch'] = dict(items=[rolled[i] for i in unlocked], faces=[s['roll_faces'][i] for i in unlocked])
        self.touch()
        return True

    def confirm_toss(self):
        s = self.state
        count = self.rules['sticksPerToss']
        if self.in_combat_stage('rethrow'):
            return self.combat_confirm()
        if s['phase'] != 'RETHROW' or len(s.get('rolled', [])) != count:
            return False
        v4 = self.rules['scoringV4']
        items, faces = s['rolled'][:], s['roll_faces'][:]
        hand = self.hand_for(items, faces)
        prev_roll = s.get('last_roll')
        rethrows = s.get('rethrows_used', 0)
        one_shot = rethrows == 0
        streak = prev_roll is not None and prev_roll == hand['id']
        combo = self.poker(items)
        cid = combo['id'] if combo else None
        v5 = self.rules['scoringV5']
        mode = s.get('throw_mode', 'all')
        info = self.coin_info(faces)
        # 규칙 v5: 예전 '같은 면 4개' 잭팟은 윷·모와 겹치므로 없애고, 코인 4개가 잭팟이다.
        jackpot = 'jackpot' if info['jackpot'] else None
        if info['guarded']:
            s['inventory'].remove('luckPouch')
            self.log('복주머니가 게임마스터의 벌칙을 막았다')
        hits = self.trait_hits(items, faces, rethrows, combo, mode=mode, hand=hand)
        # 쌓이는 A: 윷 하위 족보는 더하고, 어려운 조건(aX)은 곱한다. 쌓이는 B: 숫자 하위 족보.
        lower_add = 0.0 if info['jackpot'] else float(v5['yutLowerAdd'].get(hand['id'], 0))
        factor = math.prod(hit['aX'] for hit in hits)
        before_mult = s.get('round_mult', 1.0)
        s['round_mult'] = round((before_mult + lower_add) * factor, 4)
        s['round_b'] = s.get('round_b', 0) + int(v5['numLowerRoundB'].get(cid, 0))
        mult_gain = factor if factor != 1.0 else 0
        buff = 0
        s.update(turn=s['turn'] + 1, tosses=s['tosses'] - 1, feedback=[], enemies=[], events=[],
                 turn_add=0, turn_buff=0, turn_jackpot=jackpot)
        s['pending'] = dict(items=items, faces=faces, hand=hand, route=None,
                            rethrows_used=rethrows, one_shot=one_shot, streak=streak,
                            combo=combo, buff=0, jackpot=jackpot, mult_gain=mult_gain, mode=mode,
                            coins=info['coins'], bust=info['bust'], coin_guarded=info['guarded'],
                            round_mult_before=before_mult, round_mult_after=s['round_mult'],
                            trait_hits=hits, trait_a_add=round(sum(hit['aAdd'] for hit in hits), 4))
        s['last_roll'] = hand['id']
        if self.v6:
            import units_v6
            units_v6.settle_bet(self, hand)
            if procgen.match(self) and not info['bust'] and hand['move'] > 0:
                distance = units_v6.effective_distance(self, self.active(), hand)
                s['pending'].update(distance=distance, stride=distance > hand['move'])
        s['roll_detail'] = dict(turn=s['turn'], items=items, faces=faces, rethrows_used=s.get('rethrows_used', 0),
                                combo=combo, combo_buff=buff, jackpot=jackpot, mult_gain=mult_gain, heal=0,
                                mode=mode, coins=info['coins'], bust=info['bust'], coin_guarded=info['guarded'])
        if hand['id'] in self.rules['extraTossOn']:
            s['tosses'] += 1
        can_back = lambda g: g is not None and g['pos'] is not None and bool(g['history'])
        if hand['move'] < 0 and not can_back(self.active()):
            fallback = sorted(filter(can_back, self.living()), key=lambda g: (-self.weight(g), g['id']))
            if fallback: s['active'] = fallback[0]['id']
        if hand['move'] < 0 and not can_back(self.active()):
            s['roll_detail'].update(skipped='돌아갈 말 없음')
        if procgen.match(self) and s['v6'].get('split_used'):
            s['roll_detail'].update(trait_id='splitBeat', delta=-v4['rethrowPenalty'], uses_left=0)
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
        # 규칙 v5 정리: 이동 칸수는 윷 족보 그대로(말 이동속도·판 보너스 폐지).
        distance = pending.get('distance', max(1, hand['move'])) if self.v6 else max(1, hand['move'])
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
        group.update(pos=None, route='outer', history=[], carry=0)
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

    @staticmethod
    def combat_tier(guard):
        if guard['kind'] == 'scout':
            return 'scout'
        if (guard.get('role') in ('extra', 'gate', 'shortcut', 'gatekeeper')
                or guard['kind'] in ('reaper', 'shortcutKeeper', 'finishKeeper')):
            return 'boss'
        return 'elite'

    def _combat_intent(self, boss, turn):
        if self.v6 and boss.get('v6'):
            import waves_v6
            intent = waves_v6.combat_intent(self, boss, turn)
            if intent:
                return intent
        cfg = self.rules['combatV3']
        pattern = cfg['intents'][self.combat_tier(boss)]
        kind = pattern[turn % len(pattern)]
        value = self.stats(boss)['attack']
        if boss.get('gimmick') in ('lastStand', 'gateArmor') and boss['hp'] <= self.stats(boss)['maxHp'] / 2:
            value = math.floor(value * 1.5)
        if kind == 'heavy':
            value *= cfg['heavyX']
        return dict(kind=kind, value=value)

    def start_combat(self, group, guard, boss_first=False, resume=None):
        s = self.state
        if s.get('combat') or not group['ids'] or guard['hp'] <= 0:
            return False
        before_phase = s['phase']
        drawn = []
        # manual_combat_draw(앱)면 시작 뽑기도 덱을 눌러 한다(stage='draw', 손패를 handSize까지).
        for _ in range(0 if self.manual_combat_draw else self.rules['combatV3']['drawOnStart']):
            if s['draw']:
                drawn.append(s['draw'].pop())
        s['hand'].extend(drawn)
        s.update(selected=[], rolled=[], roll_faces=[], locked=[], rethrows_left=0, rethrows_used=0, roll_batch=None)
        s['phase'] = 'COMBAT'
        s['combat'] = dict(group_id=group['id'], boss_id=guard['id'], boss_name=guard['name'],
                           boss_kind=guard['kind'], boss_role=guard['role'], boss_tier=self.combat_tier(guard),
                           pos=guard['pos'], boss_first=boss_first, turn=0, intent=self._combat_intent(guard, 0),
                           player_block=s.pop('turn_guard', 0) or 0, enemy_block=0, buff=s.get('turn_power', 0), discard=[],
                           stage='select', roll=None,
                           last_action=None, resume=deepcopy(resume) if resume is not None else dict(kind='standalone', phase=before_phase),
                           player_before=sum(s['pieces'][i]['hp'] for i in group['ids']), boss_before=guard['hp'],
                           events=[], drawn=drawn)
        # 2026-12-07: 적이 다가와 시작한 전투는 적 선턴. 첫 공격으로는 말이 쓰러지지 않는다(최소 HP 1).
        if boss_first:
            s['combat']['opening'] = self._enemy_turn(group, guard, opening=True)
        # 규칙 v4 §4: 한 합은 평소 던지기와 같으므로 손패를 4장 이상으로 채워 둔다.
        if self.manual_combat_draw:
            s['combat']['stage'] = 'draw'
        else:
            self._combat_refill()
        if self.v6:
            import skill_deck_v6
            skill_deck_v6.start_combat(self)
        self.touch()
        return s['combat']

    def combat_hand_eval(self, items):
        items = list(items)
        if not 1 <= len(items) <= 4:
            return dict(card_sum=0, combo=None, combo_bonus=0, ranks=[])
        ranks = [self.sticks[self.item(uid)['type']]['rank'] for uid in items]
        rules = self.data['coinRules']
        rows = {row['id']: row for row in rules['poker']}
        order = {key: i for i, key in enumerate(rows)}
        best_key, best = None, None
        for replacements in product(range(rules['rankMin'], rules['rankMax'] + 1), repeat=ranks.count(None)):
            choices = iter(replacements)
            values = [next(choices) if rank is None else rank for rank in ranks]
            counts = sorted((values.count(rank) for rank in set(values)), reverse=True)
            if counts[0] == 4: cid = 'four'
            elif counts[0] == 3: cid = 'three'
            elif counts == [2, 2]: cid = 'pair' if rules.get('matchCountOnly') else 'twoPair'
            elif counts[0] == 2: cid = 'pair'
            elif len(values) == 4 and not rules.get('matchCountOnly') and max(values) - min(values) == 3: cid = 'straight'
            else: cid = None
            bonus = self.rules['combatV3']['comboBonus'].get(cid, 0)
            total = sum(values)
            key = (total + bonus, -order.get(cid, len(order)), tuple(sorted(values, reverse=True)), replacements)
            if best_key is None or key > best_key:
                combo = dict(rows[cid], jokerRanks=list(replacements)) if cid else None
                best_key, best = key, dict(card_sum=total, combo=combo, combo_bonus=bonus, ranks=values)
        return best

    def combat_roll(self, items, faces):
        """전투 한 합의 윷 조합 점수 = 이동 칸수 + 숫자 족보 전투 보너스."""
        hand = self.hand_for(items, faces)
        combo = self.poker(items)
        bonus = self.rules['scoringV4']['combatComboBonus'].get(combo['id'] if combo else None, 0)
        steps = max(1, abs(hand['move']))
        return dict(hand=hand, combo=combo, steps=steps, combo_bonus=bonus, points=steps + bonus,
                    items=list(items), faces=list(faces))

    def combat_preview(self, items=None):
        s = self.state
        v4 = self.rules['scoringV4']
        combat = s.get('combat')
        group = next((g for g in s['groups'] if combat and g['id'] == combat['group_id']), None)
        attack = sum(self.stats(s['pieces'][i])['attack'] for i in group['ids'] if s['pieces'][i]['hp'] > 0) if group else 0
        bal = self.data.get('balanceV6') if self.v6 else None
        carry_div = bal.get('carryAttackDiv', v4['carryAttackDiv']) if bal else v4['carryAttackDiv']
        carry_bonus = (group.get('carry', 0) // carry_div) if group else 0
        if bal and bal.get('carryAttackCap') is not None:
            carry_bonus = min(bal['carryAttackCap'], carry_bonus)
        power = combat['buff'] if combat else s.get('turn_power', 0)
        roll = combat.get('roll') if combat else None
        if roll is None and combat and combat.get('stage') == 'rethrow' and s.get('rolled'):
            roll = self.combat_roll(s['rolled'], s['roll_faces'])
        points = roll['points'] if roll else 0
        base = attack + power + carry_bonus
        # 2026-12-07: 윷·모·잭팟이면 피해·방어 ×bigX와 한 번 더, 꽝이면 내 행동이 무효(적 피해 ×bustX).
        cfg = self.rules['combatV3']
        info = self.coin_info(roll['faces']) if roll else self.coin_info([])
        bust = info['bust']
        big = bool(roll) and not bust and (roll['hand']['id'] in cfg.get('bigOn', ()) or info['jackpot'])
        x = 0 if bust else cfg.get('bigX', 2) if big else 1
        return dict(group_attack=attack, buff=power + carry_bonus, carry_bonus=carry_bonus, power=power,
                    base=base, points=points, roll=roll, combo=roll['combo'] if roll else None,
                    card_sum=points, combo_bonus=roll['combo_bonus'] if roll else 0,
                    attack_damage=self.attack_damage(base, points) * x, defend_block=points * v4['defendPerPoint'] * x,
                    big=big, bust=bust, big_x=cfg.get('bigX', 2) if big else 1,
                    ready=roll is not None and bool(combat) and combat.get('stage') == 'choose')

    def attack_damage(self, base, points):
        """전투 공격 피해 = (말 공격력 + 보너스) × 윷 점수 ÷ combatDamageDiv(2026-12-07 하향, 반올림·최소 1).
        점수 계산은 그대로 두고 공격력 환산만 낮춘다. 윷 점수가 0이면 피해도 0이다."""
        if points <= 0:
            return 0
        div = (self.data.get('balanceV6') or {}).get('combatDamageDiv', self.rules['scoringV4'].get('combatDamageDiv', 1)) if self.v6 else self.rules['scoringV4'].get('combatDamageDiv', 1)
        return max(1, math.floor(base * points / div + .5))

    def combat_confirm(self):
        s = self.state
        combat = s.get('combat')
        if not self.in_combat_stage('rethrow') or len(s.get('rolled', [])) != self.rules['sticksPerToss']:
            return False
        combat['roll'] = self.combat_roll(s['rolled'], s['roll_faces'])
        combat['stage'] = 'choose'
        if self.v6:
            import skill_deck_v6
            skill_deck_v6.deal_hand(self)
        self.touch()
        return True

    def _combat_refill(self):
        """다음 합을 위해 손패를 남은 슬롯 수 이상으로 채운다. 못 채우면 False."""
        s, combat = self.state, self.state['combat']
        need = max(0, self.rules['sticksPerToss'] - len(s.get('rolled', ())))
        # 봉인된 패는 쓸 수 없으므로 세지 않는다.
        while sum(1 for uid in s['hand'] if not self.is_sealed(uid)) < need:
            if not s['draw'] and combat['discard']:
                s['draw'] = self.shuffle(combat['discard'])
                combat['discard'] = []
            if not s['draw']:
                return False
            s['hand'].append(s['draw'].pop())
        return True

    def _combat_draw_if_empty(self):
        s, combat = self.state, self.state['combat']
        if s['hand']:
            return True
        if not s['draw'] and combat['discard']:
            s['draw'] = self.shuffle(combat['discard'])
            combat['discard'] = []
        if s['draw']:
            s['hand'].append(s['draw'].pop())
            return True
        return False

    def _end_combat(self, won, reason=None):
        s, combat = self.state, self.state['combat']
        group = next(g for g in s['groups'] if g['id'] == combat['group_id'])
        boss = next(b for b in s['guards'] if b['id'] == combat['boss_id'])
        reward, mult_gain = 0, 0
        player_after = sum(s['pieces'][i]['hp'] for i in group['ids'])
        if won:
            v4 = self.rules['scoringV4']
            bal = (self.data.get('balanceV6') or {}) if self.v6 else {}
            mult_gain = bal.get('aWinX', v4['aWinX'])[combat['boss_tier']]
            s['round_mult'] = round(s.get('round_mult', 1.0) * mult_gain, 4)
            reward = self.enemy_reward(boss)
            for i in group['ids']:
                piece = s['pieces'][i]
                full = self.stats(piece)['maxHp']
                piece['hp'] = min(full, max(1, piece['hp']) + math.ceil(full * v4['winHealRatio']))
            player_after = sum(s['pieces'][i]['hp'] for i in group['ids'])
            s['turn_add'] = s.get('turn_add', 0) + reward
            if self.v6:
                import loot_skills
                loot_skills.on_enemy_defeated(self, boss, combat['boss_tier'])
        else:
            self._catch_group(group)
            s['turn_add'] = 0
        s['used'].extend(combat['discard'] + s.get('rolled', []))
        combat['discard'] = []
        pending = s.get('pending')
        if pending:
            s.update(rolled=list(pending['items']), roll_faces=list(pending['faces']),
                     locked=[True] * len(pending['items']))
        else:
            s.update(rolled=[], roll_faces=[], locked=[])
        s['selected'] = []
        result = dict(type='combat', group=self.name(group), group_id=group['id'], survivors=self.name(group),
                      boss=boss['name'], boss_id=boss['id'], role=boss['role'], tier=combat['boss_tier'],
                      boss_first=combat['boss_first'], player_before=combat['player_before'], player_after=player_after,
                      boss_before=combat['boss_before'], boss_after=boss['hp'], win=won, caught=not won,
                      reward=reward, mult_gain=mult_gain, reason=reason, events=combat['events'],
                      last_action=combat['last_action'])
        s['events'].append(result)
        s['combat'] = None
        s['phase'] = 'RESOLVE'
        self.touch()
        self._resume_after_combat(combat['resume'], result)
        return result

    def play_combat_card(self, index):
        """v6 전투 스킬 덱: 제시된 스킬 카드 3장 중 하나를 선택해 발동한다."""
        s = self.state
        combat = s.get('combat')
        if not self.v6 or s['phase'] != 'COMBAT' or not combat or combat.get('stage') != 'choose':
            return False
        hand = combat.get('skill_hand') or []
        if not 0 <= index < len(hand):
            return False
        import skill_deck_v6
        card_pv = skill_deck_v6.card_preview(self, hand[index])
        skill_deck_v6.consume_hand(self, index)
        return self.combat_action(card_pv['action'], skill_card=card_pv)

    def combat_action(self, kind, skill_card=None):
        s = self.state
        if s['phase'] != 'COMBAT' or not s.get('combat') or kind not in ('attack', 'defend'):
            return False
        combat = s['combat']
        if combat.get('stage') != 'choose' or not combat.get('roll'):
            return False
        group = next(g for g in s['groups'] if g['id'] == combat['group_id'])
        boss = next(b for b in s['guards'] if b['id'] == combat['boss_id'])
        preview = self.combat_preview()
        info = self.coin_info(combat['roll']['faces'])
        if info['guarded']:
            s['inventory'].remove('luckPouch')
            self.log('복주머니가 꽝을 막았다')
        bust, big = preview['bust'], preview['big']
        attack_damage, defend_block = preview['attack_damage'], preview['defend_block']
        if skill_card is not None and not bust:
            if skill_card.get('damage', 0) > 0 and kind == 'attack':
                attack_damage = skill_card['damage']
            if skill_card.get('block', 0) > 0:
                defend_block = skill_card['block']
            if skill_card.get('heal', 0) > 0:
                for pid in group['ids']:
                    piece = s['pieces'][pid]
                    if piece['hp'] > 0:
                        piece['hp'] = min(self.stats(piece)['maxHp'], piece['hp'] + skill_card['heal'])
            iid = skill_card.get('item_id')
            if iid and iid in s.get('inventory', []):
                s['inventory'].remove(iid)
                self.log(f"전투 소지품 카드 사용 · {skill_card['title']}")
        roll = combat['roll']
        skill_events, fixed, mods = [], 0, {}
        if self.v6 and not bust:
            import loot_skills, waves_v6
            # v6 순서: 주인 대표·습득 기술 → 업힌 동료 지원 → 적 의도 반응.
            marked = (combat['intent']['kind'] == 'heavy' and
                      loot_skills.combat_state(self)['player_marks'] > 0)
            mods = loot_skills.resolve_skills(self, kind, roll, group, guarded=info['guarded'])
            if skill_card is not None:
                if skill_card.get('armor_break', 0) > 0:
                    mods['armorBreak'] = mods.get('armorBreak', 0) + skill_card['armor_break']
                if kind == 'defend' and skill_card.get('damage', 0) > 0:
                    fixed += skill_card['damage']
            attack_damage, fixed, skill_events = loot_skills.apply_skills(self, mods, kind, attack_damage, group, boss)
            waves_v6.player_action(self, kind, roll, boss, marked=marked)
        selected = list(s.get('rolled', []))
        combat['discard'].extend(selected)
        s.update(rolled=[], roll_faces=[], locked=[], rethrows_left=0, rethrows_used=0)
        combat['roll'] = None
        combat['stage'] = 'select'
        action = dict(kind='bust' if bust else kind, preview=preview, items=selected, player_damage=0, enemy_damage=0,
                      blocked=0, enemy_action=None, pos=combat['pos'], bust=bust, big=big, extra_turn=big)
        if self.v6:
            action.update(skill_events=skill_events, armor=None, fixed_damage=0, skill_card=skill_card)
        if bust:
            combat['events'].append(dict(type='bust', side='player', pos=boss['pos']))
        elif kind == 'attack':
            if skill_card is not None and skill_card.get('block', 0) > 0:
                combat['player_block'] += skill_card['block']
            blocked = min(combat['enemy_block'], attack_damage)
            combat['enemy_block'] -= blocked
            damage = attack_damage - blocked
            if self.v6:
                import waves_v6
                damage, action['armor'] = waves_v6.apply_armor(self, boss, damage, roll, mods.get('armorBreak', 0))
            before = boss['hp']
            boss['hp'] = max(0, boss['hp'] - damage)
            action.update(player_damage=before - boss['hp'], blocked=blocked)
            combat['events'].append(dict(type='strike', side='player', damage=before - boss['hp'],
                                         before=before, after=boss['hp'], pos=boss['pos']))
        else:
            combat['player_block'] += defend_block
        if fixed:
            import loot_skills
            action['fixed_damage'] = loot_skills.apply_fixed(self, boss, fixed)
        combat['last_action'] = action
        if boss['hp'] <= 0:
            return self._finish_or_hold(True, None, action)
        if action['extra_turn']:
            # 윷·모·잭팟: 한 번 더. 적은 이번 합을 건너뛴다.
            return self._combat_next_turn(action)
        action['enemy_action'] = self._enemy_turn(group, boss, mult=self.rules['combatV3'].get('bustX', 2) if action['bust'] else 1)
        action.update(enemy_damage=action['enemy_action']['damage'], taken=action['enemy_action']['taken'],
                      player_block=action['enemy_action']['player_block'])
        if sum(s['pieces'][i]['hp'] for i in group['ids']) <= 0:
            return self._finish_or_hold(False, 'hp_depleted', action)
        return self._combat_next_turn(action)

    def _combat_next_turn(self, action):
        """내 다음 차례 준비(2026-12-07): 평소 턴처럼 덱에서 손패를 handSize까지 뽑는다.
        manual_combat_draw(앱)면 stage='draw'로 멈춰 덱을 눌러 뽑게 하고, 아니면 바로 뽑는다."""
        s, combat = self.state, self.state['combat']
        if self.v6:
            import waves_v6
            boss = next(b for b in s['guards'] if b['id'] == combat['boss_id'])
            phase = waves_v6.after_exchange(self, boss)
            if phase:
                action['boss_phase'] = phase
        usable = sum(1 for uid in s['hand'] if not self.is_sealed(uid)) + len(s['draw']) + len(combat['discard'])
        if usable < self.rules['sticksPerToss']:
            return self._end_combat(False, 'cards_exhausted')
        combat['stage'] = 'draw'
        if not self.manual_combat_draw:
            self.combat_draw()
        self.touch()
        return action

    def combat_draw(self):
        """전투 중 덱 뽑기: 손패를 handSize까지 채운다. 덱이 비면 버린 패를 섞어 덱으로 만든다."""
        s, combat = self.state, self.state.get('combat')
        if not self.in_combat_stage('draw'):
            return False
        s['last_draw'] = []
        while len(s['hand']) < self.rules['handSize']:
            if not s['draw'] and combat['discard']:
                s['draw'] = self.shuffle(combat['discard'])
                combat['discard'] = []
            if not s['draw']:
                break
            uid = s['draw'].pop()
            s['hand'].append(uid)
            s['last_draw'].append(uid)
        if sum(1 for uid in s['hand'] if not self.is_sealed(uid)) < self.rules['sticksPerToss']:
            self._end_combat(False, 'cards_exhausted')
            return False
        combat['stage'] = 'select'
        self.touch()
        return True

    def _finish_or_hold(self, won, reason, action):
        if not self.defer_combat_end:
            return self._end_combat(won, reason)
        combat = self.state['combat']
        combat.update(stage='over', ending=dict(won=won, reason=reason))
        action['ending'] = 'win' if won else 'lose'
        self.touch()
        return action

    def finish_combat(self):
        """stage='over'로 멈춘 전투를 닫는다(HP 0 장면을 보여 준 뒤)."""
        combat = self.state.get('combat')
        if self.state['phase'] != 'COMBAT' or not combat or combat.get('stage') != 'over':
            return False
        ending = combat.pop('ending')
        return self._end_combat(ending['won'], ending['reason'])

    def _enemy_turn(self, group, boss, mult=1, opening=False):
        """적의 한 합(2026-12-07): 적도 윷 4개를 자동으로 던진다. 윷·모면 피해 ×bigX.
        mult: 내가 꽝을 내면 ×bustX. opening=True(적 선턴 첫 공격)는 말을 쓰러뜨리지 않는다."""
        s, combat, cfg = self.state, self.state['combat'], self.rules['combatV3']
        combat['enemy_block'] = 0
        intent = dict(combat['intent'])
        if self.v6:
            import waves_v6
            intent = waves_v6.prepare_enemy_intent(self, boss, intent)
        faces = ['flat' if self.random() < .5 else 'back' for _ in range(self.rules['sticksPerToss'])]
        flats = faces.count('flat')
        big = flats in (0, len(faces))
        hand = self.hands['mo' if flats == 0 else next(h['id'] for h in self.hands.values()
                                                       if h['flats'] == flats and not h.get('markedOnly'))]
        before = sum(s['pieces'][i]['hp'] for i in group['ids'])
        result = dict(intent, faces=faces, hand=hand['name'], big=big, mult=mult, damage=0, taken=0,
                      opening=opening, player_block=combat['player_block'], blocked=0)
        handled = False
        if self.v6:
            import waves_v6
            handled = waves_v6.enemy_action(self, group, boss, intent, result, mult)
        if handled:
            pass
        elif intent['kind'] in ('attack', 'heavy'):
            value = intent['value'] * (cfg.get('bigX', 2) if big else 1) * mult
            taken = max(0, value - combat['player_block'])
            if opening:
                taken = min(taken, max(0, before - 1))
            self.damage(group, taken)
            after = sum(s['pieces'][i]['hp'] for i in group['ids'])
            # 실제로 막힌 양만 기록한다(되울림·엇박은 이 값만 본다. 방패 의도 차례에는 0).
            result.update(value=value, damage=before - after, taken=taken, blocked=min(value, combat['player_block']))
            combat['events'].append(dict(type='strike', side='enemy', damage=before - after, before=before,
                                         after=after, pos=boss['pos'], big=big, mult=mult, faces=faces))
        else:
            combat['enemy_block'] = intent['value']
        if self.v6:
            import loot_skills
            loot_skills.after_enemy_turn(self, group, result)
        combat['player_block'] = 0
        combat['turn'] += 1
        combat['intent'] = self._combat_intent(boss, combat['turn'])
        return result

    def auto_combat_pick(self):
        """시뮬레이션용: 숫자가 큰 남은 슬롯 장수를 고른다."""
        if self.state['phase'] != 'COMBAT':
            return []
        rank = lambda uid: self.sticks[self.item(uid)['type']]['rank'] or 6
        hand = [uid for uid in self.state['hand'] if not self.is_sealed(uid)]
        need = max(0, self.rules['sticksPerToss'] - len(self.state.get('rolled', ())))
        return sorted(hand, key=lambda uid: (-rank(uid), uid))[:need]

    def auto_resolve_combat(self, max_turns=40):
        for _ in range(max(0, max_turns)):
            s = self.state
            if s['phase'] != 'COMBAT':
                return True
            combat = s['combat']
            if combat.get('stage') == 'over':
                self.finish_combat()
                continue
            if combat.get('stage') == 'draw':
                self.combat_draw()
                continue
            if combat.get('stage', 'select') == 'select':
                if not self._combat_refill():
                    self._end_combat(False, 'cards_exhausted')
                    continue
                s['selected'] = self.auto_combat_pick()
                if not self.toss():
                    self._end_combat(False, 'cards_exhausted')
                    continue
            if combat.get('stage') == 'rethrow':
                self.combat_confirm()
            if combat.get('stage') == 'choose':
                self.combat_action('attack')
        return self.state['phase'] != 'COMBAT'

    def fight(self, group, boss, boss_first=False):
        """Legacy entry point now opens interactive v3 combat; it never auto-resolves."""
        return self.start_combat(group, boss, boss_first)

    def fight_steps(self, group, boss, boss_first=False):
        combat = self.start_combat(group, boss, boss_first)
        if combat:
            yield dict(type='combatStart', title=boss['name'], pos=boss['pos'], boss_first=boss_first)
        return combat

    def _resume_after_combat(self, resume, result):
        if resume['kind'] == 'move':
            resume['had_combat'] = True
            resume['earned_rewards'] += result['reward']
            resume['caught'] = resume['caught'] or result['caught']
            resume['landing_battle'] = dict(boss=result['boss'], role=result['role'], win=result['win'],
                                           reward=result['reward'], caught=result['caught'])
            self.finish_steps(self._continue_move(resume))
        elif resume['kind'] == 'enemy':
            resume['reports'][-1]['battle'] = result
            after = resume.get('after')
            if after and after['kind'] == 'move':
                after['had_combat'] = True
                after['earned_rewards'] += result['reward']
                # 적 턴에 다른 말이 잡혀도 이동한 말의 정산은 잡힘으로 보지 않는다.
                after['caught'] = after['caught'] or (result['caught'] and result['group_id'] == after['group_id'])
            self.finish_steps(self._continue_enemies(resume))
        else:
            self.state['phase'] = resume.get('phase', 'DRAW')
            self.update_enemy_intents()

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

    def enemy_steps(self, after=None):
        if self.state.get('combat'):
            return None
        context = dict(kind='enemy', remaining_enemy_ids=[b['id'] for b in self.state['guards']
                       if b['kind'] == 'scout' and b['hp'] > 0], reports=[], after=deepcopy(after),
                       return_phase=self.state['phase'])
        return (yield from self._continue_enemies(context))

    def _continue_enemies(self, context):
        s = self.state
        while context['remaining_enemy_ids']:
            eid = context['remaining_enemy_ids'].pop(0)
            enemy = next((b for b in s['guards'] if b['id'] == eid and b['hp'] > 0), None)
            if enemy is None:
                continue
            target, path = self._scout_plan(enemy)
            report = dict(name=enemy['name'], origin=enemy['pos'], arrival=enemy['pos'], hand=None,
                          path=[], battle=None, target=None)
            context['reports'].append(report)
            enemy['targetPieceId'] = None
            if target is not None and path:
                enemy['targetPieceId'] = target['ids'][0]
                report['target'] = enemy['targetPieceId']
                if len(path) > 1:
                    start, enemy['pos'] = enemy['pos'], path[1]
                    report.update(arrival=enemy['pos'], path=[enemy['pos']])
                    yield dict(type='step', id=enemy['id'], origin=start, pos=enemy['pos'], enemy=True,
                               title=f"{enemy['name']} · 말 {self.name(target)} 추적")
                contact = next((g for g in self.living() if self.same(g['pos'], enemy['pos'])), None)
                if contact is not None:
                    if context.get('after') and context['after']['kind'] == 'move':
                        context['after']['had_combat'] = True
                    self.start_combat(contact, enemy, True, context)
                    s['enemies'] = deepcopy(context['reports'])
                    yield dict(type='combatStart', title=enemy['name'], pos=enemy['pos'], boss_first=True)
                    return context['reports']
        s['enemies'] = context['reports']
        self.update_enemy_intents()
        after = context.get('after')
        if after:
            decision = self.master_phase()
            if decision:
                ch = decision['change']
                s['events'].append(dict(type='master', kind=decision['kind'], event=decision['event'], line=decision['line']))
                yield dict(type='master', title='게임마스터', kind=decision['kind'], event=decision['event'],
                           detail=decision['line'], line=decision['line'], pos=ch.get('pos'), delta=0)
            if after['kind'] == 'move':
                yield from self._complete_move(after)
            else:
                self.finish_turn(run_enemies=False)
        else:
            s['phase'] = context['return_phase']
        return context['reports']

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

    def _gm_route_candidates(self, candidates, polarity):
        """BFS·휴리스틱으로 플레이어 전방 2~7칸 주변에 GM 이벤트를 배치한다.
        디메리트는 최단 직행 경로 위(×3), 메리트는 우회/분기 경로 위(×3)를 우선한다."""
        from collections import deque
        from maps import player_edges
        if not candidates:
            return None
        group = self.active()
        start = (group['pos'] if group and group.get('pos') not in (None, 'END') else '0')
        edges = player_edges(self.board)
        walls = set(self.obstacles)
        dist = {start: 0}
        q = deque([start])
        while q:
            cur = q.popleft()
            for nxt in edges.get(cur, ()):
                if nxt not in walls and nxt not in dist:
                    dist[nxt] = dist[cur] + 1
                    q.append(nxt)
        direct = set(self.board_path(start, 'G') or ())
        weights = []
        for pos in candidates:
            d = dist.get(pos, 99)
            w = 3.0 if 2 <= d <= 7 else (1.5 if 1 <= d <= 10 else 0.35)
            on_direct = pos in direct
            if polarity == 'demerit' and on_direct:
                w *= 3.0
            elif polarity == 'merit' and not on_direct and d <= 9:
                w *= 3.0
            weights.append(w)
        total = sum(weights)
        roll = self.random() * total
        for pos, w in zip(candidates, weights):
            roll -= w
            if roll <= 0:
                return pos
        return candidates[-1]

    def _plan_master_change(self, target_turn):
        s = self.state
        all_kinds = [t['id'] for t in self.data['specialTiles']]
        merit_kinds = {'fortune', 'well', 'haste'}
        demerit_kinds = {'tax', 'thorns'}
        pool = [k for k in self.row.get('tileKinds', []) if k in all_kinds]
        if len(pool) < 2:
            pool = all_kinds
        # 플레이어 상황에 따라 메리트/디메리트 비중 조절
        pieces = s.get('pieces') or ()
        hp_ratio = (sum(max(0, p['hp']) for p in pieces) / max(1, sum(self.stats(p)['maxHp'] for p in pieces))) if pieces else 1.0
        target = max(1, s.get('target', 1))
        score_ratio = s.get('score', 0) / target
        prefer_merit = (hp_ratio < 0.55) or (score_ratio < 0.45 and s.get('turn', 0) >= 3)
        prefer_demerit = (score_ratio >= 0.75) and hp_ratio >= 0.65
        if prefer_merit:
            typed = [k for k in pool if k in merit_kinds]
        elif prefer_demerit:
            typed = [k for k in pool if k in demerit_kinds]
        else:
            typed = pool
        if procgen.match(self):
            # 절차생성 매치에서도 전방 우회·직행 경로에 메리트/디메리트 변주를 허용하되 시작 1~3칸은 보존
            walls = set(self.obstacles)
            guard_posts = {b['pos'] for b in s['guards'] if b['hp'] > 0}
            forbidden = {'0', '1', '2', '3', 'J', 'G', 'END'} | walls | guard_posts
            candidates = [n['id'] for n in self.board['nodes'] if 'aliasOf' not in n and n['id'] not in forbidden]
            if not candidates:
                return None
            pool = ['fortune', 'haste', 'tax']
            if prefer_merit:
                pool = ['fortune', 'well', 'haste']
            elif prefer_demerit:
                pool = ['tax', 'fortune', 'haste']
            new_type = pool[int(self.random() * len(pool))]
            polarity = 'merit' if new_type in merit_kinds else 'demerit'
            pos = self._gm_route_candidates(candidates, polarity)
            existing = next((t for t in self.plan_now()['tiles'] if t['pos'] == pos), None)
            old_type = existing['type'] if existing else None
            if old_type == new_type:
                alt = [k for k in pool if k != old_type] or [k for k in all_kinds if k != old_type]
                if alt:
                    new_type = alt[int(self.random() * len(alt))]
                    polarity = 'merit' if new_type in merit_kinds else 'demerit'
        else:
            new_type = (typed or pool)[int(self.random() * len(typed or pool))]
            polarity = 'merit' if new_type in merit_kinds else 'demerit'
            existing_tiles = self.plan_now()['tiles']
            if not self.v6 and existing_tiles:
                candidates = [t['pos'] for t in existing_tiles]
            else:
                walls = set(self.obstacles)
                guard_posts = {b['pos'] for b in s['guards'] if b['hp'] > 0}
                forbidden = {'0', 'J', 'G', 'END'} | walls | guard_posts
                candidates = [n['id'] for n in self.board['nodes'] if 'aliasOf' not in n and n['id'] not in forbidden]
            if not candidates:
                return None
            pos = self._gm_route_candidates(candidates, polarity)
            existing = next((t for t in existing_tiles if t['pos'] == pos), None)
            old_type = existing['type'] if existing else None
            if old_type == new_type:
                alt = [k for k in (typed or pool) if k != old_type] or [k for k in all_kinds if k != old_type]
                if alt:
                    new_type = alt[int(self.random() * len(alt))]
                    polarity = 'merit' if new_type in merit_kinds else 'demerit'
        tile_meta = next(t for t in self.data['specialTiles'] if t['id'] == new_type)
        return dict(turn=target_turn, pos=pos, type=new_type, old_type=old_type, name=tile_meta['name'],
                    polarity=polarity, effect_text=tile_meta.get('effect', ''))

    def _gm_line(self, kind, when, **fields):
        text = self.data['gameMaster']['eventsV4']['lines'][kind][when]
        for key, value in fields.items():
            text = text.replace('{' + key + '}', str(value))
        return text

    def _plan_master_event(self, target_turn):
        """규칙 v4 §6: 칸 조정·말 배치·말 조종·패 간섭 중 하나를 고른다."""
        s = self.state
        cfg = self.data['gameMaster']['eventsV4']
        weights = dict(cfg['weights'])
        if procgen.match(self):
            # Preserve both forks, initial pressure and all response hands.
            weights = {k: w for k, w in weights.items() if k == 'tile'}
            if not weights:
                return None
        if not [g for g in self.living() if g['pos'] not in (None, 'END') and g['history']]:
            weights.pop('push', None)
        kinds = list(weights)
        roll, pick = self.random() * sum(weights.values()), kinds[-1]
        for kind in kinds:
            roll -= weights[kind]
            if roll <= 0:
                pick = kind
                break
        event = dict(turn=target_turn, event=pick, line_fields={})
        if pick == 'tile':
            change = self._plan_master_change(target_turn)
            if not change:
                return None
            event.update(change)
            event['line_fields'] = dict(pos=change['pos'], name=change['name'])
        elif pick == 'place':
            walls = set(self.obstacles)
            taken = {b['pos'] for b in s['guards'] if b['hp'] > 0} | {g['pos'] for g in self.living()}
            forbidden = {'0', 'J', 'G', 'END', None} | walls | taken
            nodes = [n['id'] for n in self.board['nodes'] if 'aliasOf' not in n and n['id'] not in forbidden]
            if not nodes:
                return None
            event['pos'] = self._gm_route_candidates(nodes, 'demerit')
            event['polarity'] = 'demerit'
            event['effect_text'] = '전방 경로에 적 출현'
            event['line_fields'] = dict(pos=event['pos'])
        elif pick == 'push':
            event['steps'] = 1 + int(self.random() * 2)
            event['line_fields'] = dict(steps=event['steps'], piece='')
        elif pick == 'ban':
            combos = ['pair', 'twoPair', 'three', 'straight']
            combo = combos[int(self.random() * len(combos))]
            name = next(r['name'] for r in self.data['coinRules']['poker'] if r['id'] == combo)
            event.update(combo=combo, combo_name=name)
            event['line_fields'] = dict(combo=name)
        event['announce_line'] = self._gm_line(pick, 'announce', **event['line_fields'])
        return event

    def _apply_master_event(self, event):
        s = self.state
        cfg = self.data['gameMaster']['eventsV4']
        kind, turn = event['event'], s['turn']
        fields = dict(event.get('line_fields', {}))
        if kind == 'tile':
            tiles = self.plan_now()['tiles']
            existing = next((t for t in tiles if t['pos'] == event['pos']), None)
            if existing is not None:
                existing['type'] = event['type']
            else:
                tiles.append(dict(pos=event['pos'], type=event['type']))
        elif kind == 'place':
            if self.boss_at(event['pos']) or any(self.same(g['pos'], event['pos']) for g in self.living()):
                return None
            guard = self._make_guard(len(s['guards']), dict(role='monster', id='scout', post=event['pos']))
            guard['id'] = f"gm-{turn}-{len(s['guards'])}"
            s['guards'].append(guard)
            event['guard_id'] = guard['id']
        elif kind == 'push':
            groups = [g for g in self.living() if g['pos'] not in (None, 'END') and g['history']]
            if not groups:
                return None
            group = groups[int(self.random() * len(groups))]
            moved = []
            for _ in range(event['steps']):
                if not group['history'] or self.boss_at(group['history'][-1]['pos']):
                    break
                group.update(group['history'].pop())
                moved.append(group['pos'])
            if not moved:
                return None
            event.update(group_id=group['id'], path=moved, pos=group['pos'])
            fields.update(piece=self.name(group), steps=len(moved))
        elif kind == 'ban':
            s['gm_ban'] = dict(combo=event['combo'], name=event['combo_name'], until=turn + cfg['banTurns'])
        elif kind == 'seal':
            pool = [uid for uid in s['deck'] if uid in s['draw'] or uid in s['hand']]
            if not pool:
                return None
            uid = pool[int(self.random() * len(pool))]
            if uid in s['selected']:
                s['selected'].remove(uid)
            s['gm_seal'] = dict(uid=uid, until=turn + cfg['sealTurns'])
            event['uid'] = uid
        elif kind == 'luck':
            s['gm_luck'] = dict(delta=cfg['luckDelta'], until=turn + cfg['luckTurns'])
        event['line'] = self._gm_line(kind, 'apply', **fields)
        s['gm_last'] = dict(event)
        self.log('마스터: ' + event['line'])
        return event

    def master_phase(self):
        s = self.state
        master = s.get('master')
        if not master:
            return None
        cycle = max(1, int(master.get('cycle', 3)))
        turn = s['turn']
        if turn > 0 and turn % cycle == 0:
            planned = s.get('master_next')
            event = planned if (planned and planned.get('turn') == turn) else self._plan_master_event(turn)
            s['master_next'] = None
            applied = self._apply_master_event(event) if event else None
            if not applied:
                return None
            return dict(kind='apply', change=applied, line=applied['line'], event=applied['event'])
        if cycle >= 2 and (turn + 1) % cycle == 0:
            event = self._plan_master_event(turn + 1)
            s['master_next'] = event
            if event:
                self.log('마스터 예고: ' + event['announce_line'])
                return dict(kind='announce', change=event, line=event['announce_line'], event=event['event'])
        return None

    def preview(self, route=None):
        if self.state['phase'] != 'MOVE': return None
        clone = Game(self.data, self.state['seed'], maps_dir=self._maps_dir, v6=self.v6)
        clone._maps = self._maps
        clone._match_maps = self._match_maps
        clone.state = deepcopy(self.state)
        result = clone._move(route)
        if clone.state['phase'] == 'COMBAT' and not clone.auto_resolve_combat():
            return None
        result = (clone.state.get('roll_detail') or {}).get('result', result)
        return dict(revision=self.state['revision'], state=clone.state, **result) if result else None

    def _move(self, route=None):
        return self.finish_steps(self.move_steps(route))

    def move_steps(self, route=None):
        s, g = self.state, self.active()
        if s['phase'] != 'MOVE' or g is None:
            return None
        s['phase'] = 'RESOLVE'
        detail = s['roll_detail']
        context = dict(kind='move', group_id=g['id'], origin_start=g['pos'], initial_size=len(g['ids']),
                       before=self.weight(g), before_score=s['score'], group_name=self.name(g),
                       remaining_steps=[] if detail.get('skipped') else self.movement(g, route),
                       moved_steps=0, path=[], earned_rewards=0, had_combat=False, caught=False,
                       checked_origin=False, landing_battle=None, stage='walk', skipped=detail.get('skipped'))
        if procgen.match(self) and s['pending'].get('stride'):
            procgen.match(self)['uses']['forkStride'] = 1
            detail.update(trait_id='forkStride', delta=1, uses_left=0)
        return (yield from self._continue_move(context))

    def _move_result(self, context):
        group = next(g for g in self.state['groups'] if g['id'] == context['group_id'])
        return dict(path=deepcopy(context['path']), arrival=context.get('arrival', group['pos']),
                    before=context['before'], after=self.weight(group), score_gain=self.state['score'] - context['before_score'],
                    group=context['group_name'], value=context.get('value'))

    def _settle_move(self, context):
        s = self.state
        group = next(g for g in s['groups'] if g['id'] == context['group_id'])
        value = self.calculate(s['pending'], size=max(context['initial_size'], len(group['ids'])),
                               steps=context['moved_steps'], arrival=context['arrival'], origin=context['origin_start'],
                               battle=context['landing_battle'], earned_rewards=context['earned_rewards'], caught=context['caught'],
                               special_score=context.get('special_add'))
        context['special_add'] = value['special_add']
        context['value'] = value
        s['turn_add'] = value['add_score']
        # 규칙 v4 §1: 득점은 말이 들고 있다가 완주하면 확정한다.
        before_carry = context.setdefault('before_carry', group.get('carry', 0))
        carried = 0 if value['caught'] else max(0, before_carry + value['gain'])
        if context['arrival'] == 'END' and group['ids'] and not value['caught']:
            s['score'] = max(0, context['before_score'] + carried)
            group['carry'] = 0
            value['banked'] = carried
        else:
            s['score'] = context['before_score']
            group['carry'] = carried
            value['banked'] = 0
        value['carry'] = group['carry']
        return value

    def _continue_move(self, context):
        s = self.state
        g = next(g for g in s['groups'] if g['id'] == context['group_id'])
        if not context['checked_origin']:
            context['checked_origin'] = True
            boss = self.boss_at(g['pos'])
            if boss:
                # 출발 칸에 이미 적이 와 있다 = 적이 나에게 온 것이므로 적 선턴(2026-12-07).
                context['had_combat'] = True
                self.start_combat(g, boss, True, resume=context)
                yield dict(type='combatStart', title=boss['name'], pos=boss['pos'], boss_first=True)
                return self._move_result(context)
        while context['remaining_steps'] and not context['caught']:
            step = context['remaining_steps'].pop(0)
            if not g['ids'] or step['pos'] == 'END':
                break
            origin = g['pos']
            if s['pending']['hand']['move'] < 0:
                if g['history']:
                    g['history'].pop()
            else:
                g['history'].append(dict(pos=g['pos'], route=g['route']))
            g.update(step)
            context['path'].append(step)
            context['moved_steps'] += 1
            context['landing_battle'] = None
            yield dict(type='step', id=g['id'], origin=origin, pos=g['pos'], enemy=False)
            boss = self.boss_at(g['pos'])
            if boss:
                context['had_combat'] = True
                self.start_combat(g, boss, resume=context)
                yield dict(type='combatStart', title=boss['name'], pos=boss['pos'], boss_first=False)
                return self._move_result(context)
        if not context['caught']:
            partner = next((x for x in s['groups'] if x is not g and g['pos'] not in (None, 'END')
                            and self.same(x['pos'], g['pos'])), None) if g['ids'] and context['path'] else None
            if partner:
                g['ids'] = sorted(g['ids'] + partner['ids'])
                # 이동한 말의 보유 점수를 먼저 기준에 넣은 뒤 업힌 말의 점수를 더한다.
                context.setdefault('before_carry', g.get('carry', 0))
                context['before_carry'] += partner.get('carry', 0)
                g['carry'] = g.get('carry', 0) + partner.get('carry', 0)
                s['groups'].remove(partner)
                self.log('업기 ' + self.name(g))
            if g['ids'] and g['pos'] == 'G' and not self.boss_at('G'):
                yield dict(type='step', id=g['id'], origin='G', pos='END', enemy=False)
                g['pos'] = 'END'
                context['path'].append(dict(pos='END', route=g['route']))
            if self.v6 and context['path'] and g['ids'] and g['pos'] != 'END':
                import loot_skills
                loot = loot_skills.visit_drop(self, g)
                if loot:
                    yield dict(loot, type='loot', title=loot['gear']['name'], delta=0)
            if context['path'] and g['ids'] and g['pos'] != 'END':
                tile_info = self.apply_tile(g)
                if tile_info and (tile_info['hpAfter'] != tile_info['hpBefore'] or tile_info['speedChanged']):
                    yield dict(type='tile', title=tile_info['tile']['name'], delta=0, detail=tile_info['tile']['effect'],
                               positive=tile_info['positive'], pos=g['pos'], hpBefore=tile_info['hpBefore'],
                               hpAfter=tile_info['hpAfter'], maxHp=tile_info['maxHp'])
        context['arrival'] = g['pos']
        if self.v6 and s['pending'].get('guide_target'):
            target = s['pending']['guide_target']
            s['roll_detail'].update(guide_target=target, guide_landed=bool(context['path']) and
                                    self.same(target, g['pos']) and not context['caught'])
        value = self._settle_move(context)
        self.change(value['cell_label'], value['gain'], s['pending']['hand']['name'], 'settled')
        yield dict(type='score', title='A × B', value=value, delta=value['gain'], pos=g['pos'])
        context['stage'] = 'finish'
        if s['score'] < s['target']:
            yield from self.enemy_steps(after=context)
        else:
            yield from self._complete_move(context)
        return self._move_result(context)

    def _complete_move(self, context):
        s = self.state
        g = next(g for g in s['groups'] if g['id'] == context['group_id'])
        old_gain = context['value']['gain']
        value = self._settle_move(context)
        if value['gain'] != old_gain:
            delta = value['gain'] - old_gain
            self.change('전투 정산', delta, 'A × B', 'settled')
            yield dict(type='score', title='전투 정산', value=value, delta=delta, pos=g['pos'])
        heal = 0
        if False:  # 규칙 v4: 숫자 족보는 B에만 영향을 준다(회복 없음).
            amount = s['turn_buff'] * self.rules['scoringV3']['healPerBuff']
            for i in g['ids']:
                piece = s['pieces'][i]
                before = piece['hp']
                piece['hp'] = min(self.stats(piece)['maxHp'], piece['hp'] + amount)
                heal += piece['hp'] - before
            s['events'].append(dict(type='heal', group_id=g['id'], amount=heal, per_piece=amount))
            self.change('숫자 족보 회복', heal, 'HP', 'hp')
            yield dict(type='heal', pos=g['pos'], amount=heal)
        if g['pos'] == 'END' and g['ids']:
            if s['score'] >= s['target']:
                for i in g['ids']:
                    s['pieces'][i]['settled'] = True
            else:
                g.update(pos=None, route='outer', history=[])
        detail = s['roll_detail']
        detail.update(arrival=context['arrival'], group=context['group_name'], value=value,
                      steps=context['moved_steps'], heal=heal, had_combat=context['had_combat'],
                      stationary_fight=not context['path'] and context['had_combat'])
        alerts = self.data['presentation'].get('alerts')
        if (alerts and not s.get('low_score_warned') and s['target'] > 0 and 0 < s['tosses'] <= alerts['lateTosses']
                and s['score'] <= s['target'] * alerts['lowScoreRatio'] and self.living()):
            s['low_score_warned'] = True
            yield dict(type='alert', title='목표 점수 부족',
                       detail=f"{s['score']:,} / {s['target']:,}점 · 남은 투척 {s['tosses']}회")
        if self.v6:
            import waves_v6
            # 이동 확정 1회 = 웨이브 시계 1칸(전투 합·재투척은 세지 않는다).
            for wave_event in waves_v6.tick(self):
                yield dict(wave_event, title=wave_event.get('name', '증원'), delta=0, pos=wave_event.get('node'))
        self.finish_turn(run_enemies=False)
        detail['result'] = self._move_result(context)
        return detail['result']

    def commit(self, projection):
        if not projection or self.state['phase'] != 'MOVE' or projection['revision'] != self.state['revision']: return False
        m = procgen.match(self)
        other = (projection['state'].get('v6') or {}).get('match')
        if m or other:
            if not m or not other or m['plan']['plan_hash'] != other['plan']['plan_hash'] or m['active'] != other['active']:
                return False
        self.state = deepcopy(projection['state']); self.touch(); return True

    def finish_turn(self, run_enemies=True):
        s = self.state
        if procgen.match(self) and s['phase'] in ('CHOICE', 'SHOP', 'DEMO_END', 'WIN', 'LOSE', 'ROUND', 'TRAIT', 'PREP'):
            return
        if s['phase'] == 'REWARD' or s.get('combat'):
            return
        if run_enemies and s['score'] < s['target']:
            self.finish_steps(self.enemy_steps(after=dict(kind='finish')))
            return
        if s.get('used'):
            s['draw'] = self.shuffle(s['draw'] + s['used'])
        s.update(selected=[], pending=None, rolled=[], roll_faces=[], locked=[], rethrows_left=0, rethrows_used=0, used=[],
                 turn_buff=0, turn_jackpot=None, turn_luck=0.0, turn_power=0, turn_guard=0)
        self.regen_pieces()
        for key in ('gm_ban', 'gm_seal', 'gm_luck'):
            effect = s.get(key)
            if effect and effect.get('until', 0) <= s['turn']:
                s[key] = None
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
        if procgen.match(self) and s['phase'] in ('REWARD', 'LOSE'):
            import waves_v6
            waves_v6.close_round(self)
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
        m = procgen.match(self)
        wrap = self.is_demo_last_round() and bool(s.get('demo_cycle'))
        # 무한 1-3: 다음 계획을 먼저 만든다. 실패(ValueError)하면 냥·총점·회차·단계가 그대로라 다시 눌러도 중복 지급이 없다.
        prepared = procgen.prepare(self, s['demo_cycle'] + 1) if wrap and m else None
        s['coins'] += s['reward']['total']; s['total'] += s['score']
        if s['select_rounds'] or m:
            s['completed_rounds'].append(s['round'])
        if m:
            m['active'] = None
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
            if prepared:
                s['round_conditions'] = {}
                procgen.install(self, prepared)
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
        self.state.update(phase='SHOP', rerolls=0, round_refill_bought=False); self.roll_shop(opening=True); self.deal_remove_offers()
        if self.v6:
            import units_v6, skill_deck_v6
            units_v6.open_shop(self)
            skill_deck_v6.refresh_shop(self)
        self.touch()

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
        # 4번째 칸: 소지품 또는 코인 유물(규칙 v5 §3)을 반반으로 진열한다(상점 4칸 배치 유지).
        fourth = 'relic' if pools.get('relics') and self.random() < .5 else 'item'
        first_relic = self.data['onboarding'].get('hooksV5', {}).get('firstShopRelic')
        if first_relic and not self.state.get('first_relic_offered') and first_relic in pools.get('relics', []):
            fourth = 'relic'
        kinds.append((fourth, pools.get('relics' if fourth == 'relic' else 'items', [])))
        self.state['shop'] = [dict(kind=kind, ref=pool[int(self.random() * len(pool))], sold=False) for kind, pool in kinds if pool]
        if fourth == 'relic' and first_relic and not self.state.get('first_relic_offered'):
            # 초반 훅: 첫 상점에는 네잎클로버를 확정 진열한다.
            self.state['shop'][-1]['ref'] = first_relic
            self.state['first_relic_offered'] = True
        if opening and self.state['round'] == 0 and self.data['economy'].get('firstShopJoker') and 'joker' in pools['sticks']:
            self.state['shop'][0]['ref'] = 'joker'

    def product(self, offer): return {'stick': self.sticks, 'deckTrait': self.traits, 'pieceTrait': self.piece_traits, 'charm': {x['id']: x for x in self.data['charms']}, 'item': self.items, 'relic': self.relics}[offer['kind']][offer['ref']]

    @property
    def items(self):
        return {x['id']: x for x in self.data.get('items', [])}

    def regen_pieces(self):
        """규칙 v4 §2: 턴이 지날 때마다 다친 말이 조금씩 회복한다."""
        v4 = self.rules['scoringV4']
        healed = 0
        for g in self.living():
            for i in g['ids']:
                piece = self.state['pieces'][i]
                full = self.stats(piece)['maxHp']
                if 0 < piece['hp'] < full:
                    amount = max(v4['regenMin'], math.ceil(full * v4['regenRatio']))
                    before = piece['hp']
                    piece['hp'] = min(full, piece['hp'] + amount)
                    healed += piece['hp'] - before
        return healed

    def use_item(self, index):
        """규칙 v4 §3: 소지품의 물약·부적을 쓴다. 쓸 수 없으면 None."""
        s = self.state
        inventory = s.get('inventory', [])
        if not 0 <= index < len(inventory) or s['phase'] not in ('DRAW', 'SELECT', 'RETHROW', 'MOVE', 'COMBAT'):
            return None
        item = self.items[inventory[index]]
        if item.get('passive'):
            return None
        group = None
        if s.get('combat'):
            group = next(g for g in s['groups'] if g['id'] == s['combat']['group_id'])
        elif s.get('groups'):
            group = self.active()
        if item.get('heal'):
            if not group:
                return None
            pieces = [s['pieces'][i] for i in group['ids']]
            if all(p['hp'] >= self.stats(p)['maxHp'] for p in pieces):
                return None
            for p in pieces:
                full = self.stats(p)['maxHp']
                p['hp'] = min(full, p['hp'] + math.ceil(full * item['heal']))
        if item.get('luck'):
            s['turn_luck'] = s.get('turn_luck', 0.0) + item['luck']
        if item.get('power'):
            s['turn_power'] = s.get('turn_power', 0) + item['power']
            if s.get('combat'):
                s['combat']['buff'] += item['power']
        if item.get('guard'):
            if s.get('combat'):
                s['combat']['player_block'] += item['guard']
            else:
                s['turn_guard'] = s.get('turn_guard', 0) + item['guard']
        inventory.pop(index)
        self.log('소지품 사용 ' + item['name'])
        self.touch()
        return item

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
        elif kind == 'relic':
            relics = s.setdefault('relics', [])
            if key in relics and not self.relics[key].get('stack'): return False
            relics.append(key)
        elif kind == 'item':
            inventory = s.setdefault('inventory', [])
            if len(inventory) >= self.rules['scoringV4']['inventorySlots']: return False
            inventory.append(key)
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
        if procgen.match(self):
            return next((i for i in range(3) if i not in s['completed_rounds']), None)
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
        if procgen.match(self):
            s['v6']['summon'].update(discount=None, budget=0)
            s['v6'].update(drops=[], wave=None, bet=None)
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
        """규칙 v5 정리(2026-12-06): 옛 Chips·Mult 강화(실패·파괴 포함)는 폐지했다."""
        return False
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
        """Exact yut-hand probabilities with locked sticks; v3 number combos do not affect odds."""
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
        if (s['phase'] == 'RETHROW' or self.in_combat_stage('rethrow')) and s.get('rolled'):
            rolled = list(s['rolled'])
            roll_faces = list(s['roll_faces'])[:len(rolled)]
            locked = list(s.get('locked', [False] * len(rolled)))
            bonus = self.combo_prob_bonus(rolled)
            if s.get('rethrows_left', 0) <= 0 or all(locked):
                fixed = dict(enumerate(roll_faces))
                cond = '확정 대기'
            elif self.rethrow_pool() < self.rethrow_cost():
                fixed = dict(enumerate(roll_faces))
                cond = '점수 부족 · 확정 대기'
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
        rolled = list(s.get('rolled', ()))
        roll_faces = list(s.get('roll_faces', ()))[:len(rolled)]
        selected = list(s.get('selected', []))
        assumed = max(0, capacity - len(rolled) - len(selected))
        chosen = rolled + selected
        bonus = self.combo_prob_bonus(chosen)
        probs = dict.fromkeys(self.hands, 0.0)
        slots = chosen + [None] * assumed
        fixed = dict(enumerate(roll_faces))
        for faces, weight in self._face_branches(slots, fixed, prob_bonus=bonus):
            probs[self.hand_for(slots, faces)['id']] += weight
        parts = []
        if rolled:
            parts.append(f'고정 {len(rolled)}장')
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
            filled=len(rolled),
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
        if s.get('v6'):
            return False  # v6 말은 유닛 공방 소환으로만 늘린다(템플릿만 늘리면 동기화 때 사라진다). 차감 전에 막는다.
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
