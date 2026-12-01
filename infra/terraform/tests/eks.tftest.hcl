# Plans avec provider simule : aucune connexion AWS et aucune ressource creee.
mock_provider "aws" {
  override_during = plan

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"sts:AssumeRole\",\"Principal\":{\"Service\":\"eks.amazonaws.com\"}}]}"
    }
  }

  mock_data "aws_caller_identity" {
    defaults = { account_id = "132415609490" }
  }
  mock_data "aws_region" {
    defaults = { region = "eu-north-1" }
  }
  mock_data "aws_vpc" {
    defaults = { cidr_block = "10.0.0.0/16" }
  }
  mock_data "aws_eks_cluster_versions" {
    defaults = { cluster_versions = [{ cluster_version = "1.37" }] }
  }
  mock_resource "aws_eks_cluster" {
    defaults = {
      identity              = [{ oidc = [{ issuer = "https://oidc.eks.eu-north-1.amazonaws.com/id/TEST" }] }]
      certificate_authority = [{ data = "dGVzdC1jYQ==" }]
    }
  }
  mock_resource "aws_security_group" {
    defaults = { id = "sg-1234567890abcdef0" }
  }
}

variables {
  project_name            = "grc-devsecops-pfs"
  vpc_id                  = "vpc-1234567890abcdef0"
  subnet_ids              = ["subnet-11111111111111111", "subnet-22222222222222222"]
  cluster_admin_role_arns = ["arn:aws:iam::132415609490:role/eks-admin"]
}

run "secure_defaults" {
  command = plan
  module { source = "./modules/eks" }

  assert {
    condition = (
      aws_eks_cluster.main.vpc_config[0].endpoint_private_access &&
      !aws_eks_cluster.main.vpc_config[0].endpoint_public_access &&
      aws_eks_cluster.main.access_config[0].authentication_mode == "API" &&
      !aws_eks_cluster.main.access_config[0].bootstrap_cluster_creator_admin_permissions &&
      length(aws_eks_access_policy_association.admin) == 1
    )
    error_message = "Le cluster doit etre prive avec des administrateurs explicites, sans droit implicite du createur."
  }
  assert {
    condition = (
      aws_launch_template.nodes.metadata_options[0].http_tokens == "required" &&
      aws_launch_template.nodes.metadata_options[0].http_put_response_hop_limit == 1 &&
      one(aws_launch_template.nodes.block_device_mappings).ebs[0].encrypted &&
      aws_iam_role_policy_attachment.cni_policy.role == aws_iam_role.vpc_cni.name &&
      aws_iam_role.vpc_cni.name != aws_iam_role.nodes.name
    )
    error_message = "Les disques et IMDS doivent etre proteges, et le role CNI separe des workers."
  }
  assert {
    condition = (
      aws_vpc_security_group_egress_rule.nodes_https.ip_protocol == "tcp" &&
      aws_vpc_security_group_egress_rule.nodes_https.from_port == 443 &&
      aws_vpc_security_group_egress_rule.nodes_https.to_port == 443 &&
      aws_vpc_security_group_egress_rule.nodes_internal.referenced_security_group_id == aws_security_group.nodes.id
    )
    error_message = "La sortie Internet doit rester limitee a HTTPS ; les flux libres sont internes aux workers."
  }
}

run "reject_public_without_allowlist" {
  command = plan
  module { source = "./modules/eks" }
  variables { endpoint_public_access = true }
  expect_failures = [aws_eks_cluster.main]
}

run "reject_worldwide_cidr" {
  command = plan
  module { source = "./modules/eks" }
  variables {
    endpoint_public_access = true
    public_access_cidrs    = ["0.0.0.0/0"]
  }
  expect_failures = [var.public_access_cidrs]
}

run "allow_explicit_team_ip" {
  command = plan
  module { source = "./modules/eks" }
  variables {
    endpoint_public_access = true
    public_access_cidrs    = ["203.0.113.10/32"]
  }
  assert {
    condition = (
      aws_eks_cluster.main.vpc_config[0].public_access_cidrs == toset(["203.0.113.10/32"]) &&
      aws_eks_cluster.main.vpc_config[0].endpoint_public_access &&
      aws_eks_cluster.main.vpc_config[0].endpoint_private_access &&
      aws_eks_cluster.main.access_config[0].authentication_mode == "API" &&
      !aws_eks_cluster.main.access_config[0].bootstrap_cluster_creator_admin_permissions
    )
    error_message = "Le mode Windows doit conserver acces prive, liste /32 exacte et authentification EKS explicite."
  }
}

run "reject_subnet_instead_of_individual_ip" {
  command = plan
  module { source = "./modules/eks" }
  variables {
    endpoint_public_access = true
    public_access_cidrs    = ["203.0.113.0/24"]
  }
  expect_failures = [var.public_access_cidrs]
}

run "reject_ipv6_admin_cidr" {
  command = plan
  module { source = "./modules/eks" }
  variables {
    endpoint_public_access = true
    public_access_cidrs    = ["2001:db8::1/128"]
  }
  expect_failures = [var.public_access_cidrs]
}

run "reject_ip_without_prefix" {
  command = plan
  module { source = "./modules/eks" }
  variables {
    endpoint_public_access = true
    public_access_cidrs    = ["203.0.113.10"]
  }
  expect_failures = [var.public_access_cidrs]
}

run "allow_multiple_explicit_admin_ips" {
  command = plan
  module { source = "./modules/eks" }
  variables {
    endpoint_public_access = true
    public_access_cidrs    = ["203.0.113.10/32", "203.0.113.11/32"]
  }
  assert {
    condition     = aws_eks_cluster.main.vpc_config[0].public_access_cidrs == toset(["203.0.113.10/32", "203.0.113.11/32"])
    error_message = "Chaque poste autorise doit rester une adresse /32 distincte."
  }
}

run "reject_missing_admin" {
  command = plan
  module { source = "./modules/eks" }
  variables { cluster_admin_role_arns = [] }
  expect_failures = [var.cluster_admin_role_arns]
}

run "reject_sts_session_as_admin" {
  command = plan
  module { source = "./modules/eks" }
  variables { cluster_admin_role_arns = ["arn:aws:sts::132415609490:assumed-role/admin/session"] }
  expect_failures = [var.cluster_admin_role_arns]
}

run "reject_unsupported_version" {
  command = plan
  module { source = "./modules/eks" }
  variables { kubernetes_version = "1.31" }
  expect_failures = [aws_eks_cluster.main]
}

run "reject_invalid_scaling" {
  command = plan
  module { source = "./modules/eks" }
  variables { node_desired_size = 4 }
  expect_failures = [aws_eks_node_group.main]
}

run "reject_disabling_private_endpoint" {
  command = plan
  module { source = "./modules/eks" }
  variables { endpoint_private_access = false }
  expect_failures = [var.endpoint_private_access]
}
