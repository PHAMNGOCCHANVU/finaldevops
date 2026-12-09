# Đề cương Đồ án Cuối kỳ — Học phần COMP1704 (Nhập môn DevOps)

- **Mã đề tài:** DT11 — MLOps: Dự báo kết quả học tập ★
- **GVHD:** Mai Vân Phương Vũ
- **Sinh viên thực hiện (Thành viên 4 – Full-stack & Model Serving):** Bạch Triều Vĩ (MSSV: 4901104173)

## 1. Kiến trúc tổng thể
- **Ứng dụng (`app/`):** FastAPI phục vụ đồng thời giao diện Web UI (`/`), API suy luận (`/predict`), kiểm tra sức khỏe (`/health`), thông tin phiên bản mô hình (`/model-info`) và metrics Prometheus (`/metrics`).
- **CI/CD (`.gitlab-ci.yml`):** Tự động kiểm thử đơn vị (`pytest`), quét bảo mật cấu hình & container (`trivy`), đóng gói image multi-stage (`uid 10001`) và triển khai đa môi trường (`dev`, `staging`, `prod`) qua Kustomize.
- **Hạ tầng & Giám sát (`infra/`, `deploy/`, `monitoring/`):** Cụm Kubernetes k3s 3 node, RollingUpdate không gián đoạn, HPA tự động co giãn và giám sát 4 tín hiệu vàng qua Prometheus + Grafana.

## 2. Phân công & Rủi ro
- **Rủi ro 1:** Chưa có tệp model huấn luyện từ thành viên ML -> *Giải pháp:* Tích hợp cơ chế nạp artifact động (`model_v1.joblib`) kèm baseline weights dự phòng để không nghẽn pipeline CI/CD.
- **Rủi ro 2:** Lộ thông tin nhạy cảm hoặc chạy container bằng quyền `root` -> *Giải pháp:* Tách `Secret` khỏi Git (`secret.example.yaml`), chạy container bằng `appuser` (`uid 10001`) và chặn lỗi bằng `trivy` trong CI.
