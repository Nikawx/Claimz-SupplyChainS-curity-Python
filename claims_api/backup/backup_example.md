# Exemple de suivi — Backup puis restauration

Cet exemple illustre un cycle complet : exécution d'une sauvegarde un lundi soir, puis restauration le lendemain après un incident (suppression accidentelle du volume devpi-data).

---

## Contexte

- **Machine hôte :** Ubuntu 24.04, `/opt/claimz`
- **Date de la backup :** lundi 24 février 2026 à 03:00
- **Incident :** le mardi 25 février, un `docker compose down -v` accidentel supprime le volume devpi-data
- **Restauration :** mardi 25 février à 09:15

---

## 1. Exécution de la backup (lundi 24/02 à 03:00)

Le cron déclenche automatiquement le script `/opt/claimz-backups/backup.sh`.

**Sortie dans `/var/log/claimz-backup.log` :**

```
[2026-02-24 03:00:01] Début backup ClaimZ → /opt/claimz-backups/20260224_030001
[2026-02-24 03:00:02] devpi OK
[2026-02-24 03:00:04] app data OK
[2026-02-24 03:00:04] ✅ Backup terminée : /opt/claimz-backups/20260224_030001
```

**Vérification manuelle du contenu de la backup :**

```bash
$ ls -lh /opt/claimz-backups/20260224_030001/

-rw-r--r-- 1 root root  42M févr. 24 03:00 devpi-data_20260224_030001.tar.gz
-rw-r--r-- 1 root root 128K févr. 24 03:00 claimz-app-data_20260224_030001.tar.gz
```

```bash
$ tar -tzf /opt/claimz-backups/20260224_030001/devpi-data_20260224_030001.tar.gz | head -5

devpi-data/
devpi-data/.data/
devpi-data/.data/root/
devpi-data/.data/root/secure/
devpi-data/.data/root/secure/+files/
```

```bash
$ tar -tzf /opt/claimz-backups/20260224_030001/claimz-app-data_20260224_030001.tar.gz | head -5

rapports/
rapports/requests_2.31.0.txt
rapports/numpy_1.26.0.txt
safe_depot/
safe_depot/requests_2.31.0/
```

✅ Backup valide, 2 packages analysés (requests, numpy) présents.

---

## 2. L'incident (mardi 25/02 à 09:10)

Un membre de l'équipe exécute par erreur :

```bash
$ docker compose down -v
# Le flag -v supprime les volumes Docker, dont devpi-data
```

**Constat :**

```bash
$ curl http://localhost:3141
curl: (7) Failed to connect to localhost port 3141

$ ls /opt/claimz/devpi-data/
ls: cannot access '/opt/claimz/devpi-data/': No such file or directory
```

Le registry devpi est perdu. Les packages approuvés ne sont plus disponibles.

---

## 3. Restauration (mardi 25/02 à 09:15)

### Identifier la backup disponible

```bash
$ ls /opt/claimz-backups/
20260224_030001/
```

```bash
$ RESTORE_DATE="20260224_030001"
$ BACKUP_DIR="/opt/claimz-backups/$RESTORE_DATE"
$ echo "Restauration depuis : $BACKUP_DIR"
Restauration depuis : /opt/claimz-backups/20260224_030001
```

### Arrêter les services

```bash
$ cd /opt/claimz && docker compose down
[+] Running 3/3
 ✔ Container claims_api  Removed
 ✔ Container devpi        Removed
 ✔ Container ollama       Removed
```

### Restaurer devpi-data

```bash
$ tar -xzf "$BACKUP_DIR/devpi-data_$RESTORE_DATE.tar.gz" -C /opt/claimz/
$ ls /opt/claimz/devpi-data/
.data/
✅ devpi-data restauré
```

### Redémarrer les services

```bash
$ docker compose up -d
[+] Running 3/3
 ✔ Container devpi        Started
 ✔ Container ollama       Started
 ✔ Container claims_api   Started

Services redémarrés, attente que devpi soit prêt...
```

### Restaurer les rapports

```bash
$ TEMP_DIR=$(mktemp -d)
$ tar -xzf "$BACKUP_DIR/claimz-app-data_$RESTORE_DATE.tar.gz" -C "$TEMP_DIR"
$ docker cp "$TEMP_DIR/rapports/." claims_api:/home/worker/rapports/
$ docker cp "$TEMP_DIR/safe_depot/." claims_api:/home/worker/safe_depot/
$ rm -rf "$TEMP_DIR"
✅ Rapports et safe_depot restaurés
```

---

## 4. Vérification post-restauration

```bash
$ curl -s -o /dev/null -w "%{http_code}" http://localhost:3141
200 ✅

$ curl -s -o /dev/null -w "%{http_code}" http://localhost:8000
200 ✅

$ docker exec claims_api ls /home/worker/rapports/
requests_2.31.0.txt
numpy_1.26.0.txt
✅ 2 rapports restaurés

$ curl -s http://localhost:8000/rapports
<body>
<a href='/rapports/requests_2.31.0.txt'>requests_2.31.0.txt</a><br>
<a href='/rapports/numpy_1.26.0.txt'>numpy_1.26.0.txt</a><br>
</body>
✅ API fonctionnelle
```

---

## Bilan

| Étape | Durée |
|---|---|
| Identification de la backup | 1 min |
| Arrêt des services | 30 sec |
| Restauration devpi-data | 1 min |
| Redémarrage des services | 30 sec |
| Restauration rapports | 1 min |
| Vérification | 2 min |
| **Total** | **~6 min** |

**Perte de données :** les analyses effectuées entre la backup (03:00) et l'incident (09:10) sont perdues (environ 6 heures de données). Avec une rétention plus courte (backup toutes les heures), cette fenêtre serait réduite.
