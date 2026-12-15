# Grafana — dashboards infrastructure et API RED as-code

Cette livraison réutilise **le Deployment `pfs-grafana` de US27**, dans
`pfs-logging`, et **le Prometheus de US25**, dans `monitoring`. Elle ne déploie
pas de second Grafana, n'active pas celui du chart kube-prometheus-stack et ne
change ni application, ni exporter, ni Application Argo CD.

## État du laboratoire et de cette correction

Le 15 décembre 2026, Grafana 13.4.0, Loki et Fluent Bit sont déployés dans le
cluster `kind-pfs-scrum30`. Grafana et Loki résident dans `pfs-logging`, Fluent
Bit dans `pfs-log-agent`. Le namespace `pfs-logging` n'est donc plus absent.
L'audit MCP a confirmé l'accès authentifié, les deux datasources saines, les
deux dashboards provisionnés et la lecture de journaux applicatifs dans Loki.
L'API Grafana refuse la recherche anonyme avec HTTP 401.

Les corrections RED et de présentation présentes dans les JSON locaux attendent
la revue et l'accord de déploiement : le Grafana en cours exécute encore les
dashboards de l'audit. Les fichiers JSON ne sont pas encore suivis par Git ;
aucun commit ni push n'est effectué avant la revue. La validation des nouvelles
requêtes contre Prometheus ne constitue pas un déploiement des dashboards.

## Sources de données et accès

| Nom | UID stable | URL interne | Source par défaut |
| --- | --- | --- | --- |
| PFS Loki | `pfs-loki` | `http://pfs-loki:3100` | Oui, inchangée |
| PFS Prometheus | `pfs-prometheus` | `http://monitoring-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090` | Non |

Les dashboards référencent explicitement `pfs-prometheus` : ils ne dépendent pas
du choix de datasource par défaut. Les deux sources restent non éditables dans
l'interface. Le mot de passe admin reste fourni par le Secret externe à Git
`pfs-grafana-admin`, clé `password`. Accès anonyme et inscription restent désactivés.

Après déploiement de la pile US27, depuis la racine du dépôt :

```powershell
$ctx = 'kind-pfs-scrum30'
kubectl --context $ctx -n pfs-logging get deployment pfs-grafana
kubectl --context $ctx -n pfs-logging rollout status deployment/pfs-grafana --timeout=180s
kubectl --context $ctx -n pfs-logging port-forward --address 127.0.0.1 svc/pfs-grafana 3300:3000
```

Ouvrir `http://127.0.0.1:3300`, s'authentifier avec le compte admin US27 puis
ouvrir le dossier **PFS Observability**. Aucun import JSON manuel n'est requis.
L'accès décrit est local ; il ne publie pas une interface sur Internet.

## Tableaux de bord

| Dashboard | UID | Fichier |
| --- | --- | --- |
| GovernSecOps / Kubernetes Infrastructure | `pfs-infrastructure` | `k8s/logging/dashboards/infrastructure.json` |
| GovernSecOps / Backend API RED | `pfs-application-red` | `k8s/logging/dashboards/application-red.json` |

### Infrastructure

- **Cluster CPU** : moyenne d'utilisation des cœurs des nœuds sélectionnés,
  `node_cpu_seconds_total`, en %. Ce n'est pas le pourcentage des requests CPU.
- **Cluster memory** : `1 - MemAvailable / MemTotal`, pondéré par les capacités
  mémoire des nœuds sélectionnés, en %.
- **Ready nodes / Node readiness** : `kube_node_status_condition`, Ready=true.
- **Node CPU / memory** : mêmes métriques Node Exporter, ventilées par nœud.
- **Running pods / Pod phase** : `kube_pod_status_phase`, avec une ligne par phase
  active. Pending, Failed, Succeeded et Unknown ne sont pas assimilés à Running.
- **Pod CPU** : `container_cpu_usage_seconds_total`, dérivée et agrégée par pod,
  en **mCPU** (1 cœur = 1000 mCPU).
