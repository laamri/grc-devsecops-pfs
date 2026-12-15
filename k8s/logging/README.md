# Journaux centralisés — SCRUM-41 / US27

La pile locale collecte les journaux des conteneurs de `pfs` et
`kube-system` sur chaque nœud Linux. Fluent Bit lit les fichiers CRI/Docker
en lecture seule. Il extrait le namespace, le pod et le conteneur du nom
du fichier, sans appel à l'API Kubernetes ni jeton de ServiceAccount.
Le namespace de l'agent autorise le montage hôte. Loki et Grafana s'exécutent
dans un namespace distinct soumis au profil `restricted`.

Les messages bruts, chemins HTTP, paramètres et champs arbitraires sont
écartés avant indexation. Loki reçoit uniquement des métadonnées Kubernetes
et des champs diagnostiques prédéfinis : flux, niveau, type d'événement et
statut HTTP reconnu. Ce choix réduit le détail accessible dans Explore.
`kubectl logs` reste la source pour un diagnostic détaillé par les opérateurs
habilités. Les journaux d'hôte hors conteneurs et les journaux d'audit cloud
sont hors de cette collecte locale.

Le même Grafana peut afficher les métriques US25 et les dashboards provisionnés
depuis Git. Loki reste sa datasource par défaut. Voir le
[guide des dashboards infrastructure et API RED](../../docs/grafana-dashboards.md)
pour le provisioning, la validation et le déploiement ciblé des seuls changements
Grafana. Les fichiers Fluent Bit et Loki restent inchangés.

## Déploiement sur kind

Utiliser un contexte kind de test avec un CNI qui applique les NetworkPolicies,
une StorageClass par défaut et les workloads PFS déjà déployés. Loki conserve
les données sept jours sur un PVC de 5 Gio. Grafana utilise un volume éphémère,
deux sources de données et deux dashboards provisionnés. Les Services sont internes et l'interface
est accessible par port-forward local.

```powershell
$pfsContext = 'kind-pfs-scrum30'
kubectl --context $pfsContext apply -k k8s/logging
# Saisir ici un mot de passe de démonstration conservé hors Git.
$grafanaPassword = Read-Host 'Mot de passe Grafana' -MaskInput
@{
    apiVersion = 'v1'
    kind = 'Secret'
    metadata = @{name = 'pfs-grafana-admin'; namespace = 'pfs-logging'}
    type = 'Opaque'
    stringData = @{password = $grafanaPassword}
} | ConvertTo-Json -Depth 4 -Compress | kubectl --context $pfsContext apply --server-side -f -
Remove-Variable grafanaPassword
kubectl --context $pfsContext -n pfs-logging rollout status deployment/pfs-loki --timeout=180s
kubectl --context $pfsContext -n pfs-logging rollout status deployment/pfs-grafana --timeout=180s
kubectl --context $pfsContext -n pfs-log-agent rollout status daemonset/pfs-fluent-bit --timeout=180s
kubectl --context $pfsContext -n pfs-logging port-forward svc/pfs-grafana 3300:3000
```

## Vérification dans Explore

1. Ouvrir `http://127.0.0.1:3300`, se connecter comme `admin` et choisir
   **PFS Loki** dans **Explore**.
2. Sur une fenêtre récente, vérifier la présence des conteneurs applicatifs
   actifs et de leurs labels avec `{namespace="pfs"} | json`.
3. Filtrer les erreurs avec `{namespace="pfs",level="error"} | json`.
   Adapter `namespace` à `kube-system` pour les journaux système.
4. Vérifier la confidentialité avec une valeur synthétique unique dans un
   message d'un conteneur de test du namespace `pfs`. Attendre de voir
   l'événement du pod, puis confirmer que la valeur est absente des entrées
   correspondantes. Conserver une preuve expurgée avec le commit testé.

Le rendu et le filtre peuvent être validés hors cluster. Les vérifications
de collecte et Grafana ci-dessus nécessitent l'environnement local de test.
