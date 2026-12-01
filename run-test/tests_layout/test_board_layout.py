"""Geometry-only checks. Run from run-test: python -m unittest discover -s tests_layout -v."""
from copy import deepcopy
from itertools import combinations
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

RUN_TEST = Path(__file__).resolve().parents[1]
ROOT = RUN_TEST.parent
sys.path.insert(0, str(RUN_TEST))
from board_layout import layout, hit_test, path_points

DATA_FILES = (RUN_TEST / "game-data.json", ROOT / "docs/detailed-design/game-data.json")
FRAMES = ((0, 0, 920, 540), (332, 282, 920, 540), (-103, -75, 920, 540), (1, 1, 920, 540))


def boards(data):
    return {"board": data["board"], "bigBoard": data["bigBoard"],
            **data["boardVariants"], **({"gridBoard": data["gridBoard"]} if "gridBoard" in data else {})}


def stats(result):
    nodes = list(result["nodes"].values())
    distance = min(math.dist(a["center"], b["center"]) for a, b in combinations(nodes, 2))
    x, y, w, h = result["frame"]
    margin = min(min(n["center"][0] - x, x + w - n["center"][0],
                     n["center"][1] - y, y + h - n["center"][1]) - n["radius"] for n in nodes)
    return len(nodes), distance, margin


class BoardLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = [json.loads(p.read_text(encoding="utf-8-sig")) for p in DATA_FILES]

    def cases(self):
        for source, data in zip(DATA_FILES, self.data):
            for name, board in boards(data).items():
                for frame in FRAMES:
                    yield source.name + "/" + source.parent.name, name, board, frame

    def test_geometry_and_center_hits_for_every_board_in_both_data_files(self):
        for source, name, board, frame in self.cases():
            with self.subTest(source=source, board=name, frame=frame):
                result = layout(board, frame)
                self.assertEqual(set(result["nodes"]), {n["id"] for n in board["nodes"]})
                _, distance, margin = stats(result)
                self.assertGreaterEqual(margin, 24)
                self.assertGreaterEqual(distance, 2.4 * max(n["radius"] for n in result["nodes"].values()))
                centers = [n["center"] for n in result["nodes"].values()]
                self.assertLessEqual(abs((min(p[0] for p in centers) + max(p[0] for p in centers)) / 2 - (frame[0] + frame[2] / 2)), 1)
                self.assertLessEqual(abs((min(p[1] for p in centers) + max(p[1] for p in centers)) / 2 - (frame[1] + frame[3] / 2)), 1)
                for ident, node in result["nodes"].items():
                    self.assertTrue(all(v % 2 == 0 for v in node["center"]))
                    self.assertEqual(hit_test(result, *node["center"]), ident)
                    self.assertIn(node["kind"], ("start", "gate", "finish", "special", "normal", "extra"))
                self.assertIsNone(hit_test(result, frame[0] - 100, frame[1] - 100))

    def test_square_boards_keep_equal_side_lengths(self):
        for data in self.data:
            for name, board in boards(data).items():
                if name not in ("board", "bigBoard", "crossBridge"):
                    continue
                result = layout(board)
                a, b, c = path_points(result, ["5", "10", "15"])
                self.assertLessEqual(abs(math.dist(a, b) - math.dist(b, c)), 2)

    def test_routes_branches_and_five_extra_cells(self):
        for data in self.data:
            for name, board in boards(data).items():
                result = layout(board)
                actual = {frozenset((e["source"], e["target"])): e for e in result["edges"]}
                for route_id, route in board["routes"].items():
                    for a, b in zip(route, route[1:]):
                        edge = actual[frozenset((a, b))]
                        self.assertIn(route_id, edge["route_ids"])
                        self.assertIn(edge["route"], ("outer", "fast", "detour"))
                        for ident in (a, b):
                            self.assertIn(edge["route"], result["nodes"][ident]["routes"])
                for ident in board.get("branchOnStop", {}):
                    self.assertTrue(result["nodes"][ident]["branch"])
                if name != "gridBoard":
                    self.assertEqual(sum(result["nodes"][i]["kind"] == "extra" for i in ("e1", "e2", "w1", "w2", "w3")), 5)
                    self.assertEqual(len(board["branchOnStop"]), 5)
                    self.assertEqual(result["nodes"][board["routes"]["east"][0]]["branch"], True)
                    self.assertEqual(result["nodes"][board["routes"]["west"][0]]["branch"], True)
                    points = path_points(result, ["w1", "w2", "w3"])
                    self.assertEqual(len({p[0] for p in points}), 1)
                    self.assertLessEqual(abs(math.dist(points[0], points[1]) - math.dist(points[1], points[2])), 2)
                    self.assertEqual(result["nodes"]["J"]["alias_of"], "0")
                    self.assertNotEqual(result["nodes"]["0"]["center"], result["nodes"]["J"]["center"])
                    self.assertEqual(len({result["nodes"][i]["center"][0] for i in ("J", "G", "END")}), 1)
                    self.assertGreater(result["nodes"]["J"]["center"][1], result["nodes"]["G"]["center"][1])
                    self.assertGreater(result["nodes"]["G"]["center"][1], result["nodes"]["END"]["center"][1])

    def test_input_and_preview_are_not_mutated(self):
        for board in boards(self.data[0]).values():
            original = deepcopy(board)
            result = layout(board)
            self.assertEqual(board, original)
            self.assertEqual(layout(board), result)
            order = ["0", "1", "J", "G", "END", "J"]
            points = path_points(result, order)
            self.assertEqual(points, [result["nodes"][i]["center"] for i in order])
            points[0][0] += 100
            self.assertNotEqual(points[0], result["nodes"]["0"]["center"])
            with self.assertRaises(KeyError):
                path_points(result, ["does-not-exist"])

    def test_radius_boundary_uses_same_geometry(self):
        result = layout(self.data[0]["board"])
        for ident, node in result["nodes"].items():
            x, y = node["center"]
            self.assertEqual(hit_test(result, x + node["radius"], y), ident)
            self.assertIsNone(hit_test(result, x + node["radius"] + .01, y))

    def test_bad_inputs_fail_without_shrinking_markers(self):
        board = self.data[0]["board"]
        for frame in ((0, 0, 70, 70), (0, 0, 200, 150), (0, 0, math.nan, 540), (0, 0, True, 540)):
            with self.subTest(frame=frame), self.assertRaises(ValueError):
                layout(board, frame)
        for value in ("unknown-board", {}, {"nodes": [{"id": "a", "x": 0, "y": math.inf}]}):
            with self.assertRaises(ValueError):
                layout(value)
        broken = deepcopy(board)
        broken["routes"]["outer"].append("missing")
        with self.assertRaises(ValueError):
            layout(broken)
        broken = deepcopy(board)
        broken["nodes"].append(deepcopy(broken["nodes"][0]))
        with self.assertRaises(ValueError):
            layout(broken)

    def test_python_javascript_exact_parity(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node is required; parity must not silently skip")
        requests = []
        expected = []
        for _, _, board, frame in self.cases():
            result = layout(board, frame)
            ids = sorted(result["nodes"])
            samples = [n["center"] for n in result["nodes"].values()]
            samples += [[n["center"][0] + n["radius"] + delta, n["center"][1]]
                        for n in result["nodes"].values() for delta in (0, .01)]
            samples.append([-1000, -1000])
            requests.append(dict(board=board, frame=frame, ids=ids, samples=samples))
            expected.append(dict(result=result, hits=[hit_test(result, *p) for p in samples], points=path_points(result, ids)))
        script = """
const fs = require('fs'), vm = require('vm');
const api = require(process.argv[1]);
const requests = JSON.parse(fs.readFileSync(0, 'utf8'));
const results = requests.map(q => {
  const result = api.layout(q.board, q.frame);
  return {result, hits: q.samples.map(p => api.hit_test(result, ...p)), points: api.path_points(result, q.ids)};
});
// Exercise direct-open browser export without require, fetch, DOM, or a server.
const sandbox = {}; vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), sandbox);
sandbox.YutoBoardLayout.set_data({board: requests[0].board});
const browser = sandbox.YutoBoardLayout.layout('board', requests[0].frame);
if (JSON.stringify(browser) !== JSON.stringify(results[0].result)) throw new Error('Browser export mismatch');
process.stdout.write(JSON.stringify(results));
"""
        command = [node, "-e", script, str(ROOT / "docs/detailed-design/board-layout.js")]
        completed = subprocess.run(command, input=json.dumps(requests), capture_output=True, text=True, encoding="utf-8", timeout=30, check=True)
        actual = json.loads(completed.stdout)
        self.assertEqual(len(actual), len(expected))
        for index, (python, javascript) in enumerate(zip(expected, actual)):
            with self.subTest(case=index):
                self.assertEqual(python, javascript)

    def test_board_id_loading_and_registered_js_data(self):
        node = shutil.which("node")
        self.assertIsNotNone(node)
        local_boards = boards(self.data[0])
        for name, board in local_boards.items():
            self.assertEqual(layout(name), layout(board))
        script = """
const api = require(process.argv[1]), fs = require('fs');
const names = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(Object.fromEntries(names.map(id => [id, api.layout(id)]))));
"""
        completed = subprocess.run([node, "-e", script, str(ROOT / "docs/detailed-design/board-layout.js")],
                                   input=json.dumps(list(local_boards)), capture_output=True, text=True, encoding="utf-8", timeout=10, check=True)
        self.assertEqual(json.loads(completed.stdout), {name: layout(board) for name, board in boards(self.data[1]).items()})

    def test_board_statistics(self):
        for name, board in boards(self.data[0]).items():
            count, distance, margin = stats(layout(board))
            print(f"LAYOUT {name}: nodes={count}, min_distance={distance:.3f}px, disk_margin={margin:.3f}px", flush=True)


if __name__ == "__main__":
    unittest.main()
