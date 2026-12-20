# Sprint 5 — finalisation et preuves locales

Document préparé le 20 décembre 2026 sur la branche `feature/sprint5-finalisation`.

## SCRUM-42 / US28 — alertes

Les règles versionnées dans `k8s/monitoring/values.yaml` couvrent l'absence de pod prêt,
l'absence de cibles PFS, et la CPU/mémoire des conteneurs au-delà de 80 % de leurs
limites. Les indisponibilités sont `critical` après 5 minutes ; les saturations sont
`warning` après 10 minutes. Prometheus résout une alerte lorsque son expression cesse
d'être vraie ; Alertmanager est activé avec un PVC de 2 Gi. Aucun webhook ni secret
n'est stocké dans Git. Le webhook local isolé doit être lancé par l'opérateur pour un
test de bout en bout firing/resolved ; il s'agit d'un canal de test temporaire, pas
d'une notification distante permanente.

La vérification statique passe avec `python scripts/test_sprint5.py`. Elle ne prouve
pas une notification réelle, la disponibilité des cibles, ni la persistance après
recréation du pod. Les alertes de logs ne sont pas ajoutées : Loki/Fluent Bit sont
présents, mais aucun seuil de logs ni canal de routage testé n'est versionné.

## SCRUM-44 / US32 — risques résiduels

Les risques observés restent notamment : quatre cibles control-plane précédemment
DOWN à recontrôler sur le cluster ; la couverture NetworkPolicy ne couvre pas toutes
les combinaisons ; la vérification Compose après recréation de MongoDB n'est pas
considérée résolue ; le stockage Prometheus local n'est pas une sauvegarde ; et la
publication/main, le sujet OIDC et le routage d'alerte restent à vérifier sur GitHub/AWS.
Ces constats sont des limites de preuve, pas des validations ni des acceptations de risque.
Les responsables proposés du registre GRC restent à confirmer par l'équipe.

## SCRUM-47 — ECR

`develop` conserve les tags `sha-<12>`. `main` utilise un tag distinct
`stable-<12>`, calculé à partir du commit fusionné et poussé uniquement après les
mêmes jobs de qualité et scans bloquants. Le workflow vérifie le label de révision
avant publication. L'ajout du sujet OIDC `ref:refs/heads/main` et du rôle/variable
GitHub correspondants doit être appliqué par l'administrateur AWS/GitHub ; aucune
modification IAM ni publication réelle n'a été effectuée ici.

## Limites et prochaines vérifications

Le rendu Helm, le cluster kind, GitHub Actions et ECR doivent être vérifiés après PR.
La publication stable ne sera confirmée qu'après fusion sur `main` et exécution du
workflow ; un accès AWS local ne constitue pas une preuve OIDC GitHub Actions.
## Vérification kind complémentaire — 20 décembre 2026

Argo CD reportait `monitoring` sain mais sur le commit distant
`b8b0acde0485882f6036eb2e137b9f631b0e1add`, et non sur cette branche. Aucun
Alertmanager ni `pfs-sprint5-alerts` n'était présent avant le test. Un
`PrometheusRule` temporaire et un webhook Python isolé ont été déployés puis
supprimés. Prometheus a chargé la règle synthétique et l'a vue `firing`, mais
son API signalait `PrometheusNotConnectedToAlertmanagers`; aucun POST `firing`
ou `resolved` n'est donc attesté. Le test de notification est non validé pour
cette raison. Aucun volume n'a été supprimé.

La disponibilité est désormais calculée sur les Deployments sans replica
disponible : un rollout conservant au moins un replica disponible ne déclenche
pas l'alerte critique. `PfsServiceDown` cible explicitement les jobs attendus
et traite leur absence. `PfsPersistentVolumeSpaceLow` couvre les PVC `pfs` et
`monitoring` sous 20 % libre pendant 15 minutes.
## Test réel Prometheus → Alertmanager → webhook — 20 décembre 2026