- **Pod memory** : `container_memory_working_set_bytes`, affichage en octets avec
  adaptation d'unité par Grafana.
- **Container restarts** : `kube_pod_container_status_restarts_total`, total des
  conteneurs principaux par pod et `increase` sur la période sélectionnée.
  Les initContainers ne sont pas inclus. `increase` peut produire une estimation
  fractionnaire à cause de l'extrapolation Prometheus.

Les KPI globaux affichent uniquement leur valeur sous un titre lisible, sans
reprendre l'expression PromQL. Les cartes de percentiles conservent le nom du
service. Le tableau des pods occupe toute la largeur avec colonnes Namespace,
Pod et Status, couleurs de phase et tri par pod. Les légendes des courbes
conservent le contexte utile et la dernière valeur, sans moyenne supplémentaire.

Filtres : **Namespace**, **Node**, **Pod**, multisélection et option All. Le
namespace initial est `pfs`. Les panneaux cluster/nœuds suivent seulement Node ;
les panneaux pods suivent les trois filtres. `kube_pod_info` relie les pods à
leur nœud. `node_uname_info.nodename` est relié au nom du nœud Kubernetes ; cette
égalité a été vérifiée dans le laboratoire kind. Adapter ce rapprochement si une
autre plateforme utilise des noms d'hôtes différents. Aucun label `cluster`
inexistant n'est inventé : « cluster » désigne le périmètre de ce Prometheus.
Sur kind, la vue CPU/mémoire de Node Exporter est celle du nœud Linux/VM Docker,
pas une mesure directe de l'hôte Windows. Les seuils visuels CPU/RAM 70/90 % et
erreurs HTTP 1/5 % sont des repères d'affichage, pas des règles d'alerte ni des SLO.

### API RED — Auth et Task

Ce dashboard couvre uniquement **Auth Service et Task Service**. Le frontend
expose des métriques Node.js, mais aucun compteur de trafic HTTP ; il n'est pas
inclus dans le RED. Aucun changement de code applicatif n'est nécessaire.

- **Rate** : `rate(http_requests_total[$__rate_interval])`, agrégé par `service`,
  en **requêtes/s**. Les répliques d'un même service sont additionnées.
- **Errors 5xx** et **Errors 4xx** sont séparés, en requêtes/s et en %. Les
  statuts sont les classes `status="5xx"` et `status="4xx"`, pas `500` et `400`.
  Le pourcentage global est pondéré par le trafic, pas une moyenne des pourcentages.
- **Duration** : P50, P95 et P99 calculés sur les taux des buckets
  `http_request_duration_seconds_bucket`, agrégés par `service,le` avant
  `histogram_quantile`. Les résultats sont convertis en **millisecondes**.
- **Scrape availability** : pourcentage des répliques dont `up=1`, distinct du
  taux de succès des requêtes HTTP. Le panneau signale une indisponibilité partielle.

Le filtre **Backend service** propose uniquement `auth-service` et `task-service`.
La période et le zoom temporel Grafana s'appliquent aux courbes. La datasource
déclare un intervalle de 30 s pour que `$__rate_interval` reste adapté au scraping.
Les cartes de synthèse sont des requêtes instantanées : une ancienne valeur de
la période ne doit pas être présentée comme la valeur actuelle.

**Interprétation des absences et des zéros :**

- Un service dont toutes les répliques découvertes sont saines, sans compteur
  de requêtes observé, affiche **0 req/s**. Une réplique saine sans compteur
  initialisé contribue zéro même si une autre réplique a déjà du trafic.
- Une classe d'erreur absente devient 0 seulement si le total de trafic est
  mesurable et le service disponible.
- Avec trafic nul, les pourcentages d'erreurs et les latences restent sans
  échantillon : **No traffic / no data**, plutôt qu'un pourcentage indéfini ou 0 ms.
- Une cible absente n'est pas transformée en faux zéro. Une réplique découverte
  DOWN rend son service incomplet : pas de total RED présenté comme complet.
  La carte Scrape availability reste disponible pour expliquer l'absence.
