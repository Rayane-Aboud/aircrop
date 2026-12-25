#!/usr/bin/env bash
# Prepare a fresh Ubuntu server (e.g. an OVH VPS) for Aircrop, from this laptop.
# Everything goes over SSH; nothing is published to a registry.
#
#   scripts/server.sh setup   <ssh-host>            install k3s, open the kubectl tunnel
#   scripts/server.sh retarget <ip>                 point the ovh-k3s-* targets at this IP
#   scripts/server.sh images  <ssh-host> [tag]      copy the locally built images (default tag: dev)
#   scripts/server.sh secrets <ssh-host> <target>   create the target's secrets (random passwords)
#   scripts/server.sh tunnel  <ssh-host>            (re)open the kubectl tunnel, print KUBECONFIG
#
# <ssh-host> is anything `ssh` accepts: ubuntu@1.2.3.4 or an alias from ~/.ssh/config.
# First deploy, in order:
#   scripts/server.sh setup ubuntu@IP && scripts/server.sh retarget IP
#   docker compose --profile simulation build
#   scripts/server.sh images ubuntu@IP && scripts/server.sh secrets ubuntu@IP ovh-k3s-staging
#   export KUBECONFIG=$PWD/.server/kubeconfig.yaml
#   scripts/deploy.sh ovh-k3s-staging dev
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$ROOT/.server"           # kubeconfig lives here (git-ignored)
PORT="${TUNNEL_PORT:-16443}"    # local end of the tunnel to the k3s API
REGISTRY="${REGISTRY:-ghcr.io/rayane-aboud}"
IMAGES=(aircrop-backend aircrop-ml aircrop-frontend aircrop-fleet)

log() { printf '\033[1m==> %s\033[0m\n' "$*" >&2; }
die() { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }
usage() { sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
need() { [ -n "${1:-}" ] || usage; }

tunnel() {
  local host="$1"
  pkill -f "ssh -f -N -L $PORT:127.0.0.1:6443" 2>/dev/null || true
  ssh -f -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L "$PORT:127.0.0.1:6443" "$host"
  mkdir -p "$STATE"
  ssh "$host" sudo cat /etc/rancher/k3s/k3s.yaml \
    | sed "s#https://127.0.0.1:6443#https://127.0.0.1:$PORT#" > "$STATE/kubeconfig.yaml"
  chmod 600 "$STATE/kubeconfig.yaml"
  KUBECONFIG="$STATE/kubeconfig.yaml" kubectl get nodes >&2
  echo "export KUBECONFIG=$STATE/kubeconfig.yaml"
}

case "${1:-}" in
  setup)
    need "${2:-}"; HOST="$2"
    log "Installing k3s on $HOST (Traefik ingress included)"
    # shellcheck disable=SC2016
    ssh "$HOST" 'command -v k3s >/dev/null || curl -sfL https://get.k3s.io | sudo sh -
      for i in $(seq 1 60); do sudo k3s kubectl get nodes 2>/dev/null | grep -q " Ready" && break; sleep 2; done
      sudo k3s kubectl get nodes'
    log "Opening the kubectl tunnel"
    tunnel "$HOST"
    ;;

  retarget)
    need "${2:-}"; IP="$2"
    [[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "expected an IPv4 address, got: $IP"
    for t in ovh-k3s-staging ovh-k3s-production; do
      sed -i -E "s/[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+\.nip\.io/$IP.nip.io/g" \
        "$ROOT/k8s/targets/$t/target.env" "$ROOT/k8s/targets/$t/kustomization.yaml"
    done
    grep -h "PUBLIC_URL" "$ROOT"/k8s/targets/ovh-k3s-*/target.env
    ;;

  images)
    need "${2:-}"; HOST="$2"; TAG="${3:-dev}"
    for img in "${IMAGES[@]}"; do
      docker image inspect "$REGISTRY/$img:$TAG" >/dev/null 2>&1 \
        || die "$REGISTRY/$img:$TAG is not built here. Run: docker compose --profile simulation build"
    done
    for img in "${IMAGES[@]}"; do
      log "Copying $img:$TAG ($(docker image inspect -f '{{.Size}}' "$REGISTRY/$img:$TAG" | numfmt --to=iec))"
      docker save "$REGISTRY/$img:$TAG" | gzip -1 | ssh "$HOST" "gunzip | sudo k3s ctr -n k8s.io images import - >/dev/null"
    done
    ;;

  secrets)
    need "${2:-}"; need "${3:-}"; HOST="$2"; TARGET="$3"
    # shellcheck source=/dev/null
    . "$ROOT/k8s/targets/$TARGET/target.env"
    rand() { head -c "$1" /dev/urandom | base64 | tr -d '/+=\n'; }
    # Values travel over SSH as stdin, never on a command line. They are
    # generated here on purpose, hence client-side expansion (SC2029/SC2087).
    # shellcheck disable=SC2029,SC2087
    ssh "$HOST" "sudo k3s kubectl create namespace $NAMESPACE 2>/dev/null || true
      if sudo k3s kubectl -n $NAMESPACE get secret postgres-secret >/dev/null 2>&1; then
        echo 'postgres-secret exists, kept'
      else
        sudo k3s kubectl -n $NAMESPACE create secret generic postgres-secret --from-env-file=/dev/stdin
      fi" <<EOF
POSTGRES_DB=aircrop
POSTGRES_USER=aircrop
POSTGRES_PASSWORD=$(rand 24)
POSTGRES_HOST=postgres-service
POSTGRES_PORT=5432
EOF
    GEMINI="$(grep -s '^GEMINI_API_KEY=' "$ROOT/backend/.env" | cut -d= -f2- || true)"
    # shellcheck disable=SC2029,SC2087
    ssh "$HOST" "if sudo k3s kubectl -n $NAMESPACE get secret aircrop-secrets >/dev/null 2>&1; then
        echo 'aircrop-secrets exists, kept'
      else
        sudo k3s kubectl -n $NAMESPACE create secret generic aircrop-secrets --from-env-file=/dev/stdin
      fi" <<EOF
SECRET_KEY=$(rand 48)
${GEMINI:+GEMINI_API_KEY=$GEMINI}
EOF
    log "Secrets ready in $NAMESPACE${GEMINI:+ (Gemini key copied from backend/.env)}"
    ;;

  tunnel)
    need "${2:-}"; tunnel "$2"
    ;;

  *) usage ;;
esac
