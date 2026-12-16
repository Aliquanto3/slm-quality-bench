"""Importeurs des sources publiques de décision et conversion de set-v3 (story 4b, AD-20).

Importer ce paquet enregistre les sources de ``decision/sources.py`` : ``qe-an-ministere``,
``massive-fr`` et, par ``decision/convert_set.py``, les trois conversions de set-v3. Il ne charge
ni ``huggingface_hub`` ni ``urllib`` : le téléchargement vit dans ``commands.py`` (importé à
l'exécution de ``fetch-decision`` seulement). ``decisionbench-fr`` : importeur prévu en story 4d
(dépôt TristanShz/decision-bench, commit 6e3d94c, MIT).
"""

from __future__ import annotations

from .. import convert_set  # noqa: F401
from . import massive_fr, qe_an  # noqa: F401
