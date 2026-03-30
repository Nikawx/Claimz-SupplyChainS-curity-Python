# Procédure de sauvegarde — ClaimZ

## Prérequis

- Accès SSH à la machine hôte Docker
- Les conteneurs ClaimZ tournent (`docker compose ps` retourne les 3 services `running`)
- Espace disque suffisant sur l'hôte (prévoir ~2× la taille des données à sauvegarder)

---

## Ce qui est sauvegardé

| Donnée | Source |
|---|---|
| Registry devpi (packages approuvés) | `./devpi-data/` sur l'hôte |
| Rapports d'analyse LLM | `rapports/` dans le conteneur `claims_api` |
| Safe depot | `safe_depot/` dans le conteneur `claims_api` |

---

## Étape 0 — Préparer le répertoire de backup

```bash
# Créer le répertoire de stockage des backups (une seule fois)
mkdir -p /opt/claimz-backups

# Définir la date du jour pour horodater les archives
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/claimz-backups/$DATE"
mkdir -p "$BACKUP_DIR"

echo "Backup dans : $BACKUP_DIR"
```

---

## Étape 1 — Sauvegarder devpi

Le volume `devpi-data` est un bind mount sur l'hôte. On le sauvegarde directement.

```bash
# Arrêter devpi proprement avant la copie (évite la corruption)
docker stop devpi

# Créer l'archive compressée
tar -czf "$BACKUP_DIR/devpi-data_$DATE.tar.gz" -C /opt/claimz devpi-data/

# Vérifier l'archive
tar -tzf "$BACKUP_DIR/devpi-data_$DATE.tar.gz" | head -5

# Redémarrer devpi
docker start devpi

echo "✅ Backup devpi terminé : $BACKUP_DIR/devpi-data_$DATE.tar.gz"
```

> **Pourquoi arrêter devpi ?** Une copie à chaud d'une base de données active peut produire une archive corrompue. Le temps d'arrêt est de quelques secondes.

---

## Étape 2 — Sauvegarder les rapports et le safe depot

Ces données sont dans le conteneur `claims_api`. On utilise `docker cp` pour les extraire.

```bash
# Extraire les rapports depuis le conteneur
docker cp claims_api:/home/worker/rapports "$BACKUP_DIR/rapports"

# Extraire le safe depot
docker cp claims_api:/home/worker/safe_depot "$BACKUP_DIR/safe_depot"

# Compresser les deux en une seule archive
tar -czf "$BACKUP_DIR/claimz-app-data_$DATE.tar.gz" \
    -C "$BACKUP_DIR" rapports/ safe_depot/

# Nettoyer les dossiers intermédiaires
rm -rf "$BACKUP_DIR/rapports" "$BACKUP_DIR/safe_depot"

echo "✅ Backup app data terminé : $BACKUP_DIR/claimz-app-data_$DATE.tar.gz"
```

---

## Étape 3 — Vérifier la sauvegarde

```bash
echo "=== Contenu de la backup ==="
ls -lh "$BACKUP_DIR/"

echo ""
echo "=== Taille totale ==="
du -sh "$BACKUP_DIR/"

echo ""
echo "=== Vérification intégrité des archives ==="
tar -tzf "$BACKUP_DIR/devpi-data_$DATE.tar.gz" > /dev/null && echo "devpi-data : OK" || echo "devpi-data : ERREUR"
tar -tzf "$BACKUP_DIR/claimz-app-data_$DATE.tar.gz" > /dev/null && echo "app-data : OK" || echo "app-data : ERREUR"
```

---

## Étape 4 — Nettoyage des anciennes backups (rétention 7 jours)

```bash
find /opt/claimz-backups -maxdepth 1 -type d -mtime +7 -exec rm -rf {} \;
echo "✅ Anciennes backups (> 7 jours) supprimées"
```

---

## Automatisation — script complet

Sauvegarder ce script sous `/opt/claimz-backups/backup.sh` et le rendre exécutable :

```bash
#!/bin/bash
set -e

DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/claimz-backups/$DATE"
CLAIMZ_DIR="/opt/claimz"

mkdir -p "$BACKUP_DIR"
echo "[$(date)] Début backup ClaimZ → $BACKUP_DIR"

# devpi
docker stop devpi
tar -czf "$BACKUP_DIR/devpi-data_$DATE.tar.gz" -C "$CLAIMZ_DIR" devpi-data/
docker start devpi
echo "[$(date)] devpi OK"

# app data
docker cp claims_api:/home/worker/rapports "$BACKUP_DIR/rapports" 2>/dev/null || echo "Pas de rapports"
docker cp claims_api:/home/worker/safe_depot "$BACKUP_DIR/safe_depot" 2>/dev/null || echo "Pas de safe_depot"
tar -czf "$BACKUP_DIR/claimz-app-data_$DATE.tar.gz" -C "$BACKUP_DIR" rapports/ safe_depot/ 2>/dev/null || true
rm -rf "$BACKUP_DIR/rapports" "$BACKUP_DIR/safe_depot"
echo "[$(date)] app data OK"

# Rétention 7 jours
find /opt/claimz-backups -maxdepth 1 -type d -mtime +7 -exec rm -rf {} \;

echo "[$(date)] ✅ Backup terminée : $BACKUP_DIR"
```

```bash
chmod +x /opt/claimz-backups/backup.sh
```

**Planification avec cron (tous les jours à 3h du matin) :**

```bash
crontab -e
# Ajouter la ligne :
0 3 * * * /opt/claimz-backups/backup.sh >> /var/log/claimz-backup.log 2>&1
```
