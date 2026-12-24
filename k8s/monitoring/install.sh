#!/usr/bin/env bash
# Monitoring for the k3s cluster, in the "monitoring" namespace:
#   kube-prometheus-stack  Prometheus, Alertmanager, Grafana, node-exporter,
#                          kube-state-metrics, kubelet/cAdvisor scraping
#   loki                   log storage
#   alloy                  ships every pod's logs to Loki
# plus Aircrop's ServiceMonitors, alert rules and dashboard (this folder).
#
# Grafana: kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80
set -euo pipefail
cd "$(dirname "$0")"

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update

kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -

helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  -n monitoring -f kube-prometheus-stack-values.yaml
helm upgrade --install loki grafana/loki -n monitoring -f loki-values.yaml
helm upgrade --install alloy grafana/alloy -n monitoring -f alloy-values.yaml

kubectl apply -k .
