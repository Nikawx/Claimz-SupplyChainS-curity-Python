ClaimZ vous permez d'analyser et de sécuriser votre supply chains en analysant les dépendances avant même qu'elle n'entre dans votre SI.

Si il faut générer rag-cache.pkl
```
python3 scripts/generate_rag.py
```

```
docker compose up --build -d
```

```
ansible-playbook -i hosts deploy.yml
```

```
devpi use http://localhost:3141
devpi login root --password=''
devpi user -m root password=acoolpasswordtochange
devpi login root --password=acoolpasswordtochange
devpi index -c root/secure bases=root/pypi
```

Lancer les tests :
```
pytest
```
*depuis le repertoire racine du projet