Un environnement temporaire `scrum42-test-*` a été déployé dans `monitoring`.
Le Prometheus existant a été raccordé temporairement à l'Endpoints headless
`alertmanager-operated`; il signalait auparavant `PrometheusNotConnectedToAlertmanagers`.
Une règle synthétique `Scrum42WebhookSynthetic` a été observée `firing` et le
webhook local a reçu un POST Alertmanager contenant `status: firing` et cette
alerte. La règle a ensuite été supprimée, ce qui a supprimé la condition.

La sortie conservée avant nettoyage n'isole pas un POST `resolved` portant
explicitement `Scrum42WebhookSynthetic` : le webhook a reçu des lots de
résolution, mais la preuve textuelle capturée concernait surtout d'autres
alertes du cluster. Le critère `resolved` synthétique reste donc non démontré
de manière probante et doit être rejoué avec un filtrage JSON par `alertname`.

Tous les objets temporaires (PrometheusRule, Alertmanager CR, Secret, Deployment
et Service webhook) ont été supprimés. Le bloc `spec.alerting` temporaire de
Prometheus a été retiré. Le PVC Prometheus de 10 Gi est resté Bound et n'a pas
été supprimé. La durée d'observation du câblage actif a été d'environ 3 minutes;
elle ne constitue pas une observation nominale prolongée.
## Preuve firing/resolved filtrée — run `run-20261220213728`

Test isolé réalisé après `f1623f7` dans kind `kind-pfs-scrum30`. Prometheus a
été temporairement raccordé à un Alertmanager et à un webhook locaux. La
notification `firing` puis la notification `resolved` ont toutes deux été
reçues pour `Scrum42WebhookSynthetic`, avec le label `test_run` identique
`run-20261220213728` et le même fingerprint `ce37992333a2ca34`. Le firing a
commencé à `21:38:26.024Z`; le resolved à `21:42:26.024Z`, soit environ quatre
minutes d'observation, incluant le délai de résolution après retrait de la
condition. Les autres alertes du cluster ont été ignorées pour cette preuve.

Le webhook local n'a envoyé aucun message externe. Les objets temporaires et le
raccordement `spec.alerting` ont été supprimés/restaurés. Le PVC Prometheus 10 Gi
est resté intact. Cette preuve valide le transport synthétique, mais ne valide
pas encore les déclenchements réels CPU, mémoire, stockage ou disponibilité,
ni un routage de logs Loki.
## Validation des expressions — 20 décembre 2026

`promtool` n'est pas installé dans l'environnement local. Le script
`scripts/test_sprint5_alert_scenarios.py` vérifie donc le contrat des règles et
des fixtures scalaires : CPU/mémoire déclenchent strictement au-dessus de 80 %,
le stockage strictement sous 20 %, et les durées sont respectivement 10, 10 et
15 minutes. La disponibilité exige un Deployment désiré supérieur à zéro et
zéro replica disponible ; un rollout avec au moins un replica disponible ne
déclenche pas l'alerte critique. `PfsServiceDown` couvre explicitement les jobs
applicatifs prévus et leur absence.

Résultat : `python scripts/test_sprint5_alert_scenarios.py` passe. Ces tests ne
remplacent pas l'évaluation PromQL par `promtool`, ni un déclenchement réel de
chaque règle dans Prometheus. Aucun test CPU/mémoire/stockage n'a modifié le
cluster ou ses PVC.

Loki et Fluent Bit sont opérationnels dans le cluster, mais `loki-config.yaml`
ne configure pas Loki Ruler ni une règle LogQL routée vers Alertmanager. Une
alerte de logs n'a donc pas été ajoutée : l'implémenter nécessiterait de définir
un stockage/routage de règles Loki et une politique anti-bruit, puis de tester
un événement contrôlé. La collecte et la visualisation des logs ne constituent
pas une preuve d'alerte de logs.
## Validation PromQL avec promtool — 20 décembre 2026

Les fixtures reproductibles sont dans `tests/promtool/`. Elles ont été
exécutées avec `prom/prometheus:v3.16.0`, identique à l'image Prometheus du
cluster observé :

