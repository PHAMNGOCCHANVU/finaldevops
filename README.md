# DT11 — MLOps: Dự báo Kết quả Học tập (COMP1704 – Nhập môn DevOps)

Kho mã nguồn được chuẩn hóa theo cấu trúc khuyến nghị của học phần **COMP1704 – Nhập môn DevOps**:

- `app/`: Mã nguồn FastAPI, giao diện Web UI, model artifact (`model_v1.joblib`) và kiểm thử tự động (`pytest`).
- `Dockerfile`: Đóng gói multi-stage (test + runtime non-root `uid 10001`).
- `.gitlab-ci.yml`: Pipeline CI/CD với cổng chất lượng (`pytest`, `trivy`) và triển khai đa môi trường.
- `deploy/`: Cấu hình Kustomize `base/` và `overlays/` (`dev`, `staging`, `prod`).
- `infra/`: Cấu hình khởi tạo cụm Kubernetes k3s 3 node bằng Vagrant.
- `monitoring/`: `ServiceMonitor`, luật cảnh báo `PrometheusRule` và `Grafana Dashboard JSON`.
- `docs/`: Đề cương 1 trang và Runbook vận hành.
