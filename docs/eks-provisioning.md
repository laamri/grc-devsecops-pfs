# US04 — SCRUM-22 — Provisionnement EKS

La configuration existante a été complétée sur la branche `srum-22` le
29 novembre 2026, en conservant les modifications locales initiales.
Aucun `terraform apply` ou `destroy` n'a été exécuté. Les AC de déploiement,
de nœuds Ready, d'accès réels et de destruction restent à valider.

## Configuration préparée

| Élément | Valeur |
|---|---|
| Compte / région / cluster | `132415609490` / `eu-north-1` / `grc-devsecops-pfs-eks` |
| Kubernetes | `1.37`, support standard vérifié par AWS CLI ; précondition Terraform sur le catalogue régional |
| Politique de support | `STANDARD`, sans maintien volontaire en support étendu |
| Workers | Managed Node Group AL2023 x86_64, `t3.medium`, min 1 / souhaité 2 / max 3 |
| Disques / métadonnées | gp3 20 Gio chiffrés, IMDSv2 obligatoire, hop limit 1 |
| Réseau | Deux subnets privés, NAT et routes attendues avant le bootstrap |
| API | Privée activée ; module privé par défaut, mode local Windows public limité aux IPv4 /32 choisi le 01/12/2026 |
| Accès | API Access Entries, rôles IAM explicites, pas de privilège implicite du créateur |
| Audit | Cinq catégories CloudWatch, rétention 30 jours, chiffrement KMS |
| Secrets Kubernetes | Chiffrement avec clé KMS à rotation activée |
| CNI | Rôle IRSA dédié, NetworkPolicy activé dans l'add-on |
| Add-ons | VPC CNI `v1.22.4-eksbuild.14`, CoreDNS `v1.14.7-eksbuild.35`, kube-proxy `v1.37.0-eksbuild.39` |

Les versions des add-ons sont épinglées et ont été confirmées compatibles par AWS
CLI. Modifier `eks_addon_versions` avec `eks_kubernetes_version` lors d'une montée
de version. Le dimensionnement reste à mesurer avec les workloads réels.
Ni driver EBS CSI, ni Ingress, ni applications ne sont déployés par ce module.
L'utilisation future de volumes EBS exigera le driver CSI et son identité IAM.

Les permissions et communications sont détaillées dans les matrices
[IAM](iam-permissions-matrix.md) et [réseau](network-flow-matrix.md).

## Préparer les paramètres réels

Depuis la racine du dépôt, dans PowerShell :

```powershell
$env:AWS_PROFILE = 'pfs-dev'
aws sts get-caller-identity
Copy-Item infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars
```

Compléter `terraform_trusted_role_arns` et `eks_admin_role_arns` avec des rôles
IAM existants et revus. Ne jamais utiliser un ARN de session STS. Ne pas laisser
les valeurs `REPLACE_WITH_*`. Les fichiers `.tfvars` sont ignorés par Git.
Le plan de revue a utilisé temporairement le rôle connecté
`arn:aws:iam::132415609490:role/managed/AccountFullAccessRole` pour examiner le code.
Ce choix n'est pas enregistré comme configuration par défaut ni comme décision
sur les futurs administrateurs.

Avec l'API privée, prévoir une connexion au VPC (VPN, bastion ou hôte SSM) et une
règle d'entrée TCP 443 limitée à cette origine sur le SG control plane. Ce chemin
n'est pas provisionné ici. Pour administrer depuis un poste public sans ce chemin,
activer `eks_endpoint_public_access` et fournir son IP publique réelle `/32` dans
`eks_public_access_cidrs`. Aucune IP d'équipe n'a été devinée. Depuis le choix du
mode Windows, seules les adresses IPv4 individuelles /32 sont acceptées ; les
plages /24, IPv6, `0.0.0.0/0` et une liste vide avec API publique sont refusées.

## Mode choisi : kubectl depuis Windows (01/12/2026)

