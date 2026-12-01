"""Deterministic board display geometry; no engine, Pico2D, or SDL imports.

Coordinates in game-data increase downward. Output centers increase upward.
J keeps its return corner; the aliased start marker moves right by one logical
unit so every logical id has its own visible, clickable center.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

DEFAULT_FRAME = (0, 0, 920, 540)
RADIUS = 18
SAFE_MARGIN = 24
ROUTE_ORDER = ("outer", "fast", "detour")


def _board(value):
    if isinstance(value, str):
        data = json.loads(Path(__file__).with_name("game-data.json").read_text(encoding="utf-8-sig"))
        value = data.get("boardVariants", {}).get(value, data.get(value))
    if not isinstance(value, dict) or not value.get("nodes"):
        raise ValueError("Expected a board id or board data with nodes")
    return value


def _route_type(name):
    return "outer" if name in ("outer", "finish") else "detour" if name in ("west", "detour") else "fast"


def layout(board_id_or_variant_data, frame=DEFAULT_FRAME):
    """Return JSON-compatible nodes and undirected display edges in bottom-left space.

    frame is (left, bottom, width, height). Invalid or overcrowded input raises
    ValueError instead of silently stacking markers or shrinking their hit areas.
    Obstacles remain in the table; movement legality belongs to the rules engine.
    """
    board = _board(board_id_or_variant_data)
    if (len(frame) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                             not math.isfinite(v) for v in frame)):
        raise ValueError("frame must contain four finite numbers")
    left, bottom, width, height = frame
    inset = RADIUS + SAFE_MARGIN + 2
    lo_x, lo_y = math.ceil((left + inset) / 2) * 2, math.ceil((bottom + inset) / 2) * 2
    hi_x = math.floor((left + width - inset) / 2) * 2
    hi_y = math.floor((bottom + height - inset) / 2) * 2
    if lo_x >= hi_x or lo_y >= hi_y:
        raise ValueError("frame is too small for markers and safe margin")
    raw = {}
    for node in board["nodes"]:
        ident = node.get("id")
        if not isinstance(ident, str) or not ident or ident in raw:
            raise ValueError("Node ids must be unique nonempty strings")
        if any(isinstance(node.get(k), bool) or not isinstance(node.get(k), (int, float)) or
               not math.isfinite(node[k]) for k in ("x", "y")):
            raise ValueError("Node coordinates must be finite numbers")
        raw[ident] = node
    ids = sorted(raw)
    points = {ident: [raw[ident]["x"], raw[ident]["y"]] for ident in ids}
    for ident in ids:
        alias = raw[ident].get("aliasOf")
        if alias is not None:
            if alias not in raw or alias == ident:
                raise ValueError("Invalid alias target")
            # Keep the return corner and J -> G -> END vertical; split its start.
            points[alias] = [raw[alias]["x"] + 1, raw[alias]["y"]]

    routes = board.get("routes", {})
    if not isinstance(routes, dict):
        raise ValueError("routes must be a mapping")
    for name in sorted(routes):
        route = routes[name]
        if not isinstance(route, list) or any(ident not in raw for ident in route):
            raise ValueError("Route references an unknown node")
        # Put each extra side-lane on one line with equal interior spacing.
        if name in ("east", "west"):
            prefix = "e" if name == "east" else "w"
            chain = []
            for ident in route[1:]:
                if not re.fullmatch(prefix + r"\d+", ident):
                    break
                chain.append(ident)
            if chain and len(route) > len(chain) + 1:
                a, b = points[route[0]], points[route[len(chain) + 1]]
                lane_x = sum(points[ident][0] for ident in chain) / len(chain)
                for index, ident in enumerate(chain, 1):
                    points[ident] = [lane_x, a[1] + (b[1] - a[1]) * index / (len(chain) + 1)]

    min_x, max_x = min(p[0] for p in points.values()), max(p[0] for p in points.values())
    min_y, max_y = min(p[1] for p in points.values()), max(p[1] for p in points.values())
    scale = min((hi_x - lo_x) / max(1, max_x - min_x),
                (hi_y - lo_y) / max(1, max_y - min_y))
    def snap(value):
        # Python round uses ties-to-even; floor(+.5) matches JavaScript exactly.
        return math.floor(value / 2 + .5) * 2
    centers = {}
    for ident in ids:
        x, y = points[ident]
        cx = (lo_x + hi_x) / 2 + (x - (min_x + max_x) / 2) * scale
        cy = (lo_y + hi_y) / 2 - (y - (min_y + max_y) / 2) * scale
        centers[ident] = [snap(cx), snap(cy)]
    for index, ident in enumerate(ids):
        for other in ids[index + 1:]:
            a, b = centers[ident], centers[other]
            if (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 < (2.4 * RADIUS) ** 2:
                raise ValueError("Nodes too close for this frame: " + ident + ", " + other)

    edge_map = {}
    def add_edge(a, b, name):
        if a == b:
            return
        key = tuple(sorted((a, b)))
        edge = edge_map.setdefault(key, {"source": a, "target": b, "route_ids": []})
        if name not in edge["route_ids"]:
            edge["route_ids"].append(name)
    for name in sorted(routes):
        for a, b in zip(routes[name], routes[name][1:]):
            add_edge(a, b, name)
    # The legacy grid is not used by the nine rounds, but still has data nodes.
    if any(re.fullmatch(r"p\d+x\d+", ident) for ident in ids):
        cells = {(raw[i]["x"], raw[i]["y"]): i for i in ids if i not in ("G", "END")}
        for ident in ids:
            if ident in ("G", "END"):
                continue
            x, y = raw[ident]["x"], raw[ident]["y"]
            for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 1)):
                neighbor = cells.get((x + dx, y + dy))
                if neighbor and (not dx or not dy or ((x + dx, y) in cells and (x, y + dy) in cells)):
                    add_edge(ident, neighbor, "outer")

    memberships = {ident: set() for ident in ids}
    edges = []
    for key in sorted(edge_map):
        edge = edge_map[key]
        edge["route_ids"].sort()
        types = {_route_type(name) for name in edge["route_ids"]}
        edge["route"] = next(kind for kind in ROUTE_ORDER if kind in types)
        for ident in key:
            memberships[ident].add(edge["route"])
        edges.append(edge)
    nodes = {}
    for ident in ids:
        node = raw[ident]
        tag = node.get("tag")
        kind = ("start" if tag == "start" or ident == "0" else
                "gate" if tag == "gate" or ident == "G" else
                "finish" if tag == "finish" or ident == "END" else
                "extra" if re.fullmatch(r"[ewx]\d+", ident) else
                "special" if tag in ("center", "special") or node.get("kind") == "special" else "normal")
        nodes[ident] = dict(center=centers[ident], radius=RADIUS, kind=kind,
                           branch=ident in board.get("branchOnStop", {}),
                           routes=[kind for kind in ROUTE_ORDER if kind in memberships[ident]],
                           alias_of=node.get("aliasOf"))
    return dict(frame=list(frame), coordinate_system="bottom-left", grid=2,
                safe_margin=SAFE_MARGIN, nodes=nodes, edges=edges)


def hit_test(board_layout, x, y):
    """Return the visible logical node id, including J, or None outside its disk."""
    for ident in sorted(board_layout["nodes"]):
        node = board_layout["nodes"][ident]
        cx, cy = node["center"]
        if (cx - x) ** 2 + (cy - y) ** 2 <= node["radius"] ** 2:
            return ident
    return None


def path_points(board_layout, node_ids):
    """Copy centers in caller order; an unknown id raises KeyError."""
    return [list(board_layout["nodes"][ident]["center"]) for ident in node_ids]
