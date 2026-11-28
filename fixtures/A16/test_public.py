import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'records': [{'name': '  Alpha '}, {'name': 'alpha'}, {'name': 'BETA'}]}
EXPECTED = ['alpha', 'beta']

if __name__ == '__main__':
    unittest.main()