L'utilisateur a choisi l'administration depuis son PC sans VPN pour le PFS.
Le fichier local `terraform.tfvars` active l'API publique et contient uniquement
l'IP publique du poste en /32. L'IP a été comparée au résultat AWS checkip le
01/12/2026 ; elle n'est pas enregistrée dans cette documentation versionnée.
Ne pas ajouter l'IP NAT des workers : ceux-ci utilisent l'endpoint privé.
L'API publique accepte uniquement HTTPS et exige toujours une identité IAM
autorisée via Access Entries. Les workers restent dans les subnets privés.

Décision de développement **US04-WIN-01**, réexamen au plus tard le
**31 décembre 2026** : les règles Trivy `AWS-0040` et `AWS-0041` sont exceptées
uniquement sur `aws_eks_cluster.main` dans le module EKS, avec expiration.
La surface d'attaque publique demeure : ce ne sont pas des alertes corrigées par
une API privée. Le module impose /32, accès privé conservé et administrateurs
explicites ; les tests vérifient ces conditions. Aucun ignore global n'a été créé.
Avant production ou à l'échéance, adopter un accès privé (VPN/CloudShell VPC),
ou réexaminer et documenter la décision ; ne pas prolonger silencieusement.

Le `kubectl` fourni par Docker sur ce poste est `v1.34.1`, trop éloigné du cluster
1.37 pour la compatibilité AWS documentée (une version mineure d'écart maximum).
Un client **v1.37.3** Windows amd64 a donc été téléchargé depuis `dl.k8s.io`,
vérifié avec son SHA-256 officiel et placé dans `.tools/kubectl/kubectl.exe`.
Ce dossier est ignoré par Git ; le PATH système et le binaire Docker ne changent
pas. Le détail local de vérification est dans `.tools/kubectl/install.json`.
Sur les autres postes, installer un client compatible selon
[la procédure Kubernetes Windows](https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/).

Depuis la racine du dépôt, vérifier le client et l'identité AWS :

```powershell
$kubectl = (Resolve-Path '.tools/kubectl/kubectl.exe').Path
& $kubectl version --client
$env:AWS_PROFILE = 'pfs-dev'
aws sts get-caller-identity
Invoke-RestMethod https://checkip.amazonaws.com
```

Si l'IP change, remplacer son ancienne valeur dans `terraform.tfvars`, sans
élargir le masque. Régénérer le plan et l'appliquer après revue. La modification
du fichier seule ne change pas l'accès sur un cluster déjà déployé.

Après déploiement uniquement, avec un profil qui assume un rôle de
`eks_admin_role_arns`, préparer le kubeconfig isolé et utiliser le client local :

```powershell
$adminProfile = Read-Host 'Profil AWS administrateur EKS'
aws sts get-caller-identity --profile $adminProfile
aws eks update-kubeconfig --profile $adminProfile --region eu-north-1 --name grc-devsecops-pfs-eks --alias pfs-eks --kubeconfig ./reports/us04/kubeconfig
& $kubectl --kubeconfig ./reports/us04/kubeconfig --context pfs-eks get nodes -o wide
& $kubectl --kubeconfig ./reports/us04/kubeconfig --context pfs-eks get pods -A
```

Le profil actuellement configuré utilise `AccountFullAccessRole`. Ce mode réseau
ne réduit pas ses permissions AWS : un rôle administrateur dédié reste à définir
et tester. Les Access Entries doivent contenir l'ARN IAM du rôle, jamais l'ARN STS
de session. Les instructions AWS sont dans
[la procédure kubeconfig](https://docs.aws.amazon.com/eks/latest/userguide/create-kubeconfig.html).

Le provider vérifie le compte cible. Le backend S3 préexistant reste inchangé.
Les zones réseau et le backend sont prévus pour Stockholm ; changer la région
exige de revoir également ces paramètres.

## Vérifications réalisées

- Authentification AWS `pfs-dev` réussie, rôle de session `AccountFullAccessRole`.
- `terraform state list` : aucune ressource.
- `eks list-clusters` : aucun cluster dans `eu-north-1`.
- Recherche VPC par tag Project, rôles par préfixe et ressources régionales taguées
  Project : listes vides. Cela ne prouve pas l'absence de ressources non taguées.
- Fournisseur GitHub OIDC et dépôts ECR `pfs-backend` / `pfs-frontend` existants.
- Terraform `1.15.8`, provider AWS `6.69.1`, versions conservées.
- Résultats finaux : [preuve synthétique](evidence/us04-config-review.json).
- Les rapports détaillés locaux sont dans `reports/us04/`, ignoré par Git.

Les tests `terraform test` utilisent un provider simulé : ils ne prouvent pas
qu'un cluster réel est utilisable. Les tests RBAC Minikube restent des preuves
Minikube et ne valident pas les autorisations AWS/EKS.

## Exceptions Trivy et limites

Le premier scan signalait 7 alertes HIGH/CRITICAL : secrets EKS, exposition API,
sorties générales des deux SG historiques et IP publiques automatiques.
Les ouvertures générales de ports et les IP automatiques ont été supprimées.
Deux règles TCP 443 vers `0.0.0.0/0` restent nécessaires à l'architecture NAT :
workers EKS et services historiques. Elles ne filtrent pas la destination HTTPS,
et un tunnel/exfiltration sur 443 reste possible.

Ces deux ressources portent une exception locale `AWS-0104`, expirant le
**31 janvier 2027**, sans fichier d'exclusion global. Le contrôle HIGH/CRITICAL
passe avec ces exceptions ; ce résultat ne signifie pas zéro risque résiduel.
Le test réseau et le test EKS verrouillent la restriction Internet à TCP 443.
Avant production ou à l'échéance, remplacer ces sorties par des VPC endpoints
et/ou un proxy de sortie avec destinations autorisées, puis retirer les exceptions.
Le mode Windows ajoute les deux exceptions ciblées US04-WIN-01, expirant le
31/12/2026. Les deux exceptions HTTPS précédentes restent distinctes et expirent
le 31/01/2027. Un scan réussi avec ces quatre exceptions ne prouve pas une
absence de risque ; conserver la décision et ses limites avec les preuves.

Le SG principal EKS généré par AWS garde sa sortie générale. Les workers ont leur
SG propre et n'héritent pas de cette sortie. Les NACL sont celles par défaut.
La NAT unique n'est pas hautement disponible. Le rôle Terraform est privilégié et
ses permissions doivent encore être exercées avec une vraie identité dédiée.

## Reproduire les contrôles sans déploiement

```powershell
$env:AWS_PROFILE = 'pfs-dev'
terraform '-chdir=infra/terraform' init -input=false
terraform '-chdir=infra/terraform' fmt -check -recursive
terraform '-chdir=infra/terraform' validate
terraform '-chdir=infra/terraform' test -no-color
trivy config --tf-vars ./infra/terraform/terraform.tfvars --skip-dirs '**/.terraform' --skip-files '**/*.tfplan' --severity 'HIGH,CRITICAL' --exit-code 1 infra/terraform
terraform '-chdir=infra/terraform' plan -input=false -lock-timeout=30s '-out=us04-windows.tfplan'
terraform '-chdir=infra/terraform' show us04-windows.tfplan
trivy config --severity 'HIGH,CRITICAL' --exit-code 1 infra/terraform/us04-windows.tfplan
```

La CI ajoute fmt/validate/tests sans backend ni identifiants AWS ; le scan IaC
existant reste obligatoire. Ne pas publier les fichiers de plan, d'état ou les
paramètres locaux. Relire les rapports et le plan avec les identités définitives.
Le scan des sources exclut les anciens plans : Trivy sait aussi lire les binaires
`.tfplan`, qui conservent leurs anciennes valeurs. Le plan final est scanné
séparément. Le scan CI sans `.tfvars` local ne remplace pas cette vérification.
Les 16 tests actuels remplacent le résultat historique de 12 tests du 29/11.
Voir [la preuve Windows du 01/12](evidence/us04-windows-admin-review.json).

## Déploiement et validation à effectuer

Le plan comprend un control plane EKS, des instances, EBS, NAT, EIP, KMS et logs
facturables. Vérifier le budget et une fenêtre de nettoyage avant exécution.
Après revue du plan final, depuis la racine du dépôt :

```powershell
terraform '-chdir=infra/terraform' apply us04-windows.tfplan
# Utiliser un profil qui assume effectivement un rôle de eks_admin_role_arns.
$adminProfile = Read-Host 'Profil AWS administrateur EKS'
aws sts get-caller-identity --profile $adminProfile
$kubectl = (Resolve-Path '.tools/kubectl/kubectl.exe').Path
aws eks update-kubeconfig --profile $adminProfile --region eu-north-1 --name grc-devsecops-pfs-eks --alias pfs-eks --kubeconfig ./reports/us04/kubeconfig
& $kubectl --kubeconfig ./reports/us04/kubeconfig --context pfs-eks wait --for=condition=Ready nodes --all --timeout=10m
& $kubectl --kubeconfig ./reports/us04/kubeconfig --context pfs-eks get nodes -o wide
& $kubectl --kubeconfig ./reports/us04/kubeconfig --context pfs-eks get pods -A
& $kubectl --kubeconfig ./reports/us04/kubeconfig --context pfs-eks auth can-i '*' '*' --all-namespaces
aws eks list-access-entries --profile $adminProfile --region eu-north-1 --cluster-name grc-devsecops-pfs-eks
```

Vérifier deux nœuds Ready et les add-ons ACTIVE. Vérifier chaque association avec
`aws eks list-associated-access-policies`. Tester un second profil IAM sans Access
Entry, avec un kubeconfig séparé et la **même connectivité réseau** : les requêtes
Kubernetes doivent échouer pour une raison d'authentification/autorisation.
Un timeout réseau seul ne prouve pas le refus IAM. L'accès au control plane et
l'administration Kubernetes sont des contrôles distincts. Vérifier également le
refus depuis une IP hors liste si l'API publique a été activée.

## Destruction et reproductibilité à effectuer

Supprimer d'abord les ressources Kubernetes éventuellement créées par des
contrôleurs (Load Balancers, volumes, etc.) avec une procédure revue. Depuis la
racine du dépôt, générer et examiner un plan de destruction :

```powershell
terraform '-chdir=infra/terraform' plan -destroy -input=false -lock-timeout=30s '-out=us04-destroy.tfplan'
terraform '-chdir=infra/terraform' show us04-destroy.tfplan
# Après revue de ce plan uniquement :
terraform '-chdir=infra/terraform' apply us04-destroy.tfplan
terraform '-chdir=infra/terraform' state list
aws eks list-clusters --region eu-north-1
aws ec2 describe-vpcs --region eu-north-1 --filters 'Name=tag:Project,Values=grc-devsecops-pfs'
aws iam list-roles --query "Roles[?starts_with(RoleName, 'grc-devsecops-pfs')].RoleName"
aws resourcegroupstaggingapi get-resources --region eu-north-1 --tag-filters 'Key=Project,Values=grc-devsecops-pfs'
```

La destruction concerne les ressources du state partagé dev, dont réseau et IAM.
Le bucket de state, GitHub OIDC et ECR préexistants sont hors de ce state et doivent
rester présents. La clé KMS sera PendingDeletion pendant 7 jours ; ce reliquat
attendu doit être enregistré et vérifié ensuite. Rechercher aussi EIP, ENI, NAT,
volumes et logs non tagués. Une liste taguée vide ne suffit pas à conclure.
Les rôles liés aux services créés automatiquement par AWS ne sont pas gérés par
ce state ; les inventorier séparément et vérifier leur usage partagé.
Recréer un nouveau plan après destruction et refaire les contrôles de nœuds et
d'accès pour prouver la reproductibilité. Ne clôturer les quatre AC qu'avec leurs
sorties réelles datées.

Références : [versions EKS](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html),
[Access Entries](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html),
[identité du CNI](https://docs.aws.amazon.com/eks/latest/best-practices/vpc-cni.html).
