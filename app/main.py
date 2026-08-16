# main.py — Module d'exemple : pousse un annuaire dans DocSearch
#
# Ce module existe pour DEUX raisons, et la seconde compte autant que la
# première :
#
#   1. montrer, en code qui tourne, comment un module alimente DocSearch
#      — le README du guide décrivait le protocole, personne ne l'avait
#      jamais exécuté ;
#   2. éprouver le contrat d'ingestion de bout en bout. S'il tient pour
#      celui-ci, il tiendra pour un module tiers.
#
# Il lit un annuaire au format JSON et en fait des documents cherchables.
# Le fichier livré dans l'image est fictif ; `chemin_donnees`, réglable
# depuis le panneau d'administration, permet d'en viser un autre.
#
# ── Ce que ce module ne fait PAS, et ne peut pas faire ───────
#
# Il ne parle ni à Elasticsearch, ni à Redis, ni à l'annuaire LDAP : il
# n'a que Kafka, et le réseau des modules ne lui donne rien d'autre. Il
# ne choisit ni son index, ni l'ACL de ses documents — c'est la source
# déclarée dans son manifeste qui les porte, et l'administrateur qui l'a
# enregistrée.

import os
KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
TOPIC = os.getenv("DOCSEARCH_TOPIC", "documents-ready")
NOM_MODULE = os.getenv("DOCSEARCH_PLUGIN", "annuaire")

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from docsearch_contract import CONTRACT_VERSION

# ── Réglages du panneau d'administration ─────────────────────
# Livrés en variables d'environnement préfixées, donc figés au démarrage
# du conteneur : les relire ici, au lancement, suffit.
SOURCE = os.getenv("DOCSEARCH_OPT_SOURCE", "annuaire")
CHEMIN_DONNEES = os.getenv("DOCSEARCH_OPT_CHEMIN_DONNEES", "") or str(Path(__file__).parent / "donnees.json")
INTERVALLE = int(os.getenv("DOCSEARCH_OPT_INTERVALLE", "300"))

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [annuaire] %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def lire_annuaire(chemin: str) -> list[dict]:
    """Lit le fichier. Une lecture qui échoue N'EST PAS une passe vide.

    C'est la distinction qui compte le plus de ce module : rendre une
    liste vide ferait croire au cœur que l'annuaire s'est vidé, et la
    réconciliation supprimerait tout. On lève, la passe est abandonnée,
    et rien n'est effacé — le garde-fou du cœur n'aurait même pas à
    servir."""
    with open(chemin, encoding="utf-8") as f:
        agents = json.load(f)
    if not isinstance(agents, list):
        raise ValueError(f"{chemin} : une liste d'agents était attendue.")
    return agents


def en_document(agent: dict) -> dict:
    """Un agent devient un document au schéma DocSearch.

    `id` est le MATRICULE, et c'est délibéré : il doit être stable d'une
    passe à l'autre. Un identifiant tiré du nom changerait au premier
    mariage, créant un doublon puis faisant supprimer l'ancien."""
    nom = agent.get("nom", "").strip()
    return {
        "id":      agent["matricule"],
        "title":   nom,
        # Le contenu est ce que la recherche plein texte indexera : on y
        # met ce qu'un collègue taperait pour retrouver la personne.
        "content": " ".join(
            str(agent.get(champ, "")) for champ in ("nom", "fonction", "bureau", "mail", "telephone")
        ).strip(),
        "author":  nom,
        "keywords": [agent[c] for c in ("bureau", "fonction") if agent.get(c)],
        "extra": {
            "bureau":    agent.get("bureau", ""),
            "fonction":  agent.get("fonction", ""),
            "matricule": agent["matricule"],
        },
    }


def enveloppe(type_: str, run_id: str, **reste) -> dict:
    return {
        "contract_version": CONTRACT_VERSION,
        "plugin": NOM_MODULE,
        "source": SOURCE,
        "run_id": run_id,
        "type":   type_,
        **reste,
    }


def passe(producteur, chemin: str = CHEMIN_DONNEES) -> int:
    """Une passe complète : tous les agents, puis la fin de passe.

    ⚠️ `run_end` n'est envoyé QU'APRÈS que tout est parti. C'est lui qui
    autorise le cœur à supprimer ce qui n'a pas été revu : l'envoyer
    après un envoi partiel ferait effacer les agents manquants."""
    run_id = f"{datetime.now(timezone.utc).isoformat()}-{uuid.uuid4().hex[:4]}"
    agents = lire_annuaire(chemin)

    for agent in agents:
        producteur.send(TOPIC, value=enveloppe("document", run_id, document=en_document(agent)))
    producteur.flush()

    producteur.send(TOPIC, value=enveloppe("run_end", run_id))
    producteur.flush()

    logger.info(f"passe {run_id} : {len(agents)} agent(s) poussé(s) depuis {chemin}")
    return len(agents)


def run():
    from kafka import KafkaProducer

    producteur = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode("utf-8"),
    )
    logger.info(
        f"module « {NOM_MODULE} » — source « {SOURCE} », contrat {CONTRACT_VERSION}, "
        f"toutes les {INTERVALLE}s vers {TOPIC} ({KAFKA_BOOTSTRAP})"
    )

    while True:
        try:
            passe(producteur)
        except Exception as e:
            # Une passe qui échoue est journalisée et SAUTÉE : surtout pas
            # de `run_end`, qui ferait supprimer ce qu'on n'a pas pu
            # relire. Le module réessaiera à l'intervalle suivant.
            logger.error(f"passe abandonnée : {e}")
        time.sleep(INTERVALLE)


if __name__ == "__main__":
    run()
