import unittest
from engine import Game
from maps import is_finish_reachable, load_map, parse_map_toml


class MapLoaderTests(unittest.TestCase):
    def test_default_toml_builds_29_station_traditional_yut_board(self):
        board = load_map('default')
        self.assertEqual(board['size'], 6)
        self.assertEqual(board['start'], [5, 5])
        self.assertEqual(board['obstacles'], [])
        self.assertEqual(board['specials'], [])
        self.assertEqual(board['units'], [])
        by_id = {n['id']: n for n in board['nodes']}
        # 20 outer + 8 diagonal + virtual C = 29 yut stations (+ J alias, G, END)
        stations = [n for n in board['nodes'] if n['id'] not in ('J', 'G', 'END')]
        self.assertEqual(len(stations), 29)
        self.assertEqual((by_id['C']['x'], by_id['C']['y']), (2.5, 2.5))
        self.assertEqual([(by_id[k]['x'], by_id[k]['y']) for k in ('b1', 'b2', 'b3', 'b4')],
                         [(1, 1), (2, 2), (3, 3), (4, 4)])
        self.assertEqual([(by_id[k]['x'], by_id[k]['y']) for k in ('a1', 'a2', 'a3', 'a4')],
                         [(4, 1), (3, 2), (2, 3), (1, 4)])
        self.assertTrue(is_finish_reachable(board))

    def test_missing_round_falls_back_to_default(self):
        board = load_map('9-9')
        self.assertEqual(board['id'], 'default')
        self.assertEqual(board['obstacles'], [])

    def test_rules_v2_example_toml_parses_all_cell_kinds(self):
        sample = '''
id = "1-2"
name = "정예 길목"
size = 6
start = [5, 5]
paths = "yut"

[[cell]]
pos = [2, 0]
kind = "wall"

[[cell]]
pos = [0, 3]
kind = "special"
special = "treasure"

[[cell]]
pos = [3, 3]
kind = "enemy"
enemy = "scout"

[[cell]]
pos = [0, 0]
kind = "gatekeeper"
enemy = "tiger"
'''
        board = parse_map_toml(sample)
        self.assertEqual(board['obstacles'], ['8'])
        self.assertEqual(board['specials'], [{'pos': '13', 'type': 'fortune', 'raw': 'treasure'}])
        self.assertEqual([(u['role'], u['id'], u['post']) for u in board['units']],
                         [('monster', 'scout', 'b3'), ('gatekeeper', 'tiger', '10')])
        self.assertTrue(is_finish_reachable(board))

    def test_wall_blocking_finish_raises_value_error(self):
        blocked = '''
id = "bad"
name = "막힌 판"
size = 6
start = [5, 5]
paths = "yut"

[[cell]]
pos = [5, 4]
kind = "wall"
'''
        with self.assertRaises(ValueError):
            parse_map_toml(blocked)

    def test_alternate_start_corner_rotates_outer_and_diagonals(self):
        alt = '''
id = "alt"
name = "좌상단 출발"
size = 6
start = [0, 0]
paths = "yut"
'''
        board = parse_map_toml(alt)
        by_id = {n['id']: n for n in board['nodes']}
        self.assertEqual((by_id['0']['x'], by_id['0']['y']), (0, 0))
        self.assertEqual((by_id['5']['x'], by_id['5']['y']), (0, 5))
        self.assertEqual((by_id['10']['x'], by_id['10']['y']), (5, 5))
        self.assertTrue(is_finish_reachable(board))

    def test_all_nine_round_tomls_load_in_engine(self):
        for idx, rid in enumerate(('1-1', '1-2', '1-3', '2-1', '2-2', '2-3', '3-1', '3-2', '3-3')):
            with self.subTest(round_id=rid):
                g = Game()
                g.start(round_index=idx)
                self.assertEqual(g.board['id'], rid)
                self.assertTrue(is_finish_reachable(g.board))
                edges = g.map_edges(True)
                self.assertTrue(edges['0'])
                for obs in g.obstacles:
                    self.assertEqual(edges[obs], [])


if __name__ == '__main__':
    unittest.main()
