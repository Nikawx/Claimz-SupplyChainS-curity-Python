# Procédure de restauration — ClaimZ

## Prérequis

- Accès SSH à la machine hôte Docker
- Une archive de backup valide dans `/opt/claimz-backups/`
- Le projet ClaimZ cloné dans `/opt/claimz`

---

## Étape 0 — Identifier la backup à restaurer

```bash
# Lister les backups disponibles
ls -lh /opt/claimz-backups/

# Exemple de sortie :
# drwxr-xr-x  20260224_030001/
# drwxr-xr-x  20260225_030001/
```

```bash
# Choisir la backup à restaurer (remplacer par la date souhaitée)
RESTORE_DATE="20260225_030001"
BACKUP_DIR="/opt/claimz-backups/$RESTORE_DATE"

echo "Restauration depuis : $BACKUP_DIR"
ls -lh "$BACKUP_DIR/"
```

---

## Étape 1 — Arrêter les services

```bash
cd /opt/claimz
docker compose down
echo "✅ Services arrêtés"
```

---

## Étape 2 — Restaurer les données devpi

```bash
# Sauvegarder l'état actuel de devpi-data (sécurité)
mv /opt/claimz/devpi-data /opt/claimz/devpi-data.old 2>/dev/null || true

# Extraire l'archive devpi
tar -xzf "$BACKUP_DIR/devpi-data_$RESTORE_DATE.tar.gz" -C /opt/claimz/

echo "✅ devpi-data restauré"
ls -lh /opt/claimz/devpi-data/
```

---

## Étape 3 — Redémarrer les services

```bash
cd /opt/claimz
docker compose up -d
echo "Services redémarrés, attente que devpi soit prêt..."
sleep 10
```

---

## Étape 4 — Restaurer les rapports et le safe depot

On injecte les données dans le conteneur `claims_api` via `docker cp`.

```bash
# Extraire l'archive app data dans un dossier temporaire
TEMP_DIR=$(mktemp -d)
tar -xzf "$BACKUP_DIR/claimz-app-data_$RESTORE_DATE.tar.gz" -C "$TEMP_DIR"

# Injecter dans le conteneur
docker cp "$TEMP_DIR/rapports/." claims_api:/home/worker/rapports/
docker cp "$TEMP_DIR/safe_depot/." claims_api:/home/worker/safe_depot/

# Nettoyer
rm -rf "$TEMP_DIR"

echo "✅ Rapports et safe_depot restaurés"
```

---

## Étape 5 — Vérifier la restauration

```bash
echo "=== Vérification devpi ==="
curl -s -o /dev/null -w "%{http_code}" http://localhost:3141
echo " (attendu: 200)"

echo ""
echo "=== Vérification API ==="
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000
echo " (attendu: 200)"

echo ""
echo "=== Vérification rapports restaurés ==="
docker exec claims_api ls /home/worker/rapports/ | head -10

echo ""
echo "=== Vérification packages devpi ==="
curl -s http://localhost:3141/root/secure/ | grep -o 'href="[^"]*"' | head -5
```

---

## Étape 6 — Nettoyer l'ancien devpi-data (optionnel)

Une fois la restauration confirmée :

```bash
rm -rf /opt/claimz/devpi-data.old
echo "✅ Ancien devpi-data supprimé"
```

---

## En cas d'échec

Si la restauration échoue ou que le service ne répond pas correctement :

```bash
# Revenir à l'état précédent
docker compose down
mv /opt/claimz/devpi-data.old /opt/claimz/devpi-data
docker compose up -d
echo "Rollback effectué"
```
