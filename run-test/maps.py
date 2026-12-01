"""TOML 6x6 yut board loader (Python stdlib tomllib)."""
from __future__ import annotations
from collections import deque
from pathlib import Path
import tomllib

MAPS_DIR = Path(__file__).resolve().parent / 'maps'
DEFAULT_SIZE = 6
DEFAULT_START = (5, 5)

# Counter-clockwise outer ring of a 6x6 grid starting from bottom-right (5, 5).
OUTER_RING = (
    (5, 5), (5, 4), (5, 3), (5, 2), (5, 1),
    (5, 0), (4, 0), (3, 0), (2, 0), (1, 0),
    (0, 0), (0, 1), (0, 2), (0, 3), (0, 4),
    (0, 5), (1, 5), (2, 5), (3, 5), (4, 5),
)
CORNERS = {(5, 5), (5, 0), (0, 0), (0, 5)}

SPECIAL_ALIASES = {
    'treasure': 'fortune',
    'trap': 'tax',
    'heal': 'well',
    'spring': 'well',
    'speed': 'haste',
    'spike': 'thorns',
}
VALID_SPECIALS = {'fortune', 'well', 'tax', 'haste', 'thorns'}

ENEMY_ALIASES = {
    'scout': 'scout',
    'elite': 'trailScout',
    'trailScout': 'trailScout',
}
VALID_GUARDIANS = {'scout', 'trailScout', 'goblin', 'tiger', 'reaper', 'shortcutKeeper', 'finishKeeper'}


def _gate_coords(start: tuple[int, int]) -> tuple[tuple[int, int], tuple[int, int]]:
    sx, sy = start
    if sx == 5:
        return (6, sy), (7, sy)
    if sx == 0:
        return (-1, sy), (-2, sy)
    if sy == 5:
        return (sx, 6), (sx, 7)
    return (sx, -1), (sx, -2)


def _outer_tail(end_id: str) -> list[str]:
    if end_id == 'J':
        return ['J', 'G', 'END']
    start_idx = int(end_id)
    return [str(i) for i in range(start_idx, 20)] + ['J', 'G', 'END']


