# Cahier des charges - ClaimZ (MVP)

## 1) Contexte et intention
Objectif: agir comme "pare-feu" de supply-chain Python: on demande une dependance (package PyPI), elle est recuperee, analysee (SAST assiste par LLM), puis promue dans un depot prive si conforme, avec un rapport consultable.

Public cible: equipes cyber / devsecops qui veulent un flux simple de pre-qualification des dependances avant integration dans le SI (CI/CD, images, environnements dev).

## 2) Perimetre
Inclus (code existant):
- API HTTP (FastAPI) pour declencher une analyse de package et exposer les rapports.
- Telechargement d'un package Python depuis PyPI (sdist) dans une zone sandbox.
- Analyse des fichiers `.py` avec un LLM local (Ollama) + RAG (base de "facts").
- Generation et publication de rapports texte.
- Quarantaine/promotion: deplacement du package analyse dans un depot local `safe_depot/`.
- Publication du package (build + upload) dans un devpi (depot PyPI prive) si `pyproject.toml` est detecte.
- UI minimale: page statique + lien vers la liste de rapports.

Hors scope (MVP / non implemente ou partiel):
- Politique de decision (allow/deny) automatique: pas de scoring, pas de blocage explicite; l'upload devpi depend de la presence de `pyproject.toml`.
- AuthN/AuthZ, multi-tenant, gestion de roles.
- Execution securisee de l'analyse (sandbox "forte"): pas d'isolation type gVisor/Firecracker, pas d'analyse dynamique.
- Observabilite: logs/metrics structures, historique des analyses.
- Gestion de la concurrence, file d'attente, retries, annulation.

## 3) Parties prenantes et usages
- Analyste cyber: declenche l'analyse d'un package, lit le rapport, decide de l'autoriser.
- Dev/Build engineer: consomme le depot devpi "secure" comme miroir/registry interne.
- Operateur infra: deploie l'API + devpi (docker compose / ansible).

## 4) Besoins operationnels (collecte et reformulation)
Besoin 1 - Intake controle:
- Pouvoir soumettre un nom de package (optionnellement une version) de maniere simple (HTTP).
- Recuperer la source (sdist) depuis PyPI pour analyse (pas de wheel uniquement).

Besoin 2 - Analyse securite exploitable:
- Produire un rapport lisible par un tech (texte) par package.
- S'appuyer sur un LLM local (pas d'envoi de code a un SaaS) et renforcer le prompt via RAG.

Besoin 3 - Promotion interne:
- Conserver une copie locale du package analyse (tracabilite / reproductibilite minimale).
- Publier le package dans un depot prive (devpi) pour consommation interne.

Besoin 4 - Consultation:
- Lister les rapports disponibles.
- Acceder a un rapport specifique.

## 5) Exigences fonctionnelles (MVP)
### 5.1 API et parcours utilisateur
F1 - Page d'accueil:
- Route: `GET /`
- Resultat: renvoie `static/index.html`.

F2 - Lister les rapports:
- Route: `GET /rapports`
- Resultat: renvoie une page HTML avec la liste des fichiers presents dans `rapports/`.

F3 - Lire un rapport:
- Route: `GET /rapports/{filename}`
- Regles: acces uniquement si `filename` est dans la whitelist `os.listdir("rapports/")`.
- Resultat: renvoie le contenu du fichier (texte brut).

F4 - Declencher une analyse:
- Route: `GET /claim?requested_package=<name>[==<version>]`
- Etapes:
  - Recupere les metadonnees du package via l'API JSON PyPI.
  - Determine la version (celle demandee, sinon "latest").
  - Telecharge le `sdist` (tar.gz) dans `sandbox/<name>_<version>/`.
  - Extract du tar.gz dans la meme zone.
  - Lance l'analyse dans un process dedie (asynchrone "fire and forget").
  - Deplace ensuite le contenu dans `safe_depot/<name>_<version>/`.
  - Si un sous-dossier contient `pyproject.toml`, build (`python -m build`) et upload dans devpi.
- Resultat: message texte confirmant que l'analyse est en cours.

### 5.2 Analyse LLM / RAG
F5 - RAG:
- Base de faits: `utils/rag-facts.txt`.
- Cache vecteur: `rag-cache.pkl` (genere via `scripts/generate_rag.py`).
- Retrieval: top chunks par similarite cosinus, ajoutes au prompt.

F6 - LLM local (Ollama):
- Invocation: `ollama run llama3.1` via subprocess.
- Prompt: `utils/prompt.txt` + `{{context}}` (RAG) + `{{code}}` (fichier python).

