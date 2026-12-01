# US17 / SCRUM-30 — Manifestes Kubernetes

Périmètre : SCRUM-9, dépendance US07 / SCRUM-23. Aucun changement GitOps
(SCRUM-31), ni création de ressource AWS.

## Point d’entrée et déploiement

Depuis la racine du dépôt, sur un cluster de test préalablement identifié :

```powershell
kubectl config current-context
kubectl cluster-info --request-timeout=10s
kubectl kustomize k8s/base
kubectl apply -k k8s/base
kubectl rollout status deployment/frontend -n pfs --timeout=180s
kubectl rollout status deployment/auth-service -n pfs --timeout=180s
kubectl rollout status deployment/task-service -n pfs --timeout=180s
kubectl rollout status statefulset/mongodb -n pfs --timeout=180s
kubectl get pods -n pfs -o wide
kubectl get pvc -n pfs
```

`k8s/base` déploie l’application complète dans **pfs**, avec namespace, comptes
de service, RBAC, secrets externes, certificat et Ingress. Les répertoires
`k8s/environments/dev` et `prod` ne sont pas des overlays applicatifs : ils
créent uniquement namespace, ServiceAccounts et RBAC dans `pfs-dev` / `pfs-prod`.
`kubectl apply -k k8s/environments/dev` ne déploie donc pas l’application.

Prérequis de la base complète :

- Cluster existant compatible Pod Security restricted ; droits de création du
  namespace et du RBAC, y compris ClusterRoles/ClusterRoleBindings.
- Accès réseau et autorisation de pull des images privées ECR pour les nœuds
  (ou mécanisme de credentials de registre déjà configuré), et accès à MongoDB
  sur Docker Hub. Aucune création de cluster ou de volume AWS pour ce test.
- StorageClass par défaut avec provisionneur disponible et capacité 10 Gi,
  ou PV compatible préprovisionné. Le PVC `data-mongodb-0` doit devenir Bound ;
  le supprimer détruit potentiellement les données selon la politique de rétention.
- External Secrets Operator et CRD `external-secrets.io/v1beta1` déjà installés,
  rôle IRSA et accès au secret AWS `pfs/prod/app` déjà configurés (voir
  `kubernetes-secrets.md`). Le Secret `pfs-app-secrets` doit fournir `MONGO_URI`
  et `JWT_SECRET` avant que les API puissent démarrer.
- cert-manager et ses CRD, contrôleur Ingress de classe `nginx`. Adapter le
  domaine d’exemple `pfs.example.com`, l’adresse ACME et le DNS pour tester HTTPS ;
  le certificat existant utilise Let's Encrypt staging, non approuvé des navigateurs.
  Ces paramètres n’empêchent pas le contrôle des rollouts par kubectl.

## Cohérence avec US07 et le code

| Composant | Démarrage / configuration effective | Service / sondes |
|---|---|---|
| Auth | Image backend commune ; uvicorn `auth_service.main:app`, `--port $(PORT)` développé par Kubernetes depuis `auth-config` ; CORS lu par FastAPI | auth-service:8001, HTTP /health |
| Task | Même image, `task_service.main:app`, `--port $(PORT)` depuis `task-config` ; CORS et MONGO_URI lus par le code | task-service:8002, HTTP /health |
| Frontend | CMD de l’image `node docker/start.cjs` ; PORT, HOSTNAME et URL internes depuis `frontend-config` | frontend:3000, HTTP / |
| MongoDB | Même image 8.0.38 et digest que Compose ; commande de l’image | mongodb:27017 headless, mongosh ping |

Les trois Deployments et leurs Services existants sont réutilisés. Les noms
référencés par l’Ingress, ServiceAccounts, capacités supprimées et racines en
lecture seule sont conservés. Les ports de Services et sondes restent alignés
sur les valeurs des ConfigMaps ; un changement de port demande de les adapter
ensemble. Après changement d’une ConfigMap, redémarrer le Deployment concerné.

Le frontend reçoit `AUTH_INTERNAL_URL=http://auth-service:8001` et
`TASK_INTERNAL_URL=http://task-service:8002`, au lieu des noms Compose auth/task.
Les chemins navigateur `/api/auth` et `/api/task` sont intégrés au build de
l’image, pas modifiables par une variable Kubernetes runtime. L’initContainer
copie `.next` dans un emptyDir appartenant au groupe 10001 : le script de
démarrage peut y écrire ses manifestes et Next.js son cache sans ouvrir la
racine du conteneur en écriture. Les clés Next.js sont générées par réplique ;
les fonctions Preview / Server Actions ne sont pas utilisées par l’application
actuelle. Leur activation avec plusieurs répliques nécessiterait des clés partagées
via le mécanisme secret `PFS_NEXT_RUNTIME_KEYS_FILE` documenté dans US08.

