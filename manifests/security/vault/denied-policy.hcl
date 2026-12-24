# Explicit deny policy for unauthorized identities used in negative security tests
path "secret/*" {
  capabilities = ["deny"]
}
