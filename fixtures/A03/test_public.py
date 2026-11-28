import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'balance': 2, 'events': [{'event_id': 'x', 'action': 'debit', 'amount': 3}, {'event_id': 'x', 'action': 'credit', 'amount': 50}]}
EXPECTED = 2

if __name__ == '__main__':
    unittest.main()
