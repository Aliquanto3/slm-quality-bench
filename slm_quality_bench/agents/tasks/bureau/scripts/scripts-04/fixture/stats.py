"""Petites statistiques sur des listes de nombres."""


def moyenne(valeurs):
    if not valeurs:
        raise ValueError("liste vide")
    return sum(valeurs) / len(valeurs)


def mediane(valeurs):
    if not valeurs:
        raise ValueError("liste vide")
    milieu = len(valeurs) // 2
    return valeurs[milieu]