MongoDB conserve son volumeClaimTemplates ReadWriteOnce de **10Gi**, monté sur
**/data/db**. `/data/configdb` et `/tmp` sont temporaires. HOME=/tmp permet à
mongosh d’utiliser un emplacement inscriptible. Readiness et liveness exécutent
un ping et échouent si `ok` n’est pas vrai ; mongosh est présent dans cette image.

Task consomme **MONGO_URI**, Auth ne consomme actuellement aucun identifiant
MongoDB. Auth est encore un stub et ne lit pas JWT_SECRET ; sa référence Secret
est conservée pour le contrat existant, sans prétendre implémenter JWT.
Task ne lit pas JWT_SECRET non plus. Aucun identifiant n’est placé en ConfigMap.
Comme Compose US07, MongoDB local n’active pas l’authentification : pour ce
StatefulSet, MONGO_URI doit cibler `mongodb:27017` dans le namespace pfs. Des
identifiants dans l’URI ne configurent pas les utilisateurs du serveur. Une base
externe authentifiée exige une URI et une configuration serveur correspondantes ;
aucun compte root ni mot de passe factice n’est ajouté ici.
Les /health API vérifient le processus HTTP, pas la disponibilité de MongoDB.

## Images publiées

`latest` a été remplacé pour les deux images ECR et l’initContainer par
**sha-150c07ba35cf**, conformément au calcul `sha-${GITHUB_SHA:0:12}` de la CI.
La publication réussie du 25 novembre 2026 est attestée par le
[job 139472218692 du run 45689528682](https://github.com/laamri/grc-devsecops-pfs/actions/runs/45689528682/job/139472218692).
Le journal confirme push, relecture des digests distants et vérification du label
revision pour les deux images :

| Dépôt | Digest vérifié par la CI |
|---|---|
| pfs-backend | sha256:6d1cc99951fe9036552597570a86278e93fe467a1570f25b95bd239db600e70f |
| pfs-frontend | sha256:8b9c798b446bd6e9329e2dbec3e99524274191ba4f128ca5f60d36d3fec12cfb |

Le dernier run develop (46041196517) échoue : son SHA n’est pas utilisé.
La consultation directe ECR locale échoue avec NoCredentials ; la preuve de
publication vient du job CI et ne constitue pas un nouveau pull local.

## Validation du 27 novembre 2026

```powershell
kubectl kustomize k8s/base
# Python + PyYAML nécessaires pour le contrôle structurel uniquement :
python k8s/tests/test-manifests.py
```

| Critère | Résultat |
|---|---|
| 1. Workloads et Services des quatre composants | Rendu réussi : 3 Deployments, 1 StatefulSet, 4 Services ; sélecteurs, ports, namespace et références Ingress vérifiés. |
| 2. Readiness et liveness | Deux sondes présentes par composant ; ping exécuté avec succès dans l’image MongoDB exacte, UID 999, racine en lecture seule et capacités supprimées. Les sondes Kubernetes ne sont pas exécutées sur cluster. |
| 3. Configuration et secrets | Trois ConfigMaps rendues ; PORT consommé par les commandes uvicorn et Next.js ; références Secret conservées ; montage PVC 10Gi /data/db contrôlé dans le rendu. |
| 4. Déploiement opérationnel et persistance | **Bloqué** : `kubectl config current-context` retourne `current-context is not set` et get-contexts ne liste aucun contexte. Aucun apply ni rollout exécuté ; Running, Ready, redémarrages et PVC Bound non observés. La persistance effective reste à valider sur cluster. |

Le test structurel réussit pour les quatre composants. Un test Docker local
complémentaire du frontend **1.0.1 déjà en cache** valide copie d’initialisation,
UID 10001, racine en lecture seule, volume `.next` et réponse HTTP 200 ; il ne
qualifie pas à lui seul l’image CI sélectionnée. Le test MongoDB emploie le digest
exact du manifeste. Les conteneurs/volumes temporaires de ces tests ont été
supprimés. Aucun service AWS payant créé. `git diff --check` réussit.

## Validation réelle du 29 novembre 2026

Cette validation complète et remplace le blocage cluster du relevé précédent.
Branche `feature/SCRUM-30-manifestes-kubernetes`, sources applicatives de
`7e9f9de84dfc34800830a15401d929ba246d90bf`, arbre initial propre. Aucun écart
applicatif entre ces sources et `150c07ba35cf` pour backend, frontend et API
(`git diff 150c07ba35cf HEAD -- backend frontend auth_service task_service` vide).

### Cluster et configuration effectivement déployée

- Aucun contexte initial. Docker Desktop a été démarré ; moteur Linux 29.8.1.
  kind v0.33.0 installé dans un répertoire temporaire, cluster dédié
  `pfs-scrum30`, contexte explicitement passé à chaque commande :
  **kind-pfs-scrum30**, Kubernetes v1.37.0, un nœud Ready.
- StorageClass par défaut `standard`, provisionneur `rancher.io/local-path`,
  liaison `WaitForFirstConsumer`. Aucun cluster de production ni ressource AWS.
- `kubectl --context kind-pfs-scrum30 apply -k k8s/base` a bien été exécuté :
  ressources natives créées, mais échec global sur les quatre ressources CRD
  Certificate, Issuer, ExternalSecret et SecretStore, contrôleurs absents.
- Le pull ECR de `pfs-backend:sha-150c07ba35cf` échoue avec
  `no basic auth credentials` ; AWS CLI confirme `NoCredentials`.
  Les images frontend/backend ont donc été construites depuis les Dockerfiles
  et sources de `7e9f9de`, avec les chemins publics `/api/auth` et `/api/task`.
- Application réussie de **k8s/overlays/local** : mêmes workloads, répliques,
  sondes, ConfigMaps, Services, RBAC, sécurité et PVC que la base ; images
  `pfs-backend:scrum30-7e9f9de` et `pfs-frontend:scrum30-7e9f9de` chargées dans
  kind ; ressources AWS, cert-manager et Ingress exclues, annotation IRSA retirée.
  L'Ingress créé par le premier apply a été supprimé explicitement dans ce cluster.
- Secret `pfs-app-secrets` créé via stdin, JWT temporaire aléatoire, URI ciblant
  le Service MongoDB local sans authentification, conformément à US07.
  Aucune valeur sensible écrite dans le dépôt ou affichée.
- Le premier chargement groupé des images n'a pas abouti pour les applications.
  Les événements et `describe` ont identifié ImagePullBackOff ; chargements
  séparés puis redémarrage des trois Deployments ont résolu le problème.
  Les logs ont confirmé le démarrage de Next.js et les HTTP 200 des API.

Identifiants Docker locaux après build :

| Image | Identifiant |
|---|---|
| backend | sha256:c211657ac966f0489748ed676c775d316c9a142761d13c630a9aa74f85b3b8c3 |
| frontend | sha256:f0b3baf81b8c9365e4358ae9afc236c8445c3337aba9f3ae837aeb169eb36117 |
| MongoDB | sha256:d97fea17ccb8d004cd137be8dab54d70d0df11be69c9f422aefe4484c8414ab7 |

### Résultats observés

`python k8s/tests/test-manifests.py` et les deux rendus Kustomize réussissent.
`python k8s/tests/test-cluster.py kind-pfs-scrum30` contrôle le déploiement réel,
les réponses HTTP par DNS des Services et la persistance après recréation du Pod.

| Ressource / critère | Résultat |
|---|---|
| deployment/frontend | Rollout réussi, 2/2 Ready et Available |
| deployment/auth-service | Rollout réussi, 2/2 Ready et Available |
| deployment/task-service | Rollout réussi, 2/2 Ready et Available |
| statefulset/mongodb | Rollout réussi, 1/1 Ready |
| Pods | 7 Running et Ready ; compteurs à 0, initContainers compris, stables sur deux relevés espacés de 30 s |
| PVC data-mongodb-0 | Bound, 10Gi, RWO, standard ; PV pvc-00c3ff09-0c28-4f44-8a24-fabc95f77c2a |
| HTTP frontend / | 200 via http://frontend:3000/ depuis un Pod frontend |
| HTTP API /health | 200 et status=ok pour auth_service et task_service |
| Persistance | Marqueur us17_validation.proof relu après suppression/recréation de mongodb-0 ; PVC conservé |

Le cluster et le volume de test sont conservés pour inspection. La procédure
reproductible et les adaptations figurent dans `k8s/overlays/local/README.md`.
Le test ajoute une collection de validation uniquement dans cette base de test.

### Limites et checks CI

Le test qualifie l'application sur kind avec images construites localement,
pas le pull des images ECR, IRSA, External Secrets/AWS, Ingress ni TLS.
Ces intégrations restent à valider sur un cluster de test équipé et autorisé.

Les runs initiaux de la PR (46053691987, 46053683042) échouent sur les gates
Terraform et images. Les rapports téléchargés montrent quatre alertes Terraform
(AWS-0104 egress illimité, AWS-0164 IP publique par défaut), 106 occurrences
HIGH/CRITICAL backend et 10 frontend. Le dernier run develop 46041196517
échoue déjà sur ces deux mêmes jobs ; les Dockerfiles et Terraform n'ont pas
été modifiés par cette story. Aucun contrôle de sécurité n'a été désactivé.
Un job `Kubernetes manifests US17` est ajouté à la CI pour contrôler le contrat
de la base et le rendu de l'overlay local à chaque push/PR.
La PR reste en brouillon tant que tous les checks requis ne sont pas verts.
