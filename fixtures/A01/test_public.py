import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'items': [{'id': 'a', 'ts': 1}, {'id': 'b', 'ts': 2}, {'id': 'c', 'ts': 2}], 'cursor': 'a', 'limit': 2}
EXPECTED = ['b', 'c']

if __name__ == '__main__':
    unittest.main()
