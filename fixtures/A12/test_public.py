import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'defaults': {'enabled': False, 'workers': 2}, 'config': {'enabled': 'true'}, 'cli': {}}
EXPECTED = {'enabled': True, 'workers': 2}

if __name__ == '__main__':
    unittest.main()
