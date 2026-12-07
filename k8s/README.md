# Local Kubernetes (kind)

```bash
kind create cluster --name hms --config k8s/kind-config.yaml
docker build -t hms-backend:local ./backend
docker build -t hms-frontend:local ./frontend
kind load docker-image hms-backend:local hms-frontend:local --name hms
kubectl apply -f k8s/00-config.yaml
# create the secret (values are generated, never committed)
DBPW=$(openssl rand -hex 16)
kubectl -n hms create secret generic hms-secret \
  --from-literal=POSTGRES_PASSWORD=$DBPW \
  --from-literal=DATABASE_URL=postgresql://hms_user:$DBPW@postgres:5432/hms \
  --from-literal=JWT_SECRET_KEY=$(openssl rand -hex 32) \
  --from-literal=SIMULATOR_SECRET=$(openssl rand -hex 32) \
  --from-literal=ANTHROPIC_API_KEY=
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml
kubectl apply -f k8s/10-postgres.yaml -f k8s/20-backend.yaml -f k8s/30-frontend.yaml -f k8s/40-mailhog.yaml
kubectl apply -f k8s/60-cronjobs.yaml
kubectl -n ingress-nginx wait --for=condition=ready pod -l app.kubernetes.io/component=controller --timeout=180s
kubectl apply -f k8s/50-ingress.yaml
```
Open http://localhost:8080