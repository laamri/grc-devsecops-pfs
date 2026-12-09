data "aws_iam_policy_document" "eks_assume_role" {
  statement {
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["eks.amazonaws.com"]
    }

    actions = ["sts:AssumeRole"]
  }
}

resource "aws_iam_role" "cluster" {
  name               = "${var.project_name}-eks-cluster-role"
  assume_role_policy = data.aws_iam_policy_document.eks_assume_role.json

  tags = {
    Name    = "${var.project_name}-eks-cluster-role"
    Project = var.project_name
  }
}

resource "aws_iam_role_policy_attachment" "cluster_policy" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
  role       = aws_iam_role.cluster.name
}

resource "aws_cloudwatch_log_group" "cluster" {
  name              = "/aws/eks/${var.project_name}-eks/cluster"
  retention_in_days = 30
  kms_key_id        = aws_kms_key.cluster.arn

  tags = {
    Name    = "${var.project_name}-eks-audit-logs"
    Project = var.project_name
  }
}

# US04-WIN-01 : administration depuis kubectl Windows sans VPN, choix du 2026-12-01.
# Exception de developpement : API privee conservee, acces public limite aux IPv4 /32,
# IAM Access Entries explicites et logs d'audit. Aucun acces anonyme n'est accorde.
# Revoir avant le 2026-12-31 et revenir a une API privee ou renouveler la decision.
# Voir docs/eks-provisioning.md ; les tests refusent les CIDRs larges/vides et IPv6.
# trivy:ignore:AWS-0040:exp:2026-12-31
# trivy:ignore:AWS-0041:exp:2026-12-31
resource "aws_eks_cluster" "main" {
  name     = "${var.project_name}-eks"
  role_arn = aws_iam_role.cluster.arn
  version  = var.kubernetes_version

  access_config {
    authentication_mode                         = "API"
    bootstrap_cluster_creator_admin_permissions = false
  }

  upgrade_policy {
    support_type = "STANDARD"
  }

  encryption_config {
    resources = ["secrets"]
    provider {
      key_arn = aws_kms_key.cluster.arn
    }
  }

  vpc_config {
    subnet_ids              = var.subnet_ids
    security_group_ids      = concat([aws_security_group.control_plane.id], var.security_group_ids)
    endpoint_private_access = var.endpoint_private_access
    endpoint_public_access  = var.endpoint_public_access
    public_access_cidrs     = var.endpoint_public_access ? var.public_access_cidrs : null
  }

  enabled_cluster_log_types = var.enabled_cluster_log_types

  lifecycle {
    precondition {
      condition     = !var.endpoint_public_access || length(var.public_access_cidrs) > 0
      error_message = "L'API publique exige au moins un CIDR IPv4 explicite et restreint."
    }
    precondition {
      condition     = contains(data.aws_eks_cluster_versions.standard.cluster_versions[*].cluster_version, var.kubernetes_version)
      error_message = "La version Kubernetes choisie doit etre disponible sous support standard dans cette region."
    }
  }

  depends_on = [
    aws_iam_role_policy_attachment.cluster_policy,
    aws_cloudwatch_log_group.cluster
  ]

  tags = {
    Name    = "${var.project_name}-eks"
    Project = var.project_name
  }
}

data "aws_iam_policy_document" "node_assume_role" {
  statement {
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }

    actions = ["sts:AssumeRole"]
  }
}

resource "aws_iam_role" "nodes" {
  name               = "${var.project_name}-eks-node-role"
  assume_role_policy = data.aws_iam_policy_document.node_assume_role.json

  tags = {
    Name    = "${var.project_name}-eks-node-role"
    Project = var.project_name
  }
}

resource "aws_iam_role_policy_attachment" "node_worker_policy" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy"
  role       = aws_iam_role.nodes.name
}

resource "aws_iam_role_policy_attachment" "node_ecr_policy" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryPullOnly"
  role       = aws_iam_role.nodes.name
}

resource "aws_eks_node_group" "main" {
  cluster_name    = aws_eks_cluster.main.name
  node_group_name = "${var.project_name}-nodes"
  node_role_arn   = aws_iam_role.nodes.arn
  subnet_ids      = var.subnet_ids

  instance_types = var.node_instance_types
  capacity_type  = var.node_capacity_type
  ami_type       = "AL2023_x86_64_STANDARD"
  version        = var.kubernetes_version

  launch_template {
    id      = aws_launch_template.nodes.id
    version = aws_launch_template.nodes.latest_version
  }

  scaling_config {
    desired_size = var.node_desired_size
    min_size     = var.node_min_size
    max_size     = var.node_max_size
  }

  update_config {
    max_unavailable = 1
  }

  depends_on = [
    aws_iam_role_policy_attachment.node_worker_policy,
    aws_iam_role_policy_attachment.node_ecr_policy,
    aws_eks_addon.vpc_cni,
    aws_eks_access_policy_association.admin,
    aws_vpc_security_group_ingress_rule.api_from_nodes,
    aws_vpc_security_group_ingress_rule.nodes_from_control_plane,
    aws_vpc_security_group_ingress_rule.nodes_internal,
    aws_vpc_security_group_egress_rule.nodes_internal,
    aws_vpc_security_group_egress_rule.nodes_https,
    aws_vpc_security_group_egress_rule.nodes_dns
  ]

  lifecycle {
    precondition {
      condition = (
        var.node_min_size >= 1 && var.node_min_size <= var.node_desired_size &&
        var.node_desired_size <= var.node_max_size &&
        alltrue([for size in [var.node_min_size, var.node_desired_size, var.node_max_size] : floor(size) == size])
      )
      error_message = "Le dimensionnement doit respecter 1 <= min <= desired <= max, en entiers."
    }
    precondition {
      condition     = var.node_disk_size >= 20 && floor(var.node_disk_size) == var.node_disk_size
      error_message = "Le disque des workers doit mesurer au moins 20 Gio, en entier."
    }
  }

  tags = {
    Name    = "${var.project_name}-eks-nodes"
    Project = var.project_name
  }
}
