import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'now': 10, 'entries': {'a': {'expires_at': 10, 'value': 8}}, 'key': 'a'}
EXPECTED = None

if __name__ == '__main__':
    unittest.main()
