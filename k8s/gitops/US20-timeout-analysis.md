# SCRUM-36 — analyse et correction des timeouts

Les premières preuves dans `docs/evidence/us20/` restent inchangées :
1 079 requêtes, 3 timeouts de connexion pendant les remplacements de Pods.
Voir aussi `US20-update-rollback.md` pour le premier essai et ses limites.

## Cause observée

Le Deployment frontend n'avait aucun hook `preStop`. Kubernetes arrêtait le
serveur dès la terminaison du Pod alors que le routage du Service pouvait
encore choisir son ancienne adresse. kube-proxy fonctionne en mode iptables
avec `minSyncPeriod: 1s` : le retrait du routage n'est pas atomique avec l'arrêt.
La disponibilité agrégée du Deployment ne couvre pas cette course réseau.

La reproduction instrumentée apporte une preuve plus précise que la simple
coïncidence temporelle du premier essai :

- `15:41:56 UTC` : événement Kubernetes `Killing`, arrêt de
  `frontend-575759c968-c7bh7`, adresse `10.244.0.22`.
- `15:41:57.300732 UTC` : DNS en 3,23 ms, puis timeout dans `connect` TCP
  après 2006,27 ms, port source `36169`, Service `10.96.84.21:3000`.
- Le même tuple figure dans conntrack à `15:41:57.304483 UTC` :
  `SYN_SENT [UNREPLIED]`, traduction vers **l'ancien backend `10.244.0.22`**.
- `15:43:09 UTC` : le diagnostic réutilise le port source `36169` et retrouve
  cette entrée sans réponse vers l'ancienne adresse, après la fin du rollout.

La panne reproduite est donc une connexion routée vers un Pod déjà arrêté,
avec possibilité de réutilisation d'une entrée conntrack morte. Ce n'est pas
un timeout de résolution DNS ou de génération HTML. Les trois requêtes
historiques n'avaient pas de trace réseau : on ne peut pas attribuer
rétrospectivement un tuple à chacune. Le mécanisme est reproduit et corrélé
dans `us20-diagnosis-2/failure-correlation.json`, les événements du Pod et les
captures conntrack. Aucune modification de kube-proxy ni purge conntrack.

## Correctif

Commit `0e95989f89137cd13dc3ca10e1d53dcb1c1e056e` :

- Hook frontend `preStop`: `node -e "setTimeout(() => {}, 15000)"`.
  Le serveur continue de répondre pendant que les endpoints et règles réseau
  cessent de sélectionner le Pod en terminaison.
- `terminationGracePeriodSeconds: 45` : 15 s pour le drainage, puis jusqu'à
  30 s pour l'arrêt après SIGTERM.
- RollingUpdate explicite : `maxUnavailable: 0`, `maxSurge: 1`, deux répliques.

Le hook utilise Node, déjà présent dans A et B, sans shell externe, privilège
supplémentaire ou accès au Secret. Il est dans la base afin de s'appliquer aux
deux images et au rollback. Le revert du **seul changement de tag** conserve
le correctif. Ce délai est une protection mesurée sur kind, pas une borne
universelle de propagation pour tous les clusters.

## Tentatives et échecs conservés

Les répertoires sous `docs/evidence/` conservent les captures complètes,
leurs résumés et les erreurs, pas seulement le dernier essai réussi :

- `us20/` : premier essai, trois timeouts HTTP.
- `us20-diagnosis/` : mesure interrompue avant le déploiement, transport exec
  expiré et lectures API en échec ; longue discontinuité d'horodatage. Cette
  tentative ne prouve aucune continuité. Les horloges hôte/nœud/Pod ont été
  revérifiées après reprise et concordaient.
- `us20-diagnosis-2/` : reproduction A → B sans correctif, sonde instrumentée
  toutes les 0,5 s, timeout inchangé de 2 s, échec TCP corrélé à conntrack.
- `us20-diagnosis-3/` : diagnostic renforcé toutes les 0,1 s, retour sans
  correctif puis installation du drainage. Les erreurs de cette période sont
  conservées séparément de la validation finale.

Le diagnostic instrumenté lie explicitement un port source pour corréler les
flux TCP, ce qui peut favoriser la réutilisation d'une entrée morte. La
validation finale utilise `--plain` : le transport urllib original, sans ce
bind, toutes les 0,5 s, timeout 2 s, sans retry ni masquage des erreurs.
Les entrées SYN_SENT mortes sont laissées expirer naturellement avant la
validation ; l'attente et leur état sont consignés, sans purge réseau.

```powershell
python k8s/tests/monitor-us20.py docs/evidence/us20-corrected --plain --network
# Modifier uniquement newTag frontend A -> B, commit et push.
# Attendre le SHA exact, Synced / Healthy, et deux Pods B Ready.
git revert --no-edit <SHA-du-nouveau-changement-de-tag>
git push origin feature/SCRUM-36-update-rollback
# Attendre le SHA du revert, Synced / Healthy, et deux Pods A Ready.
New-Item docs/evidence/us20-corrected/STOP -ItemType File
python k8s/tests/summarize-us20.py docs/evidence/us20-corrected
```

### Bilan avant la nouvelle validation

| Capture | Réponses HTTP 200 | Échecs HTTP | Autres échecs |
| --- | --- | --- | --- |
| Essai historique `us20` | 1 076 / 1 079 | 3 timeouts | Aucun échec de lecture Kubernetes |
| `us20-diagnosis` | 206 requêtes réussies | Aucun échec HTTP capturé avant interruption | 1 fin anormale du transport exec ; 1 lecture Kubernetes échouée ; capture discontinue |
| `us20-diagnosis-2` | 158 / 159 | 1 timeout TCP | Aucun échec de lecture Kubernetes |
| `us20-diagnosis-3` | 6 546 / 6 553 | 5 timeouts TCP et 2 refus de connexion | Aucun échec de lecture Kubernetes ; ENOBUFS sur le flux conntrack auxiliaire |

