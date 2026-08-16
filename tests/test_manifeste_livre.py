# tests/test_manifeste_livre.py — Le manifeste livré passe le validateur
# du contrat.
#
# Aucun service requis : `valider_manifeste()` est la fonction que
# « manage.sh plugin install » appelle en premier, avant de charger la
# moindre image. La faire tourner ici revient à installer le module à
# blanc.
#
# Pourquoi ce test existe : le 2026-08-16, le manifeste de l'autre module
# (docsearch-plugin-assistant) déclarait encore le contrat 0.5.0 alors que
# le contrat servi était en 0.7.x. Comme la majeure est 0,
# `version_compatible()` exige la MINEURE identique — ce module-là était
# devenu impossible à installer sans que rien ne le dise : suite verte,
# image construite, seule une installation réelle aurait levé le lièvre.
#
# La dérive vient de ce que le contrat vit dans docsearch-infra et que sa
# copie est synchronisée automatiquement (`./manage.sh sync-contract`),
# alors que le manifeste, lui, est écrit à la main ici. Rien ne les
# rapprochait. Le même garde-fou est donc posé dans les deux modules.
#
# Il vaut d'autant plus pour celui-ci qu'il est le module d'EXEMPLE : un
# manifeste de référence non installable serait recopié tel quel.

import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "app"))

from docsearch_contract import valider_manifeste  # noqa: E402


def test_le_manifeste_livre_est_installable():
    """Si ce test échoue, « plugin install » refusera le module — et le
    message du validateur dit quoi corriger.

    Il couvre la dérive de version parce que `valider_manifeste()` appelle
    `version_compatible()` : inutile d'exiger en plus l'égalité exacte
    avec la copie vendorisée, qui obligerait à retoucher ce fichier à
    chaque correctif du contrat sans rien attraper de plus."""
    brut = json.loads((RACINE / "manifeste.json").read_text(encoding="utf-8"))

    manifeste = valider_manifeste(brut)

    assert manifeste["nom"] == "annuaire"
    assert [s["nom"] for s in manifeste["sources"]] == ["annuaire"]


def test_les_reglages_du_panneau_alimentent_bien_le_module():
    """Les trois réglages déclarés doivent arriver au module sous le nom
    que main.py lit réellement.

    C'est la jointure que le manifeste ne peut pas vérifier seul : il
    déclare `chemin_donnees`, le cœur en fait `DOCSEARCH_OPT_CHEMIN_DONNEES`,
    et main.py doit lire ce nom-là. Une faute de frappe d'un côté donne un
    réglage enregistré, appliqué, et sans effet."""
    brut = json.loads((RACINE / "manifeste.json").read_text(encoding="utf-8"))
    manifeste = valider_manifeste(brut)

    variables = {r["variable"] for r in manifeste["interface"]["admin_panel"]}

    assert variables == {
        "DOCSEARCH_OPT_SOURCE",
        "DOCSEARCH_OPT_CHEMIN_DONNEES",
        "DOCSEARCH_OPT_INTERVALLE",
    }
