mock_provider "aws" {
  override_during = plan
  mock_resource "aws_security_group" {
    defaults = { id = "sg-1234567890abcdef0" }
  }
}

run "private_workers_and_https_only_internet_egress" {
  command = plan
  module { source = "./modules/network" }
  variables { project_name = "grc-devsecops-pfs" }

  assert {
    condition     = alltrue([for subnet in aws_subnet.public : !subnet.map_public_ip_on_launch])
    error_message = "Les subnets publics ne doivent pas attribuer automatiquement une IP publique."
  }
  assert {
    condition = alltrue([for rule in aws_security_group.cluster.egress :
      !contains(coalesce(rule.cidr_blocks, []), "0.0.0.0/0") || (rule.protocol == "tcp" && rule.from_port == 443 && rule.to_port == 443)
    ])
    error_message = "L'exception de sortie Internet historique est strictement limitee a TCP 443."
  }
  assert {
    condition = (
      aws_vpc_security_group_egress_rule.alb_to_services.referenced_security_group_id == aws_security_group.cluster.id &&
      aws_vpc_security_group_egress_rule.alb_to_services.from_port == 8001 &&
      aws_vpc_security_group_egress_rule.alb_to_services.to_port == 8002
    )
    error_message = "La sortie ALB doit cibler uniquement les ports des services prives."
  }
}
