"""Shared JSON import/export and board editing for the Pico2D tester."""
from copy import deepcopy
import json
import math
import re
from pathlib import Path


ANCHORS = {"0", "J", "G", "END"}
FINISH_EDGES = ({"J", "G"}, {"G", "END"})
MOTION_KEYS = ("stepMs", "tossMs", "scoreMs", "strikeMs", "resultMs")
REQUIRED_SPRITES = {"coin", "joker", "pawn", "deck", "node", "felt", "impact", "score", "tile"}
SPRITE_PATH = re.compile(r"assets/sprites/[A-Za-z][A-Za-z0-9]*\.png")


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_presentation(data, sprite_keys):
    presentation = data["presentation"]
    sprites, motion = presentation["sprites"], presentation["motion"]
    objects = sprites["objects"]
    if sprites["cell"] != 48 or not sprite_keys <= objects.keys():
        raise ValueError("필수 스프라이트 또는 48px 셀 규격 오류")
    for key, sheet in objects.items():
        clips = sheet["clips"]
        if not isinstance(sheet["file"], str) or not SPRITE_PATH.fullmatch(sheet["file"]) or not clips:
            raise ValueError(f"스프라이트 파일 경로 또는 클립 오류: {key}")
        rows = []
        for clip in clips.values():
            row, frames = clip["row"], clip["frames"]
            if type(row) is not int or row < 0 or type(frames) is not int or frames < 1:
                raise ValueError(f"스프라이트 행 또는 프레임 수 오류: {key}")
            rows.append(row)
        if sorted(rows) != list(range(len(rows))):
            raise ValueError(f"스프라이트 행은 0부터 연속되어야 합니다: {key}")
    for key in MOTION_KEYS:
        if not finite_number(motion[key]) or motion[key] <= 0:
            raise ValueError(f"애니메이션 시간은 양수여야 합니다: {key}")
    for coin in data["sticks"]:
        if "sprite" in coin and (not isinstance(coin["sprite"], str) or coin["sprite"] not in objects):
            raise ValueError(f"윷 스프라이트 참조 오류: {coin['id']}")
    if "alerts" in presentation:
        alerts = presentation["alerts"]
        if (not isinstance(alerts, dict)
                or not all(finite_number(alerts.get(key)) and 0 < alerts[key] < 1 for key in ("lowHpRatio", "lowScoreRatio"))
                or type(alerts.get("lateTosses")) is not int or alerts["lateTosses"] <= 0
                or not finite_number(alerts.get("luckyFactor")) or alerts["luckyFactor"] < 1
                or not all(finite_number(alerts.get(key)) and alerts[key] > 0 for key in ("telegraphMs", "scoreRevealMs"))):
            raise ValueError("경고·배율 연출 기준 오류")


