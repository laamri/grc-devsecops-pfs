# Appel du module Réseau (VPC, Subnets, NAT, Security Groups)
module "network" {
  source       = "./modules/network"
  project_name = "grc-devsecops-pfs"
}

# Appel du module IAM (Rôles least-privilege Terraform, Cluster, CI)
module "iam" {
  source              = "./modules/iam"
  project_name        = "grc-devsecops-pfs"
  aws_account_id      = "132415609490"
  tfstate_bucket_name = "pfs-tfstate-132415609490-eu-north-1"
  aws_region          = var.aws_region
  trusted_role_arns   = var.terraform_trusted_role_arns
}

# Appel du module EKS (Cluster Kubernetes et groupe de nœuds)
module "eks" {
  source = "./modules/eks"

  project_name            = "grc-devsecops-pfs"
  vpc_id                  = module.network.vpc_id
  subnet_ids              = module.network.private_subnet_ids
  kubernetes_version      = var.eks_kubernetes_version
  cluster_admin_role_arns = var.eks_admin_role_arns
  endpoint_public_access  = var.eks_endpoint_public_access
  public_access_cidrs     = var.eks_public_access_cidrs
  node_instance_types     = var.eks_node_instance_types
  node_desired_size       = var.eks_node_desired_size
  node_min_size           = var.eks_node_min_size
  node_max_size           = var.eks_node_max_size

  addon_versions = var.eks_addon_versions
}