def _build_yut_skeleton(size: int, start: tuple[int, int]) -> dict:
    if size != DEFAULT_SIZE:
        raise ValueError(f'지원하지 않는 맵 크기: {size} (6만 지원)')
    if start not in OUTER_RING:
        raise ValueError(f'출발 칸은 6x6 바깥 테두리에 있어야 합니다: {list(start)}')

    k = OUTER_RING.index(start)
    ring = OUTER_RING[k:] + OUTER_RING[:k]

    nodes: list[dict] = []
    pos_to_id: dict[tuple[int, int], str] = {}
    for idx, (cx, cy) in enumerate(ring):
        nid = str(idx)
        node: dict = {'id': nid, 'x': cx, 'y': cy, 'gridPos': [cx, cy]}
        if idx == 0:
            node['tag'] = 'start'
        elif (cx, cy) in CORNERS:
            node['tag'] = 'corner'
        nodes.append(node)
        pos_to_id[(cx, cy)] = nid

    # Diagonal A: from first corner after start (ring[5]) across C to opposite corner (ring[15]).
    # Diagonal B: from second corner (ring[10]) across C back to start/return (J).
    if k in (0, 5, 10, 15):
        a_start_coord, a_end_coord = ring[5], ring[15]
        b_start_coord, b_end_coord = ring[10], ring[0]
        a_start_id, a_end_id = '5', '15'
        b_start_id, b_end_id = '10', 'J'
    else:
        a_start_coord, a_end_coord = (5, 0), (0, 5)
        b_start_coord, b_end_coord = (0, 0), (5, 5)
        a_start_id, a_end_id = pos_to_id[a_start_coord], pos_to_id[a_end_coord]
        b_start_id, b_end_id = pos_to_id[b_start_coord], pos_to_id[b_end_coord]
        if a_end_id == '0':
            a_end_id = 'J'
        if b_end_id == '0':
            b_end_id = 'J'

    dx_a = 1 if a_end_coord[0] > a_start_coord[0] else -1
    dy_a = 1 if a_end_coord[1] > a_start_coord[1] else -1
    dx_b = 1 if b_end_coord[0] > b_start_coord[0] else -1
    dy_b = 1 if b_end_coord[1] > b_start_coord[1] else -1

    for step in range(1, 5):
        ax, ay = a_start_coord[0] + step * dx_a, a_start_coord[1] + step * dy_a
        aid = f'a{step}'
        nodes.append({'id': aid, 'x': ax, 'y': ay, 'gridPos': [ax, ay]})
        pos_to_id[(ax, ay)] = aid

        bx, by = b_start_coord[0] + step * dx_b, b_start_coord[1] + step * dy_b
        bid = f'b{step}'
        nodes.append({'id': bid, 'x': bx, 'y': by, 'gridPos': [bx, by]})
        pos_to_id[(bx, by)] = bid

    gx, gy = _gate_coords(start)[0]
    ex, ey = _gate_coords(start)[1]
    nodes.extend([
        {'id': 'C', 'x': 2.5, 'y': 2.5, 'tag': 'center'},
        {'id': 'G', 'x': gx, 'y': gy, 'tag': 'gate'},
        {'id': 'J', 'x': start[0], 'y': start[1], 'aliasOf': '0', 'tag': 'join'},
        {'id': 'END', 'x': ex, 'y': ey, 'tag': 'finish'},
    ])

    outer_path = [str(i) for i in range(20)] + ['J', 'G', 'END']
    diag_a_path = [a_start_id, 'a1', 'a2', 'C', 'a3', 'a4'] + _outer_tail(a_end_id)
    diag_b_path = [b_start_id, 'b1', 'b2', 'C', 'b3', 'b4'] + _outer_tail(b_end_id)
    center_path = ['C', 'b3', 'b4'] + _outer_tail(b_end_id)

    return {
        'size': size,
        'start': [start[0], start[1]],
        'paths': 'yut',
        'nodes': nodes,
        'routes': {
            'outer': outer_path,
            'diagA': diag_a_path,
            'diagB': diag_b_path,
            'center': center_path,
        },
        'branchOnStop': {
            a_start_id: 'diagA',
            b_start_id: 'diagB',
            'C': 'center',
        },
        'drawPaths': {
            'outer': [str(i) for i in range(20)] + ['J'],
            'diagA': [a_start_id, 'a1', 'a2', 'C', 'a3', 'a4', a_end_id],
            'diagB': [b_start_id, 'b1', 'b2', 'C', 'b3', 'b4', b_end_id],
            'finish': ['J', 'G', 'END'],
        },
        'pos_to_id': pos_to_id,
    }


def _resolve_pos(pos, size: int, pos_to_id: dict[tuple[int, int], str]) -> tuple[str | None, tuple[int, int] | None]:
    if pos == 'C' or (isinstance(pos, list) and len(pos) == 2 and pos[0] == 2.5 and pos[1] == 2.5):
        return 'C', None
    if pos in ('G', 'J'):
        return pos, None
    if isinstance(pos, list) and len(pos) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in pos):
        col, row = pos[0], pos[1]
        if not (0 <= col < size and 0 <= row < size):
            raise ValueError(f'칸 좌표가 0..{size - 1} 범위를 벗어났습니다: {pos}')
        return pos_to_id.get((col, row)), (col, row)
    raise ValueError(f'잘못된 칸 좌표 형식: {pos!r}')


def player_edges(board: dict) -> dict[str, list[str]]:
    """Build the movement graph matching Game.map_edges(player=True)."""
    walls = set(board.get('obstacles', []))
    edges: dict[str, list[str]] = {n['id']: [] for n in board['nodes']}
    for route in board['routes'].values():
        for a, b in zip(route, route[1:]):
            if 'END' in (a, b) or a == b or a in walls or b in walls:
                continue
            if b not in edges[a]:
                edges[a].append(b)
                edges[b].append(a)
    for pos in list(edges.get('0', [])):
        if '0' in edges[pos]:
            edges[pos].remove('0')
    edges['J'] = ['G'] if 'J' not in walls and 'G' not in walls else []
    return edges


