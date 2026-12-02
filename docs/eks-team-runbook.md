# Guide équipe — Déployer, administrer et arrêter Amazon EKS

**Projet :** GRC DevSecOps PFS · **US04 / SCRUM-22** · **Dernière mise à jour :** 1 décembre 2026

> À lire avant toute intervention AWS. Ce guide s'adresse aux membres de l'équipe autorisés à administrer l'environnement de développement. Il complète [eks-provisioning.md](eks-provisioning.md), dont les informations initiales de dimensionnement et d'état de validation doivent être actualisées à partir de ce retour d'expérience.

## 1. Où en sommes-nous ?

Le 1 décembre 2026, le cluster EKS a été provisionné avec Terraform, puis réparé après un échec de lancement EC2. Les vérifications réelles ont confirmé deux nœuds Ready, six Pods système Running (aucun redémarrage), trois add-ons ACTIVE, un accès administrateur fonctionnel et un plan Terraform sans changement. Le frontend, le backend et la base de données ne sont pas encore déployés sur EKS. Les images ECR et les manifestes Kubernetes sont des livrables distincts de la plateforme.

| Élément | Configuration validée ou prévue |
|---|---|
| Compte AWS / région | `132415609490` / `eu-north-1` (Stockholm) |
| Cluster / Node Group | `grc-devsecops-pfs-eks` / `grc-devsecops-pfs-nodes` |
| Kubernetes | 1.37 (nœuds observés : 1.37.1) |
| Workers | `c7i-flex.large`, x86_64, Amazon Linux 2023, 2 vCPU et 4 Gio chacun |
| Dimensionnement | min 1, souhaité 2, max 3 ; 4 vCPU et 8 Gio bruts pour 2 nœuds |
| VPC | `10.0.0.0/16` ; subnets publics `10.0.1.0/24`, `10.0.2.0/24` ; privés `10.0.10.0/24`, `10.0.11.0/24` |
| Réseau | Deux AZ, NAT Gateway unique, workers sans IP publique |
| Sécurité prévue | API privée activée ; publique optionnelle avec CIDR restreints ; chiffrement KMS, IMDSv2, logs CloudWatch, Access Entries |
| Backend Terraform | S3 `pfs-tfstate-132415609490-eu-north-1`, clé `dev/terraform.tfstate`, verrou S3 natif, versioning |
| Versions observées/documentées | Terraform 1.15.8 ; provider AWS 6.69.1 ; Trivy 0.76.2 |

Les adresses IP privées, identifiants de ressources et endpoint du cluster peuvent changer après destruction/recréation. Ne jamais les coder en dur dans les applications.

| Critère US04 | Statut au 01/12/2026 |
|---|---|
| AC1 — provisionnement automatique | Réussi après réparation Terraform ; reprovisionnement complet depuis zéro à confirmer |
| AC2 — nœuds Ready | Validé : 2/2 |
| AC3 — administrateurs explicitement autorisés | Test positif et association IAM validés ; test négatif et vérification des détenteurs des rôles à faire |
| AC4 — destruction propre documentée et testée | Procédure ci-dessous ; exécution et preuves encore à produire |

## 2. Règles de collaboration

- Chaque collègue utilise sa propre identité AWS ; aucun partage de mot de passe, de clé, de jeton ni de profil de session.
- Les collègues sont considérés comme administrateurs fonctionnels du projet, mais leurs identités AWS doivent être explicitement approuvées et autorisées. Un accès GitHub/Jira ne donne pas accès à AWS ou Kubernetes.
- Le state `dev` est partagé : un seul opérateur effectue les opérations d'écriture à la fois. Annoncer toute création, modification ou destruction à l'équipe. Ne pas désactiver le verrouillage.
- Un seul opérateur maintient la configuration effective commune (`terraform.tfvars` local transmis par un canal interne approuvé, ou variables sécurisées de CI). Ne pas appliquer un fichier local divergent qui retirerait les CIDR ou rôles des collègues.
- Le rôle de déploiement Terraform et le rôle administrateur Kubernetes ont des fonctions différentes. Le rôle `AccountFullAccessRole` a servi aux tests ; il reste trop large pour un usage courant en production. Le rôle Terraform dédié doit encore être testé avec une vraie identité qui l'assume.
- Préférer un PR relu, tests, scan, plan, approbation et apply contrôlé. Ne pas modifier manuellement les ressources suivies par Terraform sauf procédure d'urgence documentée.

