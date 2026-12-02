mock_provider "aws" {
  override_during = plan
  mock_data "aws_iam_openid_connect_provider" {
    defaults = { arn = "arn:aws:iam::132415609490:oidc-provider/token.actions.githubusercontent.com" }
  }
}

variables {
  project_name      = "grc-devsecops-pfs"
  trusted_role_arns = ["arn:aws:iam::132415609490:role/team"]
}

run "explicit_trust_and_scoped_publisher" {
  command = plan
  module { source = "./modules/iam" }

  assert {
    condition = (
      jsondecode(aws_iam_role.terraform.assume_role_policy).Statement[0].Condition.ArnEquals["aws:PrincipalArn"] == ["arn:aws:iam::132415609490:role/team"] &&
      jsondecode(aws_iam_role.ci.assume_role_policy).Statement[0].Action == "sts:AssumeRoleWithWebIdentity" &&
      jsondecode(aws_iam_role.ci.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] == var.github_oidc_subject
    )
    error_message = "Terraform doit exiger un role explicite, la CI le subject OIDC exact du depot."
  }
  assert {
    condition = (
      !contains(jsondecode(aws_iam_role_policy.ci_policy.policy).Statement[0].Resource, "*") &&
      jsondecode(aws_iam_role_policy.ci_policy.policy).Statement[1].Action == ["ecr:GetAuthorizationToken"] &&
      !contains(one([for statement in jsondecode(aws_iam_role_policy.terraform_policy.policy).Statement : statement if statement.Sid == "ManageProjectIAM"]).Action, "iam:PassRole")
    )
    error_message = "Limiter ECR aux depots et ne pas accorder PassRole sur tous les roles projet."
  }
  assert {
    condition     = length(aws_iam_role_policy.terraform_policy.policy) + length(aws_iam_role_policy.terraform_eks.policy) <= 10240
    error_message = "Les politiques inline Terraform cumulees depassent la limite IAM de 10 240 caracteres."
  }
}

run "reject_empty_terraform_trust" {
  command = plan
  module { source = "./modules/iam" }
  variables { trusted_role_arns = [] }
  expect_failures = [var.trusted_role_arns]
}