- **Chaque série de compteur présente**, avec son jeu complet de labels
  (réplique, handler, statut, etc.), doit avoir au moins deux échantillons dans
  `$__rate_interval`, avant toute agrégation par service. Le test utilise
  `count_over_time` et conserve aussi le cas d'un compteur présent dans le
  lookback mais sans échantillon dans la fenêtre de taux.
- Si une série se réchauffe, les valeurs RED de son service restent absentes,
  y compris lorsqu'une autre réplique fournit déjà un taux. Un nouveau compteur
  5xx ne peut donc pas devenir un faux 0 % par agrégation avec une série stable.
  Les totaux globaux exigent que tous les services découverts sélectionnés soient
  mesurables. Une classe entière absente reste distincte d'une série existante
  qui manque encore d'échantillons. Les buckets et compteurs de durée sont aussi
  contrôlés avant le calcul des percentiles.
- Les sondes `/health` et les scrapes `/metrics` sont exclus de l'instrumentation
  HTTP FastAPI. Sans autre trafic, les panneaux RED peuvent donc être vides.

Les buckets réellement observés sont **0.1, 0.5, 1 seconde et +Inf**. Les
percentiles sont des estimations grossières, surtout pour les requêtes rapides.
La zone +Inf ne permet pas de distinguer finement les durées supérieures au
dernier bucket fini. Ne pas interpréter un P99 affiché comme une mesure exacte
ou un SLO haute résolution. Cette US ne change pas les buckets du backend.

## Provisioning et propagation des changements

`k8s/logging/dashboard-providers.yaml` déclare le provider fichier et le dossier
de UID `pfs-observability`. Kustomize génère trois ConfigMaps Grafana :

1. Datasources, montées dans `/etc/grafana/provisioning/datasources`.
2. Provider, monté dans `/etc/grafana/provisioning/dashboards`.
3. JSON, montés dans `/etc/grafana/dashboards`.

Les montages sont en lecture seule, sans `subPath`. Les suffixes de hash
Kustomize sont conservés : modifier un JSON ou le provisioning change le nom
du ConfigMap référencé dans le Deployment et déclenche son rollout **lorsque
le nouveau rendu est déployé**. Grafana scrute aussi les fichiers toutes les
30 s ; cette valeur force le polling et évite de dépendre des événements de
fichiers lors des mises à jour de ConfigMaps. Les éditions UI des dashboards
provisionnés sont désactivées. Les UID stables maintiennent les liens entre
dashboard, dossier et datasource.

La base Grafana reste sur l'`emptyDir` existant : aucun PVC n'est ajouté. Les
dashboards de cette US sont recréés depuis Git et les ConfigMaps au démarrage.
Les dashboards manuels, sessions et préférences non décrits dans Git ne sont
pas sauvegardés par cette solution.

**Impact à approuver avant déploiement :** modifier les JSON change le hash du
ConfigMap et la référence dans le template du Deployment. Appliquer le nouveau
rendu remplacera donc le pod Grafana. Son SQLite réside dans cet `emptyDir` :
les comptes de service et leurs tokens, dont le token Editor utilisé par MCP,
seront perdus avec l'ancien pod. Les sessions existantes seront également
invalidées. Le Secret Kubernetes `pfs-grafana-admin` reste présent ; le compte
admin sera réinitialisé depuis ce Secret. Après remplacement, recréer le compte
de service Editor et son token dans Grafana, puis mettre à jour le secret Docker
MCP hors Git. Ne pas installer de renderer ni ajouter de PVC pour cette US.

