# SCRUM-45 — Fiabiliser le pipeline CI/CD

## Périmètre et diagnostic

Branche locale : `feature/SCRUM-45-fiabiliser-pipeline`, depuis develop
`210c72291ae6edea4206f86c1c772747bbd71daf`. Dépôt propre avant intervention.
Après fetch, main est à `0e7c4511224816607814688b55485e60fdb398bc`
(fusion de la PR #30, livraison du sprint 3). Aucun push, PR ou merge dans cette story.

Exécutions et artefacts examinés :

- [develop, run 46928998037](https://github.com/laamri/grc-devsecops-pfs/actions/runs/46928998037), SHA `210c722`.
- [main, run 48390688638](https://github.com/laamri/grc-devsecops-pfs/actions/runs/48390688638), SHA `0e7c451`.
- DAST : runs `47811380416` et `46410818935`, tous deux skipped. Aucun rapport
  de scan DAST disponible dans ces exécutions ; aucune cible fournie pour un nouvel essai.

Sur les deux runs CI, tous les jobs exécutés réussissent sauf
`Build backend and frontend without AWS`, à l'étape
`Enforce Docker image security gate`. Les builds réussissent ; les rapports
Trivy contiennent réellement des HIGH/CRITICAL. Les étapes de scan peuvent
apparaître success grâce à `continue-on-error`, mais le gate contrôle leur
`outcome` réel et échoue. La publication ECR est skipped : sur develop, à cause
du contrôle bloquant ; sur main, elle n'est de toute façon pas autorisée.
Les scans filesystem/SAST/IaC téléchargés ne contiennent aucun finding.
Cela ne garantit pas l'absence de vulnérabilité : les modes, dépendances résolues
et filtres diffèrent du scan des images, notamment `ignore-unfixed` côté filesystem.

Les avertissements Node 20 concernent le runtime des actions, distinct du
Node 20 installé pour le build applicatif. Les avertissements ESLint et
`punycode` ne sont pas la cause du gate rouge ; leur traitement applicatif
reste dans SCRUM-46. Les tests locaux émettent aussi un avertissement de
dépréciation Starlette/httpx, sans échec.

## Corrections

- Builds dépendants de tous les contrôles : tests backend/frontend, secrets,
  SAST, IaC, Terraform, Kubernetes et nouvelles régressions des workflows.
  Publication réservée aux push sur develop, après succès de ces contrôles.
- Suppression des chemins qui ignoraient silencieusement un service backend
  ou son requirements.txt absent. Un checkout incomplet doit échouer.
- Collecte centralisée des statuts `needs` dans `metadata/job-results.json` ;
  inclusion des fichiers cachés pour conserver `.github` et les lockfiles.
  Les téléchargements de preuves restent best-effort et ne remplacent pas
  les statuts des contrôles.
- DAST : suppression d'une ligne sans `=` écrite dans GITHUB_ENV, qui aurait
  empêché GitHub de charger le fichier après validation de la cible.
- DAST : exécution avec l'UID/GID hôte pour écrire dans le bind mount et
  HOME=/tmp pour disposer d'un répertoire utilisateur accessible.
- DAST : rejet des rapports absents, JSON invalides, sans site ou structure
  d'alertes valide. Libellés corrigés en Medium/High : le code bloquait déjà
  les riskcode 2 et 3. Aucun seuil abaissé ; ZAP n'a pas de niveau Critical.

Déclencheurs inchangés : CI sur tout push, PR vers main/develop et dispatch ;
DAST sur dispatch ou cron hebdomadaire, conditionné à la cible configurée.
Le workflow ne prouve pas l'autorisation d'une URL : elle doit être fournie
par le propriétaire du projet. Aucun DAST réseau lancé pour cette story.

## Actions et compatibilité

Métadonnées action.yml et README des références ci-dessous vérifiés en ligne,
dont les inputs réellement utilisés. Toutes les actions mises à jour ciblent
Node 24. Les runners GitHub hébergés ubuntu-latest sont conservés ; checkout,
setup-python et setup-node demandent un runner au moins 2.327.1.

| Action | Avant | Après |
|---|---|---|
| actions/checkout | v4 | v7.0.1 |
| actions/setup-python | v5 | v6 |
| actions/setup-node | v4 | v6 |
| actions/upload-artifact | v4 | v7.0.2 |
| actions/download-artifact | v4 | v8.0.2 |
| azure/setup-kubectl | v4 | v5.2.0 |
| hashicorp/setup-terraform | v3 | v4.0.1 |
| gitleaks/gitleaks-action | v2 | v3.0.0 |

Sources : [checkout](https://github.com/actions/checkout/tree/v7.0.1),
[setup-python](https://github.com/actions/setup-python/tree/v6),
[setup-node](https://github.com/actions/setup-node/tree/v6),
[upload](https://github.com/actions/upload-artifact/tree/v7.0.2),
[download](https://github.com/actions/download-artifact/tree/v8.0.2),
[kubectl](https://github.com/Azure/setup-kubectl/tree/v5.2.0),
[Terraform](https://github.com/hashicorp/setup-terraform/tree/v4.0.1),
[Gitleaks](https://github.com/gitleaks/gitleaks-action/tree/v3.0.0).

Les noms d'artefacts, overwrite des images, rétentions, compression et chemins
sont conservés. Le cache npm cible toujours le lockfile frontend et Node 20
applicatif reste inchangé. Les actions AWS et Trivy ne sont pas remplacées ;
Trivy v0.36.0 utilise déjà actions/cache v5.0.5. Les exigences runner et les
échanges réels d'artefacts devront être confirmés par une exécution GitHub.

## Inventaire pour SCRUM-46

Le [CSV exhaustif](evidence/scrum45/scrum46-vulnerabilities.csv) contient une
ligne par occurrence : run, image, cible/chemin, type, ID, paquet, version
installée, version(s) corrigée(s) indiquée(s), sévérité, statut et URL primaire.
Le [résumé JSON](evidence/scrum45/scrum46-summary.json) regroupe les versions
par paquet. Les [empreintes des sources](evidence/scrum45/source-checksums.json)
permettent de comparer les fichiers avec les artefacts téléchargés.

| Run / image | HIGH | CRITICAL | IDs uniques | Sans version corrigée |
|---|---:|---:|---:|---:|
| develop 46928998037 / backend | 104 | 2 | 34 | 96 |
| develop 46928998037 / frontend | 34 | 1 | 30 | 0 |
| main 48390688638 / backend | 90 | 2 | 33 | 72 |
| main 48390688638 / frontend | 41 | 1 | 37 | 0 |

275 occurrences conservées pour les deux runs ; aucun doublon exact au sein
d'une image et d'un run selon cible/chemin/ID/paquet/version. Un même ID peut toucher
plusieurs paquets ou chemins (notamment Kerberos, les copies de tar dans npm
et jaraco.context/wheel dans /opt/venv et /usr/local) :
ce ne sont pas autant de CVE distinctes. Les mêmes findings entre runs ne doivent
pas être additionnés comme de nouvelles vulnérabilités. Les bases d'images, la
résolution des outils et la base Trivy peuvent évoluer entre runs ; ces rapports
sont des instantanés, pas un nouveau scan du commit SCRUM-45.

Sur main, backend : paquets Debian (88 occurrences), jaraco.context et wheel
(4 occurrences Python). Frontend : Alpine (7) et dépendances npm (35), dont
tar, cross-spawn, brace-expansion, pacote, sigstore, ip-address et picomatch.

CRITICAL du dernier run examiné :

- Backend : CVE-2025-7458, libsqlite3-0 `3.40.1-2+deb12u2`, sans FixedVersion.
- Backend : CVE-2023-45853, zlib1g `1:1.2.13.dfsg-1`, sans FixedVersion.
- Frontend : CVE-2026-137199, cross-spawn `7.0.6`, FixedVersion `7.1.0, 6.0.7`.

Une FixedVersion vide signifie « non indiquée dans ce rapport pour ce paquet »,
pas une affirmation universelle qu'aucun correctif n'existe. Vérifier le statut
du fournisseur et les versions avant remédiation. Aucun paquet, lockfile
applicatif, Dockerfile, seuil ou exclusion de sécurité modifié dans SCRUM-45.

## Validation et limites

- actionlint 1.7.12 : deux workflows valides (binaire vérifié par checksums officiels).
- `python scripts/test_workflows.py` : cinq tests passent, dont 16 combinaisons
  d'outcomes des scans images et fixtures DAST synthétiques, sans requête réseau.
- Contrat Kubernetes US17 : réussi.
- Lint backend ciblé et deux tests pytest : réussis dans un venv temporaire,
  sur copies des fichiers suivis. Une première tentative sur le répertoire local
  a aussi inspecté un venv préexistant et échoué sur ses dépendances ; le checkout
  propre temporaire élimine cette interférence sans modifier les exclusions CI.
- Terraform init sans backend, fmt, validate et 16 tests mockés : réussis
  dans une copie temporaire, sans ressource AWS.
- Diff vérifié ; aucune dépendance applicative modifiée. Les builds applicatifs
  locaux complets et les nouveaux scans images n'ont pas été réexécutés : les
  workflows GitHub du commit devront les exécuter.

Après push : vérifier le run de branche puis celui de PR vers develop, les
versions des actions, caches, nouveaux besoins, archivage (y compris fichiers
cachés/statuts), et les scans. Le gate images devrait rester rouge tant que
SCRUM-46 n'est pas traitée. Les jobs de publication devraient rester skipped
sur la branche/PR ; une publication réelle ECR n'est pas validée ici.
Tester séparément DAST en dispatch sur une cible expressément autorisée, puis
vérifier rapports et droits d'écriture. Le cron configuré n'a pas été exécuté.

**SCRUM-45 reste à valider sur GitHub ; la validation locale ne suffit pas à la clôturer.**

## Suivi du run 48422319043 : fonction shell des tests

Le [run 48422319043](https://github.com/laamri/grc-devsecops-pfs/actions/runs/48422319043)
sur `f9d5156` échoue sur la règle Semgrep
`dangerous-subprocess-use-tainted-env-args`. Les tests des workflows passent,
mais SAST bloque correctement les builds et la publication.

Les appels de `Workflows.shell` proviennent de trois tests :

- gate images : texte `run` du workflow CI versionné, deux variables parmi
  success/failure/skipped/cancelled (16 combinaisons) ;
- gate DAST : texte `run` du workflow DAST versionné, rapports JSON synthétiques
  écrits dans un répertoire temporaire, aucune variable supplémentaire ;
- validation cible DAST : texte `run` du workflow DAST versionné, URL synthétiques
  (dont une fixture avec saut de ligne) et chemin temporaire GITHUB_ENV.

Ces valeurs sont passées par l'environnement, pas concaténées au code shell.
Les scripts lisent leurs variables entre guillemets. Aucun texte de ticket,
réponse réseau ou valeur d'environnement ne fournit le paramètre `script`.
L'exécution des snippets versionnés est volontaire : ce test doit être lancé
sur un checkout et avec un outillage de confiance, comme les workflows eux-mêmes.
Il ne constitue pas une sandbox pour du code de PR malveillant.

Le risque de sélection d'exécutable était néanmoins réel : `BASH` hérité
pouvait désigner un autre programme. `BASH_ENV` pouvait également faire charger
un fichier shell avant le snippet. Le helper utilise désormais un chemin Bash
fixe pour Linux ou Git for Windows ; seul PATH (outillage, notamment jq) et
SystemRoot sous Windows sont hérités, puis les fixtures explicites sont ajoutées.
Un sixième test injecte BASH/BASH_ENV/ENV dans l'environnement parent et vérifie
qu'ils ne sélectionnent ni exécutable ni script de démarrage. Aucun `nosemgrep`,
exclusion ou changement de règle/seuil n'est ajouté.

Validation du correctif : actionlint 1.7.12 réussi ; six tests de workflows
réussis ; Semgrep réussi, code de sortie 0, 107 règles sur 174 fichiers et
zéro finding. Le scan utilise l'image `semgrep/semgrep` et exactement les
configurations p/python, p/fastapi, p/typescript, p/react, p/owasp-top-ten,
avec `--severity ERROR --error --sarif`, comme la CI. Il a été exécuté sur
une copie temporaire des fichiers suivis contenant les modifications locales,
sans les environnements de développement ignorés. Le premier scan sur le bind
mount du dépôt complet a été arrêté avant résultat pour utiliser cette copie.
Les limites signalées par Semgrep restent visibles : un fichier de plus de
1 Mo et douze fichiers ignorés par ses patterns existants ; aucune nouvelle
exclusion ajoutée. Une nouvelle exécution GitHub après push reste nécessaire.
