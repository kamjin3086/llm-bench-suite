import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'defaults': {'debug': True, 'port': 3}, 'env': {'debug': False}, 'flags': {'port': 0}}
EXPECTED = {'debug': False, 'port': 0}

if __name__ == '__main__':
    unittest.main()
