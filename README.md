# DT11 — MLOps: Dự báo Kết quả Học tập (COMP1704 – Nhập môn DevOps)

Kho mã nguồn được chuẩn hóa theo cấu trúc khuyến nghị của học phần **COMP1704 – Nhập môn DevOps**, sử dụng kiến trúc **Stateless FastAPI + PostgreSQL 16 (StatefulSet)** trên cụm **k3s 3 node**:

- `app/`: Mã nguồn FastAPI, giao diện Web UI, model artifact (`model_stage1..3.joblib`), tầng DB SQLAlchemy dual-backend (SQLite cho `pytest`, PostgreSQL cho runtime) và kiểm thử tự động (`pytest`).
- `Dockerfile` & `docker-compose.yml`: Đóng gói multi-stage (test + runtime non-root `uid 10001`) và chạy cục bộ kèm `postgres:16-alpine`.
- `.gitlab-ci.yml`: Pipeline CI/CD với cổng chất lượng (`pytest`, `trivy`) và triển khai đa môi trường.
- `deploy/`: Cấu hình Kustomize `base/` (`dt11-mlops-app` stateless + `dt11-postgres` StatefulSet) và `overlays/` (`dev`, `staging`, `prod`).
- `infra/`: Cấu hình Vagrant (`Vagrantfile` 3 node) và bộ script cài k3s / import image offline / kiểm tra cụm.
- `monitoring/`: Helm values `kube-prometheus-stack`, `ServiceMonitor`, `PrometheusRule`, `Grafana Dashboard ConfigMap`, webhook nhận cảnh báo, Job tạo tải demo HPA và unit test rules (`promtool`).
- `docs/`: Đề cương, đặc tả kiến trúc ([system-design-postgresql-spec.html](docs/specs/system-design-postgresql-spec.html)) và Runbook vận hành ([runbook.md](docs/runbook.md)).
