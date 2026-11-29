# Le fournisseur GitHub existe deja (US08) : reference en lecture seule.
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}

locals {
  eks_arn = "arn:aws:eks:${var.aws_region}:${var.aws_account_id}"
}

# Politique inline complementaire ; verifier la taille cumulee avant apply.
resource "aws_iam_role_policy" "terraform_eks" {
  name = "${var.project_name}-terraform-eks"
  role = aws_iam_role.terraform.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListOIDCProviders"
        Effect   = "Allow"
        Action   = ["iam:ListOpenIDConnectProviders"]
        Resource = "*"
      },
      {
        Sid    = "ManageProjectEKS"
        Effect = "Allow"
        Action = [
          "eks:CreateCluster", "eks:DescribeCluster", "eks:UpdateClusterConfig", "eks:UpdateClusterVersion", "eks:DeleteCluster",
          "eks:CreateNodegroup", "eks:DescribeNodegroup", "eks:UpdateNodegroupConfig", "eks:UpdateNodegroupVersion", "eks:DeleteNodegroup", "eks:ListNodegroups",
          "eks:CreateAddon", "eks:DescribeAddon", "eks:UpdateAddon", "eks:DeleteAddon", "eks:ListAddons",
          "eks:CreateAccessEntry", "eks:DescribeAccessEntry", "eks:UpdateAccessEntry", "eks:DeleteAccessEntry", "eks:ListAccessEntries",
          "eks:AssociateAccessPolicy", "eks:DisassociateAccessPolicy", "eks:ListAssociatedAccessPolicies",
          "eks:DescribeUpdate", "eks:ListUpdates", "eks:TagResource", "eks:UntagResource", "eks:ListTagsForResource"
        ]
        Resource = [
          "${local.eks_arn}:cluster/${var.project_name}-eks",
          "${local.eks_arn}:nodegroup/${var.project_name}-eks/*/*",
          "${local.eks_arn}:addon/${var.project_name}-eks/*/*",
          "${local.eks_arn}:access-entry/${var.project_name}-eks/*"
        ]
      },
      {
        Sid      = "ReadEKSCatalog"
        Effect   = "Allow"
        Action   = ["eks:DescribeClusterVersions", "eks:DescribeAddonVersions", "eks:DescribeAddonConfiguration", "eks:ListClusters"]
        Resource = "*"
      },
      {
        Sid      = "AttachEKSManagedPolicies"
        Effect   = "Allow"
        Action   = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
        Resource = "arn:aws:iam::${var.aws_account_id}:role/${var.project_name}-eks-*"
        Condition = {
          ArnEquals = { "iam:PolicyARN" = [
            "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy",
            "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
            "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryPullOnly",
            "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy"
          ] }
        }
      },
      {
        Sid    = "PassEKSServiceRoles"
        Effect = "Allow"
        Action = ["iam:PassRole"]
        Resource = [
          "arn:aws:iam::${var.aws_account_id}:role/${var.project_name}-eks-cluster-role",
          "arn:aws:iam::${var.aws_account_id}:role/${var.project_name}-eks-node-role",
          "arn:aws:iam::${var.aws_account_id}:role/${var.project_name}-eks-cni-role"
        ]
        Condition = { StringEquals = { "iam:PassedToService" = ["eks.amazonaws.com", "ec2.amazonaws.com"] } }
      },
      {
        Sid      = "ManageEKSIRSAProvider"
        Effect   = "Allow"
        Action   = ["iam:CreateOpenIDConnectProvider", "iam:DeleteOpenIDConnectProvider", "iam:GetOpenIDConnectProvider", "iam:TagOpenIDConnectProvider", "iam:UntagOpenIDConnectProvider", "iam:UpdateOpenIDConnectProviderThumbprint"]
        Resource = "arn:aws:iam::${var.aws_account_id}:oidc-provider/oidc.eks.${var.aws_region}.amazonaws.com/id/*"
      },
      {
        Sid      = "ReadGitHubProvider"
        Effect   = "Allow"
        Action   = ["iam:GetOpenIDConnectProvider"]
        Resource = "arn:aws:iam::${var.aws_account_id}:oidc-provider/token.actions.githubusercontent.com"
      },
      {
        Sid       = "CreateEKSServiceLinkedRoles"
        Effect    = "Allow"
        Action    = ["iam:CreateServiceLinkedRole"]
        Resource  = "arn:aws:iam::${var.aws_account_id}:role/aws-service-role/*"
        Condition = { StringEquals = { "iam:AWSServiceName" = ["eks.amazonaws.com", "eks-nodegroup.amazonaws.com", "autoscaling.amazonaws.com"] } }
      },
      {
        Sid      = "ManageEKSLogGroup"
        Effect   = "Allow"
        Action   = ["logs:CreateLogGroup", "logs:DeleteLogGroup", "logs:PutRetentionPolicy", "logs:DeleteRetentionPolicy", "logs:AssociateKmsKey", "logs:DisassociateKmsKey", "logs:TagResource", "logs:UntagResource", "logs:ListTagsForResource", "logs:ListTagsLogGroup", "logs:TagLogGroup", "logs:UntagLogGroup"]
        Resource = ["arn:aws:logs:${var.aws_region}:${var.aws_account_id}:log-group:/aws/eks/${var.project_name}-eks/cluster", "arn:aws:logs:${var.aws_region}:${var.aws_account_id}:log-group:/aws/eks/${var.project_name}-eks/cluster:*"]
      },
      {
        Sid      = "ReadLogGroupMetadata"
        Effect   = "Allow"
        Action   = ["logs:DescribeLogGroups"]
        Resource = "*"
      },
      {
        Sid       = "CreateTaggedEKSKey"
        Effect    = "Allow"
        Action    = ["kms:CreateKey", "kms:TagResource"]
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestTag/Project" = var.project_name } }
      },
      {
        Sid       = "ManageTaggedEKSKeys"
        Effect    = "Allow"
        Action    = ["kms:DescribeKey", "kms:GetKeyPolicy", "kms:PutKeyPolicy", "kms:EnableKeyRotation", "kms:GetKeyRotationStatus", "kms:ListResourceTags", "kms:TagResource", "kms:UntagResource", "kms:ScheduleKeyDeletion", "kms:CancelKeyDeletion", "kms:CreateGrant"]
        Resource  = "arn:aws:kms:${var.aws_region}:${var.aws_account_id}:key/*"
        Condition = { StringEquals = { "aws:ResourceTag/Project" = var.project_name } }
      },
      {
        Sid      = "ManageEKSKeyAlias"
        Effect   = "Allow"
        Action   = ["kms:CreateAlias", "kms:DeleteAlias", "kms:UpdateAlias"]
        Resource = ["arn:aws:kms:${var.aws_region}:${var.aws_account_id}:alias/${var.project_name}-eks", "arn:aws:kms:${var.aws_region}:${var.aws_account_id}:key/*"]
      },
      {
        Sid      = "ReadKeyAliases"
        Effect   = "Allow"
        Action   = ["kms:ListAliases"]
        Resource = "*"
      }
    ]
  })
}
