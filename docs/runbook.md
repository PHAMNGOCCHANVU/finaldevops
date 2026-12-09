# Runbook Vận hành & Demo (Tuần 14 – Tuần 15)

## 1. Kiểm thử cục bộ & Docker
    python -m pytest -v app/tests
    docker compose up --build -d
    # Truy cập Web UI: http://localhost:8000 | Swagger API: http://localhost:8000/docs

## 2. Triển khai đa môi trường trên Kubernetes (Kustomize)
    kubectl apply -k deploy/overlays/dev
    kubectl apply -k deploy/overlays/staging
    kubectl apply -k deploy/overlays/prod

## 3. Thao tác Rolling Update, Rollback & Scaling
    # Cập nhật phiên bản model/image mới
    kubectl -n dt11-prod set image deployment/dt11-mlops-app api=zxuanreal/dt11-mlops-app:v2
    kubectl -n dt11-prod rollout status deployment/dt11-mlops-app

    # Quay lui (Rollback) nếu phát hiện lỗi
    kubectl -n dt11-prod rollout undo deployment/dt11-mlops-app
