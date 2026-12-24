"""
Generates grafana/dashboards/aircrop-overview.json (run after editing).
The same JSON is loaded by the compose Grafana and, through a ConfigMap,
by kube-prometheus-stack on k3s.
"""

import json
from pathlib import Path

PROM = {'type': 'prometheus', 'uid': 'prometheus'}
LOKI = {'type': 'loki', 'uid': 'loki'}
panels = []
y = 0


def row(title):
    global y
    panels.append({'type': 'row', 'title': title, 'collapsed': False,
                   'gridPos': {'x': 0, 'y': y, 'w': 24, 'h': 1}, 'id': len(panels) + 1})
    y += 1


def panel(title, targets, x, w, h=7, kind='timeseries', unit=None, ds=PROM, **extra):
    p = {
        'id': len(panels) + 1, 'type': kind, 'title': title, 'datasource': ds,
        'gridPos': {'x': x, 'y': y, 'w': w, 'h': h},
        'targets': [dict(t, refId=chr(65 + i), datasource=ds) for i, t in enumerate(targets)],
        'fieldConfig': {'defaults': {'unit': unit} if unit else {}, 'overrides': []},
    }
    p.update(extra)
    panels.append(p)


def q(expr, legend=''):
    return {'expr': expr, 'legendFormat': legend}


row('Health')
panel('Services up', [q('up', '{{job}}')], 0, 12, 5, kind='stat',
      options={'colorMode': 'background', 'graphMode': 'none', 'textMode': 'name'},
      fieldConfig={'defaults': {'mappings': [{'type': 'value', 'options': {
          '0': {'text': 'DOWN', 'color': 'red'}, '1': {'text': 'UP', 'color': 'green'}}}],
          'thresholds': {'mode': 'absolute', 'steps': [
              {'color': 'red', 'value': None}, {'color': 'green', 'value': 1}]}},
          'overrides': []})
panel('Firing alerts', [q('ALERTS{alertstate="firing"}', '{{alertname}}')], 12, 12, 5,
      kind='table', options={'showHeader': True})
y += 5

row('API')
panel('Requests / s by status', [q(
    'sum by (status) (rate(django_http_responses_total_by_status_total[5m]))', '{{status}}')],
    0, 8, unit='reqps')
panel('Latency p50 / p95', [
    q('histogram_quantile(0.5, sum by (le) (rate(django_http_requests_latency_seconds_by_view_method_bucket[5m])))', 'p50'),
    q('histogram_quantile(0.95, sum by (le) (rate(django_http_requests_latency_seconds_by_view_method_bucket[5m])))', 'p95')],
    8, 8, unit='s')
panel('Slowest views (p95)', [q(
    'topk(5, histogram_quantile(0.95, sum by (le, view) (rate(django_http_requests_latency_seconds_by_view_method_bucket[15m]))))',
    '{{view}}')], 16, 8, unit='s')
y += 7

row('Background jobs')
panel('Queue length', [q('redis_key_size{key=~"ml|default"}', '{{key}}')], 0, 8)
panel('Tasks / min by state', [q(
    'sum by (type) (rate(flower_events_total{type=~"task-succeeded|task-failed|task-retried"}[5m])) * 60',
    '{{type}}')], 8, 8)
panel('Task runtime p95', [q(
    'histogram_quantile(0.95, sum by (le, task) (rate(flower_task_runtime_seconds_bucket[15m])))',
    '{{task}}')], 16, 8, unit='s')
y += 7

row('Containers')
panel('CPU by container', [q(
    'sum by (name, container) (rate(container_cpu_usage_seconds_total{image!=""}[5m]))',
    '{{name}}{{container}}')], 0, 12, unit='percentunit')
panel('Memory by container', [q(
    'sum by (name, container) (container_memory_working_set_bytes{image!=""})',
    '{{name}}{{container}}')], 12, 12, unit='bytes')
y += 7

row('Machine & data')
panel('Host CPU', [q('1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))', 'cpu')],
      0, 6, unit='percentunit')
panel('Host memory used', [q('1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes', 'memory')],
      6, 6, unit='percentunit')
panel('Disk used', [q(
    '1 - node_filesystem_avail_bytes{fstype!~"tmpfs|overlay"} / node_filesystem_size_bytes{fstype!~"tmpfs|overlay"}',
    '{{mountpoint}}')], 12, 6, unit='percentunit')
panel('Postgres connections', [q('sum(pg_stat_database_numbackends)', 'connections')], 18, 6)
y += 7

row('Logs')
panel('Errors in container logs', [{'expr': '{service=~".+"} |~ "(?i)(error|exception|traceback)"'},
                                    {'expr': '{namespace=~".+"} |~ "(?i)(error|exception|traceback)"'}],
      0, 24, 10, kind='logs', ds=LOKI, options={'showTime': True, 'wrapLogMessage': True})

dashboard = {
    'uid': 'aircrop-overview', 'title': 'Aircrop overview', 'tags': ['aircrop'],
    'timezone': 'browser', 'refresh': '30s', 'schemaVersion': 39,
    'time': {'from': 'now-6h', 'to': 'now'}, 'panels': panels,
}
out = Path(__file__).parent / 'grafana' / 'dashboards' / 'aircrop-overview.json'
out.write_text(json.dumps(dashboard, indent=2) + '\n')
print(f'wrote {out} ({len(panels)} panels)')
