import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'rows': ['id,amount,status', 'a,3,ok', 'b,-1,ok', 'c,7,fail']}
EXPECTED = {'ok': 2, 'fail': 7}

if __name__ == '__main__':
    unittest.main()
