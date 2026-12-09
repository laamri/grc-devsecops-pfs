variable "project_name" {
  description = "Nom du projet utilisé pour le nommage et les tags"
  type        = string
}

variable "vpc_id" {
  description = "ID du VPC hébergeant le cluster EKS"
  type        = string
}

variable "subnet_ids" {
  description = "Sous-réseaux privés utilisés par le cluster et les nœuds"
  type        = list(string)
}

variable "security_group_ids" {
  description = "Security Groups supplémentaires attachés au cluster"
  type        = list(string)
  default     = []
}

variable "kubernetes_version" {
  description = "Version majeure.mineure de Kubernetes"
  type        = string
  default     = "1.37"
}

variable "endpoint_private_access" {
  description = "Autorise l'accès privé à l'API EKS"
  type        = bool
  default     = true

  validation {
    condition     = var.endpoint_private_access
    error_message = "L'endpoint prive est obligatoire pour les workers prives."
  }
}

variable "endpoint_public_access" {
  description = "Autorise l'accès public à l'API EKS"
  type        = bool
  default     = false
}

variable "public_access_cidrs" {
  description = "Adresses IPv4 individuelles /32 autorisees a acceder publiquement a l'API EKS"
  type        = list(string)
  default     = []

  validation {
    condition = alltrue([for cidr in var.public_access_cidrs : try(
      can(cidrnetmask(cidr)) && split("/", cidr)[1] == "32", false
    )])
    error_message = "Chaque CIDR doit etre une adresse IPv4 individuelle /32 ; les sous-reseaux, IPv6 et ouvertures mondiales sont interdits."
  }
}

variable "enabled_cluster_log_types" {
  description = "Types de journaux de contrôle EKS à activer"
  type        = list(string)
  default     = ["api", "audit", "authenticator", "controllerManager", "scheduler"]
}

variable "node_instance_types" {
  description = "Types d'instances EC2 des nœuds EKS"
  type        = list(string)
  default     = ["t3.medium"]
}

variable "node_desired_size" {
  description = "Nombre de nœuds désiré"
  type        = number
  default     = 2
}

variable "node_min_size" {
  description = "Nombre minimal de nœuds"
  type        = number
  default     = 1
}

variable "node_max_size" {
  description = "Nombre maximal de nœuds"
  type        = number
  default     = 3
}

variable "node_disk_size" {
  description = "Taille en Go du disque des nœuds"
  type        = number
  default     = 20
}

variable "node_capacity_type" {
  description = "Modèle de capacité EC2 des nœuds"
  type        = string
  default     = "ON_DEMAND"

  validation {
    condition     = contains(["ON_DEMAND", "SPOT"], var.node_capacity_type)
    error_message = "Utiliser ON_DEMAND ou SPOT."
  }
}

variable "cluster_admin_role_arns" {
  description = "Roles IAM administrateurs EKS explicites ; aucune session STS ni wildcard"
  type        = set(string)
  nullable    = false

  validation {
    condition     = length(var.cluster_admin_role_arns) > 0 && alltrue([for arn in var.cluster_admin_role_arns : can(regex("^arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9_+=,.@/-]+$", arn))])
    error_message = "Au moins un role administrateur IAM explicite est obligatoire."
  }
}

variable "addon_versions" {
  description = "Versions epinglees pour Kubernetes 1.37 ; mettre a jour ensemble si la version Kubernetes change"
  type = object({
    vpc_cni    = string
    coredns    = string
    kube_proxy = string
  })
  default = {
    vpc_cni    = "v1.22.4-eksbuild.14"
    coredns    = "v1.14.7-eksbuild.35"
    kube_proxy = "v1.37.0-eksbuild.39"
  }
}
