# Configuration locale de collecte des métriques

Configuration initiale pour **kind**, chart `kube-prometheus-stack` **94.5.0**,
release et namespace `monitoring`. Aucune dépendance AWS.

`values.yaml` active Prometheus, Node Exporter, kube-state-metrics, API Server,
CoreDNS et kubelet/cAdvisor. cAdvisor fournit les métriques de ressources des
conteneurs, y compris ceux de `pfs`. Le code des deux services FastAPI expose
désormais `/metrics` avec `prometheus-fastapi-instrumentator==8.1.0` : compteurs
HTTP et histogrammes de durée, en excluant `/health` et `/metrics` des statistiques
HTTP. L'endpoint est absent du schéma OpenAPI. Le verrou de production inclut
la bibliothèque et `prometheus-client`, avec leurs hashes SHA-256.

L'image backend commune `pfs-backend:us25-metrics-v1` et les ServiceMonitors Auth
et Task assurent désormais la collecte des quatre pods backend. Les métriques
internes MongoDB nécessitent encore un exporter et son monitor.

Le frontend utilise `prom-client@15.1.3` via le hook Next.js `instrumentation.ts`.
Le serveur Node.js dédié expose uniquement `GET /metrics` sur **9464**, lorsque
`PFS_METRICS_ENABLED=true`. Aucun endpoint `/metrics` n'est ajouté au port
applicatif 3000. Cette étape collecte les métriques par défaut du processus
(CPU, mémoire, heap, event loop, GC), sans compteurs HTTP personnalisés.
Le Service frontend expose les ports `http` et `metrics` ; son ServiceMonitor
sélectionne `app: frontend` dans `pfs` et collecte le port nommé `metrics` toutes
les 30 secondes. Les deux fichiers d'instrumentation sont explicitement inclus
dans la liste autorisée du `.dockerignore`.

L'image frontend préparée est `pfs-frontend:us25-metrics-v1`, utilisée aussi par
l'initContainer dans le rendu local. La collecte des deux pods frontend ne peut
être annoncée opérationnelle qu'après commit/push, synchronisation Argo CD et
vérification des nouvelles cibles. Le port de monitoring est indépendant du
port transmis par l'Ingress. Le mécanisme des clés runtime reste inchangé.

Valider l'image standalone sans déployer dans Kubernetes :

```powershell
node --test scripts/test_next_runtime.cjs
python scripts/validate_frontend_metrics.py pfs-frontend:us25-metrics-v1 reports/us25-frontend-metrics.json
```

Le second test crée uniquement des conteneurs et un volume Docker temporaires,
vérifie l'activation/désactivation du serveur, le format des métriques, les 404
sur les routes/méthodes non prévues, l'UID 10001 avec racine en lecture seule et
les clés runtime, puis nettoie ses propres ressources. Il n'accède à aucune base.
Npm signale que `prom-client` est remplacé par `@prometheus-io/client` ; la version
15.1.3 demandée est conservée, sans migration de bibliothèque dans cette étape.

La collecte et l'évaluation ont un intervalle de **30 s**. Prometheus demande un
PVC **10 Gi**, `ReadWriteOnce`, StorageClass locale `standard`, avec une rétention
de **15 jours**. La capacité doit être surveillée et adaptée au volume réel de
séries ; 10 Gi ne garantit pas de contenir quinze jours pour toute charge.
La persistance doit encore être vérifiée après déploiement et recréation du pod.
Le stockage local ne constitue pas une sauvegarde après suppression du cluster.

Grafana et Alertmanager sont désactivés dans cette étape. Les autres paramètres
non surchargés conservent les valeurs par défaut du chart, notamment les règles
et les scrapes scheduler, controller-manager, etcd et kube-proxy. Les quatre
écoutes internes ont été corrigées sur le cluster kind existant : voir le
[diagnostic, les modifications et le retour arrière](kind-listeners.md).
Le montage racine de Node Exporter utilise
la propagation par défaut `HostToContainer`, à vérifier avec Docker Desktop.
Ses métriques décrivent le nœud Linux kind, pas l'hôte Windows.

Prometheus découvre les ServiceMonitors du namespace `monitoring`, portant les
labels de la release Helm. Ces monitors peuvent cibler des Services d'autres
namespaces selon leur propre `namespaceSelector`.

## Générer les manifestes sans installation

Depuis la racine du dépôt, sous PowerShell :

```powershell
helm template monitoring prometheus-community/kube-prometheus-stack --version 94.5.0 --namespace monitoring --kube-version 1.37.0 --include-crds -f k8s/monitoring/values.yaml > "$env:TEMP/monitoring-rendered.yaml"
if ($LASTEXITCODE -ne 0) { throw 'Echec du rendu Helm' }
Get-Item "$env:TEMP/monitoring-rendered.yaml"
```

Ce test vérifie le rendu Helm. Il n'installe rien et ne vérifie ni les cibles UP,
ni le provisionnement du PVC, ni la persistance réelle. Le fichier généré reste
temporaire ; les sources à versionner sont les valeurs et les manifestes GitOps.

Le déploiement Argo CD est défini par `../gitops/monitoring-application.yaml` et
`../gitops/monitoring-project.yaml` : chart/version épinglés, source de ces
valeurs dans Git et projet autorisant le namespace `monitoring`, les CRD et le
RBAC nécessaires. Le projet applicatif `pfs-local` seul ne suffit pas.
Le namespace devra aussi permettre les accès hôte de Node Exporter ; les règles
Pod Security `restricted` du namespace applicatif `pfs` ne sont pas compatibles
avec ce DaemonSet. Ne pas appliquer ces manifestes manuellement ni lancer
`helm install` : le déploiement doit rester réalisé par Argo CD.
