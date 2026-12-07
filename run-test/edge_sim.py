"""규칙 v4·6x6 맵의 엣지 케이스 검사(무작위 자동 플레이, 창 없음).

사용: python run-test/edge_sim.py [판 수=40]
- 정적: 맵마다 고립 칸, 출발→완주 연결, 관문·완주 칸 점유 여부.
- 동적: 라운드마다 무작위 선택·잠금 해제·다시 던지기·도착 칸 선택과 전투로 끝까지 진행하며
  막힘(이동할 곳 없음), 예외, 끝나지 않는 루프, 완주 횟수, 적·게임마스터 행동 이상을 센다.
"""
import random
import sys
import traceback
from collections import Counter, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import Game  # noqa: E402

GAMES = int(sys.argv[1]) if len(sys.argv) > 1 else 40
MAX_STEPS = 200


def clear_round(g, index):
    g.choose_round(index)
    g.set_risk('standard')
    g.start_round()
    g.state['score'] = g.state['target']
    g.finish_turn(False)
    if g.state['phase'] == 'REWARD':
        g.claim_reward('shop')
    if g.state['phase'] in ('SHOP', 'CHOICE'):
        g.advance_round()


def static_report(g):
    b = g.board
    walls = set(g.obstacles)
    edges = g.map_edges(True)
    nodes = [n['id'] for n in b['nodes'] if 'aliasOf' not in n and n['id'] not in walls]
    isolated = [n for n in nodes if not edges.get(n) and n not in ('0', 'END')]
    seen, q = {'0'}, deque(['0'])
    while q:
        cur = q.popleft()
        for nx in edges.get(cur, []):
            if nx not in seen:
                seen.add(nx); q.append(nx)
    unreachable = [n for n in nodes if n not in seen and n not in ('END',)]
    occupied = [(u.get('id'), u.get('post')) for u in g.state.get('guards', []) if u.get('pos') in ('J', 'G', '0')]
    return dict(walls=len(walls), isolated=isolated, unreachable_from_start=unreachable,
                finish_reachable='G' in seen, guards_on_gate=occupied)


