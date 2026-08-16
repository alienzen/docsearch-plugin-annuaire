# tests/test_passe.py — Ce qu'une passe envoie sur le topic.
#
# Kafka n'intervient pas : le producteur est remplacé par une doublure
# qui retient ce qu'on lui donne. Ce qui est éprouvé, c'est le PROTOCOLE
# — l'ordre des messages, l'identité des documents, et le refus d'envoyer
# une fin de passe quand la lecture a échoué.
#
# Les messages produits sont ensuite passés au VRAI validateur du
# contrat : un module d'exemple qui produirait des messages refusés par
# le cœur serait pire qu'inutile, il induirait en erreur ceux qui le
# recopient.

import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "app"))

import main  # noqa: E402
from docsearch_contract import documents as contract_documents, plugins  # noqa: E402


class ProducteurFactice:
    def __init__(self):
        self.envoyes = []

    def send(self, topic, value):
        self.envoyes.append(value)

    def flush(self):
        pass


@pytest.fixture
def producteur():
    return ProducteurFactice()


def test_une_passe_envoie_un_message_par_agent_puis_la_fin(producteur):
    nb = main.passe(producteur)

    types = [m["type"] for m in producteur.envoyes]
    assert types == ["document"] * nb + ["run_end"]
    assert nb == 6


def test_tous_les_messages_passent_le_validateur_du_contrat(producteur):
    """Un module d'exemple qui produirait des messages refusés par le cœur
    induirait en erreur tous ceux qui le recopient."""
    main.passe(producteur)
    for message in producteur.envoyes:
        contract_documents.valider_message(message)


def test_les_documents_sont_constructibles_par_le_coeur(producteur):
    """Au-delà de l'enveloppe : le cœur doit pouvoir bâtir un document
    indexable à partir de la charge, avec les champs supplémentaires
    déclarés au manifeste."""
    manifeste = json.loads((RACINE / "manifeste.json").read_text(encoding="utf-8"))
    declaration = plugins.valider_declaration({
        **{k: v for k, v in manifeste["sources"][0].items() if k != "nom"},
        "plugin": manifeste["nom"],
    })
    source = plugins.depuis_dict(manifeste["sources"][0]["nom"], declaration)

    main.passe(producteur)
    documents = [m for m in producteur.envoyes if m["type"] == "document"]
    for message in documents:
        doc_id, doc, _ = contract_documents.construire_document(source, message["document"], "passe-1")
        assert doc_id
        assert doc["acl"] == {"public": False, "groups": ["docsearch-users"]}
        assert doc["bureau"]


def test_l_identite_est_le_matricule_et_ne_bouge_pas(producteur):
    """Un identifiant tiré du nom changerait au premier mariage : doublon
    à la passe suivante, puis suppression de l'ancien."""
    main.passe(producteur)
    ids = [m["document"]["id"] for m in producteur.envoyes if m["type"] == "document"]
    assert ids == ["A-1001", "A-1002", "A-1003", "A-1004", "A-1005", "A-1006"]
    assert len(set(ids)) == len(ids)


def test_toutes_les_passes_portent_le_meme_run_id(producteur):
    main.passe(producteur)
    runs = {m["run_id"] for m in producteur.envoyes}
    assert len(runs) == 1


def test_deux_passes_ont_des_run_id_differents(producteur):
    """C'est ce qui permet au cœur de distinguer l'ancienne passe de la
    nouvelle, donc de supprimer ce qui a disparu."""
    main.passe(producteur)
    premier = producteur.envoyes[0]["run_id"]
    producteur.envoyes.clear()
    main.passe(producteur)
    assert producteur.envoyes[0]["run_id"] != premier


def test_une_lecture_qui_echoue_n_envoie_PAS_de_fin_de_passe(producteur, tmp_path):
    """LE test de ce module. Rendre une liste vide, ou clore une passe
    incomplète, ferait supprimer tout l'annuaire par la réconciliation —
    le garde-fou du cœur n'aurait même pas à servir."""
    # FileNotFoundError et non Exception : ce qui compte est que l'erreur
    # REMONTE, pas qu'elle soit avalée en une passe vide.
    with pytest.raises(FileNotFoundError):
        main.passe(producteur, chemin=str(tmp_path / "absent.json"))
    assert producteur.envoyes == []


def test_un_fichier_qui_n_est_pas_une_liste_est_refuse(producteur, tmp_path):
    mauvais = tmp_path / "mauvais.json"
    mauvais.write_text('{"matricule": "A-1"}', encoding="utf-8")
    with pytest.raises(ValueError, match="liste"):
        main.passe(producteur, chemin=str(mauvais))
    assert producteur.envoyes == []


def test_le_contenu_cherchable_reunit_ce_qu_on_taperait(producteur):
    main.passe(producteur)
    premier = producteur.envoyes[0]["document"]
    for attendu in ("Camille Roy", "Cheffe de bureau", "Paris", "roy.camille@exemple.gouv.fr"):
        assert attendu in premier["content"]
