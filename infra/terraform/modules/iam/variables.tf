variable "project_name" {
  description = "Nom du projet utilisé pour préfixer les rôles et politiques IAM"
  type        = string
}

variable "aws_account_id" {
  description = "ID du compte AWS cible"
  type        = string
  default     = "132415609490"
}

variable "tfstate_bucket_name" {
  description = "Nom du bucket S3 stockant l'état Terraform"
  type        = string
  default     = "pfs-tfstate-132415609490-eu-north-1"
}

variable "aws_region" {
  type    = string
  default = "eu-north-1"
}

variable "trusted_role_arns" {
  description = "Roles IAM explicites autorises a assumer le role Terraform"
  type        = set(string)
  nullable    = false

  validation {
    condition     = length(var.trusted_role_arns) > 0 && alltrue([for arn in var.trusted_role_arns : can(regex("^arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9_+=,.@/-]+$", arn))])
    error_message = "La confiance Terraform doit contenir des roles IAM explicites."
  }
}

variable "github_oidc_subject" {
  description = "Subject OIDC immuable documente par la CI ; seul develop peut publier"
  type        = string
  default     = "repo:laamri@122491199/grc-devsecops-pfs@1447407909:ref:refs/heads/develop"
}

variable "ecr_repository_names" {
  type    = set(string)
  default = ["pfs-backend", "pfs-frontend"]
}
