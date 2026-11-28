import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'events': [{'id': 'a', 'ts': 10, 'status': 'ok'}, {'id': 'a', 'ts': 3, 'status': 'failed'}, {'id': 'b', 'ts': 4, 'status': 'failed'}]}
EXPECTED = {'counts': {'ok': 1, 'failed': 1}, 'failed': ['b']}

if __name__ == '__main__':
    unittest.main()
