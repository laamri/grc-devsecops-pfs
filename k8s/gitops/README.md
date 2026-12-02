# GitOps local — SCRUM-31 / US18

Réutiliser le cluster `kind-pfs-scrum30`, Argo CD dans `argocd` et
l'application dans `pfs`. Les images locales et le Secret `pfs-app-secrets`
doivent déjà être présents (voir `../overlays/local/README.md`). Ne pas
recréer le Secret, le cluster ou le PVC MongoDB existants.

Source surveillée : dépôt public
`https://github.com/laamri/grc-devsecops-pfs.git`, branche
`develop`, chemin `k8s/overlays/local`. La branche US18 supprimée est
remplacée par `develop` pour le sprint (SCRUM-36). Les observations US18
ci-dessous restent historiques. Voir `US20-update-rollback.md` pour le test US20.
Le diagnostic des timeouts et la validation du correctif figurent dans
`US20-timeout-analysis.md`.
Aucun identifiant GitHub n'est nécessaire pour ce dépôt public.

## Installation après le premier push

Depuis la racine du dépôt :

```powershell
kubectl kustomize k8s/overlays/local
kubectl --context kind-pfs-scrum30 apply --dry-run=server -k k8s/overlays/local
kubectl --context kind-pfs-scrum30 apply --dry-run=server -f k8s/gitops/project.yaml
kubectl --context kind-pfs-scrum30 apply --dry-run=server -f k8s/gitops/application.yaml
kubectl --context kind-pfs-scrum30 apply -f k8s/gitops/project.yaml
kubectl --context kind-pfs-scrum30 apply -f k8s/gitops/application.yaml
```

Le projet limite la source, la destination et les types de ressources aux
types rendus par cet overlay : Namespace et ClusterRole au niveau cluster ;
ServiceAccount, ConfigMap, Service, Role, RoleBinding, Deployment et StatefulSet
dans `pfs`. Le PVC est créé par le StatefulSet, pas par Argo CD. Le Secret est
fourni hors Git. Les ressources AWS, TLS et Ingress sont exclues de cet overlay.

La synchronisation est automatique après un push, au prochain contrôle du
dépôt par Argo CD. `selfHeal` corrige les dérives ; `prune: false` évite les
suppressions automatiques. Aucun finalizer de suppression en cascade n'est
ajouté. Ne pas utiliser Force/Replace ni supprimer le StatefulSet ou son PVC.
Pour prouver l'automatisation, attendre sans cliquer sur Sync ni appliquer les
workloads avec kubectl. Une synchronisation manuelle via Sync dans l'interface
reste possible pour l'exploitation, hors de cette preuve.

## Interface et vérifications

```powershell
kubectl --context kind-pfs-scrum30 -n argocd port-forward svc/argocd-server 8080:443
```

Ouvrir `https://localhost:8080` (certificat local autosigné). Utiliser les
identifiants Argo CD existants, sans les copier dans Git, les logs ou les preuves.

Dans un autre terminal :

```powershell
kubectl --context kind-pfs-scrum30 -n argocd get pods
kubectl --context kind-pfs-scrum30 -n argocd get application pfs-test -o custom-columns=NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status,REVISION:.status.sync.revision
git rev-parse HEAD
kubectl --context kind-pfs-scrum30 -n pfs get deploy,sts,pods,svc,pvc
kubectl --context kind-pfs-scrum30 -n pfs get secret pfs-app-secrets -o name
kubectl --context kind-pfs-scrum30 -n pfs port-forward svc/frontend 3000:3000
```

Comparer la révision Argo CD au SHA poussé et ouvrir `http://localhost:3000`.
La preuve fonctionnelle doit passer par les routes frontend d'authentification
et de tâches, relire la tâche dans une nouvelle requête et vérifier MongoDB.
Nettoyer exclusivement les données créées pour ce test.

## Validation préparatoire

Le 1er décembre 2026 : branche existante reprise à `5ec9e16` (US17), dépôt
public, 7 Pods Argo CD Ready, trois Deployments disponibles à 2/2,
StatefulSet MongoDB à 1/1, PVC `data-mongodb-0` Bound (10Gi), Secret local
présent. Les observations suivantes complètent cet état initial.

## Première synchronisation observée

Le 1er décembre 2026, après vérification du premier push, application de
`project.yaml` puis `application.yaml` sur `kind-pfs-scrum30`.
Argo CD a synchronisé automatiquement `pfs-test` : `Synced`, `Healthy`,
opération `Succeeded`, aucune condition d'erreur, révision exacte
`e87d854127759cbf45050bd80ee09d1812018cd2`.

