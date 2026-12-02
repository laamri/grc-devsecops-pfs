data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
data "aws_vpc" "selected" {
  id = var.vpc_id
}

data "aws_eks_cluster_versions" "standard" {
  version_status = "STANDARD_SUPPORT"
}

resource "aws_kms_key" "cluster" {
  description             = "Chiffrement des secrets et journaux EKS ${var.project_name}"
  enable_key_rotation     = true
  deletion_window_in_days = 7
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "DelegateToAccountIAM"
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
        Action    = "kms:*"
        Resource  = "*"
      },
      {
        Sid       = "EncryptEKSCloudWatchLogs"
        Effect    = "Allow"
        Principal = { Service = "logs.${data.aws_region.current.region}.amazonaws.com" }
        Action    = ["kms:Encrypt", "kms:Decrypt", "kms:ReEncrypt*", "kms:GenerateDataKey*", "kms:DescribeKey"]
        Resource  = "*"
        Condition = {
          ArnEquals = {
            "kms:EncryptionContext:aws:logs:arn" = "arn:aws:logs:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/eks/${var.project_name}-eks/cluster"
          }
        }
      }
    ]
  })
  tags = { Project = var.project_name }
}

resource "aws_kms_alias" "cluster" {
  name          = "alias/${var.project_name}-eks"
  target_key_id = aws_kms_key.cluster.key_id
}

resource "aws_eks_access_entry" "admin" {
  for_each      = var.cluster_admin_role_arns
  cluster_name  = aws_eks_cluster.main.name
  principal_arn = each.value
  type          = "STANDARD"
  tags          = { Project = var.project_name }
}

resource "aws_eks_access_policy_association" "admin" {
  for_each      = var.cluster_admin_role_arns
  cluster_name  = aws_eks_cluster.main.name
  principal_arn = aws_eks_access_entry.admin[each.key].principal_arn
  policy_arn    = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy"
  access_scope {
    type = "cluster"
  }
}

# Le SG historique des microservices n'est pas attache au control plane EKS.
# Les workers ont un SG explicite ; EKS n'ajoute donc pas son SG par defaut aux nodes.
resource "aws_security_group" "control_plane" {
  name        = "${var.project_name}-eks-control-plane"
  description = "API EKS privee et communications vers les workers"
  vpc_id      = var.vpc_id
  tags        = { Project = var.project_name }
}

resource "aws_security_group" "nodes" {
  name        = "${var.project_name}-eks-nodes"
  description = "Workers EKS prives, sans acces SSH ni entree Internet"
  vpc_id      = var.vpc_id
  tags        = { Project = var.project_name }
}

resource "aws_vpc_security_group_ingress_rule" "api_from_nodes" {
  security_group_id            = aws_security_group.control_plane.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
  description                  = "Workers vers API Kubernetes privee"
}

resource "aws_vpc_security_group_ingress_rule" "nodes_from_control_plane" {
  for_each                     = toset(["443", "10250"])
  security_group_id            = aws_security_group.nodes.id
  referenced_security_group_id = aws_security_group.control_plane.id
  ip_protocol                  = "tcp"
  from_port                    = tonumber(each.value)
  to_port                      = tonumber(each.value)
  description                  = "Control plane vers workers HTTPS et kubelet"
}

resource "aws_vpc_security_group_ingress_rule" "nodes_internal" {
  security_group_id            = aws_security_group.nodes.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "-1"
  description                  = "Communications inter-nodes et pods ; restrictions applicatives par NetworkPolicy"
}

resource "aws_vpc_security_group_egress_rule" "nodes_internal" {
  security_group_id            = aws_security_group.nodes.id
  referenced_security_group_id = aws_security_group.nodes.id
  ip_protocol                  = "-1"
  description                  = "Pods, DNS CoreDNS et communications inter-nodes privees"
}

# Exception temporaire : HTTPS via NAT vers ECR/STS/registries, jamais tous les ports.
# Voir docs/eks-provisioning.md ; remplacer par endpoints/proxy avant production.
# trivy:ignore:AWS-0104:exp:2027-01-31
resource "aws_vpc_security_group_egress_rule" "nodes_https" {
  security_group_id = aws_security_group.nodes.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  description       = "API EKS, STS, ECR et HTTPS externe via NAT"
}

resource "aws_vpc_security_group_egress_rule" "nodes_dns" {
  for_each          = toset(["tcp", "udp"])
  security_group_id = aws_security_group.nodes.id
  cidr_ipv4         = "${cidrhost(data.aws_vpc.selected.cidr_block, 2)}/32"
  ip_protocol       = each.value
  from_port         = 53
  to_port           = 53
  description       = "Resolution DNS du VPC"
}

resource "aws_launch_template" "nodes" {
  name_prefix            = "${var.project_name}-eks-"
  update_default_version = true
  vpc_security_group_ids = [aws_security_group.nodes.id]

  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      volume_type           = "gp3"
      volume_size           = var.node_disk_size
      encrypted             = true
      delete_on_termination = true
    }
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }

  monitoring {
    enabled = true
  }

  tag_specifications {
    resource_type = "instance"
    tags = {
      Name    = "${var.project_name}-eks-worker"
      Project = var.project_name
    }
  }
  tag_specifications {
    resource_type = "volume"
    tags          = { Project = var.project_name }
  }
  tags = { Project = var.project_name }
}