```powershell
docker run --rm --entrypoint promtool -v "${PWD}/tests/promtool:/tests:ro" `
  prom/prometheus:v3.16.0 check rules /tests/scrum42-rules.yml
docker run --rm --entrypoint promtool -v "${PWD}/tests/promtool:/tests:ro" `
  prom/prometheus:v3.16.0 test rules /tests/scrum42-rules.test.yml
```

Résultat : `check rules` trouve 5 règles et `test rules` réussit. Les scénarios
couvrent le rollout avec une réplique disponible, le zéro replica disponible
après 5 minutes, l'absence complète des quatre jobs attendus, CPU et mémoire
au-dessus de 80 % après 10 minutes, stockage sous 20 % après 15 minutes, les
cas sous seuil et un retour mémoire à la normale. Les tests contractuels
existants passent également. Ces fixtures valident les expressions dans
Prometheus, mais ne remplacent pas une observation réelle de chaque signal dans
l'environnement déployé.
## Alerte fondée sur les logs Loki — résultat SCRUM-42

Une règle versionnée `PfsSyntheticErrorLog` a été ajoutée dans
`k8s/logging/loki-rules.yaml`. Elle utilise LogQL sur les logs du namespace
`pfs`, cherche le marqueur explicite `SCRUM42_SYNTHETIC_ERROR`, déclenche après
au moins une occurrence observée sur 1 minute, avec une durée `for: 1m` et la
sévérité `warning`. Le canal prévu est l'Alertmanager configuré par
`ruler.alertmanager_url`; le webhook local reste uniquement un récepteur de
test et n'est pas versionné.

La configuration Loki Ruler et le montage de la règle sont compatibles avec
Loki `3.7.11` et ont été rendus par Kustomize. Un test de cluster a toutefois
été tenté avec un Alertmanager/webhook temporaires et un push Loki synthétique.
Après deux tentatives corrigées de payload, aucune notification
`PfsSyntheticErrorLog` n'a été reçue. La règle LogQL n'est donc pas déclarée
fonctionnelle en réel. Le blocage doit être investigué avec les logs/config
effectivement chargés par Loki Ruler et son tenant ; il peut aussi dépendre du
format de labels réellement produit par Fluent Bit. Les ressources temporaires
ont été supprimées et le déploiement Loki a été restauré à la configuration
précédente ; le PVC `pfs-loki-data` de 5 Gi n'a pas été supprimé.

Cette observation nominale n'a pas permis de conclure sur l'absence de faux
positifs logs. La collecte Loki/Grafana reste démontrée séparément, mais le
routage d'une alerte LogQL vers Alertmanager demeure non validé.
## Diagnostic Loki Ruler après `2bf41b6`

Le premier montage plaçait `loki-rules.yaml` directement sous
`/var/loki/rules`. Avec le stockage local Loki Ruler, les fichiers de règles
doivent être organisés sous un répertoire de tenant. Le manifest Loki ajoute
donc un initContainer non privilégié qui copie la règle vers
`/var/loki/rules/fake/pfs-log-alerts.yaml`, sans écrire de secret ni modifier le
PVC par suppression.

La configuration et la règle ont été rendues par Kustomize, puis déployées dans
un environnement temporaire avec Alertmanager et webhook local. L'événement
synthétique a été accepté par l'API Loki, mais aucune notification
`PfsSyntheticErrorLog` n'a été reçue après plus de 2 minutes. Les endpoints de
règles Loki ont répondu 400 dans cette configuration et les logs Loki ne
fournissaient pas de preuve d'évaluation. La chaîne LogQL → Ruler → Alertmanager
reste donc non validée ; la cause exacte nécessite un diagnostic Loki tenant/API
plus approfondi, notamment avec le format d'API de règle attendu par Loki 3.7.11.

