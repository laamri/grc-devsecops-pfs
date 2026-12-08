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

Cette instrumentation nécessite encore une nouvelle version de l'image backend
commune à Auth et Task, son déploiement GitOps et les ServiceMonitors pour être
collectée dans le cluster. Les images déjà déployées restent inchangées à cette
étape. Le frontend et les métriques internes MongoDB nécessitent encore leur
instrumentation/exporter et leurs monitors.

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