## 3. Prérequis et préparation locale (Windows / PowerShell)

Installer Git, AWS CLI v2 (avec `aws login`), Terraform, kubectl compatible avec la version EKS, Trivy ; VS Code est facultatif. Utiliser les versions fixées dans `versions.tf` et `.terraform.lock.hcl`.

```powershell
git --version
aws --version
terraform version
kubectl version --client
trivy --version
```

Depuis la racine du dépôt déjà cloné, vérifier la branche et récupérer les modifications validées par l'équipe (US04 sur `srum-22` d'après la documentation initiale ; utiliser la branche intégrée après fusion).

```powershell
git status -sb
git fetch origin
# Après avoir sélectionné la branche convenue et sauvegardé ses modifications :
git pull --ff-only
cd infra/terraform
Get-Location
```

Toutes les commandes Terraform des sections suivantes sont exécutées **depuis `infra/terraform`**. Depuis la racine uniquement, on peut utiliser `terraform "-chdir=infra/terraform" ...`. Ne pas cumuler `cd` et ce `-chdir`. Sous PowerShell, mettre entre guillemets les arguments Terraform contenant `=`.

## 4. Authentification AWS individuelle

Le responsable AWS doit d'abord attribuer à chaque collègue une identité autorisée sur le compte du projet. Le profil `pfs-dev` est simplement un nom local ; chaque poste peut employer ce même nom pour sa propre identité.

```powershell
aws login --profile pfs-dev --region eu-north-1
aws configure set region eu-north-1 --profile pfs-dev
$env:AWS_PROFILE = "pfs-dev"
$env:AWS_REGION = "eu-north-1"
aws sts get-caller-identity --profile pfs-dev
```

Vérifier le compte `132415609490` et le rôle attendu avant toute commande. Si des variables AWS de clés statiques ou de session existent, vérifier leur provenance et les retirer de cette session si elles contredisent le profil choisi. Renouveler `aws login` avant une opération longue ; la durée de session et le renouvellement dépendent du mécanisme d'authentification. Si l'organisation utilise IAM Identity Center, suivre sa procédure `aws sso login` plutôt que supposer que tous les profils utilisent `aws login`.

Le rôle IAM utilisé lors des tests est `arn:aws:iam::132415609490:role/managed/AccountFullAccessRole`. L'ARN temporaire `arn:aws:sts::...:assumed-role/...` retourné par STS ne doit pas être placé dans les listes de rôles Terraform. Demander au responsable IAM l'ARN permanent exact (chemin inclus), ou si autorisé :

```powershell
aws iam get-role --role-name AccountFullAccessRole --query "Role.Arn" --output text
```

## 5. Configurer les accès de toute l'équipe

Deux barrières indépendantes protègent l'API : la connectivité réseau et l'authentification/autorisation IAM + EKS. Il faut satisfaire les deux. Une IP autorisée ne confère pas un droit administrateur ; un rôle administrateur ne contourne pas le filtrage réseau.

### Récupérer son IP publique

Chaque collègue exécute depuis son propre poste, sur le réseau qu'il utilisera avec kubectl :

```powershell
$publicIp = (Invoke-RestMethod -Uri "https://checkip.amazonaws.com").Trim()
"$publicIp/32"
```

Envoyer le CIDR obtenu au responsable du déploiement via un canal interne. Une IP publique peut changer (box, VPN, réseau mobile) ou être partagée avec d'autres utilisateurs. `/32` désigne une seule IPv4, pas une personne. Ne jamais utiliser `0.0.0.0/0` pour dépanner.

### Préparer les variables locales

```powershell
if (-not (Test-Path terraform.tfvars)) {
    Copy-Item terraform.tfvars.example terraform.tfvars
}
code terraform.tfvars
```

Extrait à adapter au fichier exemple du dépôt, **pas à copier avec des placeholders non remplacés** :

```hcl
terraform_trusted_role_arns = [
  "<ARN_IAM_APPROUVE_POUR_TERRAFORM>"
]
eks_admin_role_arns = [
  "<ARN_IAM_ADMIN_1>",
  "<ARN_IAM_ADMIN_2>",
  "<ARN_IAM_ADMIN_3>"
]
eks_endpoint_public_access = true
eks_public_access_cidrs = [
  "<IP_PUBLIQUE_ADMIN_1>/32",
  "<IP_PUBLIQUE_ADMIN_2>/32",
  "<IP_PUBLIQUE_ADMIN_3>/32"
]
eks_kubernetes_version = "1.37"
eks_node_instance_types = ["c7i-flex.large"]
eks_node_min_size = 1
eks_node_desired_size = 2
eks_node_max_size = 3
```

