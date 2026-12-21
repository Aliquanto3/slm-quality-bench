"""Schéma de l'Expérience `experiments/*.yaml` (contracts.md §4.4).

Réduit pour la tâche : seuls `Amount` et `Budget` sont repris.
"""

from decimal import Decimal

from wavelibrarian.config.schemas import _Schema

ID_PATTERN = r"^[a-z0-9-]+$"


class Amount(_Schema):
    amount: Decimal
    currency: str


class Budget(_Schema):
    """Plafonds de dépense par fournisseur ; défaut 5 $ Anthropic par Exécution."""

    per_run: dict[str, Amount] = {"anthropic": Amount(amount=Decimal("5.00"), currency="USD")}
    period: dict[str, Amount] = {}  # mois civil UTC

