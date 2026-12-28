import unittest

from berths import free_berth
from fees import fee


class Berths(unittest.TestCase):
    def test_shortest_berth_that_fits(self):
        self.assertEqual(free_berth(100), "A2")

    def test_ship_exactly_as_long_as_the_berth(self):
        self.assertEqual(free_berth(90), "A1")

    def test_fee(self):
        self.assertEqual(fee(10, 2), 60)


if __name__ == "__main__":
    unittest.main()
