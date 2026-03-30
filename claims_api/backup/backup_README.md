# Plan de sauvegarde — ClaimZ

## Vue d'ensemble

ClaimZ génère et manipule plusieurs types de données qui nécessitent des stratégies de sauvegarde différentes. Ce document décrit ce qui devrait être sauvegardé, ce qui l'est réellement dans le MVP actuel, et renvoie vers les procédures détaillées.

---

## 1. Description globale de la stratégie de backup

ClaimZ repose sur 3 services Docker. Les données critiques sont principalement portées par **devpi** (registry de packages approuvés) et les **rapports d'analyse** générés par le LLM. Le modèle Ollama, bien que volumineux, est re-téléchargeable depuis internet et n'est pas considéré comme une donnée métier à sauvegarder en priorité.

La stratégie retenue est une **sauvegarde quotidienne automatisée par script shell**, stockant des archives compressées `.tar.gz` horodatées sur le système de fichiers hôte, avec une rétention de 7 jours.

---

## 2. Liste exhaustive des indicateurs de backup (ce qu'il faudrait sauvegarder)

| Donnée | Emplacement | Criticité | Justification |
|---|---|---|---|
| Données devpi (packages approuvés + index) | Volume Docker `./devpi-data/` | **Haute** | Perte irréversible des packages validés par les analyses |
| Rapports d'analyse LLM | `rapports/` dans le conteneur `claims_api` | **Haute** | Traçabilité des analyses effectuées, non reproductibles facilement |
| Safe depot (packages analysés) | `safe_depot/` dans le conteneur `claims_api` | Moyenne | Copie locale des packages audités, reproductible depuis PyPI |
| Cache RAG | `rag-cache.pkl` | Faible | Régénérable via `scripts/generate_rag.py` (coûteux en temps) |
| Base de connaissances RAG | `utils/rag-facts.txt` | Moyenne | Versionné dans Git, mais peut être enrichi manuellement |
| Logs applicatifs | `metrics/logs.txt` | Faible | Écrasés à chaque écriture dans le MVP actuel |
| Configuration Docker Compose | `docker-compose.yml` | Faible | Versionné dans Git |
| Code source | Dépôt GitLab | Faible | GitLab assure déjà la persistance |

---

## 3. Ce qui est réellement sauvegardé dans le MVP actuel

> ⚠️ Dans l'état actuel du projet, **aucun mécanisme de backup automatique n'est en place**.

Les seules données persistées sont :
- Le volume Docker `devpi-data` (bind mount sur l'hôte), qui survit aux redémarrages de conteneurs mais pas à une suppression accidentelle.
- Le dépôt GitLab (code source + `rag-facts.txt` + `rag-cache.pkl` commité).

`rapports/` et `safe_depot/` ne sont **pas montés en volume** dans le `docker-compose.yml` actuel — ces données sont perdues dès que le conteneur `claims_api` est recréé.

---

## 4. Sommaire des procédures

| Document | Contenu |
|---|---|
| [backup.md](backup.md) | Procédure de sauvegarde manuelle et automatisée |
| [restore.md](restore.md) | Procédure de restauration d'une sauvegarde |
| [example.md](example.md) | Exemple complet : une backup puis une restauration |
