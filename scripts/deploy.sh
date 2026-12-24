#!/usr/bin/env bash
# Deploy Aircrop to one target (k8s/targets/<name>) on any Kubernetes cluster.
#
#   scripts/deploy.sh <target> [image-tag]       deploy and wait for it
#   scripts/deploy.sh <target> [image-tag] --dry-run   print the manifests only
#
# Works the same from a laptop or from CI. It uses whichever cluster the
# current kubectl context (or $KUBECONFIG) points at; the provider-specific
# parts live in the target, never in this script.
#
# Environment overrides:
#   REGISTRY   image registry/prefix (default: REGISTRY in target.env)
#   TIMEOUT    rollout wait per Deployment (default 300s)
set -euo pipefail

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

TARGET="${1:-}"; [ -n "$TARGET" ] || usage
TAG="${2:-}"
DRY_RUN=0
for a in "$@"; do [ "$a" = "--dry-run" ] && DRY_RUN=1; done
[ "$TAG" = "--dry-run" ] && TAG=""

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TARGET_DIR="$ROOT/k8s/targets/$TARGET"
[ -f "$TARGET_DIR/kustomization.yaml" ] || { echo "Unknown target: $TARGET (see k8s/targets/)" >&2; exit 2; }

REGISTRY_OVERRIDE="${REGISTRY:-}"
# shellcheck source=/dev/null
. "$TARGET_DIR/target.env"
TARGET_REGISTRY="$REGISTRY"
REGISTRY="${REGISTRY_OVERRIDE:-$TARGET_REGISTRY}"
TIMEOUT="${TIMEOUT:-300s}"

log() { printf '\033[1m==> %s\033[0m\n' "$*" >&2; }
die() { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }
command -v kubectl >/dev/null || die "kubectl is not installed"

# Overlay on top of the target: only the registry and the tag change, so the
# image that CI tested is exactly the one that runs.
TMP="$(mktemp -d "$ROOT/k8s/targets/.deploy.XXXXXX")"
trap 'rm -rf "${TMP:?}"' EXIT
{
  echo "apiVersion: kustomize.config.k8s.io/v1beta1"
  echo "kind: Kustomization"
  echo "resources: [ ../$TARGET ]"
  echo "images:"
  for img in aircrop-backend aircrop-ml aircrop-frontend aircrop-fleet; do
    line="- { name: $TARGET_REGISTRY/$img, newName: $REGISTRY/$img"
    [ -n "$TAG" ] && line="$line, newTag: \"$TAG\""
    echo "$line }"
  done
} > "$TMP/kustomization.yaml"

if [ "$DRY_RUN" = 1 ]; then
  kubectl kustomize "$TMP"
  exit 0
fi

CTX="$(kubectl config current-context 2>/dev/null || echo '?')"
log "Target $TARGET → context '$CTX', namespace $NAMESPACE, images $REGISTRY/*:${TAG:-<target default>}"

kubectl get namespace "$NAMESPACE" >/dev/null 2>&1 || {
  log "Creating namespace $NAMESPACE"
  kubectl create namespace "$NAMESPACE"
}

kubectl -n "$NAMESPACE" get secret postgres-secret >/dev/null 2>&1 || die "secret postgres-secret is missing in $NAMESPACE.
Create it first (commands in k8s/base/config.yaml)."
kubectl -n "$NAMESPACE" get secret aircrop-secrets >/dev/null 2>&1 \
  || echo "warning: secret aircrop-secrets is missing: no Gemini, no WebODM, and Django uses its fallback SECRET_KEY" >&2

log "Applying manifests"
kubectl kustomize "$TMP" | kubectl apply -f -

log "Waiting for rollouts"
FAILED=0
for d in $(kubectl -n "$NAMESPACE" get deploy -l app.kubernetes.io/part-of=aircrop -o name 2>/dev/null \
           || kubectl -n "$NAMESPACE" get deploy -o name); do
  kubectl -n "$NAMESPACE" rollout status "$d" --timeout="$TIMEOUT" || FAILED=1
done
if [ "$FAILED" = 1 ]; then
  kubectl -n "$NAMESPACE" get pods -o wide >&2
  die "some Deployments did not become ready"
fi

log "Smoke test: API readiness from inside the cluster"
kubectl -n "$NAMESPACE" exec deploy/api -c api -- python -c \
  "import urllib.request,sys; r=urllib.request.urlopen('http://localhost:8000/api/readyz',timeout=10); sys.exit(r.status!=200)" \
  || die "API is not ready"

if [ -n "${PUBLIC_URL:-}" ]; then
  log "Smoke test: $PUBLIC_URL"
  if command -v curl >/dev/null && curl -fsS -o /dev/null --max-time 15 "$PUBLIC_URL/api/readyz"; then
    echo "public URL OK"
  else
    echo "warning: $PUBLIC_URL/api/readyz is not reachable from here (DNS, ingress or firewall)" >&2
  fi
fi
log "Deployed $TARGET"
