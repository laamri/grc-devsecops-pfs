# SCRUM-36 / US20 — mise à jour et retour stable sur kind

Ce document conserve le premier essai et ses trois timeouts. Le diagnostic
réseau, le correctif de drainage et la nouvelle validation sont décrits dans
[US20-timeout-analysis.md](US20-timeout-analysis.md). Les premières preuves
ne sont ni remplacées ni réinterprétées comme un essai sans erreur.

## Périmètre et préparation

Test du 2 décembre 2026, exclusivement sur `kind-pfs-scrum30`, namespace
`pfs`, Application `argocd/pfs-test`, chemin `k8s/overlays/local`.
Branche de travail : `feature/SCRUM-36-update-rollback`, créée depuis
`origin/develop` à `f75599507b84490e5ab753bc446f1c801d50517d`.
Le dépôt était propre ; `develop` a été avancée par fast-forward de 10 commits.
Aucune PR ouverte au démarrage. Aucun changement de `main`, aucune fusion,
aucune ressource AWS et aucune modification des données MongoDB.

L'Application active suivait la branche US18 supprimée, avec `Unknown / Healthy`
et `ComparisonError: revision not found`. Le manifeste sur `develop` suivait
`main`. Le commit SCRUM-36 corrige la source versionnée vers `develop`.
Le rendu Kustomize de develop contient 29 ressources, les images locales et
aucune ressource AWS, Ingress ou TLS. Dry-run serveur réussi.
`automated.enabled=true`, `selfHeal=true`, `prune=false`, `allowEmpty=false` ;
aucun finalizer de suppression en cascade. Secret local existant vérifié par
son nom seulement ; PVC `data-mongodb-0` Bound 10Gi conservé.
Après application du manifeste corrigé : `develop`, `Synced / Healthy` à
`f75599507b84490e5ab753bc446f1c801d50517d` (voir baseline.json).

Pour tester avant intégration par PR, seule la source de l'Application active
est temporairement changée vers la branche feature publiée. Le manifeste
versionné reste sur `develop`. Les workloads ne sont jamais appliqués ou
patchés directement pendant les transitions. Aucun refresh forcé, bouton Sync,
`argocd app sync` ou `kubectl rollout undo` n'est utilisé.

## Images et commandes reproductibles

- A stable : `pfs-frontend:scrum30-7e9f9de`.
- B candidate : `pfs-frontend:scrum36-b-f755995`.
- Les identifiants Docker et digests sont dans
  `../../docs/evidence/us20/images.json` ; les imageID réellement observés
  par Kubernetes figurent dans la capture des Pods.

B dérive de A et ajoute `/app/public/us20-version.txt` : c'est un artefact
distinct, sans mise à jour de dépendances ni nouvelle fonctionnalité métier.
Le test qualifie le mécanisme de déploiement, pas une nouvelle release produit.
Le runtime et l'initContainer frontend utilisent la même image.

```powershell
docker build --pull=false -f k8s/tests/us20-image.Dockerfile -t pfs-frontend:scrum36-b-f755995 k8s/tests
kind load docker-image --name pfs-scrum30 pfs-frontend:scrum36-b-f755995
python k8s/tests/monitor-us20.py docs/evidence/us20
```

Lors de l'exécution, le binaire `kind` n'était pas dans PATH. L'import a utilisé
un flux binaire Python `docker save` → `docker exec -i pfs-scrum30-control-plane
ctr -n k8s.io images import --all-platforms -` avec vérification des deux codes
de sortie. Ne pas utiliser un pipeline texte PowerShell pour cette archive.

Après avoir publié la branche et vérifié `Synced / Healthy` sur son commit
initial A, changer uniquement `newTag` de l'image frontend dans l'overlay :

```powershell
kubectl kustomize k8s/overlays/local
git add k8s/overlays/local/kustomization.yaml
git commit -m "feat(SCRUM-36): mettre a jour le frontend local de A vers B"
git push origin feature/SCRUM-36-update-rollback
kubectl --context kind-pfs-scrum30 -n pfs rollout status deployment/frontend --timeout=240s
kubectl --context kind-pfs-scrum30 -n argocd get application pfs-test
```

`rollout status` est une lecture ; attendre aussi la bonne révision Argo CD,
car il peut retourner avant la détection du nouveau commit. Conserver le suivi
HTTP pendant la détection Git et le déploiement.

Rollback traçable, après B disponible et validée :

