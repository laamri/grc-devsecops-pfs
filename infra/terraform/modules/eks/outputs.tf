output "cluster_name" {
  description = "Nom du cluster EKS"
  value       = aws_eks_cluster.main.name
}

output "cluster_endpoint" {
  description = "Endpoint de l'API Kubernetes"
  value       = aws_eks_cluster.main.endpoint
}

output "cluster_ca_certificate" {
  description = "Autorité de certification du cluster en base64"
  value       = aws_eks_cluster.main.certificate_authority[0].data
}

output "cluster_arn" {
  description = "ARN du cluster EKS"
  value       = aws_eks_cluster.main.arn
}

output "cluster_version" {
  description = "Version Kubernetes du cluster"
  value       = aws_eks_cluster.main.version
}

output "cluster_security_group_id" {
  description = "Security Group créé par EKS pour le plan de contrôle"
  value       = aws_eks_cluster.main.vpc_config[0].cluster_security_group_id
}

output "node_group_name" {
  description = "Nom du node group EKS"
  value       = aws_eks_node_group.main.node_group_name
}

output "cluster_role_arn" {
  description = "ARN du rôle IAM du plan de contrôle EKS"
  value       = aws_iam_role.cluster.arn
}

output "node_role_arn" {
  description = "ARN du rôle IAM des nœuds EC2"
  value       = aws_iam_role.nodes.arn
}

output "admin_role_arns" {
  value = [for entry in aws_eks_access_policy_association.admin : entry.principal_arn]
}

output "node_security_group_id" {
  value = aws_security_group.nodes.id
}

output "cni_role_arn" {
  value = aws_iam_role.vpc_cni.arn
}