## 6) Exigences techniques et contraintes (alignement)
### 6.1 Stack et deploiement
- Services:
  - `api`: FastAPI + Uvicorn (port 8000).
  - `devpi`: devpi-server/web (port 3141) pour registry prive.
- Conteneurisation: Docker (compose).
- Deploiement: playbook Ansible `deploy.yml` (generer un compose depuis template puis `docker compose up`).

### 6.2 Contraintes d'execution
- Reseau sortant requis depuis l'API pour joindre PyPI (telechargement sdist).
- RAG: generation/chargement de `rag-cache.pkl` (cout CPU/temps au premier run).
- LLM: Ollama doit etre present et fonctionnel dans l'environnement qui execute l'analyse.
- Ressources: l'analyse LLM est couteuse; le compose fixe des limites CPU/RAM.
- Etat actuel: dans `utils/llm.py`, l'appel LLM est desactive (variable `rapport = ""`) pour test; en l'etat, les rapports ne contiennent pas de contenu d'analyse.

### 6.3 Stockage / artefacts
- `sandbox/`: zone de travail pour telechargement/extraction.
- `safe_depot/`: zone de conservation apres analyse.
- `rapports/`: rapports texte consultables via l'API.
- `devpi-data/`: persistence devpi (a valider selon configuration runtime).

## 7) Securite (attendus et points de vigilance)
Attendus (MVP):
- Reduction du privilege des conteneurs: `cap_drop: [ALL]` dans compose.
- Option seccomp disponible (`seccomp-claim-api.json`) mais desactivee par defaut dans compose.

Points de vigilance (risques techniques identifies dans le code):
- Extraction tar non durcie: `tarfile.extractall()` peut permettre path traversal / tarbomb si archive malveillante.
- Telechargement/traitement de code non fiable: le pipeline manipule du code tiers; l'isolation doit etre plus stricte si usage en prod.
- Secrets devpi en dur (`utils/devpi_upload.py`): mot de passe root en clair et identique a la doc.
- Auth absente: endpoints non proteges; risques d'abus (DoS via analyses, enumeration rapports).
- Process management: analyse en process detache sans suivi; risque d'accumulation.
- Logs: `metrics/logger.py` ecrase `metrics/logs.txt` (pas d'append) et pas de correlation par analyse.
- Devpi/compose: l'initialisation auto (`init-devpi.sh`) et la persistence (`devpi-data/`) sont a valider selon l'entrypoint/volumes utilises.

## 8) Risques et opportunites (C24.1)
Risques principaux:
- Faux positifs/faux negatifs LLM (hallucination) => mauvaises decisions de promotion.
- Surface d'attaque via archives PyPI (tar traversal, consommation disque/CPU).
- Disponibilite: pas de queue; sous charge, l'API peut declencher trop de process.
- Confiance: rapports non normalises, pas de score, pas de politique explicite.

Opportunites:
- LLM local + RAG: meilleure pertinence sans fuite de code a l'exterieur.
- Devpi "secure": integration facile cote dev (pip index interne) une fois le flux stabilise.
- Durcissement container: seccomp profile deja present, cap_drop deja en place.

## 9) Choix techniques et justifications (C24.2)
- FastAPI: API simple, rapide a iterer, testable via TestClient.
- Devpi: registry PyPI prive "light" pour usage interne, compatible `pip`.
- Ollama: execution locale d'un modele LLM (contraintes de confidentialite).
- RAG (cache pickle): evite de recalculer les embeddings a chaque run; latence reduite.
- Async par process: evite de bloquer la requete HTTP pendant l'analyse.
- Docker compose + Ansible: demarrage reproductible en local et deploy automatisable.

## 10) Criteres d'acceptation (verifiables)
- `GET /` renvoie la page statique.
- `GET /rapports` liste les rapports existants.
- `GET /rapports/{filename}` renvoie le contenu si le fichier existe dans `rapports/`, sinon refuse.
- `GET /claim?requested_package=...` telecharge un sdist PyPI, lance une analyse en arriere-plan, cree un rapport et deplace le package dans `safe_depot/`.
- Si `pyproject.toml` est present dans le package, un build est produit et le package est uploade sur devpi (index `root/secure`).

## 11) Annexes (artefacts projet)
- API: `main.py`
- Telechargement PyPI: `utils/download_requested_package.py`
- Analyse / LLM: `utils/llm.py`, `utils/llm_rag.py`, `utils/prompt.txt`
- Publication devpi: `utils/devpi_upload.py`
- RAG init: `scripts/generate_rag.py`
- Tests: `test/test_main.py`
- Durcissement: `seccomp-claim-api.json`, `syscalls.txt`
