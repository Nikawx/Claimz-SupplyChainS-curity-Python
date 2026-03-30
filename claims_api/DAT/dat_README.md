# Dossier d'Architecture Technique — ClaimZ

| Champ | Valeur |
|---|---|
| Projet | ClaimZ |
| Version | 1.0 (MVP) |
| Date | Février 2026 |
| Statut | En production (déploiement local / VPS) |

---

## Table des matières

1. [Présentation du projet](#1-présentation-du-projet)
2. [Contexte et objectifs](#2-contexte-et-objectifs)
3. [Vue d'ensemble de l'architecture](#3-vue-densemble-de-larchitecture)
4. [Composants applicatifs](#4-composants-applicatifs)
5. [Architecture des conteneurs Docker](#5-architecture-des-conteneurs-docker)
6. [Réseau et communications](#6-réseau-et-communications)
7. [Stockage et persistance des données](#7-stockage-et-persistance-des-données)
8. [Déploiement et automatisation](#8-déploiement-et-automatisation)
9. [Sécurité](#9-sécurité)
10. [Flux fonctionnels détaillés](#10-flux-fonctionnels-détaillés)
11. [Tests](#11-tests)
12. [Dépendances et librairies](#12-dépendances-et-librairies)
13. [Dimensionnement et ressources](#13-dimensionnement-et-ressources)
14. [Limites connues et axes d'amélioration](#14-limites-connues-et-axes-damélioration)
15. [Glossaire](#15-glossaire)

---

## 1. Présentation du projet

ClaimZ est une solution de **pré-qualification de dépendances Python** avant intégration dans un Système d'Information. Elle agit comme un « pare-feu de supply chain » : avant qu'un package PyPI n'entre dans un environnement de production, de développement ou de CI/CD, ClaimZ le télécharge, l'analyse automatiquement via un LLM local, génère un rapport de sécurité, et si le package est acceptable, le publie dans un registry PyPI privé à disposition des équipes internes.

L'objectif est de détecter des comportements suspects (backdoors, exfiltration de données, obfuscation, secrets en dur, etc.) dans le code source des packages Python **sans envoyer le code vers un service tiers**, en s'appuyant sur un modèle de langage exécuté localement.

---

## 2. Contexte et objectifs

### 2.1 Contexte

Les attaques sur la supply chain logicielle (type SolarWinds, event-stream, etc.) ciblent de plus en plus les gestionnaires de paquets open source comme PyPI. Un package malveillant intégré dans une base de code peut compromettre l'ensemble d'un SI. Les équipes cyber ont besoin d'un outil simple pour auditer les dépendances **avant** leur utilisation.

### 2.2 Objectifs

- Fournir une API HTTP simple pour déclencher l'analyse d'un package PyPI.
- Analyser le code source (sdist) via un LLM local enrichi par RAG.
- Produire un rapport humainement lisible par un analyste cyber.
- Promouvoir les packages analysés dans un registry interne (devpi).
- Déployer le tout de manière reproductible via Docker et Ansible.

### 2.3 Non-objectifs (hors scope MVP)

- Politique de décision automatique (allow/deny scoring).
- Authentification et gestion des rôles utilisateurs.
- Analyse dynamique (sandbox forte type gVisor).
- File d'attente et gestion de la concurrence.
- Observabilité avancée (métriques structurées, historique).

---

## 3. Vue d'ensemble de l'architecture

```
                        ┌─────────────────────────────────────────────┐
                        │              Hôte Docker (Linux)             │
                        │                                              │
   Analyste / CI/CD     │  ┌──────────────┐      ┌─────────────────┐  │
   ──────────────────►  │  │  claims_api  │──────►│     ollama      │  │
   HTTP :8000           │  │  (FastAPI)   │       │  (llama3.1)     │  │
                        │  │  port 8000   │       │  port 11434     │  │
                        │  └──────┬───────┘       └─────────────────┘  │
                        │         │                                     │
                        │         │ devpi-client                        │
                        │         ▼                                     │
   Dev / pip install    │  ┌──────────────┐                            │
   ◄──────────────────  │  │    devpi     │                            │
   HTTP :3141           │  │  (registry)  │                            │
                        │  │  port 3141   │                            │
                        │  └──────────────┘                            │
                        │                                              │
                        └─────────────────────────────────────────────┘
                                          │
                                          │ sdist téléchargé
                                          ▼
                                    pypi.org (Internet)
```

L'architecture repose sur **3 conteneurs Docker** communiquant sur un réseau interne Docker Compose :

| Service | Rôle | Port exposé |
|---|---|---|
| `claims_api` | API HTTP, orchestration de l'analyse | 8000 |
| `devpi` | Registry PyPI privé | 3141 |
| `ollama` | Moteur d'inférence LLM local | non exposé sur l'hôte |

---

## 4. Composants applicatifs

### 4.1 API FastAPI (claims_api)

**Rôle :** Point d'entrée unique de la solution. Expose les routes HTTP, orchestre le téléchargement des packages, lance l'analyse LLM en arrière-plan, et sert les rapports générés.

**Justification du choix FastAPI :** FastAPI est un framework Python moderne, asynchrone, basé sur les standards OpenAPI. Il est rapide à développer, dispose d'une validation automatique des paramètres via Pydantic, et inclut un client de test (`TestClient`) permettant d'écrire des tests unitaires sans démarrer un vrai serveur. C'était la technologie maîtrisée par l'équipe et elle correspond parfaitement à un besoin d'API REST légère.

**Fichier principal :** `main.py`

**Routes exposées :**

| Route | Méthode | Description |
|---|---|---|
| `/` | GET | Sert la page statique `static/index.html` |
| `/claim?requested_package=<nom>[==<version>]` | GET | Déclenche l'analyse d'un package PyPI |
| `/rapports` | GET | Liste les rapports disponibles (page HTML générée dynamiquement) |
| `/rapports/{filename}` | GET | Retourne le contenu d'un rapport (texte brut) |

**Détail de la route `/claim` :**

1. Parse le paramètre `requested_package` (format `nom` ou `nom==version`).
2. Interroge l'API JSON de PyPI (`https://pypi.org/pypi/<nom>/json`) pour récupérer les métadonnées.
3. Résout la version (celle demandée ou la dernière disponible).
4. Télécharge le fichier source `.tar.gz` (sdist) dans `sandbox/<nom>_<version>/`.
5. Extrait l'archive dans le même répertoire.
6. Lance `llm.analyse()` dans un **Process séparé** (non bloquant) via `multiprocessing.Process`.
7. Retourne immédiatement un message de confirmation à l'appelant.

**Sécurité de la route `/rapports/{filename}` :** L'accès à un rapport est contrôlé par une whitelist construite dynamiquement depuis `os.listdir("rapports/")`. Tout nom de fichier non présent dans cette liste est rejeté, ce qui prévient les attaques de type path traversal.

**Serveur WSGI/ASGI :** Uvicorn, lancé en mode production (`--host 0.0.0.0 --port 8000`).

---

### 4.2 Registry privé devpi

**Rôle :** Serveur PyPI privé hébergeant les packages analysés et approuvés. Les développeurs peuvent configurer `pip` pour utiliser ce registry comme source de paquets, garantissant que seuls des packages ayant été analysés par ClaimZ sont consommés.

**Justification du choix devpi :** devpi est un outil léger, compatible pip nativement, qui peut fonctionner comme miroir de PyPI ou comme index privé. Il est simple à déployer en conteneur et ne nécessite pas d'infrastructure lourde (pas de base de données externe). L'alternative principale aurait été JFrog Artifactory ou Nexus Repository, mais leur complexité de déploiement est disproportionnée pour un MVP.

**Image Docker :** Construite depuis `Dockerfile_devpi` (base `python:3.10-slim`).

**Initialisation :** Le script `init-devpi.sh` crée le serveur si le répertoire `/srv/devpi/.data` n'existe pas encore, puis démarre `devpi-server`. Cela permet un démarrage idempotent : la réinitialisation n'a pas lieu si les données existent déjà.

**Index utilisé :** `root/secure` — index dédié aux packages validés par ClaimZ.

**Interaction depuis l'API :** Le module `utils/devpi_upload.py` utilise le client CLI `devpi` (installé dans le conteneur `api`) pour s'authentifier sur le serveur devpi et uploader le package buildé.

---

### 4.3 Moteur LLM local Ollama

**Rôle :** Exécuter le modèle de langage `llama3.1` localement pour analyser le code source Python des packages.

**Justification du choix Ollama :** Ollama est une solution d'inférence locale de LLM open source. Elle permet d'exécuter des modèles comme Llama 3.1 sur du matériel standard (CPU ou GPU) sans envoyer de données vers un service externe. C'est un choix stratégique fort pour un outil de cybersécurité : le code analysé peut être sensible ou confidentiel, et son envoi vers une API cloud (OpenAI, Anthropic, etc.) poserait des problèmes de confidentialité. Ollama expose une API REST compatible avec la bibliothèque Python `ollama`.

**Modèle utilisé :** `llama3.1` (8B paramètres). Ce modèle représente un bon compromis entre capacité de raisonnement et ressources nécessaires — il peut tourner sur CPU avec suffisamment de RAM, sans nécessiter de GPU dédié.

**Communication :** Le service `api` contacte Ollama via la variable d'environnement `OLLAMA_HOST=http://ollama:11434`, ce qui permet la résolution DNS interne au réseau Docker Compose.

**Pull automatique :** Si le modèle n'est pas encore présent localement, `utils/llm.py` tente de le télécharger automatiquement via `client.pull(model)` avant de relancer la génération.

---

### 4.4 Système RAG

**Rôle :** Enrichir le prompt envoyé au LLM avec des connaissances spécialisées en cybersécurité, afin d'améliorer la pertinence et la précision des analyses.

**Principe de fonctionnement (Retrieval-Augmented Generation) :**

```
rag-facts.txt  ──► vectorisation (embeddings llama3.1) ──► rag-cache.pkl
                                                                  │
                                              lors d'une analyse  │
                                                                  ▼
                    code à analyser ──► query embedding ──► similarité cosinus
                                                                  │
                                                                  ▼
                                                         top 50 chunks pertinents
                                                                  │
                                                                  ▼
                                                    prompt final envoyé à Ollama
```

**Base de connaissances (`utils/rag-facts.txt`) :** Liste de faits sur les techniques de backdoor et de code malveillant (obfuscation, exfiltration, secrets en dur, reverse shells, DNS tunneling, etc.). Cette base a été générée par distillation depuis un LLM plus puissant, selon la technique décrite dans [arxiv:2305.02301](https://arxiv.org/pdf/2305.02301).

**Vectorisation :** Le script `scripts/generate_rag.py` génère les embeddings de chaque ligne de `rag-facts.txt` via `llama3.1` et les sérialise dans `rag-cache.pkl` (format pickle Python). Ce fichier est chargé en mémoire au démarrage pour éviter de recalculer les embeddings à chaque analyse.

**Similarité :** La fonction `cosine_similarity` dans `utils/llm_rag.py` calcule la similarité entre l'embedding de la requête d'analyse et chaque chunk de la base. Les 50 chunks les plus proches sont injectés dans le prompt.

**Enrichissement du prompt :** Le prompt (`utils/prompt.txt`) contient deux placeholders : `{{context}}` (remplacé par les chunks RAG) et `{{code}}` (remplacé par le code Python à analyser).

---

## 5. Architecture des conteneurs Docker

### 5.1 Dockerfile de l'API (`Dockerfile_api`)

```dockerfile
FROM python:3.11-slim

RUN adduser --disabled-password --gecos "" worker
USER worker
WORKDIR /home/worker
ENV PATH="/home/worker/.local/bin:${PATH}"

COPY --chown=worker:worker requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt
RUN pip install --user --no-cache-dir devpi-client

COPY --chown=worker:worker . .
ENV PYTHONPATH=/home/worker
CMD ["python3", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Justifications des choix :**
- **`python:3.11-slim`** : Image légère (pas de Debian complet), Python 3.11 pour les performances et le support des dernières features.
- **Utilisateur non-root (`worker`)** : Principe de moindre privilège. Si le conteneur est compromis, l'attaquant n'a pas les droits root. C'est une bonne pratique de sécurité systématique.
- **`--no-cache-dir`** : Réduit la taille de l'image finale en ne conservant pas le cache pip.

### 5.2 Dockerfile de devpi (`Dockerfile_devpi`)

```dockerfile
FROM python:3.10-slim
RUN pip install --no-cache-dir devpi-server devpi-web devpi-client
RUN mkdir -p /srv/devpi
VOLUME ["/srv/devpi"]
EXPOSE 3141
ENTRYPOINT ["sh", "-c", "if [ ! -d /srv/devpi/.data ]; then devpi-init ...; fi; exec devpi-server ..."]
```

**Justifications :**
- **Initialisation conditionnelle** dans l'entrypoint : permet de relancer le conteneur sans perdre les données existantes (idempotence).
- **`VOLUME ["/srv/devpi"]`** : Déclaration explicite du volume pour la persistance des données du registry.

### 5.3 Docker Compose

Le fichier `docker-compose.yml` définit les 3 services et leurs relations :

```yaml
services:
  devpi:    # Registry PyPI privé
  api:      # FastAPI - dépend de devpi ET ollama
  ollama:   # LLM local
```

**Points notables :**
- `api` déclare `depends_on: [devpi, ollama]` — Docker Compose démarre les services dans l'ordre.
- `ollama` n'expose pas son port sur l'hôte par défaut : il n'est accessible qu'en interne au réseau Compose, réduisant la surface d'attaque.
- `cap_drop: [ALL]` sur tous les services : supprime toutes les capabilities Linux, principe de moindre privilège au niveau kernel.
- Les limites CPU et RAM sont fixées à 4 vCPU et ~3.8 Go par service dans le compose statique, ou calculées dynamiquement via le template Ansible (25% des ressources disponibles par service).

---

## 6. Réseau et communications

### 6.1 Réseau Docker interne

Docker Compose crée automatiquement un réseau bridge dédié (`claims_api_default`). Les conteneurs communiquent entre eux par leur nom de service (résolution DNS interne Docker) :

| Source | Destination | Protocole | Port |
|---|---|---|---|
| `api` | `ollama` | HTTP | 11434 |
| `api` | `devpi` | HTTP | 3141 |
| Hôte / extérieur | `api` | HTTP | 8000 |
| Dev / pip | `devpi` | HTTP | 3141 |

### 6.2 Communications sortantes

L'API a besoin d'accès Internet sortant pour interroger PyPI :

| Destination | Protocole | Raison |
|---|---|---|
| `pypi.org` | HTTPS | Récupération des métadonnées de packages |
| `files.pythonhosted.org` | HTTPS | Téléchargement des archives sdist |

Ollama peut également nécessiter un accès Internet pour télécharger un modèle s'il n'est pas déjà présent en local.

### 6.3 Isolation réseau

Ollama n'est pas exposé sur l'hôte, ce qui est une bonne pratique : son API n'est accessible que depuis le conteneur `api`. Cela évite qu'un attaquant ayant accès au réseau hôte puisse directement interroger le modèle.

---

## 7. Stockage et persistance des données

### 7.1 Volumes Docker

| Volume | Contenu | Persistant |
|---|---|---|
| `ollama-data` | Modèles LLM téléchargés par Ollama | Oui (volume nommé) |
| `./devpi-data` | Données du registry devpi (packages, index) | Oui (bind mount) |

### 7.2 Répertoires applicatifs (dans le conteneur `api`)

| Répertoire | Contenu | Persistant |
|---|---|---|
| `sandbox/` | Packages en cours d'analyse (téléchargés et extraits) | Non (éphémère) |
| `safe_depot/` | Packages après analyse (copie locale de traçabilité) | Oui (si bind mount configuré) |
| `rapports/` | Rapports d'analyse texte générés par le LLM | Oui (si bind mount configuré) |
| `metrics/logs.txt` | Journal applicatif | Non (écrasé à chaque écriture) |
| `rag-cache.pkl` | Cache vectoriel du RAG (sérialisé) | Oui (inclus dans l'image) |

**Note :** Dans le compose actuel, `rapports/` et `safe_depot/` ne sont pas montés sur l'hôte, ce qui signifie que les données sont perdues à la recréation du conteneur. C'est une limite du MVP identifiée.

---

## 8. Déploiement et automatisation

### 8.1 Déploiement local

```bash
# Générer le cache RAG (première installation uniquement)
python3 scripts/generate_rag.py

# Démarrer tous les services
docker compose up --build -d

# Initialiser devpi (première fois)
devpi use http://localhost:3141
devpi login root --password=''
devpi user -m root password=acoolpasswordtochange
devpi login root --password=acoolpasswordtochange
devpi index -c root/secure bases=root/pypi
```

### 8.2 Déploiement via Ansible

Le playbook `deploy.yml` automatise le déploiement sur un hôte distant :

```yaml
- name: Déploiement devpi + API
  hosts: docker_hosts
  tasks:
    - name: Générer docker-compose.yml à partir du template
      template:
        src: templates/docker-compose.yml.j2
        dest: ./docker-compose.yml

    - name: Lancer docker compose (build + detach)
      command: docker compose up --build -d
```

**Template Jinja2 (`templates/docker-compose.yml.j2`) :** Le template génère un `docker-compose.yml` avec des limites de ressources calculées dynamiquement en fonction des caractéristiques de la machine cible (`ansible_processor_vcpus`, `ansible_memtotal_mb`). Chaque service reçoit 25% des ressources disponibles.

**Inventaire (`hosts`) :** Actuellement configuré pour un déploiement local (`localhost ansible_connection=local`). Pour un déploiement distant, on modifierait ce fichier pour pointer vers l'IP/hostname du serveur cible.

**Justification d'Ansible :** Ansible est un outil d'automatisation sans agent (agentless), basé sur SSH. Il est idéal pour déployer des applications Docker sur des serveurs Linux sans installer de dépendances particulières sur la cible. Par rapport à un simple script Bash, il offre de l'idempotence et une meilleure lisibilité des tâches.

---

## 9. Sécurité

### 9.1 Mesures implémentées

**Isolation des processus conteneurs :**
- `cap_drop: [ALL]` sur chaque service Docker Compose : supprime toutes les capabilities Linux (NET_RAW, SYS_ADMIN, etc.). Les conteneurs ne peuvent pas faire d'opérations privilégiées kernel.
- Utilisateur non-root `worker` dans le conteneur `api` : si le processus est compromis, l'attaquant n'a pas les droits root dans le conteneur.

**Profil seccomp (`seccomp-claim-api.json`) :**
Un profil seccomp a été développé et liste explicitement les syscalls autorisés pour le conteneur `api`. Ce profil est prêt à l'emploi mais désactivé par défaut dans le compose (commenté) car il nécessite des ajustements selon l'environnement d'exécution. Le fichier `syscalls.txt` documente la liste complète des syscalls identifiés comme nécessaires.

**Filtrage de l'accès aux rapports :**
La route `/rapports/{filename}` utilise une whitelist dynamique (`os.listdir("rapports/")`) pour éviter tout path traversal.

**LLM local :**
Le code source des packages analysés ne quitte jamais le périmètre de la machine hôte. Aucune donnée n'est envoyée vers un service cloud.

### 9.2 Points de vigilance identifiés (risques résiduels)

| Risque | Description | Mitigations possibles |
|---|---|---|
| **Extraction tar non durcie** | `tarfile.extractall()` sans filtre peut permettre du path traversal ou une tarbomb | Utiliser `tarfile.extract()` avec validation du chemin, ou `tarfile.extractall(filter='data')` (Python 3.12+) |
| **Secrets devpi en dur** | Mot de passe root devpi en clair dans `utils/devpi_upload.py` | Utiliser des variables d'environnement ou un gestionnaire de secrets (Vault, Docker secrets) |
| **Endpoints non authentifiés** | N'importe qui peut déclencher une analyse ou lire un rapport | Ajouter une authentification (API key, OAuth) |
| **Process sans supervision** | Les analyses LLM sont lancées en fire and forget — accumulation possible | Ajouter une queue (Celery, RQ) avec suivi des tâches |
| **Logger écrasant** | `metrics/logger.py` ouvre le fichier en mode `wt` — les logs précédents sont perdus | Utiliser `mode="a"` ou le module `logging` Python |
| **Dépendances non épinglées** | `requirements.txt` sans versions précises expose à des ruptures | Épingler toutes les versions |

---

## 10. Flux fonctionnels détaillés

### 10.1 Flux d'analyse d'un package

```
Utilisateur
    │
    │  GET /claim?requested_package=requests==2.31.0
    ▼
[claims_api : main.py]
    │
    ├─► download_requested_package("requests==2.31.0")
    │       │
    │       ├─► GET https://pypi.org/pypi/requests/json
    │       ├─► télécharge requests-2.31.0.tar.gz → sandbox/requests_2.31.0/
    │       └─► extrait l'archive
    │
    ├─► lance Process(llm.analyse, sandbox/requests_2.31.0/)
    │       │  [en arrière-plan]
    │       │
    │       ├─► pour chaque fichier .py dans le package :
    │       │       ├─► retrieve(query) via RAG (cosine similarity sur rag-cache.pkl)
    │       │       ├─► construit le prompt (prompt.txt + context RAG + code)
    │       │       └─► ask_ollama(code) → ollama:11434
    │       │
    │       ├─► écrit le rapport dans rapports/requests_2.31.0.txt
    │       ├─► déplace sandbox/requests_2.31.0/ → safe_depot/requests_2.31.0/
    │       └─► si pyproject.toml trouvé : devpi_upload()
    │               ├─► devpi use http://devpi:3141/root/secure
    │               ├─► devpi login root
    │               ├─► python -m build
    │               └─► devpi upload --from-dir dist
    │
    └─► retourne "Votre package est en cours d'analyse..."
```

### 10.2 Flux d'initialisation RAG

```
Admin
    │
    │  python3 scripts/generate_rag.py
    ▼
[generate_rag.py]
    ├─► lit utils/rag-facts.txt ligne par ligne
    ├─► pour chaque ligne : ollama.embed(model="llama3.1", input=ligne)
    ├─► construit VECTOR = [(chunk, embedding), ...]
    └─► sérialise dans rag-cache.pkl (pickle)
```

---

## 11. Tests

**Framework :** pytest avec `fastapi.testclient.TestClient`

**Fichier :** `test/test_main.py`

| Test | Route | Ce qui est vérifié |
|---|---|---|
| `test_index` | `GET /` | Status 200, content-type HTML |
| `test_claim_missing_package` | `GET /claim` (sans paramètre) | Status 422 (validation FastAPI) |
| `test_claim_fake_package` | `GET /claim?requested_package=randomfakepackage==0.0.1` | Réponse contient "Version not found" |
| `test_rapports` | `GET /rapports` | Status 200, les noms de fichiers mockés apparaissent dans la réponse HTML |

**Technique de mock :** `unittest.mock.patch` est utilisé pour simuler `os.listdir` dans le test `test_rapports`, afin de rendre le test indépendant du contenu réel du dossier `rapports/`.

**Lancement :**
```bash
pytest
# depuis le répertoire racine du projet
```

---

## 12. Dépendances et librairies

### 12.1 Dépendances Python (`requirements.txt`)

| Librairie | Rôle | Justification |
|---|---|---|
| `fastapi` | Framework API REST | Performant, basé sur les standards OpenAPI, validation automatique |
| `fastapi-cli` | Outil CLI FastAPI | Facilite le développement |
| `uvicorn` | Serveur ASGI | Serveur de production léger pour FastAPI |
| `requests` | Client HTTP | Téléchargement des packages depuis PyPI |
| `ollama` | Client Python pour Ollama | Interface avec le moteur LLM local |
| `pytest` | Framework de tests | Standard Python pour les tests unitaires |
| `httpx` | Client HTTP async | Requis par TestClient de FastAPI pour les tests |
| `build` | Outil de build Python | Construction des packages pour upload devpi |

### 12.2 Services tiers

| Service | Version | Usage |
|---|---|---|
| Docker | ≥ 20.10 | Conteneurisation de tous les services |
| Docker Compose | ≥ 2.0 | Orchestration multi-conteneurs |
| Ansible | ≥ 2.14 | Déploiement automatisé |
| devpi-server | 6.x | Registry PyPI privé |
| Ollama | latest | Moteur d'inférence LLM |
| llama3.1 | 8B | Modèle de langage pour l'analyse |

---

## 13. Dimensionnement et ressources

### 13.1 Ressources par service

| Service | CPU max | RAM max |
|---|---|---|
| `api` | 4 vCPU | 3803 Mo |
| `devpi` | 4 vCPU | 3803 Mo |
| `ollama` | 4 vCPU | 3803 Mo |

Ces valeurs sont fixées dans le compose statique. Le template Ansible calcule dynamiquement 25% des ressources de la machine cible par service.

### 13.2 Configuration recommandée de l'hôte

| Ressource | Minimum | Recommandé |
|---|---|---|
| CPU | 4 cœurs | 8 cœurs |
| RAM | 16 Go | 32 Go |
| Disque | 20 Go | 50 Go |
| OS | Linux (Ubuntu 22.04+) | Linux (Ubuntu 24.04) |

Le modèle llama3.1 8B nécessite environ 8-10 Go de RAM pour fonctionner en inférence CPU. Un GPU NVIDIA avec 8 Go de VRAM permettrait des analyses significativement plus rapides.

### 13.3 Espace disque estimé

| Donnée | Taille estimée |
|---|---|
| Modèle llama3.1 (Ollama) | ~5 Go |
| Image Docker `api` | ~800 Mo |
| Image Docker `devpi` | ~300 Mo |
| Image Docker `ollama` | ~1 Go |
| `rag-cache.pkl` | ~7.5 Mo |
| Packages analysés | Variable |

---

## 14. Limites connues et axes d'amélioration

### 14.1 Limites actuelles du MVP

- **Pas de scoring décisionnel** : le LLM retourne un entier 0-100 mais il n'y a pas de logique de blocage automatique basée sur ce score.
- **Pas d'authentification** : tous les endpoints sont publics.
- **Logger non fonctionnel** : `mode="wt"` écrase les logs à chaque écriture au lieu de les accumuler.
- **Pas de persistance des rapports** : `rapports/` et `safe_depot/` ne sont pas montés en volume Docker — les données sont perdues à la recréation du conteneur.
- **Secrets en dur** : le mot de passe devpi est dans le code source.
- **Concurrence non gérée** : analyses simultanées non limitées.

### 14.2 Évolutions envisagées

- Ajout d'une API key pour sécuriser les endpoints.
- Scoring automatique avec seuil de décision allow/deny configurable.
- File d'attente Celery pour la gestion de la concurrence.
- Stack de monitoring (Prometheus + Grafana).
- Pipeline CI/CD pour les tests automatisés.
- Durcissement sandbox (gVisor) pour l'analyse de code non fiable.
- Activation du profil seccomp en production.
- Volumes Docker pour la persistance des rapports et du safe_depot.

---

## 15. Glossaire

| Terme | Définition |
|---|---|
| **DAT** | Dossier d'Architecture Technique |
| **FastAPI** | Framework Python pour la création d'APIs REST |
| **LLM** | Large Language Model — modèle de langage de grande taille |
| **RAG** | Retrieval-Augmented Generation — enrichissement du prompt par recherche dans une base de connaissances |
| **devpi** | Serveur PyPI privé permettant de créer un registry de packages Python interne |
| **Ollama** | Outil d'inférence locale de modèles LLM open source |
| **llama3.1** | Modèle de langage open source développé par Meta, 8 milliards de paramètres |
| **sdist** | Source distribution — archive du code source d'un package Python (`.tar.gz`) |
| **seccomp** | Secure Computing Mode — mécanisme Linux de restriction des syscalls accessibles à un processus |
| **cap_drop** | Directive Docker permettant de supprimer des capabilities Linux d'un conteneur |
| **Ansible** | Outil d'automatisation agentless pour le déploiement et la configuration de systèmes |
| **Docker Compose** | Outil d'orchestration de conteneurs multi-services |
| **PyPI** | Python Package Index — registry public des packages Python |
| **supply chain** | Chaîne d'approvisionnement logicielle — ensemble des dépendances tierces utilisées dans un projet |
| **embedding** | Représentation vectorielle d'un texte dans un espace de haute dimension |
| **cosine similarity** | Mesure de similarité entre deux vecteurs, utilisée pour le retrieval RAG |
| **pickle** | Format de sérialisation Python utilisé pour persister le cache vectoriel du RAG |