Les échecs d'installation sont attendus tant que les anciens Pods **sans**
hook sont remplacés : ajouter le hook au template ne modifie pas les Pods
déjà démarrés. Ils ne sont pas supprimés du bilan. `failure-ledger-before-validation.json`
conserve les heures, erreurs et durées. À `15:53:47.652973 UTC`, le contrôle
conntrack confirme zéro SYN_SENT sans réponse pour le Service, après une
attente documentée de leur expiration naturelle.

## Nouveau cycle avec correction

| Étape | Commit | Révision Kubernetes | Résultat |
| --- | --- | --- | --- |
| Installation du drainage sur A | `0e95989f89137cd13dc3ca10e1d53dcb1c1e056e` | 10 | Deux Pods A corrigés, Synced / Healthy |
| Mise à jour A → B | `0499afebf7b8f7a48a0a35a6cf62388fce506811` | 11 | Automatique, Synced / Healthy, deux Pods B Ready |
| Git revert B → A | `691ed2efa5e678902d49f7c34340b026f5e962c7` | 12 | Automatique, Synced / Healthy, deux Pods A Ready |

Les checkpoints `baseline-a.json`, `update-b.json` et `revert-a.json` dans
`docs/evidence/us20-corrected/` vérifient le SHA complet, l'image du runtime
et de l'initContainer, les imageID et la readiness. Les opérations Argo CD
portent `initiatedBy.automated=true`. Le revert ne retire pas le hook.

La capture des Pods et EndpointSlices montre le drainage en action : pendant
A → B, les anciens Pods sont encore en exécution alors que leurs endpoints
portent `ready=false` et `terminating=true`, sur des intervalles observés de
12,22 s et 14,37 s. Ce sont des intervalles entre échantillons, pas une mesure
exacte de la durée du hook ; sa durée configurée est 15 s. Les observations
correspondantes sont dans `drain-observations.json`.

### Source finale et intégration

L'Application est remise sur **develop** après le cycle corrigé, conformément
au fonctionnement du sprint. Aucune sync manuelle ni apply/patch des workloads
n'est utilisé pendant les transitions ; seule la configuration de source de
l'Application est appliquée pour l'installation et la restauration.

Attention : avant fusion de cette PR, `develop` ne contient pas encore le hook.
Le retour sur develop redéploie donc son template sans drainage. Le correctif
validé est versionné dans cette PR et sera durablement intégré au cluster
suivant develop après fusion et synchronisation. La restauration de source
est aussi couverte par la surveillance, mais ne constitue pas un déploiement
permanent du correctif. Aucune fusion de PR ni modification de main.

## Résultat de la nouvelle mesure

Capture continue du `2026-12-02T15:53:49.201418Z` au
`2026-12-02T16:03:49.392056Z`, incluant l'attente Git, A → B, le Git revert
B → A et la restauration vers develop : **1 201 requêtes, 1 201 HTTP 200 avec
HTML, zéro timeout et zéro autre erreur HTTP**. Le transport exec ne s'est pas
interrompu et aucun trou de capture n'est observé : écart maximal entre
débuts de requêtes **0,503826 s**, durée maximale d'une réponse **114,83 ms**.

Les **212 échantillons Kubernetes** sont sans erreur de lecture, avec au moins
**2 répliques disponibles**. Argo CD est Synced / Healthy sur les SHA exacts
après mise à jour et revert. Les captures montrent l'endpoint des anciens Pods
retiré du trafic (`ready=false`) tandis que le conteneur reste en exécution.
Le retour sur develop termine à la révision Kubernetes 13, image A, Synced /
Healthy sur `f75599507b84490e5ab753bc446f1c801d50517d`.

Les 7 Pods applicatifs et 7 Pods Argo CD sont Ready à la fin. Le PVC MongoDB
conserve le même UID et volume Bound ; aucun Secret ni donnée MongoDB modifié.
Les identifiants exacts A/B sont dans `execution-context.json` et les checkpoints.

La correction élimine les échecs **dans ce nouvel essai local mesuré**. Ce
résultat ne garantit pas toutes les charges, les requêtes longues ou un autre
cluster. Ingress/TLS et trafic externe ne sont pas testés. Les échecs des
premiers essais restent conservés, avec leurs paramètres de mesure distincts.

La capture réseau auxiliaire conntrack du diagnostic renforcé et du nouvel essai signale aussi
**ENOBUFS : perte d'événements netlink, buffer de réception insuffisant**.
Son journal est conservé dans `conntrack-stderr.log.gz`, avec un inventaire
dans `auxiliary-errors.json`. Cette trace TCP n'est donc pas exhaustive.
Cela ne masque ni ne retire aucune requête de la capture HTTP indépendante :
ses 1 201 résultats et son transport sont complets sur la fenêtre annoncée.
La perte d'événements limite les analyses réseau fines ; elle n'est pas un
échec HTTP et ne permet pas de déduire une panne réseau supplémentaire.

### Vérifications et publication

Rendu Kustomize, dry-run serveur de l'overlay corrigé, tests de manifestes US17,
compilation des scripts Python, checkpoints live, opérations automatiques,
drainage observé et reconstruction des résumés depuis les archives vérifiés.
Les fichiers sont accompagnés de sommes SHA256 et les captures gzip
conservent tous les échantillons et erreurs.

Le blocage CI préexistant `Enforce Docker image security gate` est distinct de
la correction de drainage ; aucun scan n'est désactivé et aucune dépendance
n'est mise à jour dans cette story. La PR reste en brouillon tant que la CI
n'est pas verte, même si la nouvelle mesure HTTP n'a aucun échec.
