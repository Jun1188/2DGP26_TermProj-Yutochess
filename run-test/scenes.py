"""Deterministic scene setup, shared by the visual runner and diagnostics."""
import math

from engine import Game


def catalog(data):
    rows = [('play', '실제 런 · 난수'), ('stack', '업기 · 갈림길'), ('combat', '지름길 수문장'), ('finish', '완주 수문장 · 정산'), ('failure', '투척 소진'), ('reward', '라운드 보상'), ('choice', '상점 / 추가 이자'), ('shop', '상점 · 덱 · 강화'), ('normal:gain', '일반 칸 +10'), ('normal:loss', '일반 칸 -5')]
    rows += [('boss:' + key, label) for key, label in [('outside', '몬스터 시야 밖 대기'), ('detect', '몬스터 시야 안 접근'), ('combat', '몬스터 선공 · 반격')]]
    rows += [('boss:' + b['id'], b['name'] + ' 전투') for b in data['guardians'] if b['kind'] == 'boss']
    rows += [('tile:' + t['id'], '특수칸 · ' + t['name']) for t in data['specialTiles']]
    rows += [('field:' + t['id'], '판 전체 · ' + t['name']) for t in data['roundTraits']]
    rounds = [r for a in data['run']['acts'] for r in a['rounds']]
    rows += [('round:' + str(i), r['id'] + (' · 빅 라운드' if r['type'] == 'boss' else ' · 일반 크기')) for i, r in enumerate(rounds)]
    rows += [('hand:' + h['id'], '윷 결과 · ' + h['name']) for h in data['hands']]
    rows += [('risk:' + r['id'], '리스크 · ' + r['name']) for r in data['riskChoices']]
    rows += [('starter:' + d['id'], '시작 덱 · ' + d['name']) for d in data['starterDecks']]
    names = {x['id']: x['name'] for key in ('sticks', 'deckTraits', 'pieceTraits', 'charms') for x in data[key]}
    for key, kind in [('sticks', 'stick'), ('deckTraits', 'deckTrait'), ('pieceTraits', 'pieceTrait'), ('charms', 'charm')]:
        rows += [('product:' + kind + ':' + ref, '상점 상품 · ' + names[ref]) for ref in data['shopPool'][key]]
    return rows


def next_player_hand(game: Game):
    s = game.state
    if s.get('practice_fixed') and s['round'] == 0:
        hands = game.data['onboarding']['firstThreeHands']
        if s['turn'] < len(hands):
            return hands[s['turn']]
    return s.get('forced')


def _spawn_guard(game: Game, guardian_id: str, role: str, post: str):
    s, c = game.state, game.config
    b = next(row for row in game.data['guardians'] if row['id'] == guardian_id)
    risk = game.row['baseRisk'] + s['risk']['risk']
    calm = .9 if s['risk']['bossGimmick'] == 'calm' else 1
    diff = game.difficulty()
    base_hf = b['healthX'] * (1 + risk * c['riskHealthStep']) * calm
    base_af = b['attackX'] * (1 + risk * c['riskAttackStep']) * calm
    unit = dict(
        id='boss-' + str(len(s['guards'])), kind=b['id'], role=role, name=b['name'], gimmick=b['gimmick'],
        pickGimmick=s['risk']['bossGimmick'], pos=post, next=None, weight=math.floor(b['weight'] * game.row['bossScale'] + .5),
        baseHealth=c['bossBaseHealth'], baseAttack=c['bossBaseAttack'],
        healthCoeff=c['bossHealthWeightCoeff'], attackCoeff=c['bossAttackWeightCoeff'],
        healthScale=1, attackScale=1, baseHealthFactor=base_hf, baseAttackFactor=base_af,
        healthFactor=1, attackFactor=1, hp=1, traits=[],
        visionRange=game.rules['guardianCombat']['visionRange'], targetPieceId=None, history=[], lastRoll=None,
    )
    if b['kind'] == 'monster':
        m_scale = max(0.0, game.row.get('bossScale', 1) - 1)
        unit.update(baseHealth=b['baseHealth'], baseAttack=b['baseAttack'], healthCoeff=0, attackCoeff=0,
                    baseHealthFactor=1 + m_scale * 0.55, baseAttackFactor=1 + m_scale * 0.45, visionRange=b['visionRange'])
    unit['healthFactor'] = unit['baseHealthFactor'] * diff['enemyHpScale']
    unit['attackFactor'] = unit['baseAttackFactor'] * diff['enemyAttackScale']
    unit['hp'] = game.stats(unit)['maxHp']
    s['guards'].append(unit)
    return unit


