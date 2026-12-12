# SCRUM-45 — Fiabiliser le pipeline CI/CD

> Suite de l'intervention avec remédiation des images : voir
> [le bilan SCRUM-45 / SCRUM-46](scrum46-images.md). Les comptes et conclusions
> ci-dessous décrivent les runs historiques, avant cette remédiation locale.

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

## Vérification du run 48427015910 — 10 décembre 2026

Branche vérifiée : `feature/SCRUM-45-fiabiliser-pipeline`. HEAD local et distant :
`2b8f5ad7df051a03dd2439fcc6a7e214f1a1c45d`, arbre de travail propre avant audit.
Le [run push 48427015910](https://github.com/laamri/grc-devsecops-pfs/actions/runs/48427015910)
est le dernier run de cette branche observé. Il valide le correctif Semgrep du
run précédent : neuf jobs de contrôle réussis, builds Docker réussis, collecte
des preuves réussie. Seul le gate des images échoue ; ECR est skipped.

Les rapports ont été téléchargés depuis `docker-image-security-reports`
(artefact `16344224162`). Les logs montrent Trivy 0.70.0, l'analyse Debian/Python
du backend et Alpine/npm du frontend, puis un code de sortie 1 pour chacun.
Les deux JSON de schéma 2 contiennent des résultats et vulnérabilités.
Aucune erreur technique de scan observée : les deux échecs sont dus aux findings,
puis le gate bloque leurs outcomes `failure`, malgré les conclusions `success`
affichées avec `continue-on-error`. Ce comportement est conservé.

| Image | HIGH occurrences / CVE uniques | CRITICAL occurrences / CVE uniques | Total occurrences / CVE uniques |
|---|---:|---:|---:|
| Backend | 90 / 31 | 2 / 2 | 92 / 33 |
| Frontend | 41 / 36 | 1 / 1 | 42 / 37 |

Les 134 occurrences représentent 70 CVE distinctes sur les deux images.
Les niveaux UNKNOWN/LOW/MEDIUM ne figurent pas dans ces rapports filtrés
HIGH/CRITICAL : cela ne prouve pas leur absence. Une occurrence est une entrée
du rapport pour un paquet et une cible ; plusieurs paquets ou chemins peuvent
porter la même CVE. Aucun doublon exact dans l'inventaire exporté.

Le [nouvel inventaire CSV](evidence/scrum45/48427015910/vulnerabilities.csv)
donne chaque paquet, chemin, version installée, FixedVersion, statut et URL.
Le [résumé JSON](evidence/scrum45/48427015910/summary.json) conserve les comptes,
empreintes SHA-256 des rapports originaux et statuts des jobs de ce run.
Les rapports bruts téléchargés restent hors Git dans
`%TEMP%/scrum45-run-48427015910/images`.

SCRUM-46 doit traiter les paquets Debian et les copies Python jaraco.context/wheel
du backend, puis BusyBox/OpenSSL et les dépendances npm du frontend, notamment
tar (22 occurrences) et cross-spawn. Les trois occurrences CRITICAL sont :

- Backend : CVE-2025-7458, libsqlite3-0 `3.40.1-2+deb12u2`, FixedVersion absente.
- Backend : CVE-2023-45853, zlib1g `1:1.2.13.dfsg-1`, FixedVersion absente.
- Frontend : CVE-2026-137199, cross-spawn `7.0.6`, FixedVersion `7.1.0, 6.0.7`.

72 occurrences backend n'indiquent aucune FixedVersion, contre zéro frontend.
Ces valeurs sont celles de l'instantané Trivy, à revérifier lors de SCRUM-46.

### Dépendances, artefacts, caches et avertissements

Le graphe bloque le build sur tout contrôle amont non réussi, puis bloque ECR
sur le build et ses scans. La publication est limitée aux push develop.
Le collecteur `always()` conserve les résultats même quand le gate bloque.
L'archive `security-evidence-48427015910` a été téléchargée : ses 41 empreintes
SHA256SUMS sont valides, les deux rapports images sont identiques aux originaux,
les workflows et le lockfile Terraform sont présents, et job-results.json
enregistre bien l'échec Docker. Tous ses téléchargements de preuves ont réussi.
Les caches pip, npm, binaire Trivy et base Trivy ont été restaurés sans erreur.
Les noms des artefacts et leurs consommateurs correspondent. Le transfert des
images vers ECR reste non exécuté sur cette branche.

Avertissements à conserver dans l'interprétation des résultats :

- Trivy IaC ignore une règle CloudFront exigeant Trivy >= 0.72.0. Aucune
  ressource CloudFront n'existe dans ce dépôt ; ce n'est pas un échec technique
  des scans images. Une mise à niveau de l'outil sera à vérifier séparément.
- Les variables Terraform `eks_admin_role_arns` et `terraform_trusted_role_arns`
  ne sont pas fournies au scan statique : son évaluation de leurs valeurs reste
  limitée. Les validations et tests Terraform passent, sans prouver la sécurité
  de futures valeurs de déploiement.
- L'avertissement Alpine 3.24 absent de la liste EOL limite l'information de
  support de l'OS ; il n'empêche pas l'analyse des paquets.
- Sévérités provenant d'autres fournisseurs, détection de licences Python
  ignorée faute de site-packages, dépréciations Starlette/httpx et runtimes
  d'actions (`punycode`, `url.parse`, `Buffer`) : aucun ne cause le gate rouge.

Aucun défaut technique supplémentaire nécessitant de modifier CI ou DAST n'a
été identifié. Aucun seuil, scan, exclusion, dépendance ou Dockerfile modifié.
Cette intervention corrige le bilan documentaire devenu obsolète et ajoute
les preuves du run réellement exécuté après le correctif Semgrep.

### Validation locale et vérification après push

Validation locale de cette intervention : six tests de workflows réussis
(dont les 16 combinaisons du gate images et les fixtures DAST hors réseau),
actionlint 1.7.12 réussi sur les deux workflows, contrat Kubernetes réussi.
Les tests applicatifs, Terraform et builds ne sont pas relancés localement :
ils sont réussis sur GitHub au SHA audité et aucun code exécutable ne change ici.

Après le push manuel, retrouver le run correspondant au **nouveau SHA**, plutôt
que relancer l'ancien run qui conserverait l'ancien commit :

```powershell
git push origin feature/SCRUM-45-fiabiliser-pipeline
gh run list --repo laamri/grc-devsecops-pfs --branch feature/SCRUM-45-fiabiliser-pipeline --commit (git rev-parse HEAD) --limit 5
gh run view <RUN_ID> --repo laamri/grc-devsecops-pfs
gh run view <RUN_ID> --repo laamri/grc-devsecops-pfs --log-failed
gh run download <RUN_ID> --repo laamri/grc-devsecops-pfs --name docker-image-security-reports --dir <DOSSIER_VIDE>
```

Vérifier les neuf contrôles, les deux builds/scans et leurs rapports, puis
l'archive centralisée, ses statuts et ses empreintes. Le gate peut et doit rester
rouge tant que les images comportent des HIGH/CRITICAL. Les comptes peuvent
évoluer avec les bases/images non figées. ECR doit rester skipped sur feature
et PR ; sa publication réelle est **non validée**, à tester ultérieurement dans
un environnement autorisé. Le DAST reste **non validé** : les deux derniers
runs programmés `47811380416` et `46410818935` sont skipped ; les tests synthétiques
ne valident ni ZAP dans Docker ni une cible réelle. Un futur dispatch exige une
cible de test expressément autorisée et la vérification des rapports JSON/HTML
et du gate Medium/High. Aucun scan réseau DAST ni appel AWS n'a été lancé ;
aucune ressource AWS créée.

**Le seul échec du dernier run CI est le gate images qui détecte correctement
des vulnérabilités. La CI n'est pas verte. Les contrôles exécutés de SCRUM-45
sont validés sur GitHub ; ECR et DAST restent non validés.**

## Suivi du run 48634851905 — Gitleaks et preuves

Audit du 11 décembre 2026, branche `feature/SCRUM-45-fiabiliser-pipeline`,
arbre propre au départ, HEAD `cacd7be98107943adb58c0f729f88329a80a937f`.
Le [run 48634851905](https://github.com/laamri/grc-devsecops-pfs/actions/runs/48634851905)
échoue sur Gitleaks. Les autres contrôles exécutés réussissent ; Trivy filesystem
et les builds/scans images ne sont pas exécutés après cet échec amont.

Rapport Gitleaks téléchargé depuis l'artefact `16450033640`. Les valeurs
détectées ne sont reproduites ni ici ni dans le résumé versionné.

| Règle | Fichier | Ligne | Commit |
|---|---|---:|---|
| generic-api-key | docs/evidence/scrum46/backend-trivy.json | 70 | cacd7be98107943adb58c0f729f88329a80a937f |
| generic-api-key | docs/evidence/scrum46/backend-trivy.json | 194 | cacd7be98107943adb58c0f729f88329a80a937f |

Les deux occurrences sont des **faux positifs**, pas des données de test ni
des secrets réels : elles recopient la même empreinte publique de vérification
GPG dans l'historique et l'environnement de l'image officielle Python.
La correspondance exacte et l'usage `gpg --recv-keys` pour vérifier les sources
ont été contrôlés dans le [Dockerfile Python officiel](https://github.com/docker-library/python/blob/master/3.11/alpine3.25/Dockerfile),
sans afficher l'empreinte. Aucun secret réel suspecté ; aucune révocation ou
rotation d'identifiant n'est nécessaire pour ces findings.

`.gitleaksignore` contient seulement leurs deux identifiants exacts
commit/fichier/règle/ligne, conformément au mécanisme de
[fingerprints de Gitleaks](https://github.com/gitleaks/gitleaks#-gitleaksignore).
Le rapport Trivy original reste intact, ainsi que ses empreintes de traçabilité.
Supprimer ces lignes seulement du dernier état du dépôt ne corrigerait pas
leur présence dans le commit historique déjà poussé. Aucun historique Git
n'est réécrit, aucun fichier entier ni règle entière n'est exclu.

Deux causes distinctes expliquent les artefacts manquants :

- `security-scan-reports` : l'upload attendait `gitleaks.sarif` et un JSON non
  produit, alors que [gitleaks-action v3.0.0](https://github.com/gitleaks/gitleaks-action/blob/v3.0.0/src/gitleaks.js)
  écrit `results.sarif`. Après l'échec Gitleaks, Trivy était skipped ; aucun des
  chemins attendus n'existait. `if-no-files-found: ignore` masquait cet upload vide.
  Le rapport Gitleaks restait disponible dans l'artefact propre à l'action.
- `docker-image-security-reports` : le build était correctement skipped à cause
  du contrôle de sécurité amont en échec. Aucun rapport image n'était attendu.

La CI archive maintenant `results.sarif` et `trivy-results.sarif`. Les deux scans
utilisent `continue-on-error` pour permettre leur exécution et la collecte
indépendante des preuves, puis un gate `always()` bloque si l'un des outcomes
n'est pas `success`, y compris erreur technique, skipped ou cancelled.
Un upload vide échoue désormais explicitement. Les règles Gitleaks par défaut,
le checkout complet, les seuils et filtres Trivy restent inchangés.

Le collecteur ne télécharge plus un rapport Docker quand le job est skipped ;
il archive `NOT-RUN.txt` et les résultats amont dans `metadata/job-results.json`.
Il continue à tenter de récupérer les rapports d'un job en échec, afin de
préserver les findings ou de signaler une absence inattendue.
Une collecte réussie ne signifie pas que les scans ignorés ont réussi.

Validation locale : Gitleaks **8.24.3**, même version que le run (binaire vérifié
avec les checksums officiels), reproduit les deux findings en clone isolé avant
correction (exit 1), puis zéro après (exit 0). Un finding synthétique non émis
par un fournisseur, ajouté au même chemin dans un nouveau commit du clone
temporaire, reste bloquant (exit 1). Ses sorties sont entièrement expurgées.
Huit tests des workflows et actionlint 1.7.12 passent, dont les seize combinaisons
du nouveau gate et le marqueur de scan Docker non exécuté.
Semgrep avec les mêmes configurations et gate ERROR que la CI réussit également,
sans finding. Aucun test applicatif ou scan d'image relancé : leurs sources
et dépendances ne sont pas modifiées par cette correction de workflows.

Les rapports/logs d'origine sont conservés hors dépôt dans
`%TEMP%/scrum45-gitleaks-48634851905`. Le
[résumé versionné](evidence/scrum45/48634851905/analysis.json) contient uniquement
les métadonnées et conclusions, sans valeur détectée.

Après push manuel, vérifier Gitleaks, Trivy filesystem, leur gate et l'artefact
combiné, puis le déblocage des builds/scans images et l'archive centralisée.
Les anciens runs restent en échec : il faut examiner le nouveau SHA.
Aucun push, merge, scan DAST réseau ou appel AWS effectué dans cette correction.
ECR et DAST réel restent non validés.
