# ==============================================================================
# 1. RÔLE TERRAFORM (Infrastructure Engineers : Oussama, Sayf, L7sen)
# ==============================================================================
resource "aws_iam_role" "terraform" {
  name = "${var.project_name}-terraform-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${var.aws_account_id}:root" }
        Action    = "sts:AssumeRole"
        Condition = { ArnEquals = { "aws:PrincipalArn" = sort(tolist(var.trusted_role_arns)) } }
      }
    ]
  })

  tags = {
    Name    = "${var.project_name}-terraform-role"
    Project = var.project_name
  }
}

resource "aws_iam_role_policy" "terraform_policy" {
  name = "${var.project_name}-terraform-least-privilege"
  role = aws_iam_role.terraform.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CreateTaggedProjectNetwork"
        Effect = "Allow"
        Action = [
          "ec2:CreateVpc", "ec2:CreateSubnet", "ec2:CreateInternetGateway",
          "ec2:CreateNatGateway", "ec2:AllocateAddress", "ec2:CreateRouteTable",
          "ec2:CreateSecurityGroup", "ec2:CreateLaunchTemplate"
        ]
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestTag/Project" = var.project_name } }
      },
      {
        Sid    = "ModifyTaggedProjectNetwork"
        Effect = "Allow"
        Action = [
          "ec2:DeleteVpc", "ec2:ModifyVpcAttribute", "ec2:DeleteSubnet", "ec2:ModifySubnetAttribute",
          "ec2:DeleteInternetGateway", "ec2:AttachInternetGateway", "ec2:DetachInternetGateway",
          "ec2:DeleteNatGateway", "ec2:ReleaseAddress",
          "ec2:DeleteRouteTable", "ec2:AssociateRouteTable", "ec2:DisassociateRouteTable",
          "ec2:CreateRoute", "ec2:DeleteRoute", "ec2:ReplaceRoute",
          "ec2:DeleteSecurityGroup",
          "ec2:AuthorizeSecurityGroupIngress", "ec2:AuthorizeSecurityGroupEgress",
          "ec2:RevokeSecurityGroupIngress", "ec2:RevokeSecurityGroupEgress", "ec2:ModifySecurityGroupRules",
          "ec2:DeleteLaunchTemplate", "ec2:CreateLaunchTemplateVersion", "ec2:DeleteLaunchTemplateVersions", "ec2:ModifyLaunchTemplate",
          "ec2:CreateTags", "ec2:DeleteTags"
        ]
        Resource  = "arn:aws:ec2:${var.aws_region}:${var.aws_account_id}:*/*"
        Condition = { StringEquals = { "aws:ResourceTag/Project" = var.project_name } }
      },
      {
        Sid      = "TagNetworkAtCreation"
        Effect   = "Allow"
        Action   = ["ec2:CreateTags"]
        Resource = "arn:aws:ec2:${var.aws_region}:${var.aws_account_id}:*/*"
        Condition = {
          StringEquals = {
            "ec2:CreateAction"       = ["CreateVpc", "CreateSubnet", "CreateInternetGateway", "CreateNatGateway", "AllocateAddress", "CreateRouteTable", "CreateSecurityGroup", "CreateLaunchTemplate"]
            "aws:RequestTag/Project" = var.project_name
          }
        }
      },
      {
        Sid    = "ReadNetworkMetadata"
        Effect = "Allow"
        Action = [
          "ec2:DescribeVpcs", "ec2:DescribeVpcAttribute", "ec2:DescribeSubnets", "ec2:DescribeInternetGateways",
          "ec2:DescribeNatGateways", "ec2:DescribeAddresses", "ec2:DescribeRouteTables",
          "ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules",
          "ec2:DescribeLaunchTemplates", "ec2:DescribeLaunchTemplateVersions", "ec2:DescribeNetworkInterfaces",
          "ec2:DescribeAvailabilityZones"
        ]
        Resource = "*"
      },
      {
        Sid    = "ManageProjectIAM"
        Effect = "Allow"
        Action = [
          "iam:CreateRole",
          "iam:DeleteRole",
          "iam:GetRole",
          "iam:ListRolePolicies",
          "iam:ListAttachedRolePolicies",
          "iam:PutRolePolicy",
          "iam:DeleteRolePolicy",
          "iam:GetRolePolicy",
          "iam:TagRole",
          "iam:UntagRole",
          "iam:UpdateAssumeRolePolicy",
          "iam:UpdateRole",
          "iam:ListInstanceProfilesForRole",
          "iam:CreateInstanceProfile",
          "iam:DeleteInstanceProfile",
          "iam:GetInstanceProfile",
          "iam:AddRoleToInstanceProfile",
          "iam:RemoveRoleFromInstanceProfile",
          "iam:TagInstanceProfile",
          "iam:UntagInstanceProfile"
        ]
        Resource = [
          "arn:aws:iam::${var.aws_account_id}:role/${var.project_name}-*",
          "arn:aws:iam::${var.aws_account_id}:instance-profile/${var.project_name}-*"
        ]
      },
      {
        Sid      = "ListTerraformStateS3"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = "arn:aws:s3:::${var.tfstate_bucket_name}"
      },
      {
        Sid    = "AccessTerraformStateObjects"
        Effect = "Allow"
        Action = ["s3:GetObject", "s3:PutObject"]
        Resource = [
          "arn:aws:s3:::${var.tfstate_bucket_name}/dev/terraform.tfstate",
          "arn:aws:s3:::${var.tfstate_bucket_name}/dev/terraform.tfstate.tflock"
        ]
      },
      {
        Sid      = "ReleaseTerraformLock"
        Effect   = "Allow"
        Action   = ["s3:DeleteObject"]
        Resource = "arn:aws:s3:::${var.tfstate_bucket_name}/dev/terraform.tfstate.tflock"
      }
    ]
  })
}

