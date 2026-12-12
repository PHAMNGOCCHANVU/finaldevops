import os


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "DT11 - Student Performance MLOps API")
    APP_ENV: str = os.getenv("APP_ENV", "dev")
    APP_VERSION: str = os.getenv("APP_VERSION", "2.0.0")
    MODEL_VERSION: str = os.getenv("MODEL_VERSION", "v2-multistage")
    MODEL_DIR: str = os.getenv("MODEL_DIR", "app/models")
    MODEL_PATH: str = os.getenv("MODEL_PATH", "app/models/model_v1.joblib")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///data/app.db")
    ALLOWED_ORIGINS: list[str] = os.getenv("ALLOWED_ORIGINS", "*").split(",")


settings = Settings()