Le deuxième commit ajoute uniquement au Deployment frontend (métadonnées,
sans modification du Pod) l'annotation
`pfs.example.com/gitops-proof: scrum31-us18-auto-sync-v1` via l'overlay local.
Avant ce push, le 1er décembre 2026 à 14:20:06 UTC, le marqueur est présent
dans le rendu et absent du cluster. Les trois Deployments restent à 2/2,
MongoDB à 1/1 et le PVC `data-mongodb-0` reste Bound sur le volume
`pvc-00c3ff09-0c28-4f44-8a24-fabc95f77c2a` (10Gi).
Après le push, observer sans sync manuelle ni apply/patch des workloads :

```powershell
kubectl --context kind-pfs-scrum30 -n pfs get deployment frontend -o go-template='{{index .metadata.annotations "pfs.example.com/gitops-proof"}}{{"\n"}}'
kubectl --context kind-pfs-scrum30 -n argocd get application pfs-test -o custom-columns=SYNC:.status.sync.status,HEALTH:.status.health.status,REVISION:.status.sync.revision
```

## Parcours fonctionnel observé

Le 1er décembre 2026 à 14:30:16 UTC, après la deuxième synchronisation,
via un port-forward du seul Service
frontend (`http://127.0.0.1:3000`), requêtes HTTP avec de nouvelles connexions
et sans cache :

- `GET /` : HTTP 200, page HTML du frontend servie.
- `POST /api/auth/login` avec un utilisateur de test : HTTP 404,
  `Unknown API route`. Le proxy frontend n'autorise que health et tasks.
  Le backend possède `/login`, mais c'est un stub retournant un faux token ;
  le frontend n'expose pas cette route et ne présente pas de formulaire login.
  Le parcours authentifié complet reste donc **bloqué** par l'application.
- `POST /api/task/tasks` : HTTP 200, tâche
  `SCRUM-31-US18-3addf8ad-25cb-4ad9-a9cd-408d71298afd`, statut `todo`,
  identifiant `6b0ed9f63ee57aefabd11e9a`.
- Rechargement HTTP `GET /`, puis nouvelle requête `GET /api/task/tasks` :
  le titre et le statut exacts sont retrouvés une seule fois.
- Lecture directe via `mongosh` dans `mongodb-0` : document exact retrouvé
  dans `tasks_db.tasks` par `_id`, titre et statut.
- Nettoyage ciblé par `_id` et titre : exactement un document supprimé.
  Une nouvelle requête frontend confirme l'absence de la tâche.

Ce test valide le transport frontend → backend → MongoDB et la persistance
entre requêtes. Il utilise les routes HTTP du frontend ; il ne simule pas de
clic dans un navigateur et ne valide pas une authentification fonctionnelle.
Le Secret, le PVC et les autres données n'ont pas été modifiés par le test.

## Synchronisation automatique après le deuxième push

Révision distante vérifiée : `30d35e99f69b5ed44e333c1d264c79a00c2adc11`.
Sans sync manuelle, refresh forcé, apply ou patch des workloads pendant cette
phase, Argo CD a détecté la révision à 14:29:52 UTC (`OutOfSync / Healthy`),
puis atteint `Synced / Healthy` à 14:29:54 UTC le 1er décembre 2026.
L'opération est `Succeeded`, commencée et terminée à 14:29:54 UTC ;
`status.operationState.operation.initiatedBy.automated` vaut `true`.
`status.sync.revision` correspond exactement au SHA ci-dessus et le Deployment
`frontend` porte `pfs.example.com/gitops-proof: scrum31-us18-auto-sync-v1`.
Le parcours HTTP décrit ci-dessus a été rejoué après cette synchronisation.

| Critère US18 | Résultat | Preuve observée |
| --- | --- | --- |
| Opérateur opérationnel | Validé | 7 Pods Argo CD Ready ; contrôleur ayant terminé une opération automatique Succeeded. |
| Application Synced / Healthy | Validé | pfs-test Synced / Healthy sur 30d35e99f69b5ed44e333c1d264c79a00c2adc11. |
| Synchronisation automatique après push | Validé | initiatedBy.automated=true ; annotation frontend présente à la deuxième révision. |
| Frontend → backend → MongoDB | Validé ; parcours authentifié à valider | Création, relecture après rechargement, document MongoDB exact et nettoyage validés ; login frontend HTTP 404. |

US18 est validée sur `kind-pfs-scrum30`. Argo CD a synchronisé automatiquement la révision `30d35e9`. L’application `pfs-test` a atteint `Synced / Healthy` et l’annotation attendue est apparue sur le Deployment `frontend`. Le test a confirmé la création d’une tâche via le frontend, sa relecture, sa présence dans MongoDB et son nettoyage. Le login `/api/auth/login` renvoie `404` et le parcours authentifié reste à valider.
