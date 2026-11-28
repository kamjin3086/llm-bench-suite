import unittest
from app import solve

class PublicTests(unittest.TestCase):
    def test_visible_example(self):
        self.assertEqual(solve(INPUT), EXPECTED)

INPUT = {'threshold': 100, 'probes': [{'id': 'db', 'critical': True, 'up': False, 'latency_ms': 0}]}
EXPECTED = {'status': 'failed', 'failing': ['db']}

if __name__ == '__main__':
    unittest.main()
