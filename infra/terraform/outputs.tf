output "project_name" {
  description = "Nom du projet pour identifier cet etat Terraform"
  value       = "grc-devsecops-pfs"
}

output "vpc_id" {
  description = "ID du VPC principal"
  value       = module.network.vpc_id
}

output "private_subnet_ids" {
  description = "IDs des sous-réseaux privés"
  value       = module.network.private_subnet_ids
}

output "nat_public_ip" {
  description = "IP publique du NAT Gateway"
  value       = module.network.nat_public_ip
}

output "ci_role_arn" {
  description = "ARN du rôle CI/CD"
  value       = module.iam.ci_role_arn
}

output "eks_cluster_name" {
  description = "Nom du cluster EKS créé"
  value       = module.eks.cluster_name
}

output "eks_cluster_endpoint" {
  description = "Endpoint de l'API Kubernetes"
  value       = module.eks.cluster_endpoint
}

output "eks_admin_role_arns" {
  value       = module.eks.admin_role_arns
  description = "Roles explicitement autorises par EKS Access Entries"
}

output "eks_node_group_name" {
  value = module.eks.node_group_name
}

output "terraform_role_arn" {
  value = module.iam.terraform_role_arn
}
