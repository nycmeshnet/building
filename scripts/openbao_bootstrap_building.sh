#!/usr/bin/env bash
# Set up OpenBao so the building chart can read its secrets on prod3, the same way
# map-infra's website-map does.
#
# Creates/updates:
#   kv/<cluster>/building                       the app's secrets (KV v2)
#   policy/<cluster>-building                   read-only policy on that path
#   auth/kubernetes/role/<cluster>-building     role bound to the chart's ServiceAccount
#
# Needs a token that can write secrets, policies and auth roles (an openbao-admin login):
#   bao login -address=https://bao.mesh.nycmesh.net -method=oidc
#
# First run: put the secrets in a file of KEY=value lines (never commit it) and pass it in:
#   ./scripts/openbao_bootstrap_building.sh prod3 building prod.env
#
# Re-running is safe: existing values are left alone unless --force is given.

set -euo pipefail

CLUSTER="${1:-prod3}"
NAMESPACE="${2:-building}"
ENV_FILE="${3:-}"
BAO_ADDR="${BAO_ADDR:-https://bao.mesh.nycmesh.net}"
export BAO_ADDR

FORCE=0
for arg in "$@"; do
  [[ "$arg" == "--force" ]] && FORCE=1
done

ROLE="${CLUSTER}-building"
KV_MOUNT="kv"
KV_PATH="${CLUSTER}/building"
SA_NAME="building"
KEYS=(SECRET_KEY MESHDB_API_KEY UISP_API_KEY STRIPE_API_KEY NINJA_API_KEY
      OIDC_RP_CLIENT_ID OIDC_RP_CLIENT_SECRET GOOGLE_SHEET_CSV_URL)

write_secrets() {
  if [[ -z "$ENV_FILE" || ! -f "$ENV_FILE" ]]; then
    echo "ERROR: pass a file of KEY=value lines as the third argument" >&2
    exit 1
  fi
  set -a; source "$ENV_FILE"; set +a
  local args=()
  for key in "${KEYS[@]}"; do
    if [[ -z "${!key:-}" ]]; then
      echo "ERROR: ${key} is missing from ${ENV_FILE}" >&2
      exit 1
    fi
    if [[ "${!key}" == *"'"* ]]; then
      echo "ERROR: ${key} contains a single quote, which the env file template can't hold" >&2
      exit 1
    fi
    args+=("${key}=${!key}")
  done
  bao kv put -mount="$KV_MOUNT" "$KV_PATH" "${args[@]}" >/dev/null
}

echo "== OpenBao at ${BAO_ADDR}"
bao status | sed -n '1,6p'

if ! bao kv get -mount="$KV_MOUNT" "$KV_PATH" >/dev/null 2>&1; then
  echo "== ${KV_PATH} not found, writing secrets"
  write_secrets
elif [[ "$FORCE" == 1 ]]; then
  echo "== ${KV_PATH} already exists; --force given, overwriting values"
  write_secrets
else
  echo "== ${KV_PATH} already exists, leaving values untouched (use --force to replace)"
fi

echo "== policy ${ROLE}"
bao policy write "$ROLE" - <<EOF
path "${KV_MOUNT}/data/${KV_PATH}"
{
    capabilities = ["read"]
}

path "${KV_MOUNT}/metadata/${KV_PATH}"
{
    capabilities = ["read"]
}
EOF

echo "== kubernetes auth role ${ROLE} (service account '${SA_NAME}' in namespace '${NAMESPACE}')"
bao write "auth/kubernetes/role/${ROLE}" \
  bound_service_account_names="$SA_NAME" \
  bound_service_account_namespaces="$NAMESPACE" \
  policies="$ROLE" \
  ttl=1h

echo "== verify (key names only)"
bao kv get -format=json -mount="$KV_MOUNT" "$KV_PATH" | python3 -c 'import json,sys; print("\n".join(sorted(json.load(sys.stdin)["data"]["data"])))'
bao policy read "$ROLE"
bao read "auth/kubernetes/role/${ROLE}"