def play_round(seed, round_index, stats):
    rng = random.Random(seed)
    g = Game(seed=seed)
    g.start(prepare=True, select_rounds=True)
    for _ in range(round_index):
        card = next(c for c in g.round_cards() if c.get('available', True))
        clear_round(g, card['index'])
    card = next(c for c in g.round_cards() if c.get('available', True))
    g.choose_round(card['index']); g.set_risk('standard'); g.start_round()
    rid = g.row['id']
    if seed == 0:
        stats['static'][rid] = static_report(g)
    s = g.state
    seen_events = set()
    finish_turns = set()

    def record_results():
        for index, event in enumerate(s['events']):
            key = (s['turn'], index)
            if key in seen_events or event.get('type') != 'combat':
                continue
            seen_events.add(key)
            stats['combat_win' if event['win'] else 'combat_loss'][rid] += 1
            stats['caught'][rid] += bool(event.get('caught'))
        result = (s.get('roll_detail') or {}).get('result')
        if result and result['arrival'] == 'END' and result['value']['banked'] > 0:
            if s['turn'] not in finish_turns:
                finish_turns.add(s['turn'])
                stats['finish'][rid] += 1

    for _ in range(MAX_STEPS):
        record_results()
        ph = s['phase']
        if ph in ('REWARD', 'WIN', 'LOSE', 'SHOP', 'CHOICE', 'ROUND'):
            stats['end'][rid][ph] += 1
            if ph == 'LOSE':
                reason = 'tosses_exhausted' if s.get('tosses', 0) <= 0 else 'other'
                stats['lose_reason'][rid][reason] += 1
            break
        if ph == 'DRAW':
            g.draw_hand(); g.reveal_hand(); continue
        if ph == 'REVEAL':
            g.reveal_hand(); continue
        if ph == 'SELECT':
            hand = [uid for uid in s['hand'] if not g.is_sealed(uid)]
            rng.shuffle(hand)
            need = g.rules['sticksPerToss'] - len(s.get('rolled', ()))
            count = need if rng.random() < .7 else rng.randint(1, need)
            for uid in hand[:count]:
                g.select(uid)
            if not g.toss():
                stats['issue'][rid]['toss_refused'] += 1
                break
            continue
        if ph == 'RETHROW' or g.in_combat_stage('rethrow'):
            if g.can_rethrow(require_unlocked=False) and rng.random() < .5:
                for index, locked in enumerate(s['locked']):
                    if locked and rng.random() < .5:
                        g.toggle_lock(index)
                if any(not locked for locked in s['locked']):
                    if not g.rethrow():
                        stats['issue'][rid]['rethrow_refused'] += 1
                        break
                    continue
            if not g.confirm_toss():
                stats['issue'][rid]['combat_confirm_refused' if ph == 'COMBAT' else 'confirm_refused'] += 1
                break
            continue
        if ph == 'COMBAT':
            if g.in_combat_stage('select'):
                picks = g.auto_combat_pick()
                need = g.rules['sticksPerToss'] - len(s.get('rolled', ()))
                if len(picks) < need:
                    g.auto_resolve_combat(max_turns=1)
                    continue
                count = need if rng.random() < .7 else rng.randint(1, need)
                for uid in picks[:count]:
                    g.select(uid)
                if not g.toss():
                    stats['issue'][rid]['combat_toss_refused'] += 1
                    break
            elif g.in_combat_stage('choose'):
                if not g.combat_action('attack'):
                    stats['issue'][rid]['combat_action_refused'] += 1
                    break
            else:
                stats['issue'][rid]['unknown_combat_stage:' + s['combat']['stage']] += 1
                break
            continue
        if ph == 'MOVE':
            pend = s['pending']
            opts = g.route_options()
            skipped = s.get('roll_detail', {}).get('skipped')
            if pend and pend['hand']['move'] > 0 and not opts and not skipped:
                stats['issue'][rid]['no_destination'] += 1
                grp = g.active()
                stats['examples'].append((rid, 'no_destination', grp and grp['pos'], pend['hand']['id']))
            route = rng.choice(opts) if opts else None
            if 'G' in opts and rng.random() < .7:
                route = 'G'
            g._move(route)
            continue
        if ph == 'RESOLVE':
            stats['issue'][rid]['stuck_resolve'] += 1
            break
        stats['issue'][rid]['unknown_phase:' + ph] += 1
        break
    else:
        stats['issue'][rid]['max_steps'] += 1
    record_results()
    for guard in s.get('guards', []):
        if guard.get('hp', 0) > 0 and guard.get('pos') in g.obstacles:
            stats['issue'][rid]['enemy_on_wall'] += 1
        if guard.get('hp', 0) > 0 and guard.get('pos') in ('J', 'G'):
            stats['issue'][rid]['enemy_on_gate'] += 1


def main():
    stats = dict(static={}, end={}, issue={}, finish=Counter(), caught=Counter(),
                 combat_win=Counter(), combat_loss=Counter(), lose_reason={}, examples=[])
    for r in range(3):  # 데모는 1막 3라운드
        for seed in range(GAMES):
            rid_probe = None
            try:
                g = Game(seed=seed); g.start(prepare=True, select_rounds=True)
                stats['end'].setdefault('?', Counter())
                play_round(seed, r, stats_setdefault(stats))
            except Exception as error:  # noqa: BLE001
                stats['issue'].setdefault(f'round{r}', Counter())[type(error).__name__ + ': ' + str(error)[:80]] += 1
                if len(stats['examples']) < 12:
                    stats['examples'].append((f'round{r}', 'exception', traceback.format_exc().splitlines()[-3:]))
    print('== 정적 검사')
    for rid, rep in stats['static'].items():
        print(rid, rep)
    print('== 라운드 종료 결과')
    for rid, c in stats['end'].items():
        if rid != '?':
            parts = [rid, dict(c), '완주 이벤트', stats['finish'][rid], '잡힘', stats['caught'][rid],
                     '전투 승리', stats['combat_win'][rid], '전투 패배', stats['combat_loss'][rid]]
            if stats['lose_reason'][rid]:
                parts.extend(['패배사유', dict(stats['lose_reason'][rid])])
            print(*parts)
    print('== 문제')
    for rid, c in stats['issue'].items():
        if c:
            print(rid, dict(c))
    print('== 예시')
    for e in stats['examples'][:12]:
        print(e)


class _Auto(dict):
    def __missing__(self, key):
        self[key] = Counter()
        return self[key]


def stats_setdefault(stats):
    if not isinstance(stats['end'], _Auto):
        stats['end'] = _Auto(stats['end'])
        stats['issue'] = _Auto(stats['issue'])
        stats['lose_reason'] = _Auto(stats['lose_reason'])
    return stats


if __name__ == '__main__':
    main()
