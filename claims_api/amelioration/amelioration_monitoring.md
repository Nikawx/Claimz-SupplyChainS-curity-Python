# Monitoring — ClaimZ

## Quels indicateurs surveiller pour ClaimZ ?

ClaimZ repose sur 3 services conteneurisés qui doivent tous fonctionner correctement pour qu'une analyse aboutisse. Le monitoring doit couvrir la santé des machines, des services, et du pipeline applicatif lui-même.

---

## 1. Monitoring système (hôte et conteneurs)

### Hôte Docker

Pour la machine hôte, on surveille les métriques classiques avec Prometheus + node_exporter :

- CPU > 85% pendant 5 min
- RAM > 90%
- Disque > 80% (ou moins de 5 Go libres)
- Load average > nombre de cœurs × 1.5
- Trafic réseau anormal (pic > 3× la baseline)

### Conteneurs

Pour chaque conteneur, via cAdvisor et les Docker health checks :

**claims_api** — alerte si le statut passe à autre chose que `running`, si le CPU dépasse 80% de la limite (4 vCPU), ou si la RAM approche des 3500 Mo (limite : 3803 Mo).

**devpi** — mêmes seuils, plus une surveillance de l'espace du volume `devpi-data` (alerte si > 80% rempli).

**ollama** — en plus du CPU/RAM, on vérifie que le modèle `llama3.1` est bien chargé au démarrage. Un script de health check custom suffit pour ça.

---

## 2. Monitoring applicatif

### Disponibilité des endpoints

On vérifie périodiquement que les routes principales répondent bien :

- `GET http://localhost:8000/` — toutes les minutes
- `GET http://localhost:8000/rapports` — toutes les minutes
- `GET http://localhost:3141` — toutes les 5 minutes

Ça peut se faire avec Blackbox Exporter (Prometheus) ou juste avec des scripts `curl` dans un cron si on veut rester simple.

### Santé du pipeline d'analyse

Ce qui nous intéresse surtout c'est que les analyses produisent bien des résultats corrects :

- Nombre de rapports générés dans les 24 dernières heures (0 = problème)
- Délai moyen entre le lancement d'une analyse et l'apparition du rapport (alerte si > 30 min)
- Présence de `[ERROR]` dans les fichiers de rapport (alerte si > 20% des rapports)
- Taille des rapports — un rapport < 100 octets est probablement vide

### Registry devpi

On vérifie que l'index `root/secure` est accessible et que le nombre de packages ne diminue pas de façon inattendue.

---

## 3. Métrologie réseau

Quelques indicateurs réseau à suivre :

- Bande passante sortante vers PyPI (`files.pythonhosted.org`) — Prometheus node_exporter
- Trafic interne Docker entre `api` et `ollama`, et entre `api` et `devpi` — cAdvisor
- Latence réseau inter-conteneurs (temps de réponse ollama depuis l'api) — métriques applicatives

---

## 4. Profiling applicatif

ClaimZ fait des opérations coûteuses (inférence LLM, cosine similarity sur 50+ vecteurs). Ça vaut le coup de mesurer :

- Temps d'exécution de `retrieve()` — le retrieval RAG — avec `cProfile` ou `time.perf_counter()`
- Durée d'une inférence LLM par fichier Python via `ask_ollama()`
- Mémoire occupée par `llm_rag.VECTOR` avec `tracemalloc`
- Nombre de fichiers `.py` analysés par package (indicateur de charge)

---

## 5. Logs

Le logger actuel (`metrics/logger.py`) écrase le fichier à chaque écriture, ce qui est problématique. Ce qu'on changerait :

- Passer en `mode="a"` pour conserver l'historique
- Ajouter des timestamps sur chaque entrée
- Introduire des niveaux de log (INFO / WARNING / ERROR)
- Centraliser les logs vers une stack Loki + Grafana (plus léger qu'ELK pour ce cas d'usage)

---

## 6. Stack recommandée

La stack la plus adaptée pour un projet Docker est **Prometheus + Grafana + cAdvisor** :

- **Prometheus** collecte les métriques (node_exporter pour le système, cAdvisor pour les conteneurs, Blackbox Exporter pour les HTTP checks)
- **Grafana** pour les dashboards
- **cAdvisor** pour les métriques détaillées par conteneur
- **Alertmanager** pour envoyer des alertes par email ou Slack

Tout ça s'intègre dans le `docker-compose.yml` existant en ajoutant 4 services :

```
prometheus   :9090
grafana      :3000
cadvisor     :8080
alertmanager :9093
```

Pour un monitoring de disponibilité simple uniquement, **Uptime Kuma** est une alternative très légère déployable en un seul conteneur.
