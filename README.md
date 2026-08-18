# docsearch-plugin-annuaire

**Module d'exemple** : il pousse un annuaire d'agents dans DocSearch, et
c'est le plus court chemin pour comprendre comment un module alimente la
recherche. Voir
[HOWTO-creer-module-complementaire.md](../docsearch-infra/HOWTO-creer-module-complementaire.md)
pour le guide, celui-ci pour le code qui tourne.

Il existe pour deux raisons, et la seconde compte autant que la première :

1. donner un exemple **exécuté**, pas seulement décrit — le §2 du guide
   montrait le protocole, personne ne l'avait jamais lancé ;
2. éprouver le contrat d'ingestion de bout en bout. S'il tient pour
   celui-ci, il tiendra pour un module tiers.

L'autre module du produit,
[docsearch-plugin-assistant](../docsearch-plugin-assistant), couvre
l'autre moitié du contrat : `service_web`, sans rien pousser.

## Ce qu'il montre

| | |
|---|---|
| **Pousser des documents** | une passe complète, un message par agent, sur `documents-ready` |
| **`run_id` et `run_end`** | ce qui permet au cœur de supprimer ce qui a disparu |
| **Champs supplémentaires** | `bureau`, `fonction`, `matricule` — déclarés au manifeste, dont deux en facettes |
| **`admin_panel`** | trois réglages : source visée, fichier d'annuaire, intervalle |
| **Identité stable** | `id` = le matricule, jamais le nom |

## Les deux pièges qu'il évite, et que vous devez éviter aussi

**Une lecture qui échoue n'est pas une passe vide.** Si le fichier manque
ou n'est pas lisible, `lire_annuaire()` lève et la passe est abandonnée
**sans `run_end`**. Rendre une liste vide ferait croire au cœur que
l'annuaire s'est vidé, et la réconciliation supprimerait tout. Le
garde-fou du cœur (pas plus de la moitié d'un index) n'aurait même pas à
servir : il ne faut pas en arriver là.

**L'identifiant doit être stable d'une passe à l'autre.** Ici c'est le
matricule. Un identifiant tiré du nom changerait au premier mariage :
doublon à la passe suivante, puis suppression de l'ancien.

## Configuration

Tout arrive en variables d'environnement — celles que l'unité pose, et
celles du panneau d'administration, préfixées `DOCSEARCH_OPT_`.

| Variable | Défaut | Origine |
|---|---|---|
| `KAFKA_BOOTSTRAP` | `kafka:9092` | l'unité |
| `DOCSEARCH_TOPIC` | `documents-ready` | l'unité |
| `DOCSEARCH_PLUGIN` | `annuaire` | l'unité |
| `DOCSEARCH_OPT_SOURCE` | `annuaire` | panneau d'administration |
| `DOCSEARCH_OPT_CHEMIN_DONNEES` | le fichier livré dans l'image | panneau d'administration |
| `DOCSEARCH_OPT_INTERVALLE` | `300` | panneau d'administration |

⚠️ Ces réglages sont lus **au démarrage**. Les changer depuis le panneau
ne prend effet qu'après `sudo ./manage.sh plugin appliquer annuaire`, qui
réécrit l'unité et redémarre le module — le panneau le signale.

## Construire et installer

```bash
podman build -t localhost/docsearch/plugin-annuaire:0.1.0 .
# ⚠️ Supprimer l'archive AVANT : le transport docker-archive de podman ne
# sait pas écrire dans une archive existante et s'arrête sur « Error:
# docker-archive doesn't support modifying existing images ». Il n'a pas
# d'option de forçage — vérifié sur podman 5.7.
rm -f image.tar
podman save -o image.tar localhost/docsearch/plugin-annuaire:0.1.0
tar -cf annuaire-0.1.0.tar manifeste.json image.tar

cd ../docsearch-infra
sudo ./manage.sh plugin install ../docsearch-plugin-annuaire/annuaire-0.1.0.tar
sudo ./manage.sh plugin enable annuaire
```

Les six agents fictifs doivent apparaître dans la recherche sous la
source « Annuaire », avec les facettes Bureau et Fonction. Ils ne sont
visibles que des membres de `docsearch-users` : c'est la politique d'ACL
déclarée au manifeste, appliquée par le cœur — le module ne la choisit
pas.

## Trois facettes fixes s'affichent vides, et deux ne se corrigent pas d'ici

En limitant la recherche à la source « Annuaire », la colonne de gauche
montre « Type de fichier → Aucun type », « Dossier → Aucun dossier » et
une « Période de modification » qui ne rend jamais rien. Les facettes
Bureau et Fonction, elles, fonctionnent — ce sont celles du manifeste.

**Type de fichier et Dossier ne dépendent pas du module.** Le contrat
écrit `extension: ""` sur TOUT document poussé par un module
(`documents.py`, `construire_document`) et interdit `folder`, qui est un
champ réservé. C'est l'interface qui décide d'afficher les sections :
`dimensionsDeLaSource()`, dans `docsearch-ui-vue/src/utils/facettes.ts`,
n'a pas de cas pour le type `plugin` et retombe sur les cinq facettes
fixes. Rien dans ce dépôt ne peut les retirer.

**La période, elle, vient bien du module — et reste sans réponse.** Ce
module ne pousse **aucune date**, ni `date_created` ni `date_modified`,
parce que `donnees.json` n'en porte aucune. Les seules dates qu'il
pourrait fabriquer — l'heure d'indexation, ou le `mtime` du fichier
d'annuaire — seraient identiques sur les six agents et sauteraient
ensemble à chaque édition du fichier : un `indexed_at` déguisé en date de
fiche. On préfère le champ absent au champ faux.

⚠️ **Si vous recopiez ce module pour une source qui, elle, a des
dates**, poussez `date_modified` et pas seulement `date_created` : la
facette « Période de modification » et le tri par date portent sur
`date_modified` seul, et un document qui ne le porte pas est exclu de
toute période cochée, en silence. Voir
[docsearch-plugin-rss](../docsearch-plugin-rss), qui s'y est fait prendre.

## Tests

```bash
python -m pytest
```

11 tests, aucun service requis. Les messages produits sont passés au
**vrai validateur du contrat** : un module d'exemple qui produirait des
messages refusés par le cœur induirait en erreur tous ceux qui le
recopient.