Référence : [provisioning Grafana](https://grafana.com/docs/grafana/latest/administration/provisioning/).

## Validation locale sans mutation du cluster

Prérequis : Python avec PyYAML et kubectl. Aucun nouveau Grafana ni serveur
Prometheus n'est lancé par le validateur.

```powershell
python -B scripts/validate_grafana_dashboards.py
python -B scripts/validate_grafana_dashboards.py --context kind-pfs-scrum30 --report reports/grafana-dashboards-validation.json
git diff --check
```

Le premier contrôle vérifie JSON/YAML, rendu Kustomize, UID, références de
ConfigMaps, montages, conservation de Loki et des paramètres de sécurité.
Le second exécute les requêtes des panneaux contre Prometheus et vérifie les
filtres. Il teste aussi les règles RED avec des vecteurs synthétiques évalués
par le moteur PromQL : aucune série synthétique n'est écrite dans Prometheus
et aucune panne applicative n'est provoquée. Les cas couvrent notamment erreurs,
trafic nul, absence de cible, cible DOWN et compteurs en phase de démarrage.
Les régressions utilisent plusieurs séries par réplique et plusieurs répliques
par service : compteur total ou erreur en démarrage, handler nouveau, première
valeur zéro, série hors fenêtre, réplique sans compteur, réplique DOWN et
pondération des erreurs. Les fixtures sont des expressions PromQL constantes,
pas des séries écrites dans Prometheus.
Ces tests ne remplacent pas la vérification de l'interface Grafana.

Résultat de la correction du 15 décembre : JSON/YAML/Kustomize et les 27 requêtes
de panneaux passent. Les huit cas historiques RED, les agrégats pondérés et les
12 scénarios multi-séries/multi-répliques (72 assertions) passent contre le moteur
PromQL local. Le contrôle couvre aussi les histogrammes au repos ou en démarrage.
Le validateur utilise un proxy localhost temporaire limité à l'endpoint de
requête Prometheus et des corps POST pour éviter la limite de longueur des
commandes Windows ; ce proxy est arrêté à la fin, sans mutation du cluster.
Grafana MCP a également exécuté les 27 nouvelles expressions et confirmé les
deux régressions corrigées et le cas réplique saine sans compteur, sans modifier
les dashboards déployés. Le rapport local est
`reports/grafana-final-correction-validation.json` (ignoré par Git).

## Déployer uniquement les changements Grafana après revue

**Prérequis : US27 déjà déployée, namespace et Secret admin existants.** Ces
prérequis sont maintenant présents dans le laboratoire. Les commandes suivantes
ne créent pas de namespace et ne réinstallent pas Loki ou Fluent Bit. L'accord
doit porter explicitement sur le remplacement du pod et la perte du token MCP.

```powershell
$ctx = 'kind-pfs-scrum30'
kubectl --context $ctx get namespace pfs-logging
if ($LASTEXITCODE -ne 0) { throw 'Reprendre US27 avant de deployer ces changements Grafana' }
kubectl --context $ctx -n pfs-logging get secret pfs-grafana-admin -o name
if ($LASTEXITCODE -ne 0) { throw 'Le Secret admin US27 doit etre fourni hors Git' }

# Rendu limité au Deployment/Service/NetworkPolicy Grafana et à ses trois ConfigMaps.
python -B scripts/validate_grafana_dashboards.py --render-grafana |
  kubectl --context $ctx apply --dry-run=server -f -

$before = (kubectl --context $ctx -n pfs-logging get pods -l app=pfs-grafana -o json | ConvertFrom-Json).items[0].metadata.uid

# APRES accord explicite sur le remplacement/perte du token et sauvegarde des dashboards manuels :
python -B scripts/validate_grafana_dashboards.py --render-grafana |
  kubectl --context $ctx apply -f -
kubectl --context $ctx -n pfs-logging rollout status deployment/pfs-grafana --timeout=180s
```

La pile locale a été installée par `kubectl-client-side-apply` : conserver ce
mode pour ce déploiement ciblé. Le dry-run server-side apply a signalé des
avertissements non bloquants de migration de l'annotation last-applied ; aucune
migration ni prise de contrôle forcée n'est nécessaire. Ne pas forcer un conflit
de gestion de champs. Ne pas appliquer un rendu complet de la pile
logging pour tester uniquement ce changement. Aucun mot de passe n'est inclus
dans les manifestes rendus par `--render-grafana`.

Le Service Prometheus et son namespace ont été vérifiés. Aucune NetworkPolicy
n'était présente dans `monitoring` ; la politique Grafana existante ne filtre
que l'ingress, pas l'egress. Aucune ouverture réseau supplémentaire n'est donc
ajoutée. La connexion depuis Grafana a été validée pour Prometheus et Loki.

## Vérifier l'authentification, les datasources et les dashboards

Garder le port-forward `3300:3000` actif dans un autre terminal. Les commandes
suivantes utilisent **PowerShell 7**, un mot de passe saisi à l'invite et seulement
le port-forward loopback. Ne pas enregistrer les credentials dans les preuves.

```powershell
$base = 'http://127.0.0.1:3300'
$status = (Invoke-WebRequest "$base/api/search" -SkipHttpErrorCheck).StatusCode
if ($status -notin @(401, 403)) { throw "Acces API anonyme inattendu : $status" }
$grafanaCredential = Get-Credential -UserName admin -Message 'Compte admin Grafana US27'

# AllowUnencryptedAuthentication est limité ici au tunnel local 127.0.0.1.
$auth = @{Authentication='Basic'; Credential=$grafanaCredential; AllowUnencryptedAuthentication=$true}
Invoke-RestMethod "$base/api/datasources/uid/pfs-prometheus/health" @auth
Invoke-RestMethod "$base/api/datasources/uid/pfs-loki/health" @auth
foreach ($dashboardUid in @('pfs-infrastructure', 'pfs-application-red')) {
    $dashboard = Invoke-RestMethod "$base/api/dashboards/uid/$dashboardUid" @auth
    if ($dashboard.dashboard.uid -ne $dashboardUid -or -not $dashboard.meta.provisioned) {
        throw "Dashboard non provisionne : $dashboardUid"
    }
    $dashboard.dashboard | Select-Object uid, title
}
```

Attendu : health des deux datasources OK, deux dashboards provisionnés, aucun
accès anonyme à la recherche. Vérifier aussi dans **Explore / PFS Loki** que les
journaux US27 restent consultables, et dans **Explore / PFS Prometheus** que `up`
retourne des séries. Ces contrôles ont réussi sur le déploiement de l'audit et
devront être rejoués après le rollout approuvé des corrections.

## Générer du trafic de validation sans écrire dans MongoDB

Dans deux terminaux séparés :

```powershell
kubectl --context kind-pfs-scrum30 -n pfs port-forward --address 127.0.0.1 svc/auth-service 8001:8001
```

```powershell
kubectl --context kind-pfs-scrum30 -n pfs port-forward --address 127.0.0.1 svc/task-service 8002:8002
```

Puis, sous PowerShell 7, générer uniquement des GET de schéma (200) et de route
inexistante (404). Aucun POST de tâche, aucun arrêt de service :

```powershell
1..20 | ForEach-Object {
    foreach ($port in @(8001, 8002)) {
        Invoke-WebRequest "http://127.0.0.1:$port/openapi.json" -SkipHttpErrorCheck | Out-Null
        Invoke-WebRequest "http://127.0.0.1:$port/grafana-validation-not-found" -SkipHttpErrorCheck | Out-Null
    }
    Start-Sleep -Seconds 2
}
```

Attendre au moins deux scrapes, sélectionner les 15 dernières minutes et vérifier
les requêtes/s, les 4xx séparés des 5xx, puis les latences. Les 5xx doivent rester
à zéro lorsque le trafic est mesurable sans erreurs serveur. Aucune erreur 500
n'est artificiellement provoquée ; son calcul est vérifié par les tests PromQL
synthétiques. Les percentiles sont approchés à la résolution des buckets existants.

## CA4 — test de réapparition après remplacement du pod

**Test non exécuté. Accord explicite requis avant le remplacement.** Le rollout
déclenché par le déploiement des nouveaux JSON peut servir directement de test
CA4 ; inutile de provoquer un deuxième redémarrage. Capturer `$before` avec les
commandes de déploiement précédentes avant l'apply. Le remplacement détruit
l'`emptyDir`, les tokens MCP et les modifications manuelles non sauvegardées.
Ne supprimer ni PVC, ni namespace, ni Deployment, ni cluster.

```powershell
$ctx = 'kind-pfs-scrum30'
# Après l'apply approuvé ci-dessus ; ne pas écraser la valeur $before.
kubectl --context $ctx -n pfs-logging rollout status deployment/pfs-grafana --timeout=180s
$after = (kubectl --context $ctx -n pfs-logging get pods -l app=pfs-grafana -o json | ConvertFrom-Json).items |
    Where-Object { $_.metadata.deletionTimestamp -eq $null -and $_.status.phase -eq 'Running' } |
    Select-Object -ExpandProperty metadata | Select-Object -ExpandProperty uid
if ($before -in @($after)) { throw 'Le pod initial est encore present ; attendre la fin du rollout' }
```

Relancer le port-forward s'il s'est arrêté avec l'ancien pod. Rejouer les
vérifications API et UI ci-dessus, sans import manuel : mêmes UID de dashboards,
`meta.provisioned=true`, datasource Prometheus opérationnelle et Loki conservée.
Vérifier aussi le nouveau tableau des pods, les libellés KPI, les légendes et les
filtres. Le token MCP précédent sera invalide : utiliser d'abord le compte admin
du Secret, recréer un compte de service Editor et son token, puis mettre à jour
la configuration secrète Docker MCP. Rejouer enfin les outils MCP de santé,
récupération des dashboards et requêtes. Aucun token ne doit apparaître dans Git
ou dans les captures. L'absence de renderer laisse la vérification visuelle au
navigateur ; elle ne justifie pas une installation supplémentaire.
Conserver les UID de pods avant/après, le commit, les résultats et des captures
sans credentials. À la fin : `Remove-Variable grafanaCredential, auth`.

## Mise à jour par Git et limites GitOps

1. Modifier les JSON, `dashboard-providers.yaml` ou `datasources.yaml`.
2. Exécuter les validations, examiner `git diff` et faire relire les changements.
3. Après accord, commiter/pousser selon le workflow du dépôt puis déployer le
   nouveau rendu Grafana par le processus autorisé ci-dessus.
4. Vérifier le rollout, les UID, les panneaux et les sources de données.

**Un push seul ne déploie pas cette pile aujourd'hui.** Aucune Application Argo CD
versionnée ne suit `k8s/logging`. L'Application monitoring suit toujours la branche
`scrum-11-us25` et le dossier des ServiceMonitors. Ses AppProjects n'autorisent pas
automatiquement la destination `pfs-logging`. Ces limitations sont documentées,
sans modifier les Applications ni leurs `targetRevision` dans cette US.

## Incident distinct : cible controller-manager

L'audit du 15 décembre 2026 a trouvé `up{job="kube-controller-manager"}=0`.
L'EndpointSlice vise `172.23.0.4:10257`, alors que l'InternalIP actuelle du nœud
est `172.23.0.2`. Cela suggère une adresse obsolète après redémarrage kind ; le
diagnostic et la correction restent séparés de cette US. Aucun ServiceMonitor,
endpoint, composant Kubernetes ou paramètre d'écoute n'est modifié ici. Les
métriques Node Exporter, kube-state-metrics, cAdvisor et backend utilisées par les
dashboards restent disponibles.

## Critères restant à clôturer

- CA1 : accès authentifié et deux datasources validés ; à revérifier après rollout.
- CA2 : métriques et provisioning validés ; nouvelle présentation à vérifier au navigateur.
- CA3 : requêtes corrigées et régressions validées contre Prometheus et via MCP ;
  rollout approuvé et vérification des panneaux corrigés encore à effectuer.
- CA4 : fichiers JSON prêts à être suivis par Git après revue ; commit et test de
  réapparition après remplacement encore à effectuer. Le démarrage initial
  provisionné ne prouve pas à lui seul la réapparition après remplacement.

Le test CA4 ci-dessus concerne les dashboards Grafana ; il ne prouve pas la
persistance historique ou les 15 jours de rétention de Prometheus (CA4 US25).
Les données historiques restent dans Prometheus, pas dans les JSON Grafana.
