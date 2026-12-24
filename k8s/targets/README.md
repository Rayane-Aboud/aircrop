# Deployment targets

A target is one environment on one cluster. It combines the neutral app
(`../base/`), one provider (`../providers/`) and one environment
(`../environments/`), and sets the namespace, the image registry and the
public host. `target.env` gives `scripts/deploy.sh` the namespace, registry
and URL for its checks.

| Target              | Cluster                        | Provider        | Environment |
|---------------------|--------------------------------|-----------------|-------------|
| `ovh-k3s-staging`   | OVH VPS, k3s                   | `k3s`           | staging     |
| `ovh-k3s-production`| OVH VPS, k3s                   | `k3s`           | production  |
| `managed-example`   | any managed Kubernetes         | `managed-nginx` | staging     |
| `local`             | k3s in Docker on a workstation | `k3s`           | staging     |

Moving to another provider: copy `managed-example` (or a k3s target), set
host and registry, point CI's deploy at it (`DEPLOY_TARGET`, `KUBECONFIG`
in the GitHub environment). No application manifest changes.
