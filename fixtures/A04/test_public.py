import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'root': 'r', 'nodes': [{'id': 'b', 'parent': 'r'}, {'id': 'a', 'parent': 'r'}, {'id': 'c', 'parent': 'b'}]}
EXPECTED = ['a', 'b', 'c']

if __name__ == '__main__':
    unittest.main()
