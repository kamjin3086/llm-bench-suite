import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'operations': [{'op': 'set', 'key': 'a', 'value': None}, {'op': 'get', 'key': 'a'}, {'op': 'get', 'key': 'b'}]}
EXPECTED = {'hits': 1, 'outputs': [None, None]}

if __name__ == '__main__':
    unittest.main()
