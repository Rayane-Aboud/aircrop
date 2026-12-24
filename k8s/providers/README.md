# Providers

A provider component holds what differs between Kubernetes clusters, and
nothing else. A target (`../targets/<name>/`) picks exactly one.

| Component       | For                                                   | Ingress | Media volume |
|-----------------|-------------------------------------------------------|---------|--------------|
| `k3s`           | k3s on a VPS (OVH today, any VPS host)                | Traefik (bundled with k3s) | local-path, single node |
| `managed-nginx` | Managed Kubernetes: OVH MKS, Scaleway Kapsule, Hetzner, GKE, EKS, AKS… with ingress-nginx installed | nginx | cluster default class; api and workers kept on one node (`components/media-colocated`) |

To support a new kind of cluster, add a folder here with a
`kustomization.yaml` of `kind: Component`, then a target that uses it.
The application manifests in `../base/` never change for a provider.
