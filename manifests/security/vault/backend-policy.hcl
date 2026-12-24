# Least-privilege Vault policy for Backend workload ONLY
path "secret/data/app/backend" {
  capabilities = ["read"]
}
