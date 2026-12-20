# US03 / US04 — Matrice des permissions IAM

Configuration préparée le 29 novembre 2026. Les noms réels commencent par
`grc-devsecops-pfs-` ; les anciens exemples `safeops-*` ne correspondent pas au code.
Les rôles décrits ici ne sont pas encore créés par cette livraison.

| Rôle | Confiance | Permissions / usage |
|---|---|---|
| `grc-devsecops-pfs-terraform-role` | Compte projet avec condition `aws:PrincipalArn` égale aux rôles explicites de `terraform_trusted_role_arns` | Réseau tagué Project, rôles IAM préfixés projet, EKS du projet, logs EKS, clé KMS taguée et état S3 |
| `grc-devsecops-pfs-eks-cluster-role` | Service `eks.amazonaws.com` | `AmazonEKSClusterPolicy`, control plane |
| `grc-devsecops-pfs-eks-node-role` | Service `ec2.amazonaws.com` | `AmazonEKSWorkerNodePolicy` et `AmazonEC2ContainerRegistryPullOnly`, sans CNI |
| `grc-devsecops-pfs-eks-cni-role` | OIDC du cluster, audience STS et subject exact `system:serviceaccount:kube-system:aws-node` | `AmazonEKS_CNI_Policy`, via IRSA sur l'add-on VPC CNI |
| Rôles de `eks_admin_role_arns` | Confiance gérée hors de ce dépôt | Access Entry STANDARD et `AmazonEKSClusterAdminPolicy` à portée cluster pour chaque ARN fourni |
| `grc-devsecops-pfs-ci-role` | Fournisseur GitHub OIDC existant, audience STS, subject exact du dépôt et de `develop` | Lecture/publication sur `pfs-backend` et `pfs-frontend` uniquement ; token ECR sur `*` |
| `grc-devsecops-pfs-cluster-role` et son instance profile | Service EC2 | Rôle historique US03, conservé pour compatibilité ; aucun consommateur trouvé dans ce dépôt, non utilisé par EKS |

Le subject GitHub provient de la configuration documentée dans la CI :
`repo:laamri@122491199/grc-devsecops-pfs@1447407909:ref:refs/heads/develop`.
Le fournisseur OIDC existant est lu, sans être recréé ou importé. La variable GitHub
`AWS_ECR_PUBLISH_ROLE_ARN` n'a pas été modifiée ; le changement éventuel vers le
nouveau rôle demande d'abord sa création et un test de publication.

Les actions réseau sont explicites. Les créations exigent le tag Project, les
mutations le tag existant, et les tags initiaux sont limités aux opérations de
création autorisées. Les lectures EC2 restent globales. Les permissions EKS ciblent
les ARN cluster/nodegroup/addon/access-entry du projet. `iam:PassRole` cible les
trois rôles EKS et seulement les services EKS/EC2.

L'état est limité à `dev/terraform.tfstate` et à son fichier `.tflock` ; seule la
suppression du verrou est autorisée, pas celle du state. `ecr:GetAuthorizationToken`,
les catalogues EKS et certaines lectures AWS nécessitent `Resource="*"`.
Le rôle worker utilise encore la politique AWS PullOnly, dont le périmètre ECR
est plus large que les deux dépôts applicatifs.

Le rôle Terraform reste privilégié : il gère des politiques IAM, y compris les
siennes. Il ne constitue pas une frontière contre l'élévation de privilèges.
Une permissions boundary/SCP et un rôle de bootstrap séparé restent à définir
pour une séparation forte. Le rôle est créé par la configuration, mais le provider
et le backend ne l'assument pas automatiquement. Le premier déploiement nécessite
une identité de bootstrap autorisée ; les essais suivants devront utiliser un
profil qui assume réellement ce rôle.

Ne pas effectuer un test de refus par une commande destructive réelle.
Utiliser IAM Policy Simulator / `simulate-principal-policy` pour les refus IAM,
puis tester les accès Kubernetes avec une identité distincte non autorisée.
Access Analyzer valide la structure des politiques, sans prouver les permissions
effectives, les SCP, les boundaries ou le bon fonctionnement d'un apply.

Voir [la procédure et les preuves US04](eks-provisioning.md).
## Livraison stable sur `main`

La publication stable utilise le même rôle ECR minimal mais exige un sujet GitHub
OIDC distinct pour `ref:refs/heads/main`, en plus de celui de `develop`. Cette
extension n'est pas appliquée par cette branche : l'administrateur doit modifier la
confiance IAM et vérifier la variable `AWS_ECR_PUBLISH_ROLE_ARN`. Ne pas élargir la
confiance à toutes les branches ; un accès AWS local ne prouve pas le fonctionnement
de GitHub Actions.
