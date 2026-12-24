#!/usr/bin/env bash
# Render every deployment target and the monitoring stack, then check each
# resource against the Kubernetes schemas (and CRD schemas for the
# Prometheus Operator resources).
#
#   scripts/validate-k8s.sh            all targets
#   scripts/validate-k8s.sh local      only the named targets
#
# Uses kustomize and kubeconform from PATH, or their Docker images.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
K8S_VERSION="${K8S_VERSION:-1.33.0}"
OUT="$(mktemp -d)"
trap 'rm -rf "${OUT:?}"' EXIT

kustomize_build() {
  if command -v kustomize >/dev/null; then
    kustomize build "$ROOT/k8s/$1"
  elif command -v kubectl >/dev/null; then
    kubectl kustomize "$ROOT/k8s/$1"
  else
    docker run --rm -v "$ROOT/k8s:/k8s:ro" registry.k8s.io/kustomize/kustomize:v5.7.1 build "/k8s/$1"
  fi
}

if [ $# -gt 0 ]; then
  targets=("$@")
else
  targets=()
  for d in "$ROOT"/k8s/targets/*/; do targets+=("$(basename "$d")"); done
fi

for t in "${targets[@]}"; do
  kustomize_build "targets/$t" > "$OUT/$t.yaml"
  printf '%-22s %3d resources\n' "$t" "$(grep -c '^kind:' "$OUT/$t.yaml")"
done
kustomize_build monitoring > "$OUT/monitoring.yaml"
printf '%-22s %3d resources\n' monitoring "$(grep -c '^kind:' "$OUT/monitoring.yaml")"

SCHEMAS=(-schema-location default
         -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json')
if command -v kubeconform >/dev/null; then
  kubeconform -strict -summary -kubernetes-version "$K8S_VERSION" "${SCHEMAS[@]}" "$OUT"
else
  docker run --rm -v "$OUT:/r:ro" ghcr.io/yannh/kubeconform:v0.7.0 \
    -strict -summary -kubernetes-version "$K8S_VERSION" "${SCHEMAS[@]}" /r
fi
