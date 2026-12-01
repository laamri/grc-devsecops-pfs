# US03 / US04 — Matrice des flux réseau

Configuration Terraform préparée le 29 novembre 2026, région `eu-north-1`.
Les flux ci-dessous décrivent le code ; aucun cluster EKS n'a été déployé pour cette validation.

Le VPC est `10.0.0.0/16`, avec deux subnets publics (`10.0.1.0/24`,
`10.0.2.0/24`) et deux privés (`10.0.10.0/24`, `10.0.11.0/24`) sur deux AZ.
Les workers utilisent exclusivement les subnets privés et une NAT Gateway commune.
Aucun subnet n'attribue automatiquement d'adresse publique. L'EIP de la NAT reste explicite.

| Source | Destination | Ports / protocole | état dans le code |
|---|---|---|---|
| Internet | SG ALB historique | TCP 80, 443 | Règles présentes ; aucun ALB/listener ni redirection HTTP n'est provisionné |
| SG ALB historique | SG services historique | TCP 8001–8002 | Entrées services et sortie ALB restreintes ; ces SG ne sont pas attachés à EKS |
| SG services historique | Lui-même | TCP 8001–8002 | Communications historiques |
| SG services historique | Internet via NAT | TCP 443 | Exception HTTPS temporaire décrite dans le guide EKS |
| SG workers EKS | SG control plane supplémentaire | TCP 443 | API Kubernetes privée |
| SG control plane supplémentaire | SG workers EKS | TCP 443, 10250 | HTTPS et kubelet ; pas de SSH ni de plage NodePort publique |
| SG workers EKS | Lui-même | Tous protocoles / ports | Trafic pods et inter-nœuds privé, dont CoreDNS TCP/UDP 53 |
| SG workers EKS | Internet via NAT | TCP 443 | ECR, S3, STS, registres et HTTPS ; exception temporaire |
| SG workers / services | Résolveur VPC `10.0.0.2` | TCP/UDP 53 | Règles DNS explicites ; AWS ne permet pas de filtrer AmazonProvidedDNS par SG |
| Administrateur Windows | API EKS publique | TCP 443 | Mode dev choisi le 01/12/2026 ; IPv4 /32 uniquement, IAM Access Entries et exception US04-WIN-01 jusqu'au 31/12/2026. Le module reste privé par défaut |
| Administrateur via réseau connecté au VPC | API privée | TCP 443 | VPN/bastion non provisionné ici ; routage et règle d'entrée dédiée à prévoir |

Les Security Groups filtrent les entrées non autorisées. Les NACL restent celles
par défaut du VPC : aucun Deny All personnalisé n'est implémenté. Le SG principal
créé par EKS conserve ses règles AWS, dont sa sortie générale ; il est attaché au
control plane, pas aux workers (le launch template fournit leur propre SG).
Le SG supplémentaire porte les règles explicites Terraform.

Les règles inter-nœuds permettent les échanges Kubernetes. Le CNI est configuré
avec `enableNetworkPolicy=true`, mais aucune isolation applicative n'est prouvée
sans NetworkPolicies déployées et tests réels. Les webhooks sur d'autres ports
(par exemple 9443) demanderont des règles ciblées lors de leur installation.
Les contrôleurs Ingress/ALB, les listeners et les applications sont hors de cette US04.

Le guide [EKS](eks-provisioning.md) décrit les validations et les limites.
Les exigences AWS sont détaillées dans la
[documentation des Security Groups EKS](https://docs.aws.amazon.com/eks/latest/userguide/sec-group-reqs.html).
