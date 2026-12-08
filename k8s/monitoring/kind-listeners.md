# Accès aux métriques des composants kind — US25

Correction locale du 8 décembre 2026 sur `kind-pfs-scrum30`, nœud Docker
`pfs-scrum30-control-plane`, Kubernetes v1.37.0. Le cluster existant est conservé.

## Diagnostic et modifications

Prometheus avait 15 cibles actives : 11 UP et 4 DOWN. Les quatre erreurs étaient
des connexions refusées vers l'adresse réseau du nœud. Les processus écoutaient
sur localhost, inaccessible depuis le pod Prometheus.

| Composant | Configuration modifiée | Avant | Après |
| --- | --- | --- | --- |
| Controller Manager | `/etc/kubernetes/manifests/kube-controller-manager.yaml`, `--bind-address` | `127.0.0.1` | `0.0.0.0` |
| Scheduler | `/etc/kubernetes/manifests/kube-scheduler.yaml`, `--bind-address` | `127.0.0.1` | `0.0.0.0` |
| etcd | `/etc/kubernetes/manifests/etcd.yaml`, `--listen-metrics-urls` | `http://127.0.0.1:2381` | `http://0.0.0.0:2381` |
| kube-proxy | ConfigMap `kube-system/kube-proxy`, `data.config.conf`, `metricsBindAddress` | `""` (localhost par défaut) | `0.0.0.0:10249` |

Les ports de Controller Manager et Scheduler restent respectivement 10257 et
10259. Les URL clients et pairs, certificats et données etcd n'ont pas été
modifiés. L'écoute étendue concerne cet environnement kind local ; les endpoints
HTTP de métriques etcd et kube-proxy deviennent accessibles sur le réseau du nœud.

Les manifestes statiques ont été sauvegardés, puis chaque remplacement préparé
hors du dossier surveillé et déplacé atomiquement vers son fichier d'origine.
Kubelet a redémarré les pods correspondants. Le champ kube-proxy a été remplacé
par un patch JSON avec contrôle de `resourceVersion`, puis :

```powershell
kubectl --context kind-pfs-scrum30 -n kube-system rollout restart daemonset/kube-proxy
kubectl --context kind-pfs-scrum30 -n kube-system rollout status daemonset/kube-proxy --timeout=45s
```

Le redémarrage d'etcd a entraîné une indisponibilité transitoire de l'API et un
redémarrage d'API Server ; les lectures ont notamment rencontré EOF et Forbidden
pendant la reprise. L'API a ensuite retrouvé `/readyz = ok`. Les premières
attentes de 45 s ont aussi expiré avant confirmation complète ; le contrôle de
socket de Controller Manager cherchait uniquement une adresse IPv4 explicite,
alors que `ss` affiche l'écoute wildcard sous la forme `*:10257`.
Le compteur de redémarrages de kube-state-metrics est passé de 0 à 4 pendant
l'intervention ; il est ensuite Running et Ready, avec sa cible UP.

## Sauvegardes et retour arrière

Les sauvegardes originales sont conservées dans le conteneur du nœud, sous
`/var/lib/pfs-monitoring-backups/us25-listeners-7e993e95b6/` (dossier mode 0700).
Elles sont hors de `/etc/kubernetes/manifests` : kubelet peut traiter aussi les
fichiers `.bak` déposés dans ce dernier dossier.

Une copie locale des trois manifestes et du ConfigMap kube-proxy, les cibles
avant/après et les identités des PVC figurent dans `reports/us25-listeners/`,
ignoré par Git. `backup-location.txt` contient le chemin de sauvegarde du nœud.

Pour revenir aux écoutes précédentes, restaurer un manifeste à la fois depuis
la sauvegarde, en préparant la copie hors du dossier surveillé avant déplacement
atomique, puis attendre la reprise du composant. Pour kube-proxy, restaurer
uniquement `metricsBindAddress` à sa valeur initiale dans `data.config.conf` et
relancer le DaemonSet. Cette restauration rendrait de nouveau les quatre cibles
inaccessibles à Prometheus.

## Contrôles

Résultat observé : **15/15 cibles UP**, confirmé sur deux collectes complètes
successives, avec le même ensemble d'URL qu'avant l'intervention. La requête
`up` ci-dessous retourne bien quatre séries de valeur 1. `monitoring` et
`pfs-test` sont `Synced / Healthy`. Le frontend répond en HTTP 200 sur une lecture
de tâches passant par Task et MongoDB ; les sept pods applicatifs et le pod
Prometheus sont prêts, sans redémarrage. Les deux PVC restent Bound avec les
mêmes UID et volumes. La preuve synthétique figure dans
[`docs/evidence/us25-kind-listeners.json`](../../docs/evidence/us25-kind-listeners.json).

Interroger les cibles réelles via le proxy API Kubernetes, sans port-forward :

```powershell
$targetsJson = kubectl --context kind-pfs-scrum30 --request-timeout=15s get --raw '/api/v1/namespaces/monitoring/services/http:monitoring-kube-prometheus-prometheus:9090/proxy/api/v1/targets'
if ($LASTEXITCODE -ne 0) { throw 'Lecture des cibles impossible' }
$targets = ($targetsJson | ConvertFrom-Json).data.activeTargets
$targets | Group-Object health | Select-Object Name, Count
$targets | Where-Object health -ne 'up' | Select-Object scrapeUrl, lastError
```

La requête PromQL suivante doit donner quatre séries de valeur 1 :

```promql
up{job=~"kube-controller-manager|kube-scheduler|kube-etcd|kube-proxy"}
```

Le contrôle compare aussi l'ensemble des URL de cibles à l'état initial : une
disparition de cible ne peut donc pas être comptée comme une réparation.
Les PVC MongoDB et Prometheus doivent garder leur UID, volume et état Bound.
Cette comparaison ne remplace pas le test de rétention après recréation du pod
Prometheus prévu par la user story.

## Relation avec GitOps

Argo CD gère la pile monitoring et ses ServiceMonitors ; les fichiers des pods
statiques du nœud et le ConfigMap kube-proxy sont des prérequis de ce cluster
kind. Cette intervention locale ne change ni le chart, ni ses valeurs, ni les
applications Argo CD. Elle devra être réappliquée si le nœud est remplacé ou ses
manifestes régénérés. Aucun PVC supprimé et aucune modification Terraform.

Références : [pods statiques et sauvegardes](https://kubernetes.io/docs/tasks/configure-pod-container/static-pod/),
[configuration de kube-proxy](https://kubernetes.io/docs/reference/config-api/kube-proxy-config.v1alpha1/).
