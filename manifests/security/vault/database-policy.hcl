# Least-privilege Vault policy for PostgreSQL database workload ONLY
path "secret/data/app/database" {
  capabilities = ["read"]
}
