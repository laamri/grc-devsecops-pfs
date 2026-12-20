# SCRUM-44 / US32 — Synthèse finale sécurité et audit GRC

**Date :** 20 décembre 2026  
**Révision examinée :** `e0dc7ec`, branche `feature/sprint5-finalisation`  
**Statut :** projet de revue, non validé par l'équipe

## Périmètre et résultats

Le périmètre couvre les actifs A01 à A10 de [perimetre.md](perimetre.md), de
la CI et des images jusqu'à Kubernetes, MongoDB, Terraform et la supervision.
Les résultats distinguent tests locaux, simulations et état réellement déployé.

| Domaine | Résultat et preuve | Limite |
| --- | --- | --- |
| DAST | ZAP 2.17.1 local, gate Medium/High à 0 : [dast.md](../dast.md), [preuve](../evidence/scrum45/dast-local-validation.json). | Pas de run GitHub, URL externe ou audit authentifié/API prouvé. |
| Scans | Images runtime, Trivy et Semgrep documentés : [scrum46-images.md](../scrum46-images.md), [validation](../evidence/scrum46/validation.json). | Pas de nouveau run CI sur cette révision ; ECR/protections GitHub non vérifiés ici. |
| Rollback | Retour kind avec PVC Mongo conservé : [US20](../../k8s/gitops/US20-update-rollback.md). | Historique kind, pas EKS ni restauration de sauvegarde. |
| RBAC/secrets | Refus de lecture et modification consignés : [RBAC](../../security-evidence/rbac-test-results.txt), [secrets](../kubernetes-secrets.md). | Ne remplace pas revue IAM/EKS ni rotation réelle. |
| Réseau | Manifestes et matrice présents : [network-flow-matrix.md](../network-flow-matrix.md). | CNI et sondes autorisées/interdites non complètement démontrés. |
| Alertes/logs | promtool et firing/resolved webhook, parcours Fluent Bit→Loki→Alertmanager testés : [sprint5-finalisation.md](../sprint5-finalisation.md). | Webhook temporaire supprimé ; canal permanent et routage Argo non prouvés. |
| Argo | Manifestes versionnés inspectés : [monitoring-application.yaml](../../k8s/gitops/monitoring-application.yaml). | La révision Argo effective peut différer de la branche locale. |

## Risques, limites et décisions

Les risques inhérents R01, R02, R03, R05 et R09 restent prioritaires. Le
[registre révisé](registre-risques.md) détaille les contrôles et ne recalcule
pas un score résiduel sans preuve suffisante.

L'équipe doit confirmer les responsables, échéances et acceptations ; capturer
la révision Argo et les targets Prometheus effectives ; décider le canal
Alertmanager permanent ; fournir les preuves IAM/OIDC, restauration MongoDB,
NetworkPolicy+CNI, PSA et backend Terraform ; et décider si un DAST
authentifié/API est requis. Ce document n'est ni une validation d'équipe ni
une attestation AWS.

Voir aussi le [plan d'amélioration](plan-amelioration-continue-scrum44.md), la
[matrice](matrice-controles.md) et le [guide](guide-auditabilite.md).
