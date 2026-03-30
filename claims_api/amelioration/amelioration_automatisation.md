# Automatisation — ClaimZ

## Comment automatiser complètement le déploiement de ClaimZ ?

L'objectif serait de partir de zéro et d'arriver à un ClaimZ fonctionnel sans toucher à rien manuellement, idéalement en une seule commande.

---

## État actuel

On a déjà un début d'automatisation :

- **Docker Compose** : les 3 services démarrent avec `docker compose up --build -d`
- **Ansible** (`deploy.yml`) : génère le docker-compose adapté à la machine et le lance

Ce qui reste manuel : le provisioning de la machine, l'installation de Docker, l'init de devpi, et la génération du cache RAG.

---

## 1. Provisioning de l'infrastructure — Terraform

Avant de déployer quoi que ce soit, il faut une machine. Terraform permet de créer une VM depuis le code, quel que soit le provider (OVH, Hetzner, AWS, GCP...).

```hcl
# main.tf — exemple avec Hetzner
resource "hcloud_server" "claimz" {
  name        = "claimz-prod"
  server_type = "cx41"       # 8 vCPU, 16 Go RAM
  image       = "ubuntu-24.04"
  location    = "nbg1"
  ssh_keys    = [hcloud_ssh_key.default.id]
}
```

Un `terraform apply` et la machine est créée avec l'IP et les accès SSH. L'avantage par rapport à un script shell c'est l'idempotence — on peut relancer sans tout casser — et le fait que l'état est versionné.

---

## 2. Configuration de la machine — Ansible (étendu)

Le playbook Ansible actuel couvre seulement le déploiement Docker. Il faudrait l'étendre pour gérer toute la config initiale de la machine.

```yaml
# deploy_full.yml

- name: 1. Préparer la machine
  hosts: claimz_servers
  become: yes
  tasks:
    - name: Mettre à jour les paquets
      apt: update_cache=yes upgrade=dist

    - name: Installer Docker
      apt: name={{ item }} state=present
      loop:
        - docker.io
        - docker-compose-plugin
        - python3-pip
        - git

    - name: Ajouter l'utilisateur deploy au groupe docker
      user: name=deploy groups=docker append=yes

    - name: Installer Ansible collection community.docker
      pip: name=docker

- name: 2. Déployer ClaimZ
  hosts: claimz_servers
  tasks:
    - name: Cloner le dépôt
      git:
        repo: https://gitlab.com/carambole258/claims_api
        dest: /opt/claimz
        version: main

    - name: Générer docker-compose.yml depuis le template
      template:
        src: templates/docker-compose.yml.j2
        dest: /opt/claimz/docker-compose.yml

    - name: Démarrer les conteneurs
      command: docker compose up --build -d
      args:
        chdir: /opt/claimz

    - name: Attendre que devpi soit prêt
      wait_for:
        host: localhost
        port: 3141
        timeout: 60

    - name: Initialiser devpi (idempotent)
      command: >
        docker exec devpi sh -c
        "devpi use http://localhost:3141 &&
         devpi login root --password='' &&
         devpi index -c root/secure bases=root/pypi || true"

    - name: Générer le cache RAG
      command: docker exec claims_api python3 scripts/generate_rag.py
```

Ansible est agentless (pas d'agent à installer sur la cible), idempotent, et déjà utilisé dans le projet — pas de raison d'introduire Puppet ou Chef pour ça.

---

## 3. CI/CD — GitLab CI

Pour automatiser les tests et le déploiement à chaque push, on ajouterait un `.gitlab-ci.yml` :

```yaml
# .gitlab-ci.yml

stages:
  - test
  - build
  - deploy

test:
  stage: test
  image: python:3.11-slim
  script:
    - pip install -r requirements.txt
    - pytest
  only:
    - merge_requests
    - main

build:
  stage: build
  image: docker:24
  services:
    - docker:dind
  script:
    - docker build -f Dockerfile_api -t registry.gitlab.com/carambole258/claims_api:$CI_COMMIT_SHORT_SHA .
    - docker push registry.gitlab.com/carambole258/claims_api:$CI_COMMIT_SHORT_SHA
  only:
    - main

deploy:
  stage: deploy
  image: cytopia/ansible:latest
  script:
    - ansible-playbook -i hosts deploy.yml
  only:
    - main
  environment:
    name: production
```

Le flux complet serait :

```
git push → GitLab CI
    ├── pytest
    ├── docker build + push image dans le registry GitLab
    └── ansible-playbook deploy.yml → serveur de prod
```

Le projet est déjà sur GitLab donc l'intégration est native, pas besoin d'un Jenkins externe.

---

## 4. Secrets — ne plus les mettre en dur dans le code

Le mot de passe devpi est actuellement en clair dans `devpi_upload.py`, ce qui est un vrai problème. On règlerait ça avec :

- **Variables CI/CD GitLab** pour le pipeline : `DEVPI_PASS`, `ANSIBLE_VAULT_PASS`, etc.
- **Fichier `.env`** non versionné pour le dev local, chargé par Docker Compose
- **Ansible Vault** pour chiffrer les secrets dans les playbooks

```bash
# Chiffrer un secret avec Ansible Vault
ansible-vault encrypt_string 'acoolpassword' --name 'devpi_password'
```

---

## 5. Vue d'ensemble du pipeline complet

```
Developer
    │
    │  git push
    ▼
GitLab CI
    ├── pytest
    ├── docker build + push
    └── ansible-playbook
            │
            ├── (1ère fois) Terraform : provisioning VM
            ├── Installation Docker + dépendances
            ├── Clone du repo
            ├── Génération docker-compose.yml (template Jinja2)
            ├── docker compose up --build -d
            ├── Initialisation devpi
            └── Génération cache RAG

Résultat : ClaimZ opérationnel sur http://<IP>:8000
```
