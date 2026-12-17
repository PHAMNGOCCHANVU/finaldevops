# Runbook Vận hành & Demo (DT11 MLOps — PostgreSQL 16 + k3s 3 Node)

## 1. Kiểm thử cục bộ (SQLite tạm) & Docker Compose (PostgreSQL 16)
```bash
# Chạy unit tests (dùng SQLite tạm qua tmp_path)
python -m pytest -v app/tests

# Khởi chạy FastAPI + PostgreSQL 16 cục bộ
docker compose up --build -d
docker compose ps

# Kiểm tra kết nối DB & dữ liệu
curl -s http://localhost:8000/health
curl -s http://localhost:8000/students | head -c 300
```
- Truy cập Web UI: `http://localhost:8000` | Swagger API: `http://localhost:8000/docs`

---

## 2. Dựng cụm Kubernetes k3s 3 Node

### Cách A (Khuyên dùng trên Windows có Docker Desktop / Hyper-V): Cụm k3s 3 Node bằng `k3d`
```powershell
# Tạo cụm k3s 3 node (1 server + 2 agent) và ánh xạ cổng 80 qua Traefik LoadBalancer
k3d cluster create dt11 --servers 1 --agents 2 -p "80:80@loadbalancer" --wait

# Xuất kubeconfig (đổi host.docker.internal sang 127.0.0.1 để kubectl & GitLab Runner kết nối ổn định)
$kc = (k3d kubeconfig get dt11 | Out-String) -replace "https://host\.docker\.internal:", "https://127.0.0.1:"
[System.IO.File]::WriteAllText("D:\finaldevops\infra\kubeconfig", $kc, [System.Text.UTF8Encoding]::new($false))
$env:KUBECONFIG = "D:\finaldevops\infra\kubeconfig"
kubectl get nodes -o wide

# Build & import image trực tiếp vào cụm k3d (tùy chọn khi demo offline)
docker build -t phamngocchanvu/dt11-mlops-app:latest .
k3d image import phamngocchanvu/dt11-mlops-app:latest -c dt11
```

Thêm ánh xạ tên miền vào tệp `hosts` của Windows (`C:\Windows\System32\drivers\etc\hosts`):
```text
127.0.0.1 dev.dt11-mlops.lab.local
127.0.0.1 staging.dt11-mlops.lab.local
127.0.0.1 dt11-mlops.lab.local
127.0.0.1 grafana.lab.local
```

### Cách B: Cụm k3s 3 Node bằng Vagrant + VirtualBox *(yêu cầu máy không bật Hyper-V/WSL2)*
Từ thư mục `infra/`:
```bash
cd infra
vagrant up

# Cài đặt Control Plane (k3s-server + Helm 3)
vagrant ssh k3s-server -c "sudo bash /vagrant/scripts/install-server.sh"

# Tham gia 2 Worker Node
vagrant ssh k3s-agent1 -c "sudo bash /vagrant/scripts/install-agent.sh 192.168.56.31"
vagrant ssh k3s-agent2 -c "sudo bash /vagrant/scripts/install-agent.sh 192.168.56.32"

# (Tùy chọn offline) Build & import image trực tiếp vào cả 3 node k3s
bash scripts/import-image.sh
```

Nếu dùng Vagrant/VirtualBox, trỏ các tên miền ở trên về `192.168.56.30` trong tệp `hosts`.

---

## 3. Tạo Kubernetes Secret & Triển khai 3 Môi trường (Kustomize)
Tạo namespace và Secret chứa thông tin PostgreSQL trước khi apply Kustomize (không commit Secret vào Git):
```bash
export KUBECONFIG=$PWD/infra/kubeconfig

for ns in dt11-dev dt11-staging dt11-prod; do
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n "$ns" create secret generic dt11-mlops-secret \
    --from-literal=POSTGRES_USER=dt11_user \
    --from-literal=POSTGRES_PASSWORD='ChangeMe_StrongPass123!' \
    --from-literal=POSTGRES_DB=dt11_db \
    --from-literal=DATABASE_URL='postgresql+psycopg://dt11_user:ChangeMe_StrongPass123!@dt11-postgres:5432/dt11_db' \
    --dry-run=client -o yaml | kubectl apply -f -
done

kubectl apply -k deploy/overlays/dev
kubectl apply -k deploy/overlays/staging
kubectl apply -k deploy/overlays/prod
```