```powershell
git revert --no-edit <SHA-du-commit-A-vers-B>
git push origin feature/SCRUM-36-update-rollback
```

Le revert est un nouveau commit ; il rétablit A dans Git, puis Argo CD réalise
le rolling update inverse. Vérifier la révision Git exacte, les images runtime
et initContainer, les imageID des Pods, les ReplicaSets et les statuts.

Après rollback, remettre la source sur `develop` en appliquant le manifeste
versionné (configuration de l'Application uniquement) :

```powershell
kubectl --context kind-pfs-scrum30 apply -f k8s/gitops/application.yaml
kubectl --context kind-pfs-scrum30 -n argocd get application pfs-test -o custom-columns=BRANCHE:.spec.source.targetRevision,SYNC:.status.sync.status,HEALTH:.status.health.status,REVISION:.status.sync.revision
```

## Conditions de mesure

Deux répliques, stratégie RollingUpdate avec valeurs Kubernetes effectives
`maxSurge=25%` et `maxUnavailable=25%` : pour deux répliques, au plus un Pod
supplémentaire et zéro indisponibilité planifiée. Les sondes readiness sont
actives. Ce paramétrage ne constitue pas à lui seul une preuve de disponibilité.

Le script démarre avant le changement A → B. Un processus Python dans un Pod
auth existant interroge `http://frontend.pfs.svc.cluster.local:3000/` toutes
les 0,5 s, timeout 2 s, connexion HTTP distincte, sans cache ; il lit le corps
et vérifie la présence de HTML. Les réponses et erreurs sont horodatées UTC,
avec la durée. Il passe par le Service et ses endpoints, sans port-forward
attaché à un Pod frontend. Le Pod source et les paramètres sont consignés dans
`measurement.json`. Le flux exec est surveillé et ses interruptions conservées.

En parallèle, capture Kubernetes/Argo CD toutes les 2 s plus la durée des
lectures API séquentielles : readiness, images/imageID, états des Pods,
ReplicaSets, révisions Deployment, statut et opérations Argo CD. Les heures
HTTP proviennent du conteneur ; les heures de capture proviennent du poste.
La mesure ne couvre ni Ingress/TLS, ni trafic utilisateur externe, ni charge,
ni toutes les requêtes possibles entre deux échantillons. Un résultat sans
erreur signifie uniquement aucune erreur dans les requêtes mesurées.

Les traces brutes sont conservées compressées dans `docs/evidence/us20`.
Elles ne contiennent ni valeurs du Secret ni jetons. Pour arrêter proprement
la capture depuis un autre terminal :

```powershell
New-Item docs/evidence/us20/STOP -ItemType File
```

## Résultats observés

| Étape | Commit Git | Révision Deployment | Résultat |
| --- | --- | --- | --- |
| A initiale sur develop | `f75599507b84490e5ab753bc446f1c801d50517d` | 5 | Synced / Healthy, 2 répliques disponibles |
| A sur la branche de test publiée | `9bd9bfce379836a4fa97211ef70277655e02dbb4` | 5 | Synced / Healthy avant le changement d'image |
| Mise à jour A → B | `dfa7f7161b03f69a6e0f1794a2551c68bc015707` | 6 | Automatique, Succeeded, Synced / Healthy ; 2 nouveaux Pods Ready sur B |
| Git revert B → A | `122d4470410d4fdd6a8895f12d88ba8515243025` | 7 | Automatique, Succeeded, Synced / Healthy ; 2 nouveaux Pods Ready sur A |
| Source finale develop | `f75599507b84490e5ab753bc446f1c801d50517d` | 7 | Synced / Healthy, image A conservée |

Les opérations de mise à jour et rollback ont
`initiatedBy.automated=true`. Le tag B est utilisé dans le conteneur frontend
et l'initContainer. Les échantillons montrent `updatedReplicas` passant de 1 à
2 pendant chaque rolling update ; les anciens Pods sont remplacés et les
ReplicaSets sont conservés dans les preuves.

Première observation B dans la capture à `13:33:08 UTC`, puis Healthy à
`13:33:15 UTC`. Première observation du retour A à `13:37:13 UTC`, puis Healthy
à `13:37:20 UTC`. Ce sont des heures d'échantillonnage, pas des bornes exactes
de début et fin d'indisponibilité. Les heures d'opération Argo CD sont aussi
conservées dans `candidate-b.json` et `rollback-a.json`.

Le fichier distinct `/us20-version.txt` répond en HTTP 200 sur B. Après rollback,
il répond 404 tandis que `/` répond 200. ImageID réellement exécutés :

- A, avant **et** après rollback :
  `docker.io/library/import-2026-11-29@sha256:3c5d95c09d0bce56732f3702e6e8c8a5bcc4605dbbece51bfce1ba889537ecae`.
- B : `sha256:0db0e1cd0d6b737340b4af7014f426975a91bcc61a69ca72287408d76d916ed7`.

Les identifiants Docker/OCI de `images.json` et les imageID du runtime
containerd désignent des objets différents (index, configuration ou manifeste
d'import) ; ils sont rapportés séparément, sans supposer leur égalité.

### Disponibilité mesurée et limites

Capture HTTP du `2026-12-02T13:29:29.441900Z` au
`2026-12-02T13:38:33.103797Z` : **1 079 requêtes**, **1 076 HTTP 200 avec HTML**,
**3 timeouts**. Aucun arrêt imprévu du transport exec ; son journal est conservé,
même vide. Aucun échantillon Kubernetes en erreur ; **231 échantillons**,
minimum de **2 availableReplicas**. Écart maximal entre débuts de requêtes :
2,003495 s ; les requêtes sont séquentielles et un timeout allonge cet écart.

| Début de requête UTC | Résultat | Durée |
| --- | --- | --- |
| 13:33:14.003310 | Timeout pendant A → B | 2003,21 ms |
| 13:37:16.577132 | Timeout pendant B → A | 2002,68 ms |
| 13:37:18.579976 | Timeout pendant B → A | 2001,62 ms |

La cause précise des timeouts n'était pas établie par ces premières captures. Ils
coïncident avec le remplacement des Pods. Une disponibilité Kubernetes de 2
répliques ne prouve pas la continuité de toutes les réponses HTTP. **Aucune
absence d'interruption n'est revendiquée** ; la continuité HTTP sans erreur
reste à valider après diagnostic. La durée réelle d'une interruption ne peut
pas être déduite des seules durées de timeout.

Les 7 Pods applicatifs et les 7 Pods Argo CD sont Ready à la fin. Le PVC
MongoDB a conservé son UID et son volume
`pvc-00c3ff09-0c28-4f44-8a24-fabc95f77c2a`, état Bound. Aucune recréation du
cluster, du Secret ou du PVC, ni écriture de données de test dans MongoDB.

### CI et critères restant à valider

Les runs observés sont dans `ci-observed.json`. Les tests backend/frontend,
manifestes Kubernetes, Terraform, Semgrep, scan des dépendances et collecte
de preuves passent. Le job `Build backend and frontend without AWS` échoue
à `Enforce Docker image security gate` : les deux scans d'images ont une
issue négative. L'artefact du run 46892068598 contient 104 HIGH + 2 CRITICAL
côté backend et 34 HIGH + 1 CRITICAL côté frontend (occurrences de paquets,
pas un nombre de CVE uniques). Extraits dans `initial-ci-image-scans.json`.

Ce même échec est présent avant US20 sur develop à `f755995`, run
[46776014171](https://github.com/laamri/grc-devsecops-pfs/actions/runs/46776014171),
voir `develop-ci-baseline.json`. Les vulnérabilités et problèmes de pipeline
restent dans des stories distinctes au prochain sprint ; aucun garde-fou n'a
été désactivé. La publication ECR est skipped sur cette branche feature.

La mise à jour automatique, le rolling update et le rollback traçable sont
démontrés sur kind. Restent non validés : continuité HTTP sans erreur et CI
entièrement verte. La PR vers develop reste donc en brouillon, sans fusion.

## Exploiter les preuves

Répertoire : `docs/evidence/us20/` depuis la racine du dépôt.
`baseline.json`, `candidate-b.json`, `rollback-a.json` et `final-state.json`
conservent les checkpoints. `http.jsonl.gz` et `cluster.jsonl.gz` contiennent
tous les échantillons, erreurs comprises ; `http-transport.log.gz` conserve
le stderr du transport. `SHA256SUMS` permet de vérifier les fichiers.

```powershell
python k8s/tests/summarize-us20.py docs/evidence/us20
python k8s/tests/test-manifests.py
```

Le résumé peut être recalculé depuis les captures gzip, sans accès au cluster.
Pour une nouvelle mesure, choisir un nouveau répertoire : le script refuse
d'écraser les captures existantes.
