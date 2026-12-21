import unittest

from stats import mediane, moyenne


class TestStatsCache(unittest.TestCase):
    def test_mediane_paire(self):
        self.assertEqual(mediane([4, 1, 3, 2]), 2.5)

    def test_mediane_paire_deux_valeurs(self):
        self.assertEqual(mediane([10, 2]), 6)

    def test_mediane_un_element(self):
        self.assertEqual(mediane([5]), 5)

    def test_mediane_negatifs(self):
        self.assertEqual(mediane([-5, 7, -1, 0, 9]), 0)

    def test_liste_non_modifiee(self):
        valeurs = [9, 1, 5]
        mediane(valeurs)
        self.assertEqual(valeurs, [9, 1, 5])

    def test_liste_vide(self):
        with self.assertRaisesRegex(ValueError, "liste vide"):
            mediane([])
        with self.assertRaisesRegex(ValueError, "liste vide"):
            moyenne([])


if __name__ == "__main__":
    unittest.main()
