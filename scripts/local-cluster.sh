#!/usr/bin/env bash
# A throwaway k3s cluster in Docker, to try deployments without a cloud.
#
#   scripts/local-cluster.sh up            start k3s, write ./.local-cluster/kubeconfig
#   scripts/local-cluster.sh load [tag]    copy local aircrop images (default tag: dev) into it
#   scripts/local-cluster.sh secrets       create the secrets in the "local" target namespace
#   scripts/local-cluster.sh down          delete the cluster and its data
#
# Then:  export KUBECONFIG=$PWD/.local-cluster/kubeconfig
#        REGISTRY=ghcr.io/rayane-aboud scripts/deploy.sh local dev
#        open http://aircrop.localhost:18080
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${CLUSTER_NAME:-aircrop-k3s}"
K3S_IMAGE="${K3S_IMAGE:-rancher/k3s:v1.33.13-k3s2}"
API_PORT="${API_PORT:-16443}"
HTTP_PORT="${HTTP_PORT:-18080}"
DIR="$ROOT/.local-cluster"
REGISTRY="${REGISTRY:-ghcr.io/rayane-aboud}"

in_cluster() { docker exec -i "$NAME" "$@"; }

case "${1:-}" in
  up)
    if ! docker inspect "$NAME" >/dev/null 2>&1; then
      docker run -d --name "$NAME" --privileged --restart unless-stopped \
        -p "127.0.0.1:$API_PORT:6443" -p "127.0.0.1:$HTTP_PORT:80" \
        -v "$NAME-data:/var/lib/rancher/k3s" \
        "$K3S_IMAGE" server --tls-san 127.0.0.1 >/dev/null
    fi
    echo "waiting for k3s..."
    until grep -q ' Ready' <<<"$(in_cluster kubectl get nodes 2>/dev/null)"; do sleep 2; done
    mkdir -p "$DIR"
    in_cluster cat /etc/rancher/k3s/k3s.yaml \
      | sed "s#https://127.0.0.1:6443#https://127.0.0.1:$API_PORT#" > "$DIR/kubeconfig"
    chmod 600 "$DIR/kubeconfig"
    echo "ready: export KUBECONFIG=$DIR/kubeconfig"
    ;;
  load)
    TAG="${2:-dev}"
    for img in aircrop-backend aircrop-ml aircrop-frontend aircrop-fleet; do
      echo "importing $REGISTRY/$img:$TAG"
      docker save "$REGISTRY/$img:$TAG" | in_cluster ctr -n k8s.io images import - >/dev/null
    done
    ;;
  secrets)
    # shellcheck source=/dev/null
    . "$ROOT/k8s/targets/local/target.env"
    in_cluster kubectl create namespace "$NAMESPACE" 2>/dev/null || true
    in_cluster kubectl -n "$NAMESPACE" create secret generic postgres-secret \
      --from-literal=POSTGRES_DB=aircrop --from-literal=POSTGRES_USER=aircrop \
      --from-literal=POSTGRES_PASSWORD="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')" \
      --from-literal=POSTGRES_HOST=postgres-service --from-literal=POSTGRES_PORT=5432
    in_cluster kubectl -n "$NAMESPACE" create secret generic aircrop-secrets \
      --from-literal=SECRET_KEY="$(head -c 48 /dev/urandom | base64 | tr -d '/+=')"
    ;;
  down)
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker volume rm "$NAME-data" >/dev/null 2>&1 || true
    echo "deleted $NAME"
    ;;
  *) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
