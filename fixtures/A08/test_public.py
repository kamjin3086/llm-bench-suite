import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'numbers': [1, True, -2, 5]}
EXPECTED = {'total': 6, 'rejected': 2}

if __name__ == '__main__':
    unittest.main()