def unreachable_nodes(board: dict) -> list[str]:
    """Return non-wall path node IDs (excluding END) unreachable from '0'."""
    walls = set(board.get('obstacles', []))
    edges = player_edges(board)
    seen = {'0'}
    queue = deque(['0'])
    while queue:
        cur = queue.popleft()
        for nxt in edges.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return [
        n['id'] for n in board['nodes']
        if 'aliasOf' not in n and n['id'] != 'END' and n['id'] not in walls and n['id'] not in seen
    ]


def is_finish_reachable(board: dict) -> bool:
    """Return True if a player piece can travel from '0' to 'G' without entering wall nodes."""
    return 'G' not in unreachable_nodes(board)


def build_board_from_toml(raw: dict, source: str = '') -> dict:
    """Validate parsed TOML dict and construct an engine-compatible board graph."""
    if not isinstance(raw, dict):
        raise ValueError('TOML 맵 루트는 테이블이어야 합니다.')
    map_id = str(raw.get('id') or 'default')
    map_name = str(raw.get('name') or '정석 윷판')
    size = raw.get('size', DEFAULT_SIZE)
    if type(size) is not int:
        raise ValueError(f'맵 크기(size)는 정수여야 합니다: {size!r}')
    paths_mode = str(raw.get('paths') or 'yut')
    if paths_mode != 'yut':
        raise ValueError(f'지원하지 않는 paths 형식: {paths_mode}')

    start_raw = raw.get('start', list(DEFAULT_START))
    if not (isinstance(start_raw, list) and len(start_raw) == 2
            and all(type(v) is int for v in start_raw)):
        raise ValueError(f'출발 좌표(start)는 [열, 행] 정수 2개여야 합니다: {start_raw!r}')
    start = (start_raw[0], start_raw[1])

    board = _build_yut_skeleton(size, start)
    pos_to_id = board['pos_to_id']
    by_id = {n['id']: n for n in board['nodes']}

    obstacles: list[str] = []
    walls: list[list[int]] = []
    specials: list[dict] = []
    units: list[dict] = []
    cells_meta: list[dict] = []
    seen_pos: set[tuple] = set()

    for cell in raw.get('cell', []):
        if not isinstance(cell, dict) or 'pos' not in cell or 'kind' not in cell:
            raise ValueError(f'[[cell]]에는 pos와 kind가 필요합니다: {cell!r}')
        node_id, grid_pos = _resolve_pos(cell['pos'], size, pos_to_id)
        dedup_key = ('grid', grid_pos) if grid_pos is not None else ('node', node_id)
        if dedup_key in seen_pos:
            raise ValueError(f'같은 좌표에 중복 [[cell]] 항목이 있습니다: {cell["pos"]}')
        seen_pos.add(dedup_key)

        kind = str(cell['kind'])
        entry = dict(pos=cell['pos'], node_id=node_id, kind=kind)
        if kind == 'path':
            cells_meta.append(entry)
            continue

        if kind == 'wall':
            if node_id in {'0', 'J', 'G', 'END'}:
                raise ValueError(f'출발·관문·완주 칸에는 벽을 둘 수 없습니다: {cell["pos"]}')
            if grid_pos is not None:
                walls.append([grid_pos[0], grid_pos[1]])
            if node_id is not None:
                obstacles.append(node_id)
                by_id[node_id]['kind'] = 'wall'
            cells_meta.append(entry)
            continue

        if kind == 'special':
            raw_special = str(cell.get('special') or 'fortune')
            canonical = SPECIAL_ALIASES.get(raw_special, raw_special)
            if canonical not in VALID_SPECIALS:
                raise ValueError(f'지원하지 않는 특수칸 종류: {raw_special}')
            entry['special'] = raw_special
            entry['canonical_special'] = canonical
            if node_id is not None and node_id not in {'0', 'J', 'G', 'END'}:
                specials.append({'pos': node_id, 'type': canonical, 'raw': raw_special})
                by_id[node_id]['kind'] = 'special'
                by_id[node_id]['special'] = canonical
            cells_meta.append(entry)
            continue

        if kind == 'enemy':
            if node_id in {'0', 'J', 'G', 'END'}:
                raise ValueError(f'출발(0)·귀환(J)·관문(G) 칸에는 적을 둘 수 없습니다: {cell["pos"]}')
            raw_enemy = str(cell.get('enemy') or 'scout')
            guardian_id = ENEMY_ALIASES.get(raw_enemy, raw_enemy)
            if guardian_id not in VALID_GUARDIANS:
                raise ValueError(f'지원하지 않는 적 종류: {raw_enemy}')
            entry['enemy'] = raw_enemy
            if node_id is not None:
                units.append({'role': 'monster', 'id': guardian_id, 'post': node_id, 'kind': 'enemy', 'enemy': raw_enemy})
                by_id[node_id]['kind'] = 'enemy'
                by_id[node_id]['enemy'] = raw_enemy
            cells_meta.append(entry)
            continue

        if kind == 'boss':
            if node_id in {'0', 'J', 'G', 'END'}:
                raise ValueError(f'출발(0)·귀환(J)·관문(G) 칸에는 보스를 둘 수 없습니다: {cell["pos"]}')
            raw_enemy = str(cell.get('enemy') or 'reaper')
            guardian_id = ENEMY_ALIASES.get(raw_enemy, raw_enemy)
            if guardian_id not in VALID_GUARDIANS:
                raise ValueError(f'지원하지 않는 보스 종류: {raw_enemy}')
            entry['enemy'] = raw_enemy
            if node_id is not None:
                units.append({'role': 'extra', 'id': guardian_id, 'post': node_id, 'kind': 'boss', 'enemy': raw_enemy})
                by_id[node_id]['kind'] = 'boss'
                by_id[node_id]['enemy'] = raw_enemy
            cells_meta.append(entry)
            continue

        if kind == 'gatekeeper':
            if node_id in {'0', 'J', 'G', 'END'}:
                raise ValueError(f'출발(0)·귀환(J)·관문(G) 칸에는 수문장을 둘 수 없습니다: {cell["pos"]}')
            raw_enemy = str(cell.get('enemy') or 'shortcutKeeper')
            guardian_id = ENEMY_ALIASES.get(raw_enemy, raw_enemy)
            if guardian_id not in VALID_GUARDIANS:
                raise ValueError(f'지원하지 않는 수문장 종류: {raw_enemy}')
            role = 'shortcut' if node_id == 'C' else 'gatekeeper'
            entry['enemy'] = raw_enemy
            if node_id is not None:
                units.append({'role': role, 'id': guardian_id, 'post': node_id, 'kind': 'gatekeeper', 'enemy': raw_enemy})
                by_id[node_id]['kind'] = 'gatekeeper'
                by_id[node_id]['enemy'] = raw_enemy
            cells_meta.append(entry)
            continue

        raise ValueError(f'지원하지 않는 칸 종류(kind): {kind}')

    board.update(
        id=map_id,
        name=map_name,
        obstacles=obstacles,
        walls=walls,
        specials=specials,
        units=units,
        cells=cells_meta,
        source=source,
    )
    unreachable = unreachable_nodes(board)
    if 'G' in unreachable:
        raise ValueError(f'{map_id}: 벽으로 인해 출발에서 완주까지 도달할 수 없습니다.')
    if unreachable:
        raise ValueError(f'{map_id}: 벽으로 인해 출발에서 도달할 수 없는 고립 칸이 있습니다: {", ".join(unreachable)}')
    return board


def parse_map_toml(text: str, source: str = '<string>') -> dict:
    """Parse a TOML map string into an engine board dict."""
    raw = tomllib.loads(text.lstrip('\ufeff'))
    return build_board_from_toml(raw, source=source)


def load_map(round_id: str, maps_dir: Path | str | None = None) -> dict:
    """Load run-test/maps/<round_id>.toml, falling back to default.toml if missing."""
    base = Path(maps_dir) if maps_dir is not None else MAPS_DIR
    candidate = base / f'{round_id}.toml'
    path = candidate if candidate.is_file() else base / 'default.toml'
    if not path.is_file():
        raise FileNotFoundError(f'맵 TOML 파일을 찾을 수 없습니다: {candidate} (기본 {path}도 없음)')
    return parse_map_toml(path.read_text(encoding='utf-8-sig'), source=str(path))
