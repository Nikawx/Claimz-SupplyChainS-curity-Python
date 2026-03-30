# Redondance — ClaimZ

## Qu'est-ce qu'on aurait redondé ?

Dans l'état actuel du MVP, chaque composant est un point de défaillance unique (SPOF). Voici ce qu'on aurait mis en place pour améliorer la disponibilité.

---

## 1. Redondance de l'API FastAPI

Un seul conteneur `claims_api` tourne sur le port 8000. Si ce conteneur crash ou si la machine est surchargée, le service est mort.

La solution serait de déployer 3 instances derrière un reverse proxy Nginx (ou Traefik) en round-robin :

```
Utilisateur
    │
    ▼
[ Nginx / Traefik ] ── port 80/443
    ├──► claims_api_1 :8001
    ├──► claims_api_2 :8002
    └──► claims_api_3 :8003
```

Nginx ferait un health check HTTP sur `/` et redirigerait automatiquement le trafic si une instance ne répond plus. En environnement cloud ou avec Docker Swarm, la directive `replicas: 3` dans le compose gère ça nativement.

Ce que ça apporte : tolérance à la panne d'une ou deux instances, et répartition de charge en cas d'analyses simultanées.

---

## 2. Redondance du registry devpi

Un seul conteneur `devpi` stocke tous les packages approuvés. Une corruption ou une perte du volume `devpi-data` = perte de tout l'historique.

devpi supporte nativement la réplication. On configurerait un nœud master et un slave en lecture seule :

```
devpi-master :3141  ──► réplication continue ──►  devpi-slave :3142
```

Si le master tombe, on peut promouvoir le slave manuellement (ou automatiquement avec un script de surveillance). Pour aller plus loin, on monterait le volume `devpi-data` sur un stockage réseau partagé (NFS ou Ceph) accessible depuis les deux nœuds.

---

## 3. Redondance d'Ollama (LLM)

Un seul conteneur Ollama gère toutes les inférences. C'est la tâche la plus coûteuse en ressources — si Ollama est saturé ou crash, aucune analyse ne peut aboutir.

On déploierait 2 ou 3 instances Ollama, et l'API choisirait dynamiquement l'instance disponible :

```
claims_api
    ├──► ollama_1 :11434  (GPU #1 ou CPU node 1)
    ├──► ollama_2 :11435  (GPU #2 ou CPU node 2)
    └──► ollama_3 :11436  (CPU node 3, fallback)
```

Le code dans `utils/llm.py` lirait une liste d'endpoints Ollama depuis une variable d'environnement et distribuerait les requêtes. Ce que ça permet : analyses parallèles sans saturation, et tolérance à la panne d'une instance.

---

## 4. Redondance de l'hôte (infrastructure)

Tous les conteneurs tournent sur une seule machine. Une panne matérielle et tout est indisponible.

Avec Docker Swarm, on formerait un cluster de 3 nœuds (1 manager + 2 workers). Le `docker-compose.yml` serait converti en stack Swarm avec des contraintes de placement pour éviter que tous les replicas d'un service se retrouvent sur le même nœud :

```
Node 1 (manager)  ──  claims_api replica 1 + devpi master
Node 2 (worker)   ──  claims_api replica 2 + ollama instance 1
Node 3 (worker)   ──  claims_api replica 3 + ollama instance 2
```

Ça permettrait de survivre à la panne d'un nœud complet, et de faire des mises à jour sans interruption de service (rolling updates). C'est la solution la plus lourde à mettre en place, donc priorité basse pour un MVP.