Le test a été nettoyé : Alertmanager, Secret, webhook et déploiement temporaires
supprimés, Loki restauré à son manifest précédent, PVC `pfs-loki-data` de 5 Gi
préservé. Aucun message externe ni ressource AWS n'a été utilisé.
Le diagnostic a aussi montré qu'une fenêtre LogQL `[1m]` combinée à `for: 1m`
était trop courte pour un événement unique : la condition disparaissait avant
de satisfaire la durée. La règle utilise maintenant une fenêtre `[5m]` et garde
`for: 1m`; l'occurrence est ainsi maintenue assez longtemps sans abaisser le
seuil ni créer de données persistantes sensibles.
## Diagnostic final Loki Ruler — 20 décembre 2026

La réponse exacte des endpoints de règles était `HTTP 400` avec un corps vide
sur `/loki/api/v1/rules` et `/loki/api/v1/rules/fake`; `/ruler/rule` répondait
`404`. Le endpoint `/config` confirmait toutefois `enable_api: true`, le tenant
par défaut `fake`, le stockage local et l'Alertmanager. Les métriques ont ensuite
montré `loki_ruler_managers_total 1`, six évaluations sans échec et une règle
chargée depuis `/var/loki/rules-temp/fake/pfs-log-alerts.yaml`.

La cause fonctionnelle était la fenêtre LogQL `[1m]` combinée à `for: 1m` : un
événement unique ne restait pas vrai assez longtemps. La fenêtre est passée à
`[5m]`, sans abaisser le seuil ni conserver de contenu de log sensible.

Preuve directe Loki, run `diag-fix` : le webhook local a reçu `firing` pour
`PfsSyntheticErrorLog`, fingerprint `1277356ac011cc83`, puis `resolved` avec le
même fingerprint. Le firing a commencé à `22:45:31.092Z`; le resolved est arrivé
à `22:50:01.092Z`. Le tenant, les labels `severity=warning` et `source=loki`
étaient présents.

Un second test a créé un pod PFS sécurisé qui a écrit
`SCRUM42_SYNTHETIC_ERROR run=fluentbit-final`. Fluent Bit n'a pas pu le livrer
pendant le rollout Loki : ses logs montrent `connection refused`, timeout et
`no upstream connections available`. La requête Loki n'a donc pas retrouvé cet
événement. La preuve complète concerne le push direct Loki ; la collecte
Fluent Bit reste non validée dans cette exécution et doit être rejouée après un
rollout stable.

Les Alertmanager, Secret, webhook et pod de test ont été supprimés, puis Loki a
été restauré à son état précédent. Le PVC `pfs-loki-data` de 5 Gi est resté
intact. Aucun AWS, message externe ou volume n'a été utilisé.
## Preuve complète via Fluent Bit — run `fluentbit-cf42269`

`sanitize.lua` ne conserve pas le texte brut : il transforme une ligne
`ERROR: ...` en schéma expurgé avec `namespace`, `pod`, `container`, `stream`,
`level=error`, `event=container_log` et éventuellement `status`. La règle Loki
a donc été corrigée pour utiliser
`{namespace="pfs", level="error"} | json | event="container_log"` sur une
fenêtre de 5 minutes, avec `for: 1m`.

Après attente de Ready pour Loki et Fluent Bit et vérification de leur stabilité,
un pod PFS sécurisé a produit `ERROR: SCRUM42_SYNTHETIC_ERROR
run=fluentbit-cf42269`. Loki a retrouvé l'événement après Fluent Bit avec les
labels `namespace=pfs`, `pod=scrum42-fluentbit-log-test`, `container=test`,
`level=error`, `event=container_log`, `stream=stdout` et `job=pfs`. Le texte
brut n'apparaît pas dans la ligne Loki, conformément au filtrage.

Le webhook local a reçu `firing` puis `resolved` pour `PfsSyntheticErrorLog`,
avec le même fingerprint `1277356ac011cc83`. Le firing a commencé à
`23:03:31.092Z`; le resolved à `23:07:31.092Z`. Loki Ruler évaluait la règle
sans échec et Alertmanager avait un récepteur local actif.

Le pod, Alertmanager, Secret, webhook et Services temporaires ont été supprimés,
puis Loki a été restauré à son état précédent. Le PVC `pfs-loki-data` de 5 Gi
est resté intact. Aucun canal externe ni AWS n'a été utilisé.
