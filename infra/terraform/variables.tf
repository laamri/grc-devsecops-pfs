variable "aws_region" {
  description = "Region AWS du projet"
  type        = string
  default     = "eu-north-1"
}

variable "eks_admin_role_arns" {
  description = "Roles IAM permanents explicitement autorises a administrer EKS (pas d'ARN STS)"
  type        = set(string)
  nullable    = false

  validation {
    condition     = length(var.eks_admin_role_arns) > 0 && alltrue([for arn in var.eks_admin_role_arns : can(regex("^arn:aws:iam::132415609490:role/.+$", arn))])
    error_message = "Fournir au moins un ARN IAM de role du compte projet ; les sessions STS sont interdites."
  }
}

variable "terraform_trusted_role_arns" {
  description = "Roles IAM de l'equipe autorises a assumer le role Terraform"
  type        = set(string)
  nullable    = false

  validation {
    condition     = length(var.terraform_trusted_role_arns) > 0 && alltrue([for arn in var.terraform_trusted_role_arns : can(regex("^arn:aws:iam::132415609490:role/.+$", arn))])
    error_message = "Fournir des ARN IAM de roles explicites du compte projet."
  }
}

variable "eks_kubernetes_version" {
  description = "Version EKS ; le module verifie son support standard dans la region cible"
  type        = string
  default     = "1.37"
}

variable "eks_endpoint_public_access" {
  description = "Activer seulement avec une liste de CIDRs autorises ; sinon acces prive via VPN/bastion"
  type        = bool
  default     = false
}

variable "eks_public_access_cidrs" {
  description = "IPv4 publiques individuelles /32 autorisees pour kubectl ; aucune plage reseau ni ouverture mondiale"
  type        = list(string)
  default     = []
}

variable "eks_node_instance_types" {
  description = "Types EC2 des workers ; dimensionner selon les workloads et le budget"
  type        = list(string)
  default     = ["t3.medium"]
}

variable "eks_node_desired_size" {
  type    = number
  default = 2
}

variable "eks_node_min_size" {
  type    = number
  default = 1
}

variable "eks_node_max_size" {
  type    = number
  default = 3
}

variable "eks_addon_versions" {
  description = "Versions compatibles verifiees avec AWS CLI ; a adapter avec eks_kubernetes_version"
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
