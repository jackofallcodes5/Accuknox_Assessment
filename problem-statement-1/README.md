# Wisecow — Containerized Kubernetes Deployment with TLS & CI/CD

Containerized deployment of the [Wisecow](https://github.com/nyrahul/wisecow) application on Kubernetes with automated GitHub Actions CI/CD and TLS termination via NGINX Ingress.

## Folder Structure

```text
problem-statement-1/
├── k8s/
│   ├── namespace.yaml            # Dedicated wisecow namespace
│   ├── deployment.yaml           # Wisecow Deployment (non-root, probes, resource limits)
│   ├── service.yaml              # ClusterIP Service exposing port 80 -> 4499
│   ├── ingress.yaml              # NGINX Ingress with TLS termination (wisecow.local)
│   ├── tls-cert-manager.yaml     # Optional cert-manager self-signed Issuer & Certificate
│   └── kind-config.yaml          # Local kind cluster config mapping ports 8080/8443
├── scripts/
│   └── generate-tls.sh           # Generates self-signed TLS secret (wisecow-tls) via openssl
├── Dockerfile
├── .dockerignore
└── wisecow.sh
```

*(GitHub Actions workflow is at the repository root: `../.github/workflows/ci-cd.yml`.)*

## 1. Local Docker Build & Run

```bash
docker build -t wisecow:local .
docker run -d --name wisecow -p 4499:4499 wisecow:local
curl http://localhost:4499
```

## 2. Local Kubernetes Deployment (`kind`) with TLS

1. Create the `kind` cluster:
   ```bash
   kind create cluster --name wisecow --config k8s/kind-config.yaml
   ```

2. Load the local image (or pull from `ghcr.io/jackofallcodes5/accuknox_assessment:latest`):
   ```bash
   docker build -t ghcr.io/jackofallcodes5/accuknox_assessment:latest .
   kind load docker-image ghcr.io/jackofallcodes5/accuknox_assessment:latest --name wisecow
   ```

3. Install the NGINX Ingress Controller for `kind`:
   ```bash
   kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml
   kubectl wait --namespace ingress-nginx \
     --for=condition=ready pod \
     --selector=app.kubernetes.io/component=controller \
     --timeout=180s
   ```

4. Apply the Kubernetes manifests and create the TLS secret:
   ```bash
   ./scripts/generate-tls.sh wisecow wisecow.local
   kubectl apply -f k8s/namespace.yaml
   kubectl apply -f k8s/service.yaml
   kubectl apply -f k8s/ingress.yaml
   kubectl apply -f k8s/deployment.yaml
   kubectl -n wisecow rollout status deployment/wisecow
   ```

   *(Alternative TLS option: if `cert-manager` is installed in the cluster, apply `kubectl apply -f k8s/tls-cert-manager.yaml` instead of `scripts/generate-tls.sh`.)*

5. Verify HTTPS access:
   ```bash
   curl -k --resolve wisecow.local:8443:127.0.0.1 https://wisecow.local:8443
   ```

## 3. GitHub Actions CI/CD

Workflow: `../.github/workflows/ci-cd.yml` (at repository root)

- **Continuous Integration (`build-and-push`):**
  - Triggers on `push` and `pull_request` to `main`.
  - Builds the Docker image with Buildx and pushes to `ghcr.io/<owner>/<repo>` tagged with `sha-<commit>` and `latest` on `main`.
- **Continuous Deployment (`deploy`):**
  - Runs after `build-and-push` on pushes to `main`.
  - Expects a repository secret named `KUBECONFIG` containing a **base64-encoded** kubeconfig (`base64 -w0 ~/.kube/config`).
  - Applies the manifests in `k8s/` and rolls out the newly built `sha-<commit>` image.
  - If `KUBECONFIG` is not set, the job logs a notice and skips deployment cleanly.
