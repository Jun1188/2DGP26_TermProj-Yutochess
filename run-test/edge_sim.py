"""규칙 v2·6x6 맵의 엣지 케이스 검사(무작위 자동 플레이, 창 없음).

사용: python run-test/edge_sim.py [판 수=40]
- 정적: 맵마다 고립 칸, 출발→완주 연결, 관문·완주 칸 점유 여부.
- 동적: 라운드마다 무작위 선택·고정·다시 던지기·도착 칸 선택으로 끝까지 진행하며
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
MAX_TURNS = 200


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
    for i in range(round_index):
        clear_round(g, g.state.get('round', i) if False else next(c['index'] for c in g.round_cards() if c.get('available', True)))
    rid = g.row['id']
    card = next(c for c in g.round_cards() if c.get('available', True))
    g.choose_round(card['index']); g.set_risk('standard'); g.start_round()
    if seed == 0:
        stats['static'][rid] = static_report(g)
    s = g.state
    for turn in range(MAX_TURNS):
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
            hand = list(s['hand'])
            rng.shuffle(hand)
            for uid in hand[:4]:
                g.select(uid)
            if not g.toss():
                stats['issue'][rid]['toss_refused'] += 1
                break
            continue
        if ph == 'RETHROW':
            if rng.random() < .5 and s.get('rethrows', 1) > 0:
                for i in range(4):
                    if rng.random() < .5:
                        g.toggle_lock(i)
                if g.rethrow():
                    continue
            if not g.confirm_toss():
                stats['issue'][rid]['confirm_refused'] += 1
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
            before_settled = sum(1 for p in s['pieces'] if p['settled'])
            g._move(route)
            stats['caught'][rid] += sum(1 for e in s['events'] if e.get('caught'))
            if sum(1 for p in s['pieces'] if p['settled']) > before_settled:
                stats['finish'][rid] += 1
            continue
        if ph == 'RESOLVE':
            stats['issue'][rid]['stuck_resolve'] += 1
            break
        stats['issue'][rid]['unknown_phase:' + ph] += 1
        break
    else:
        stats['issue'][rid]['max_turns'] += 1
    for guard in s.get('guards', []):
        if guard.get('hp', 0) > 0 and guard.get('pos') in g.obstacles:
            stats['issue'][rid]['enemy_on_wall'] += 1
        if guard.get('hp', 0) > 0 and guard.get('pos') in ('J', 'G'):
            stats['issue'][rid]['enemy_on_gate'] += 1


def main():
    stats = dict(static={}, end={}, issue={}, finish=Counter(), caught=Counter(), lose_reason={}, examples=[])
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
            parts = [rid, dict(c), '완주 이벤트', stats['finish'][rid], '잡힘', stats['caught'][rid]]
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
