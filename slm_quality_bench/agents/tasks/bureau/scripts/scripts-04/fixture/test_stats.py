import unittest

from stats import mediane, moyenne


class TestStats(unittest.TestCase):
    def test_moyenne(self):
        self.assertEqual(moyenne([1, 2, 3, 6]), 3)

    def test_mediane_impaire_non_triee(self):
        self.assertEqual(mediane([3, 1, 2]), 2)


if __name__ == "__main__":
    unittest.main()
