import os

class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "DT11 - Student Performance MLOps API")
    APP_ENV: str = os.getenv("APP_ENV", "dev")
    APP_VERSION: str = os.getenv("APP_VERSION", "1.0.0")
    MODEL_VERSION: str = os.getenv("MODEL_VERSION", "v1")
    MODEL_PATH: str = os.getenv("MODEL_PATH", "app/models/model_v1.joblib")
    ALLOWED_ORIGINS: list[str] = os.getenv("ALLOWED_ORIGINS", "*").split(",")

settings = Settings()