Kiểm tra phân bố Pod trên 2 worker node (`k3s-agent1` & `k3s-agent2`):
```bash
kubectl -n dt11-prod get pods,pvc,svc,ingress,hpa -o wide
bash infra/scripts/kiem-tra.sh
```

---

## 4. Cài đặt Giám sát (Prometheus, Alertmanager, Grafana) & Demo HPA
```bash
# Trên k3s-server (hoặc dùng KUBECONFIG tại host có helm)
vagrant ssh k3s-server -c "sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml bash /workspace/monitoring/scripts/install-monitoring.sh"
```
- Truy cập Grafana: `http://grafana.lab.local` (Dashboard `DT11 MLOps – Dự báo Học lực Đa Giai đoạn (4 Tín hiệu vàng)` tự động nạp qua sidecar).
- **Demo HPA auto-scale (2 → 4 Pod) & quan sát 4 tín hiệu vàng:**
  ```bash
  kubectl apply -f monitoring/tao-tai-job.yaml
  kubectl -n dt11-prod get hpa -w
  # Dọn dẹp sau demo
  kubectl delete -f monitoring/tao-tai-job.yaml
  ```
- **Kiểm tra unit test luật cảnh báo (`promtool`):**
  ```bash
  promtool test rules monitoring/tests/dt11-rules.test.yaml
  ```
- **Kiểm tra webhook nhận cảnh báo Alertmanager:**
  ```bash
  kubectl -n monitoring logs -l app=nhan-canh-bao --tail=30
  ```

---

## 5. Sao lưu & Khôi phục PostgreSQL (`pg_dump` / `psql`)
```bash
# Sao lưu DB môi trường prod
kubectl -n dt11-prod exec dt11-postgres-0 -- \
  pg_dump -U dt11_user -d dt11_db > backup_dt11_prod.sql

# Khôi phục DB môi trường prod
cat backup_dt11_prod.sql | kubectl -n dt11-prod exec -i dt11-postgres-0 -- \
  psql -U dt11_user -d dt11_db
```

---

## 6. Thao tác Rolling Update & Rollback
```bash
# Cập nhật phiên bản image mới không gián đoạn
kubectl -n dt11-prod set image deployment/dt11-mlops-app api=phamngocchanvu/dt11-mlops-app:v2
kubectl -n dt11-prod rollout status deployment/dt11-mlops-app

# Quay lui (Rollback) nếu phát hiện lỗi
kubectl -n dt11-prod rollout undo deployment/dt11-mlops-app
```

---

## 7. Kết nối GitLab Runner cục bộ (`k3s-local`) cho CD tự động
Hai job `deploy_staging` và `deploy_production` trong `.gitlab-ci.yml` gắn tag `k3s-local` và tự động cập nhật image tag theo `$CI_COMMIT_SHORT_SHA`. Để GitLab CI/CD triển khai được vào cụm k3s cục bộ (`192.168.56.30`):

1. **Cài & đăng ký GitLab Runner trên `k3s-server` (hoặc máy Windows host):**
   ```bash
   # Trên k3s-server (executor docker hoặc shell)
   curl -L https://packages.gitlab.com/install/repositories/runner/gitlab-runner/script.deb.sh | sudo bash
   sudo apt-get install -y gitlab-runner
   sudo gitlab-runner register \
     --url "https://gitlab.com/" \
     --token "<RUNNER_TOKEN_TU_GITLAB>" \
     --executor "docker" \
     --docker-image "bitnami/kubectl:1.31" \
     --tag-list "k3s-local"
   ```
2. **Cấu hình GitLab CI/CD Variables** (trong *Settings → CI/CD → Variables*):
   - `DOCKERHUB_USER`, `DOCKERHUB_TOKEN` (Mask & Protect): đẩy image lên Docker Hub.
   - `KUBECONFIG` (kiểu **File**, nội dung lấy từ `infra/kubeconfig` trỏ về `https://192.168.56.30:6443`): giúp job `deploy_staging` / `deploy_production` kết nối được tới API Server của k3s.