def validate_data(data):
    if not isinstance(data, dict) or data.get("schemaVersion") != 8:
        raise ValueError("1.8 규칙 데이터(schemaVersion 8)가 필요합니다.")
    try:
        if len({x["id"] for x in data["sticks"]}) != len(data["sticks"]):
            raise ValueError("중복 코인 ID")
        coin_ids = {x["id"] for x in data["sticks"]}
        for coin in data["sticks"]:
            if not 0 <= coin["pFlat"] <= 1 or (coin["rank"] is not None and coin["rank"] not in range(1, 7)):
                raise ValueError("잘못된 코인 숫자 또는 앞면 확률")
        if not data["starterDecks"]:
            raise ValueError("시작 덱이 하나 이상 필요합니다.")
        for deck in data["starterDecks"]:
            if (not set(deck["sticks"]) <= coin_ids
                    or any(type(count) is not int or count < 0 for count in deck["sticks"].values())
                    or sum(deck["sticks"].values()) != data["rules"]["deckSize"]):
                raise ValueError("시작 덱 코인 유형 또는 개수 오류")
        for board_name in ("board", "bigBoard"):
            board = data[board_name]
            ids = {n["id"] for n in board["nodes"]}
            if len(ids) != len(board["nodes"]) or not ANCHORS <= ids:
                raise ValueError(f"{board_name}: 중복 노드 또는 출발·귀환·관문·완주 미등록")
            for node in board["nodes"]:
                if (not all(finite_number(node[key]) and node[key] >= 0 for key in ("x", "y"))
                        or ("aliasOf" in node and node["aliasOf"] not in ids)):
                    raise ValueError(f"{board_name}: 좌표 또는 별칭 오류")
            if not all(any(node[key] > 0 for node in board["nodes"]) for key in ("x", "y")):
                raise ValueError(f"{board_name}: 보드의 가로·세로 범위는 양수여야 합니다.")
            for path in (*board["routes"].values(), *board["drawPaths"].values()):
                if len(path) < 2 or not set(path) <= ids or len(path) != len(set(path)):
                    raise ValueError(f"{board_name}: 경로의 칸이 누락되었거나 중복됩니다.")
            for route in board["routes"].values():
                if route[-3:] != ["J", "G", "END"]:
                    raise ValueError(f"{board_name}: 귀환 → 관문 → 완주 연결이 필요합니다.")
            if board["routes"]["outer"][0] != "0":
                raise ValueError(f"{board_name}: 외곽길은 출발 칸에서 시작해야 합니다.")
            for origin, route in board["branchOnStop"].items():
                if origin not in ids or board["routes"][route][0] != origin:
                    raise ValueError(f"{board_name}: 갈림길의 시작 칸이 일치하지 않습니다.")
        tiles = {t["id"] for t in data["specialTiles"]}
        units = {u["id"]: u["kind"] for u in data["guardians"]}
        fields = {t["id"] for t in data["roundTraits"]}
        boss_kinds = {key for key, kind in units.items() if kind == "boss"}
        validate_presentation(data, REQUIRED_SPRITES | tiles | set(units))
        for act in data["run"]["acts"]:
            for row in act["rounds"]:
                board = data["bigBoard" if row["type"] == "boss" else "board"]
                ids = {n["id"] for n in board["nodes"]}
                limit = row.get("turnLimit", data["rules"]["tossesPerRound"])
                if type(limit) is not int or not 1 <= limit <= 99:
                    raise ValueError(f"{row['id']}: 턴 제한은 1~99")
                for key, allowed in (("tileKinds", tiles), ("fieldTraits", fields), ("extraBossKinds", boss_kinds)):
                    pool = row[key]
                    if not isinstance(pool, list) or not pool or not set(pool) <= allowed:
                        raise ValueError(f"{row['id']}: {key} 목록이 비었거나 ID가 올바르지 않습니다.")
                places = row.get("tilePlacements", [])
                physical = {node["id"]: node.get("aliasOf", node["id"]) for node in board["nodes"]}
                if not isinstance(places, list) or len({t["pos"] for t in places}) != len(places) or any(
                    t["pos"] not in physical or physical[t["pos"]] != t["pos"] or t["pos"] in ANCHORS or t["type"] not in tiles for t in places
                ):
                    raise ValueError(f"{row['id']}: 특수칸 위치 또는 종류 오류")
                pinned = {t["pos"] for t in places}
                available = {pos for pos, target in physical.items() if pos == target} - ANCHORS
                if "C" not in pinned:
                    available.discard("C")
                if type(row["tileCount"]) is not int or not len(places) <= row["tileCount"] <= len(available):
                    raise ValueError(f"{row['id']}: 특수칸 수 오류")
                occupants = row["bosses"] + row.get("monsters", [])
                if len({physical.get(u["post"]) for u in occupants}) != len(occupants) or any(
                    u["post"] not in ids or u["post"] in {"0", "J", "END"} or u["id"] not in units for u in occupants
                ):
                    raise ValueError(f"{row['id']}: 몬스터·보스 배치 오류")
                extra = row["extraBossPosts"]
                if not isinstance(extra, list) or len(set(extra)) != len(extra) or any(
                    pos not in physical or physical[pos] != pos or pos in {"0", "J", "END"} for pos in extra
                ):
                    raise ValueError(f"{row['id']}: 추가 보스 위치 오류")
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        raise ValueError(f"게임 데이터 구조 오류: {error}") from error


def edit_board(board, action, first, second=None):
    """Insert a node on an edge, or remove a non-anchor simple node."""
    if action not in {"add", "remove"}:
        raise ValueError("지원하지 않는 보드 편집")
    data = deepcopy(board)
    by_id = {n["id"]: n for n in data["nodes"]}
    if first not in by_id or (action == "add" and second not in by_id):
        raise ValueError("보드에 없는 칸입니다.")
    paths = [*data["routes"].values(), *data["drawPaths"].values()]
    if action == "add":
        if {first, second} in FINISH_EDGES:
            raise ValueError("귀환–관문–완주 구간에는 칸을 추가할 수 없습니다.")
        current = next((i for i in range(1, 1000) if f"edit{i}" not in by_id), None)
        if current is None:
            raise ValueError("추가할 칸 ID가 없습니다.")
        ident = f"edit{current}"
        updated = False
        for path in paths:
            for index, edge in enumerate(zip(path, path[1:])):
                if edge in ((first, second), (second, first)):
                    path.insert(index + 1, ident)
                    updated = True
                    break
        if not updated:
            raise ValueError("서로 연결된 두 칸을 선택하세요.")
        data["nodes"].append({key: (by_id[first][key] + by_id[second][key]) / 2 for key in ("x", "y")} | {"id": ident})
    else:
        protected = ANCHORS | set(data["branchOnStop"]) | {"C"}
        protected.update(path[-1] for path in data['drawPaths'].values())
        if first in protected or by_id[first].get("aliasOf") or any(n.get("aliasOf") == first for n in data["nodes"]):
            raise ValueError("출발·완주·갈림길·별칭 칸은 보호됩니다.")
        for path in paths:
            if first in path:
                path.remove(first)
        data["nodes"] = [n for n in data["nodes"] if n["id"] != first]
    return data


def write_data(path, data):
    validate_data(data)
    destination = Path(path)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8-sig")
    temporary.replace(destination)
