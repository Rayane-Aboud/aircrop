"""
Copies the shared monitoring definitions into k8s/monitoring/, so compose
and k3s always run the same alert rules and dashboard:

  monitoring/rules.yml                        -> k8s/monitoring/prometheusrule.yaml
  monitoring/grafana/dashboards/*.json        -> k8s/monitoring/ (ConfigMap source)

Run after editing either: python3 monitoring/sync_k8s.py
"""

import shutil
from pathlib import Path

here = Path(__file__).parent
k8s = here.parent / 'k8s' / 'monitoring'

rules = (here / 'rules.yml').read_text()
body = '\n'.join('  ' + line if line else line for line in rules.splitlines())
(k8s / 'prometheusrule.yaml').write_text(
    '# GENERATED from monitoring/rules.yml by monitoring/sync_k8s.py. Do not edit.\n'
    'apiVersion: monitoring.coreos.com/v1\n'
    'kind: PrometheusRule\n'
    'metadata:\n'
    '  name: aircrop\n'
    'spec:\n'
    + '\n'.join(line for line in body.splitlines() if not line.lstrip().startswith('#'))
    + '\n'
)
for dashboard in (here / 'grafana' / 'dashboards').glob('*.json'):
    shutil.copy(dashboard, k8s / dashboard.name)
print('k8s/monitoring updated')
