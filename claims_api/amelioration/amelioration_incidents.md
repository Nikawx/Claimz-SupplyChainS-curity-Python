# Gestion d'incidents — ClaimZ

## Quels outils pour gérer les incidents ?

ClaimZ est un outil interne à destination d'équipes cyber et DevSecOps. Sa nature hybride (mi-outil de dev, mi-service interne) oriente vers une gestion d'incidents légère : les Issues GitLab pour les bugs et évolutions, et quelque chose de simple pour les incidents opérationnels.

---

## 1. Types d'incidents possibles

Avant de choisir les outils, voici les situations qu'on aurait à gérer :

- **Incident applicatif** : l'API retourne des erreurs 500, les rapports sont vides
- **Incident LLM** : Ollama ne répond plus, le modèle n'est pas chargé
- **Incident infrastructure** : un conteneur crash en boucle, le disque est plein
- **Incident sécurité** : rapport avec faux positif grave, analyse déclenchée de façon abusive
- **Bug / régression** : un commit casse une route de l'API, les tests échouent en CI

---

## 2. GitLab Issues — pour les bugs et évolutions

Pour tout ce qui touche au code (bugs, régressions, nouvelles features), les Issues GitLab sont l'outil naturel puisque le projet est déjà hébergé là-bas.

On utiliserait quelques labels simples :

- `bug` pour les régressions identifiées via les tests ou les rapports
- `incident` pour les problèmes opérationnels remontés en production
- `enhancement` pour les évolutions
- Un milestone par sprint pour suivre l'avancement

L'avantage c'est que tout est au même endroit que le code, et les issues peuvent être liées à des commits ou des merge requests.

---

## 3. Remontée utilisateur

Les utilisateurs (analystes cyber, ingénieurs DevSecOps) ont besoin d'un moyen de signaler des problèmes rapidement.

On partirait sur :

- Un channel `#claimz-incidents` dans Slack ou Teams pour les remontées rapides
- Un lien dans la page `/rapports` vers GitLab Issues pour les signalements formels

Ce qu'on n'a pas implémenté mais qui serait pertinent : un endpoint `/feedback` dans l'API qui permettrait de signaler un faux positif directement depuis l'interface, en créant automatiquement une issue GitLab via l'API GitLab.

---

## 4. Incidents opérationnels

Pour les incidents d'infrastructure, on n'introduirait pas un outil de ticketing supplémentaire dans la stack. Un projet GitLab dédié `claimz-ops` avec des issues labellisées par criticité (`P1`, `P2`, `P3`) suffirait pour tracer les interventions.

Si l'équipe grossit ou que ClaimZ devient un service partagé, GLPI (open source, déployable en Docker) ou Jira Service Management seraient des alternatives plus structurées — avec gestion des SLA, escalade, et base de connaissance.

---

## 5. Procédure de gestion d'incident

```
1. Détection
   └── Alerte Prometheus/Alertmanager  OU  signalement sur #claimz-incidents

2. Qualification
   └── Criticité :
       - P1 : service totalement indisponible
       - P2 : service dégradé (analyses en erreur, API accessible)
       - P3 : anomalie mineure (log suspect, rapport incomplet isolé)

3. Création de l'issue
   └── GitLab Issue : titre, criticité, description, logs attachés

4. Investigation & résolution
   └── Logs dans metrics/logs.txt
       docker logs claims_api / ollama / devpi
       Rollback si nécessaire : git revert + docker compose up --build

5. Post-mortem (P1 uniquement)
   └── Document court : timeline, cause racine, actions correctives
       → Archivé dans le GitLab Wiki du projet
```