Si tous les collègues utilisent un même rôle IAM approuvé, une seule entrée ARN suffit ; vérifier les personnes pouvant l'assumer. Pour une administration privée uniquement, désactiver l'endpoint public et prévoir une connectivité privée VPN/bastion/SSM et les règles réseau adaptées (non provisionnées actuellement). L'endpoint privé reste activé dans les deux modes. Conserver les versions des add-ons du fichier exemple, vérifier leur compatibilité avant tout changement. `terraform_trusted_role_arns` autorise la prise du rôle Terraform, mais ne configure pas automatiquement l'assumption de ce rôle par le provider.

Pour ajouter un collègue ou modifier une IP après déploiement, mettre à jour la liste commune complète puis suivre la procédure plan/apply. Un administrateur existant peut effectuer le changement via Terraform même si kubectl est devenu inaccessible, sous réserve des permissions AWS nécessaires. Vérifier ensuite l'accès des collègues.

## 6. Préparer et déployer l'infrastructure

### 6.1 Budget, type EC2 et disponibilité

Avant toute création, consulter [AWS Billing](https://console.aws.amazon.com/billing/home). EKS, NAT, IPv4 publiques, EC2, disques, KMS et logs peuvent coûter de l'argent. Free Tier eligible n'est pas une garantie de gratuité ni de capacité de lancement. Si passage au plan payant, revoir quotas, budget et alertes ; ne pas supposer que les crédits s'appliquent à toutes les ressources.

```powershell
aws ec2 describe-instance-types --region eu-north-1 `
  --filters "Name=free-tier-eligible,Values=true" "Name=processor-info.supported-architecture,Values=x86_64" `
  --query "InstanceTypes[].{Type:InstanceType,vCPU:VCpuInfo.DefaultVCpus,RAM_MiB:MemoryInfo.SizeInMiB}" --output table
aws ec2 describe-instance-type-offerings --region eu-north-1 `
  --location-type availability-zone --filters "Name=instance-type,Values=c7i-flex.large" `
  --query "InstanceTypeOfferings[].Location" --output table
```

Le lancement réel de `c7i-flex.large` a réussi le 1 décembre. Le type `t3.medium` avait été refusé par le compte Free Tier. Vérifier aussi les versions EKS/add-ons dans le catalogue AWS si le déploiement est effectué ultérieurement.

### 6.2 Initialisation et contrôles

```powershell
terraform init -input=false
terraform workspace show
terraform state list
terraform fmt -check -recursive
terraform validate
terraform test -no-color
```

Le state partagé doit correspondre à l'environnement `dev` prévu par le backend ; ne pas créer de workspace ou de backend différent sans décision d'équipe. `terraform test` exécute les trois fichiers `.tftest.hcl` du dossier `tests/` (9 EKS, 2 IAM, 1 réseau). Les 12 tests ont réussi avec un provider simulé : ils valident des règles du code, pas le fonctionnement du cloud réel. Un résultat `0 passed` ne valide rien.

```powershell
terraform plan "-input=false" "-lock-timeout=30s" "-out=us04-deploy.tfplan"
# Seulement si le plan a réussi :
terraform show us04-deploy.tfplan
trivy config --tf-vars terraform.tfvars --skip-dirs .terraform --severity HIGH,CRITICAL --exit-code 1 .
trivy config --severity HIGH,CRITICAL --exit-code 1 us04-deploy.tfplan
```

Ne poursuivre qu'après succès des contrôles ou acceptation formelle des risques résiduels par l'équipe. Le scan du dossier peut inclure d'anciens plans locaux : scanner aussi explicitement le plan final. L'avertissement de variables manquantes doit être résolu ou expliqué. Contrôler le plan : type EC2, CIDR effectifs, rôles, chiffrement, absence de destruction imprévue. Un nouveau déploiement avait prévu 54 créations ; un environnement existant doit produire seulement les différences attendues.

### 6.3 Appliquer le plan approuvé

```powershell
terraform apply "us04-deploy.tfplan"
```

Ne jamais appliquer un ancien plan si le fichier de variables a changé. Régénérer le plan et le faire relire. Ne pas lancer d'opérations Terraform concurrentes. Un apply réussi affiche `Apply complete!`. En cas d'erreur, voir section 10.

## 7. Utiliser EKS depuis son poste

Chaque collègue autorisé peut se connecter **sans refaire Terraform** si le cluster existe et que son identité et son réseau sont autorisés.

```powershell
$cluster = "grc-devsecops-pfs-eks"
aws eks describe-cluster --profile pfs-dev --region eu-north-1 --name $cluster `
  --query "cluster.{Status:status,Version:version,Access:accessConfig,VPC:resourcesVpcConfig}" --output json
aws eks update-kubeconfig --profile pfs-dev --region eu-north-1 --name $cluster --alias pfs-eks
kubectl config current-context
kubectl --context pfs-eks get nodes -o wide
kubectl --context pfs-eks wait --for=condition=Ready nodes --all --timeout=10m
kubectl --context pfs-eks get pods -A
kubectl --context pfs-eks get deployments,services -A
```

`update-kubeconfig` nécessite notamment `eks:DescribeCluster`. Le fichier kubeconfig configure l'endpoint et la commande d'authentification ; il ne crée pas de privilèges. Toujours préciser `--context pfs-eks` pour ne pas toucher Minikube par erreur. Ne pas publier le kubeconfig. Après recréation, exécuter à nouveau `update-kubeconfig`.

### Add-ons et vérifications

```powershell
aws eks describe-nodegroup --region eu-north-1 --cluster-name $cluster `
  --nodegroup-name grc-devsecops-pfs-nodes `
  --query "nodegroup.{Status:status,Instances:instanceTypes,Health:health,Scaling:scalingConfig}" --output json
foreach ($addon in @("vpc-cni", "coredns", "kube-proxy")) {
    aws eks describe-addon --region eu-north-1 --cluster-name $cluster --addon-name $addon `
      --query "addon.{Name:addonName,Status:status,Health:health}" --output json
}
```

| Add-on | Rôle | Résultat observé |
|---|---|---|
| VPC CNI (`aws-node`) | Attribution des IP aux Pods et réseau VPC | 2 Pods Running |
| CoreDNS | Résolution des noms de Services Kubernetes | 2 Pods Running |
| kube-proxy | Règles de routage des Services vers les Pods | 2 Pods Running |

Les add-ons sont des composants de plateforme, pas les applications. Leurs états ACTIVE/Running sont de bonnes preuves de santé, sans remplacer des tests applicatifs de DNS et de réseau.

### Vérifications IAM

```powershell
kubectl --context pfs-eks auth whoami
kubectl --context pfs-eks auth can-i '*' '*' --all-namespaces
aws eks list-access-entries --region eu-north-1 --cluster-name $cluster
$adminArn = Read-Host "ARN IAM permanent de l'administrateur a verifier"
aws eks list-associated-access-policies --region eu-north-1 --cluster-name $cluster --principal-arn $adminArn
```

Le rôle testé a reçu `AmazonEKSClusterAdminPolicy` de portée `cluster`. Les deux autres entrées observées sont le rôle de service EKS et celui des nœuds ; leur présence ne signifie pas qu'ils sont administrateurs humains. Vérifier toutes les entrées et les RBAC pertinents. `auth whoami` contient des identifiants de session : expurger avant partage.

**Test négatif encore à faire :** utiliser une vraie seconde identité IAM approuvée pour le test, sans Access Entry ni autre droit Kubernetes, avec un profil `pfs-denied` et la même connectivité réseau. Elle doit disposer des droits AWS nécessaires à `DescribeCluster` si on génère un kubeconfig par cette méthode. Ne pas ajouter d'accès Kubernetes à cette identité pour le test.

```powershell
aws sts get-caller-identity --profile pfs-denied
$denyConfig = Join-Path $env:TEMP "pfs-denied-kubeconfig"
aws eks update-kubeconfig --profile pfs-denied --region eu-north-1 --name $cluster --alias pfs-denied --kubeconfig $denyConfig
kubectl --kubeconfig $denyConfig --context pfs-denied get nodes
```

Attendu : `Unauthorized` ou `Forbidden` ; un timeout ou un échec de `DescribeCluster` ne valide pas le refus Kubernetes. Tester également l'accès depuis une IP hors liste si l'API publique est activée. Ne pas réutiliser la session admin pour simuler ce test.

## 8. Continuer les User Stories applicatives

Les images Docker existantes (`pfs-frontend`, `pfs-backend`) sont stockées dans ECR ; cela ne signifie pas qu'elles tournent dans EKS. Les nœuds sont des machines EC2 qui hébergent les Pods. Les adresses IP des Pods et des nœuds sont dynamiques ; les applications utilisent des Services et noms DNS Kubernetes.

- Relire les manifestes `k8s/` et leurs overlays avant utilisation ; ne pas appliquer aveuglément toute l'arborescence, notamment les tests et configurations Minikube.
- Vérifier le registre, les tags/digests, les permissions de pull, les namespaces, Secrets, quotas, RBAC, NetworkPolicies et probes.
- Le module EKS n'installe pas le driver EBS CSI, un contrôleur Ingress/Load Balancer, Argo CD ou la base de données. Ces composants doivent être provisionnés selon les US correspondantes ; les volumes EBS nécessitent le CSI et les permissions IAM adaptées.
- GitOps doit ensuite déployer les applications et maintenir leur état désiré. Ne pas modifier simultanément une même ressource via GitOps et `kubectl apply` sans coordination.

```powershell
aws ecr describe-repositories --region eu-north-1
aws ecr list-images --region eu-north-1 --repository-name pfs-frontend
aws ecr list-images --region eu-north-1 --repository-name pfs-backend
kubectl --context pfs-eks get namespaces
kubectl --context pfs-eks get pods -A -o wide
```

## 9. Modifier l'infrastructure sans tout reconstruire

Terraform compare le code souhaité, le state et les ressources réelles. Pour ajouter un service AWS, un module ou un nœud : modifier le code ou les variables, initialiser si nécessaire, tester, scanner, examiner un nouveau plan puis appliquer. Exemple : passer `eks_node_desired_size` de 2 à 3 (max 3) si le budget le permet et si aucun autoscaler ne gère déjà cette valeur. Une augmentation de capacité ne nécessite normalement pas de recréer le cluster.

```powershell
terraform init -input=false
terraform validate
terraform test -no-color
terraform plan "-input=false" "-lock-timeout=30s" "-out=us04-change.tfplan"
terraform show us04-change.tfplan
# Après scan, revue et accord :
terraform apply "us04-change.tfplan"
```

Lire les symboles : `+` création, `~` modification, `-` destruction, `-/+` remplacement. Une modification peut interrompre les applications ; pour un remplacement de Node Group en production, prévoir un nouveau groupe et une migration progressive des Pods avec capacité, répliques et contraintes de disponibilité adaptées. Ne pas utiliser `destroy` comme routine de mise à jour. Éviter `-target` sauf dépannage exceptionnel revu.

## 10. Incidents rencontrés et dépannage

| Symptôme | Cause / action |
|---|---|
| `Too many command line arguments` | Mettre les options Terraform avec `=` entre guillemets sous PowerShell. |
| `chdir ... path specified` | Déjà dans `infra/terraform` : retirer `-chdir`. |
| `0 passed, 0 failed` | Vérifier le dossier des tests ; attendu 12 tests dans la version actuelle. |
| `CREATE_FAILED`, `AsgInstanceLaunchFailures`, instance non éligible | `t3.medium` refusé ; `c7i-flex.large` a fonctionné. Vérifier le catalogue et le Node Group. |
| `ExpiredToken` pendant S3 PutObject | Renouveler la session ; vérifier state distant et éventuel `errored.tfstate` avant tout nouvel apply. |
| `kubectl` timeout | Vérifier IP actuelle, CIDR effectif, réseau privé/public et endpoint ; ne pas élargir à tout Internet. |
| `Unauthorized` / `Forbidden` | Vérifier profil réellement utilisé, ARN permanent, Access Entry, policy et RBAC. |
| State lock | Vérifier si un collègue exécute Terraform ; ne pas forcer le déverrouillage d'une opération active. |

### Cas réel : réparation ciblée du Node Group

Le premier apply a créé le VPC et le control plane mais échoué sur les nœuds ; un token S3 a également expiré. Après réauthentification, le state contenait le Node Group défaillant et aucun fichier de récupération n'était visible. Le plan de réparation a remplacé uniquement ce Node Group et créé CoreDNS/kube-proxy. Résultat : `3 added, 0 changed, 1 destroyed`, puis `No changes`.

En cas de nouvel échec :

```powershell
aws login --profile pfs-dev --region eu-north-1
$env:AWS_PROFILE = "pfs-dev"
Get-ChildItem -Force -File -Filter "*.tfstate*"
terraform state list
```

Comparer AWS et state avant toute opération. Sauvegarder le state dans un emplacement local protégé hors dépôt (`terraform state pull`), conserver tout `errored.tfstate`. Ne pas faire de `state push`, `state rm`, import ou `force-unlock` sans revue du problème, sauvegarde et accord d'équipe. Si le state connaît le Node Group défaillant et que le type a été corrigé, une réparation ciblée peut être planifiée :

```powershell
terraform plan "-input=false" "-lock-timeout=30s" "-replace=module.eks.aws_eks_node_group.main" "-out=us04-recovery.tfplan"
terraform show us04-recovery.tfplan
# Seulement si le périmètre est correct et approuvé :
terraform apply "us04-recovery.tfplan"
```

Ne pas remplacer un Node Group sain par cette procédure de dépannage.

## 11. Destruction complète de l'environnement dev (AC4)

> Opération destructive réservée à un administrateur autorisé après accord collectif. Le state couvre US03 (réseau et IAM) et US04 (EKS). La suppression du rôle CI peut interrompre la publication ECR via GitHub Actions jusqu'au reprovisionnement. Ne pas supprimer le compte AWS, le bucket S3 du state, les dépôts ECR préexistants ou le fournisseur GitHub OIDC.

Avant destruction : annoncer l'arrêt ; vérifier qu'aucun collègue n'utilise l'environnement ; sauvegarder les preuves et les données métier éventuelles. Aujourd'hui, seuls les Pods système ont été observés. Si des applications sont installées ultérieurement, arrêter la réconciliation GitOps et supprimer proprement les ressources applicatives qui créent des Load Balancers, volumes ou autres objets AWS, avec sauvegarde et validation des propriétaires. Ne pas effacer `kube-system` manuellement.

```powershell
aws login --profile pfs-dev --region eu-north-1
$env:AWS_PROFILE = "pfs-dev"
$env:AWS_REGION = "eu-north-1"
aws sts get-caller-identity
terraform state list
terraform plan "-destroy" "-input=false" "-lock-timeout=30s" "-out=us04-destroy.tfplan"
terraform show us04-destroy.tfplan
```

Vérifier toutes les destructions et l'absence du bucket de state, des ECR et de GitHub OIDC dans le plan. Ne pas appliquer si le plan échoue, si un autre environnement est concerné ou si des dépendances partagées ne sont pas validées. Après accord explicite :

```powershell
terraform apply "us04-destroy.tfplan"
```

### Contrôler le nettoyage réel

```powershell
terraform state list
aws eks list-clusters --region eu-north-1
aws ec2 describe-vpcs --region eu-north-1 --filters "Name=tag:Project,Values=grc-devsecops-pfs" --query "Vpcs[].VpcId"
aws ec2 describe-nat-gateways --region eu-north-1 --filter "Name=tag:Project,Values=grc-devsecops-pfs" --query "NatGateways[].{ID:NatGatewayId,State:State}"
aws ec2 describe-addresses --region eu-north-1 --filters "Name=tag:Project,Values=grc-devsecops-pfs" --query "Addresses[].AllocationId"
aws iam list-roles --query "Roles[?starts_with(RoleName, 'grc-devsecops-pfs')].RoleName"
aws logs describe-log-groups --region eu-north-1 --log-group-name-prefix /aws/eks/grc-devsecops-pfs-eks
aws resourcegroupstaggingapi get-resources --region eu-north-1 --tag-filters "Key=Project,Values=grc-devsecops-pfs"
aws s3api head-bucket --bucket pfs-tfstate-132415609490-eu-north-1
aws ecr describe-repositories --region eu-north-1 --repository-names pfs-frontend pfs-backend
aws iam get-open-id-connect-provider --open-id-connect-provider-arn arn:aws:iam::132415609490:oidc-provider/token.actions.githubusercontent.com
```

Vérifier aussi dans AWS les instances, EBS, interfaces ENI, EIP, NAT et Load Balancers non tagués associés au projet. Comparer avec l'inventaire avant destruction ; une liste de tags vide ne prouve pas l'absence de ressources orphelines. La NAT peut apparaître temporairement `deleted`. Les clés KMS peuvent rester `PendingDeletion` pendant le délai prévu (7 jours selon la documentation initiale) ; consigner et vérifier ensuite. Les rôles de service AWS automatiques peuvent subsister : vérifier leurs usages, ne pas les supprimer aveuglément.

Consulter Billing/Cost Explorer après nettoyage : les coûts peuvent apparaître avec un décalage. Le bucket S3, ses versions, ECR et autres ressources conservées peuvent encore générer des frais. Le passage au plan payant est une opération de gestion du compte distincte de Terraform.

### Reprovisionnement ultérieur

Reprendre sections 3 à 7 avec le state dev conservé, les CIDR actuels, les rôles approuvés et un nouveau plan. Ne pas réutiliser un plan d'avant destruction. Pour clôturer AC1/AC4, conserver les preuves datées d'un apply intégral depuis zéro et d'une destruction propre. Si le budget impose de laisser l'environnement arrêté, différer le test de reprovisionnement et le déclarer en attente plutôt que le déclarer réussi.

## 12. Sécurité, preuves GRC et Git

Le code privé par défaut avait deux exceptions locales `AWS-0104` (sortie HTTPS vers Internet pour workers et services historiques), échéance 31 janvier 2027 selon la documentation initiale. Le mode public restreint a remonté `AWS-0040` et `AWS-0041` CRITICAL. Le CIDR /32 réduit l'exposition mais ne supprime pas le risque. Ne pas présenter le scan comme vert sans preuves ; documenter propriétaire, justification, environnement, approbation, contrôles compensatoires et échéance. Préférer une API privée avec accès administrateur dédié et une sortie réseau filtrée en production. NAT unique et SG EKS généré par AWS restent des limites documentées.

Conserver les logs bruts dans un espace local protégé (par exemple `reports/us04/` selon la convention existante), puis produire des preuves expurgées dans `docs/evidence/`. Enregistrer date, environnement, commit, commande, résultat, code de retour et éventuelles exceptions. Inclure les tests, apply, Ready, add-ons, accès positif/négatif, plan sans changement, scan Trivy, destroy et reprovisionnement. Ne jamais fabriquer des preuves manquantes.

Avant de pousser, vérifier depuis la racine du dépôt :

```powershell
cd ../..
git status --short
git check-ignore infra/terraform/terraform.tfvars infra/terraform/us04-deploy.tfplan infra/terraform/errored.tfstate
# Ajouter le guide et les fichiers de code/docs relus explicitement :
git add docs/eks-team-runbook.md
git diff --cached --stat
git diff --cached
# Si Gitleaks est installé :
gitleaks git --staged --redact .
git commit -m "docs(eks): add team deployment and operations runbook"
git push -u origin HEAD
```

Ne pas pousser `.terraform/`, fichiers `.tfvars` locaux, states, plans binaires ou JSON, kubeconfigs, credentials, IP publiques personnelles ou logs bruts contenant des identifiants de session. Conserver `.terraform.lock.hcl` et le fichier exemple sans valeurs sensibles. Vérifier que les exclusions couvrent également les noms personnalisés de plans et sauvegardes. Mettre à jour `eks-provisioning.md` et `terraform.tfvars.example` (type EC2 réellement validé ou valeur explicitement paramétrée) dans le PR approprié ; ne pas modifier les autres documents sans relire leurs dépendances.

## 13. Références

- [Documentation de provisionnement US04](eks-provisioning.md)
- [Backend distant US02 et réseau US03](terraform-state.md)
- [Matrice IAM](iam-permissions-matrix.md) · [Matrice réseau](network-flow-matrix.md)
- [Audit RBAC local](cluster-admin-access.md) — les preuves Minikube ne remplacent pas les tests EKS.
- [Backlog Jira](https://uca-team-o1mjbk8j.atlassian.net/jira/software/projects/SCRUM/boards/1/backlog)
- [Terraform backend S3](https://developer.hashicorp.com/terraform/language/backend/s3) · [Récupération de state](https://developer.hashicorp.com/terraform/language/state/backends)
- [Trivy — Terraform](https://trivy.dev/docs/latest/guide/coverage/iac/terraform/)
- [AWS EKS — Access Entries](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html) · [Endpoint du cluster](https://docs.aws.amazon.com/eks/latest/userguide/cluster-endpoint.html)

*Guide établi à partir des documents du projet et des sorties de terminal du 1 décembre 2026. Les nouvelles procédures, notamment le test négatif IAM et la destruction, n'ont pas encore été exécutées dans le cadre de cette rédaction. Vérifier les noms de variables dans le fichier exemple de la branche réellement utilisée avant de copier les extraits.*
