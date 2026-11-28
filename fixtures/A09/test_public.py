import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'events': [{'id': 'a', 'ok': True}, {'id': 'a', 'ok': False}, {'id': 'b', 'ok': False}]}
EXPECTED = {'successful': ['a'], 'failed': ['b']}

if __name__ == '__main__':
    unittest.main()