# ==============================================================================
# 2. RÔLE CLUSTER (Nœuds de calcul hébergeant auth_service et task_service)
# ==============================================================================
resource "aws_iam_role" "cluster" {
  name = "${var.project_name}-cluster-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "ec2.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Name    = "${var.project_name}-cluster-role"
    Project = var.project_name
  }
}

resource "aws_iam_role_policy" "cluster_policy" {
  name = "${var.project_name}-cluster-least-privilege"
  role = aws_iam_role.cluster.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "PullContainerImagesFromECR"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchGetImage"
        ]
        Resource = [for name in var.ecr_repository_names : "arn:aws:ecr:${var.aws_region}:${var.aws_account_id}:repository/${name}"]
      },
      {
        Sid      = "GetECRToken"
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Sid    = "WriteClusterLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:${var.aws_account_id}:log-group:/aws/${var.project_name}/*"
      }
    ]
  })
}

resource "aws_iam_instance_profile" "cluster" {
  name = "${var.project_name}-cluster-profile"
  role = aws_iam_role.cluster.name
}

# ==============================================================================
# 3. RÔLE CI/CD (GitHub Actions — Push d'images uniquement, aucun droit réseau)
# ==============================================================================
resource "aws_iam_role" "ci" {
  name = "${var.project_name}-ci-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Federated = data.aws_iam_openid_connect_provider.github.arn }
        Action    = "sts:AssumeRoleWithWebIdentity"
        Condition = {
          StringEquals = {
            "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
            "token.actions.githubusercontent.com:sub" = var.github_oidc_subject
          }
        }
      }
    ]
  })

  tags = {
    Name    = "${var.project_name}-ci-role"
    Project = var.project_name
  }
}

resource "aws_iam_role_policy" "ci_policy" {
  name = "${var.project_name}-ci-least-privilege"
  role = aws_iam_role.ci.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "PushImagesToECR"
        Effect = "Allow"
        Action = [
          "ecr:DescribeRepositories",
          "ecr:DescribeImages",
          "ecr:BatchGetImage",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchCheckLayerAvailability",
          "ecr:InitiateLayerUpload",
          "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload",
          "ecr:PutImage"
        ]
        Resource = [for name in var.ecr_repository_names : "arn:aws:ecr:${var.aws_region}:${var.aws_account_id}:repository/${name}"]
      },
      {
        Sid      = "GetECRToken"
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      }
    ]
  })
}
