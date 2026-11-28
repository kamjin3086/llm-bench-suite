import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'ranges': [[1, 3], [3, 5], [7, 7], [6, 8]]}
EXPECTED = [[1, 5], [6, 8]]

if __name__ == '__main__':
    unittest.main()
