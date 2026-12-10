# Infrastructure (Terraform)

Azure resources for one environment: Databricks Premium workspace with VNet
injection, no public IPs and front-end Private Link; Key Vault (RBAC, purge
protection, private) backing a Databricks secret scope; Azure OpenAI with a
private endpoint; an Entra ID group for agent users.

```bash
terraform init
terraform plan -var environment=dev
```

Not included (usually owned by a platform team): Unity Catalog metastore
assignment, private DNS zones, hub-spoke peering, back-end Private Link to the
control plane, and SCIM provisioning. The CI workflow runs `terraform fmt` and
`terraform validate` only; nothing is applied from this repo.
