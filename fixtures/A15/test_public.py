import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'events': [{'id': 'a', 'value': 0}, {'id': 'a', 'value': 1}, {'id': 'b', 'value': False}]}
EXPECTED = [0, False]

if __name__ == '__main__':
    unittest.main()
