# SCRUM-44 / US32 — Plan d'amélioration continue

Les responsables et échéances sont proposés pour décision ; « à planifier »
ne signifie pas accepté.

| Priorité | Action | Risque | Responsable proposé | Échéance proposée | Preuve attendue | État |
| --- | --- | --- | --- | --- | --- | --- |
| P0 | Capturer révision Argo, targets Prometheus et manifests chargés. | R03,R10 | Exploitation/Kubernetes | Avant validation | Export Argo, targets et SHA concordants | À planifier |
| P0 | Tester sauvegarde et restauration des deux bases sur cible isolée. | R05 | Référent données | Prochain exercice | Journaux, comptages, durée, checksums | À planifier |
| P0 | Vérifier OIDC, séparation des rôles et refus IAM/ECR. | R01,R09 | Infrastructure AWS | Prochaine revue AWS | Politiques expurgées et sorties de refus | À planifier |
| P1 | Tester NetworkPolicy avec CNI et PSA conforme/non conforme. | R06-R08 | Kubernetes | Prochaine revue cluster | Sondes, `auth can-i`, admission | À planifier |
| P1 | Décider un canal permanent, secret hors Git et rotation. | R02,R10 | Exploitation/Sécurité | Après décision | Configuration expurgée et reçu firing/resolved | À planifier |
| P1 | Exécuter DAST/API authentifié sur cible autorisée et archiver le run. | R03,R04 | Application/CI-CD | Prochaine livraison | Rapport ZAP, contexte et gate | À planifier |
| P2 | Tester intercomptes JWT/Mongo et TLS/Ingress effectifs. | R04,R08 | Application/Données | Prochaine campagne | Cas autorisés/refusés sans données personnelles | À planifier |

Les preuves suivront le [guide d'auditabilité](guide-auditabilite.md), sans
secrets, jetons ni données personnelles.
