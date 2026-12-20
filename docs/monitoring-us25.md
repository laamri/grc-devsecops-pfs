# US25 / SCRUM-11 — Collecte des métriques Kubernetes et applicatives

**Projet :** GovernSecOps — PFS DevSecOps & GRC  
**Périmètre :** laboratoire Kubernetes kind, branche `scrum-11-us25`  
**Référence :** [commit d'intégration MongoDB Exporter `35f70e8`](https://github.com/laamri/grc-devsecops-pfs/commit/35f70e81a727430d5b79e7c2a127744bd9f0a95b)  
**Dépendance :** US18 / SCRUM-31 (déploiement applicatif GitOps).

## 1. Objectif et état de livraison

Collecter les métriques du cluster, des nœuds et de l'application PFS avec Prometheus, Node Exporter et kube-state-metrics. Les services applicatifs disposent également de métriques internes. L'installation et les configurations de scraping sont versionnées et déployées via Argo CD.

Dernier état local rapporté : **22/22 cibles UP**, deux Applications Argo CD `Synced / Healthy`, huit pods prêts dans `pfs`, MongoDB Exporter accessible et `mongodb_up = 1`. Aucun déploiement AWS n'a été réalisé pour cette US.

| Critère | État | Preuve / limite |
|---|---|---|
| CA1 — Prometheus et cibles UP | Validé localement | `count(up) = sum(up) = 22` selon le compte rendu de validation. |
| CA2 — CPU, mémoire, disque, réseau des nœuds | CPU et réseau confirmés ; compléter les preuves RAM/disque | Requêtes Node Exporter disponibles ci-dessous. |
| CA3 — Métriques des pods et services | Collecte opérationnelle localement | 7 pods métier observés (CPU, RAM, état) ; Auth/Task, frontend et exporter accessibles. Conserver aussi une preuve des métriques Auth sous trafic et des métriques internes Node.js dans Prometheus. |
| CA4 — Persistance après remplacement du pod | Configuré, test restant | PVC 10 GiB et rétention 15 jours déclarés ; la récupération d'échantillons historiques après remplacement du pod reste à démontrer. |

Ne pas assimiler une configuration présente à une preuve d'efficacité du contrôle. La validation EKS est distincte du laboratoire kind.

## 2. Architecture et responsabilités

```mermaid
flowchart TD
    Git[GitHub : manifestes et valeurs Helm] --> Argo[Argo CD : namespace argocd]
    Argo --> App[pfs-test / pfs-local]
    Argo --> Mon[monitoring / pfs-monitoring]
    App --> PFS[Namespace pfs : Frontend, Auth, Task, MongoDB, Exporter]
    Mon --> P[Namespace monitoring : Prometheus, Operator, ServiceMonitors]
    P -->|Scraping HTTP| PFS
    P -->|Scraping| K8s[Node Exporter, kube-state-metrics, kubelet/cAdvisor, composants Kubernetes]
    P --> TSDB[TSDB Prometheus : PVC 10 GiB]
```

Une seule installation Argo CD gère deux Applications : `pfs-test` déploie les workloads PFS et `monitoring` déploie le chart Helm et les ServiceMonitors. Les AppProjects limitent les sources, destinations et types de ressources autorisés. Dans kind, les deux namespaces partagent un même nœud.

| Source | Collecteur / instrumentation | Cibles attendues |
|---|---|---:|
| Infrastructure Kubernetes | kube-prometheus-stack : API server, etcd, scheduler, controller manager, kube-proxy, CoreDNS, kubelet/cAdvisor, Operator, Prometheus, Node Exporter, kube-state-metrics | 15 |
| Auth FastAPI | `prometheus-fastapi-instrumentator==8.1.0`, `8001/metrics` | 2 |
| Task FastAPI | Même image backend, `8002/metrics` | 2 |
| Frontend Next.js | `prom-client@15.1.3`, `9464/metrics` (processus Node.js) | 2 |
| MongoDB | Percona MongoDB Exporter `0.54.0`, `9216/metrics` | 1 |
| **Total (topologie actuelle)** | | **22** |

Les deux endpoints backend excluent `/health` et `/metrics` des statistiques HTTP et masquent `/metrics` dans Swagger (ce masquage n'est pas un contrôle d'accès). Le frontend active son serveur de métriques avec `PFS_METRICS_ENABLED=true` ; le port applicatif 3000 reste distinct. Le frontend expose les métriques de processus Node.js, pas des compteurs HTTP frontend personnalisés. L'exporter MongoDB est un Deployment séparé : pas de modification du StatefulSet ou de son PVC. Il active `--collector.diagnosticdata`.

Un Service Kubernetes fournit un accès stable aux pods. Un ServiceMonitor est une ressource déclarative lue par le Prometheus Operator : il sélectionne les Services via leurs labels, puis Prometheus scrape les endpoints découverts. Ce n'est ni un pod ni un proxy.

## 3. Fichiers à connaître

| Chemin | Rôle |
|---|---|
| `k8s/monitoring/values.yaml` | Configuration kube-prometheus-stack : chart 94.5.0 défini dans l'Application ; 1 Prometheus, 30 s de scraping/évaluation, rétention 15d, PVC 10 GiB `standard` RWO. Grafana et Alertmanager désactivés pour US25. |
| `k8s/gitops/monitoring-project.yaml` | AppProject `pfs-monitoring`. |
| `k8s/gitops/monitoring-application.yaml` | Application `monitoring`, sources Helm et Git, dossier des ServiceMonitors. |
| `k8s/gitops/project.yaml`, `application.yaml` | AppProject `pfs-local`, Application `pfs-test`. Le manifeste applicatif référence `develop`, modifié temporairement dans le cluster de test. |
| `k8s/monitoring/servicemonitors/` | Quatre ServiceMonitors et leur `kustomization.yaml` : Auth, Task, frontend, MongoDB Exporter. |
| `k8s/base/workloads.yaml` | Labels des Services Auth/Task/frontend ; port metrics 9464 et variable d'activation frontend. |
| `k8s/overlays/local/kustomization.yaml` | Images locales et inclusion du Deployment/Service exporter ; retrait des dépendances AWS/TLS pour kind. |
| `k8s/overlays/local/mongodb-exporter.yaml` | Exporter non-root, racine en lecture seule, capacités supprimées, image fixée par digest. |
| `k8s/kind/monitoring-cluster.yaml` | Configuration du laboratoire exposant les endpoints de métriques des composants de contrôle sur le réseau du nœud. |
| `auth_service/main.py`, `task_service/main.py` | Instrumentation FastAPI. |
| `backend/requirements.in`, `backend/requirements.lock` | Dépendances backend et hashes ; conserver également les dépendances CI alignées. |
| `frontend/instrumentation.ts`, `frontend/instrumentation.node.ts`, `frontend/package*.json` | Instrumentation Node.js et dépendances verrouillées. |

Les ServiceMonitors sont dans `monitoring`, portent le label `release: monitoring` et sélectionnent les Services dans `pfs`. Ils utilisent le **nom** du port (`http` pour FastAPI, `metrics` pour frontend/exporter). Le nom du Service devient disponible via le label Prometheus `service`.

## 4. Reprendre l'environnement local

### Cluster déjà disponible (cas recommandé)

Prérequis : Git, Docker Desktop démarré, kind, kubectl, accès aux dépôts Git/Helm et Docker Hub ; Argo CD installé conformément à US18. Les commandes suivantes sont prévues pour PowerShell depuis la racine du dépôt. Toujours vérifier le contexte avant une modification.

```powershell
$ctx = 'kind-pfs-scrum30'
kubectl --context $ctx get nodes
kubectl --context $ctx get applications -n argocd
kubectl --context $ctx get pods -n pfs
kubectl --context $ctx get pods -n monitoring
kubectl --context $ctx get pvc -n monitoring
```

Sur un cluster déjà synchronisé et en état de marche, aucune réinstallation ni reconstruction d'image n'est nécessaire pour accéder aux métriques :

```powershell
kubectl --context $ctx port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
```

Interfaces : [Prometheus Query](http://localhost:9090/query), [Targets](http://localhost:9090/targets). Garder le port-forward actif dans un terminal séparé ; ne pas le publier sur toutes les interfaces.

### Reproduction sur un nouveau cluster (sans AWS)

Ne pas supprimer le cluster existant pour suivre cette procédure. La configuration kind ci-dessous est versionnée, mais une recréation complète à partir de zéro avec ce fichier n'a pas été attestée dans les résultats transmis. Le fichier ne fixe pas encore l'image `kindest/node` par digest ; documenter les versions utilisées pour une reproduction stricte.

```powershell
git switch scrum-11-us25
git pull --ff-only
kind create cluster --name pfs-scrum30 --config k8s/kind/monitoring-cluster.yaml --wait 180s
$ctx = 'kind-pfs-scrum30'
```

Sur ce nouveau cluster, installer Argo CD selon US18. Vérifier la StorageClass `standard` et créer le namespace `pfs` ainsi que le Secret local `pfs-app-secrets` (`MONGO_URI=mongodb://mongodb:27017/`, `JWT_SECRET` généré localement). Ne jamais commiter de Secret en clair. L'overlay local retire External Secrets et Ingress/TLS ; il ne convient pas à la production.

Construire les images depuis le code US25 et les charger avant que l'Application les déploie :

```powershell
docker build -f backend/Dockerfile -t pfs-backend:us25-metrics-v1 .
docker build -t pfs-frontend:us25-metrics-v1 frontend
kind load docker-image --name pfs-scrum30 pfs-backend:us25-metrics-v1 pfs-frontend:us25-metrics-v1
docker exec pfs-scrum30-control-plane crictl pull docker.io/percona/mongodb_exporter@sha256:934e9db87e85e0fa63654e73c3504845993a254e898783ca905e65a68848b5a4
```

`crictl pull` contourne l'erreur `content digest not found` observée avec `kind load docker-image` pour l'image publique Percona. Kubernetes peut également la récupérer directement du registre. Les tags locaux doivent correspondre au rendu Kustomize ; éviter de réutiliser un tag pour un code différent.

Créer les AppProjects, puis les Applications Argo CD. Pour `pfs-test`, préparer une copie temporaire du manifeste `application.yaml` dont `spec.source.targetRevision` vaut `scrum-11-us25` avant de l'appliquer, afin de ne pas déployer par erreur `develop`. Ne pas changer les champs `status`.

```powershell
kubectl --context $ctx apply -f k8s/gitops/project.yaml
kubectl --context $ctx apply -f k8s/gitops/monitoring-project.yaml
# Appliquer la copie temporaire de application.yaml pointant vers scrum-11-us25.
kubectl --context $ctx apply -f k8s/gitops/monitoring-application.yaml
```

Les deux Applications doivent finalement être `Synced / Healthy`, sur le commit Git attendu. Vérifier les rollouts et les métriques après au moins un cycle de scraping. L'Application monitoring utilise plusieurs sources : `.status.sync.revisions` contient la version Helm et le SHA Git.

## 5. Requêtes PromQL réutilisables (Grafana, alertes, preuves)

| Besoin | Requête |
|---|---|
| Nombre total de cibles | `count(up)` |
| Cibles disponibles | `sum(up)` |
| Cibles indisponibles | `up == 0` |
| CPU nœud (%) | `100 * (1 - avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])))` |
| RAM nœud (%) | `100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)` |
| Disque racine utilisé (%) | `100 * (1 - node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"})` |
| Réseau reçu (octets/s) | `rate(node_network_receive_bytes_total{device!="lo"}[5m])` |
| CPU pod (mCPU) | `sum by(pod) (rate(container_cpu_usage_seconds_total{namespace="pfs",container!="",container!="POD"}[5m])) * 1000` |
| RAM pod (MiB) | `sum by(pod) (container_memory_working_set_bytes{namespace="pfs",container!="",container!="POD"}) / 1024 / 1024` |
| Pods Running | `kube_pod_status_phase{namespace="pfs",phase="Running"} == 1` |
| Disponibilité backend | `up{namespace="pfs",service="auth-service"}` ; idem `task-service` |
| Requêtes HTTP par service et statut | `sum by(service,status) (http_requests_total{namespace="pfs"})` |
| Débit HTTP (req/s) | `sum by(service) (rate(http_requests_total{namespace="pfs"}[5m]))` |
| Heap Node.js (MiB) | `nodejs_heap_size_used_bytes{namespace="pfs",service="frontend"} / 1024 / 1024` |
| Event loop lag (ms) | `nodejs_eventloop_lag_seconds{namespace="pfs",service="frontend"} * 1000` |
| Exporter MongoDB accessible | `up{namespace="pfs",service="mongodb-exporter"}` |
| MongoDB accessible par l'exporter | `mongodb_up{namespace="pfs",service="mongodb-exporter"}` |

Latence P95 backend (ms, après trafic et suffisamment d'échantillons) :

```promql
histogram_quantile(0.95,
  sum by(service,le) (
    rate(http_request_duration_seconds_bucket{namespace="pfs"}[5m])
  )
) * 1000
```

`up = 1` signifie que le scraping réussit ; `up = 0` signifie qu'il échoue. Un résultat vide peut indiquer une cible non découverte, un mauvais filtre ou l'absence d'échantillons. Les compteurs HTTP exigent du trafic réel ; les sondes `/health` et les scrapes `/metrics` sont exclus des statistiques FastAPI.

## 6. Ajouter une cible de monitoring pour les prochaines US

1. Exposer des métriques dans le service (instrumentation ou exporter) et définir le port nommé dans le Service Kubernetes.
2. Ajouter un label au Service et créer un ServiceMonitor dans `k8s/monitoring/servicemonitors/` avec `release: monitoring`, `namespaceSelector.matchNames: [pfs]`, le label cible et le port nommé.
3. Référencer le nouveau fichier dans le `kustomization.yaml` du dossier.
4. Vérifier localement : `kubectl kustomize k8s/monitoring/servicemonitors` puis `kubectl --context kind-pfs-scrum30 apply --server-side --dry-run=server -k k8s/monitoring/servicemonitors`. Le dry-run valide sans créer les ressources.
5. Commit/push sur la branche surveillée. Argo CD détecte le commit et synchronise automatiquement. Vérifier le SHA synchronisé et les cibles dans Prometheus ; ne pas modifier les ressources gérées manuellement.

Argo CD ne construit pas les images. Si le code change, construire/publier ou charger l'image avant de modifier sa référence dans Git. L'ajout d'une ressource dans un dossier surveillé ne nécessite pas de modifier l'Application Argo CD.

## 7. Clôture et preuves de persistance (CA4)

La rétention `15d` et le PVC `10Gi` sont configurés ; le test suivant est recommandé avant de déclarer CA4 validé. Le remplacement du seul pod Prometheus entraîne une brève interruption du monitoring (une seule réplique). Ne jamais supprimer le PVC/PV ni le cluster.

- Avant : enregistrer le UID du pod Prometheus, le UID du PVC et le nom du PV ; vérifier `storageRetention` via `http://localhost:9090/api/v1/status/runtimeinfo`.
- Interroger `mongodb_up{namespace="pfs",service="mongodb-exporter"}[5m]` à un timestamp fixe via `/api/v1/query?query=...&time=...` ; sauvegarder la réponse non vide.
- Supprimer uniquement le pod `prometheus-monitoring-kube-prometheus-prometheus-0` dans `monitoring`. Attendre sa recréation par le StatefulSet et relancer le port-forward.
- Rejouer exactement la même requête au même timestamp. Comparer les échantillons (timestamps et valeurs), vérifier que le UID du pod a changé, que PVC et PV sont identiques et que 22/22 cibles reviennent UP.

Un test court prouve la conservation des données pendant un remplacement du pod, pas 15 jours complets de rétention ni la survie à une destruction du cluster.

## 8. Passation et limites de production

- **Grafana / dashboards :** réutiliser le Prometheus existant comme datasource interne (`http://monitoring-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090`). Grafana est actuellement désactivé ; son activation devra être versionnée et les droits AppProject adaptés si nécessaire.
- **Alertes :** réutiliser les labels `namespace`, `service`, `pod` et les métriques `up`, `mongodb_up`, CPU, RAM, HTTP et latence. Alertmanager est désactivé. Définir règles, seuils et notification dans la US dédiée.
- **Stockage :** surveiller l'espace disque TSDB et le nombre de séries ; MongoDB Exporter a produit 3 464 noms de métriques distincts lors du test. Mesurer les besoins avant d'activer davantage de collecteurs ou de retenir 15 jours en production. `standard`/local-path dans kind ne garantit pas la conservation après destruction du nœud/cluster.
- **EKS :** adapter la StorageClass à EBS CSI (par ex. une classe gp3 réellement configurée), la taille du volume, les images ECR instrumentées et les cibles control-plane selon les métriques disponibles dans EKS. Ne pas reproduire l'ouverture des endpoints kind (`0.0.0.0`) en production ; etcd et kube-proxy locaux ont été ouverts uniquement pour le laboratoire. Ne pas exposer `/metrics` backend via les routes publiques de l'Ingress ; restreindre le réseau et protéger les endpoints. `include_in_schema=False` ne suffit pas. L'exporter local sans authentification doit être adapté avec un compte MongoDB dédié, droits minimaux et Secret ; aucun identifiant dans Git.
- **Fusion :** après validation, passer les références GitOps vers la branche cible convenue (normalement `develop`) une fois les changements fusionnés ; vérifier les deux Applications. Le manifeste monitoring référence encore `scrum-11-us25` ; le `pfs-test` live a été modifié temporairement. Vérifier les scans CI et les permissions avant la fusion. L'avertissement npm concernant le remplacement éventuel de `prom-client` est à examiner séparément, sans changer la dépendance validée sans test.

## 9. Éléments de preuve et références

Commits : [correction du mapping images](https://github.com/laamri/grc-devsecops-pfs/commit/2c6718dc2463bfe4766d3d545938e36c57824274), [ServiceMonitors FastAPI](https://github.com/laamri/grc-devsecops-pfs/commit/201684ed5ac676030448103318cf485a4a1575f1), [instrumentation frontend](https://github.com/laamri/grc-devsecops-pfs/commit/99022bf284eb094695758bcc1e0f0ebda1eba2a4), [MongoDB Exporter](https://github.com/laamri/grc-devsecops-pfs/commit/35f70e81a727430d5b79e7c2a127744bd9f0a95b).

Rapports locaux signalés par Codex : `reports/us25-frontend-metrics.json`, `reports/us25-mongodb-exporter/validation.json`. Leur contenu et leur présence dans Git n'ont pas été vérifiés ; ne pas les présenter comme preuves versionnées sans contrôle. Conserver des captures Targets/PromQL, les résultats CA2/CA4 et les SHA de synchronisation dans un dossier de preuves convenu (par exemple `docs/evidence/us25/`), après vérification de l'absence de secrets ou d'informations sensibles. Ajouter un lien vers ce document dans `docs/README.md` et SCRUM-11.

Documentation complémentaire : [US17 — manifestes](kubernetes-us17.md), [Prometheus](https://prometheus.io/docs/prometheus/latest/querying/basics/), [Prometheus Operator](https://prometheus-operator.dev/), [Argo CD](https://argo-cd.readthedocs.io/), [Percona MongoDB Exporter](https://github.com/percona/mongodb_exporter).