def load_scene(game: Game, key='stack', seed=None):
    if key not in dict(catalog(game.data)): raise ValueError('알 수 없는 장면: ' + key)
    parts = key.split(':'); category = parts[0]; value = parts[1] if len(parts) > 1 else ''
    index = int(value) if category == 'round' else 1 if category == 'boss' else 3 if category == 'field' else 0
    game.start(seed=seed, round_index=index, risk=value if category == 'risk' else 'standard',
               starter=value if category == 'starter' else 'woodcutter', practice=key != 'play', prepare=(key == 'stack'))
    if key == 'stack':
        while len(game.state['templates']) < 2:
            game.state['templates'].append(game.make_template(len(game.state['templates'])))
        game.set_risk('standard')
        game.start_round()
    s = game.state; g = s['groups'][0]
    s['scene'] = key
    s['practice_fixed'] = key == 'stack'
    s['forced'] = None if key in ('play', 'stack') else value if category == 'hand' else 'do'
    if key == 'stack':
        # Keep the fixed three-turn stacking lesson independent of the new live opening.
        s['guards'] = [unit for unit in s['guards'] if unit['kind'] != 'trailScout']
        scout = next((unit for unit in s['guards'] if unit['kind'] == 'scout' and unit['pos'] == '1'), None)
        if scout:
            scout['pos'] = '2'
        game.place(g, '4'); game.place(s['groups'][1], '5'); game.grow(s['pieces'][1], 400)
    if key == 'combat':
        if not game.boss_at('C'):
            _spawn_guard(game, 'shortcutKeeper', 'shortcut', 'C')
        game.place(g, 'a2', 'diagA')
        game.grow(s['pieces'][0], 1800)
        for plan in s['master']['plans']:
            plan['tiles'] = [dict(pos='C', type='fortune')]
        s['forced'] = 'gae'
    if key == 'finish':
        game.place(g, 'J')
        gate = next((b for b in s['guards'] if b['role'] == 'gate'), None)
        if gate is None:
            gate = _spawn_guard(game, 'finishKeeper', 'gate', 'G')
        game.grow(s['pieces'][0], max(s['target'] + game.config['overflowStep'], math.ceil(game.stats(gate)['maxHp'] / (game.config['pieceAttackWeightCoeff'] * game.config['gateDamageX'])) * 2))
        s['score'] = max(0, s['target'] - 100)
    if key == 'failure':
        s['tosses'] = 1
        s['guards'] = [guard for guard in s['guards'] if guard['role'] != 'monster']
    if category == 'normal':
        game.place(g, '3' if value == 'loss' else '1')
        # 일반 칸 효과만 격리하도록 몬스터를 치운다(시작 칸 1번에 정찰병이 있어 전투가 먼저 일어남).
        s['guards'] = [guard for guard in s['guards'] if guard['role'] != 'monster']
    if category == 'tile':
        game.place(g, '4'); s['pieces'][0]['hp'] = max(1, s['pieces'][0]['hp'] - 30)
        s['master']['plans'] = [dict(tiles=[dict(pos='5', type=value)], roundTraitId='calm') for _ in s['master']['plans']]
    if category == 'field':
        game.place(g, '4')
        for plan in s['master']['plans']: plan['roundTraitId'] = value
    if category == 'hand':
        game.place(g, '4')
        marked = next((uid for uid in s['draw'] if game.sticks[game.item(uid)['type']].get('marked')), None)
        if marked is not None: s['draw'].remove(marked); s['draw'].append(marked)
    if category == 'boss':
        definition = next((b for b in game.data['guardians'] if b['id'] == value and b['kind'] == 'boss'), None)
        target_role = 'extra' if definition else 'monster'
        boss = next((b for b in s['guards'] if b['role'] == target_role), None)
        if boss is None:
            boss = _spawn_guard(game, value if definition else 'scout', target_role, '4')
        elif definition:
            old = next(b for b in game.data['guardians'] if b['id'] == boss['kind'])
            boss['healthFactor'] *= definition['healthX'] / old['healthX']; boss['attackFactor'] *= definition['attackX'] / old['attackX']
            boss.update(kind=value, name=definition['name'], gimmick=definition['gimmick'], weight=int(definition['weight'] * game.row['bossScale'] + .5)); boss['hp'] = game.stats(boss)['maxHp']
        if not definition:
            s['guards'] = [u for u in s['guards'] if u['role'] != 'monster' or u is boss]
        s['master']['plans'] = [dict(tiles=[], roundTraitId='calm') for _ in s['master']['plans']]
        game.place(g, '1' if value in ('outside', 'detect') else '2')
        boss.update(pos='10' if value == 'outside' else '4', history=[] if value in ('outside', 'detect') else ['3'], targetPieceId=None)
        s['pieces'][0]['healthScale'] = 6; s['pieces'][0]['hp'] = game.stats(s['pieces'][0])['maxHp']
    if key in ('reward', 'choice', 'shop') or category == 'product':
        s['score'] = s['target'] + game.config['overflowStep']; game.finish_turn()
        if key != 'reward': game.claim_reward()
        if key == 'shop' or category == 'product': game.enter_shop()
        s['coins'] = 100
        if category == 'product':
            s['shop'][0] = dict(kind=value, ref=parts[2], sold=False)
            if value == 'deckTrait': s['deck_traits'] = [t for t in s['deck_traits'] if t['id'] != parts[2]]
    s['feedback'] = []; game.update_enemy_intents(); game.touch()
    return game
