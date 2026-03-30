### main.py

Fichier contenant les routes de l'API
```
GET /
input : None

steps :
-> renvoie la page static/index.html

output : static/index.html
```
```
GET /claim?requested_package={}
input : requested_package : string

steps :
-> Essaye de télécharge le package via pypi.org
-> Lance utils/llm.py analyse() dans un thread à part

output :
Votre package : {package_name, package_version} est en cours d analyse, il serra bientot disponible sur le depot privée !
Package not found
```
```
GET /rapports
input : None

steps :
-> renvoie la page généré via utils/generate_html.py qui liste les fichiers présent dans /rapports

output : liste des rapports
```
```
GET /rapports/{filename}
input : filename : string

steps :
-> renvoie en brut le fichier dans /rapports/{filename}.txt

output : /rapports/{filename}.txt
```

### README.md

-> Présentation du projet

-> Tuto d'installation du projet

-> Tuto pour lancer les tests

-> Lien vers DOCS.md

### test/test_main.py

Tests du projet, voir tuto dans le README.

Fastapi dispose d'un module TestClient qui permet de vérifier notamement les status code des routes dont on simule l'appelle.

Certain test nécessite l'utilisation d'un mock afin d'obtenir une réponse toujours constante.

Ici par exemple on hook le retour de listdir pour vérifier la génération de la page sans que le contenue réel du dossier /rapports impact le test :
```
with patch("utils.generate_html.os.listdir") as mock_listdir:
        mock_listdir.return_value = ["rapport1.txt", "rapport2.txt"]
```

### utils/generate_html.py

Contient les fonctions pour générer les pages html qui récupère dynamiquement des informations. Pour plus de propreté on pourrait utiliser un vrais système de templating un jours.

### script/generate_rag.py

Un script à lancer lors de l'installation pour "RAG" le llm via les données dans utils/rag-facts.txt

### script/learn.py

Un script à lancer pour que le LLM génère des nouvelles fact à rajouter dans rag-facts.txt 

Pour l'instant ce coté et très manuel parce que si non suppervisé ça peu générer beaucoup d'hallucination en chaine.

### utils/llm.py
Ce fichiers contient les fonctions permettant de ce connecté à l'api local du modèle llama3.1. C'est ici que le prompt final est construit en fonction du context généré via llm_rag.

### utils/llm_rag.py
C'est dans ce fichier qu'est effectué le "rag"~ing du llm. Le programme va générer des vecteurs en fonction de la sémentique des mots présent dans rag-facts.txt et enregister le tout dans un fichier serialisé (pickl en python).

Ce fichier doit être lancé avant d'utiliser l'api et prend beaucoup de temps.

Suite à la génération des vecteurs ; lors du lancement de la fonction ask_ollama dans llm.py le llm va ajouter au prompt les "facts" utile en fonction du prompt constitué de la demande (constante) et de la partie de code a analyser.

### utils/rag-facts.txt
Contient une listes de facts. Généré égalemnt par une IA dans un processus de distilation (le faite d'utiliser un gros llm pour entrainer une plus petit). Voir : https://arxiv.org/pdf/2305.02301