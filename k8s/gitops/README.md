# GitOps local — SCRUM-31 / US18

Réutiliser le cluster `kind-pfs-scrum30`, Argo CD dans `argocd` et
l'application dans `pfs`. Les images locales et le Secret `pfs-app-secrets`
doivent déjà être présents (voir `../overlays/local/README.md`). Ne pas
recréer le Secret, le cluster ou le PVC MongoDB existants.

Source surveillée : dépôt public
`https://github.com/laamri/grc-devsecops-pfs.git`, branche
`feature/SCRUM-31-gitops`, chemin `k8s/overlays/local`.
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
suppression automatiques. Aucun finalizer de suppression en cascade n'est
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
présent. Les preuves de synchronisation et du parcours seront consignées
après les deux pushs ; elles ne sont pas encore acquises.
