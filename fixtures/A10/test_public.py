import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'lines': [' # comment', 'a: 1', 'a:2', 'url:abc:def', 'broken']}
EXPECTED = {'a': '2', 'url': 'abc:def'}

if __name__ == '__main__':
    unittest.main()
