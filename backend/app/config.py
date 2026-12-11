from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: Literal["local", "trial", "production"] = "local"
    database_url: SecretStr
    wechat_app_id: str = ""
    wechat_app_secret: SecretStr = SecretStr("")
    worker_poll_seconds: float = Field(default=5, gt=0)
    review_timeout_hours: int = Field(default=24, ge=1)
    receipt_retention_days: int = Field(default=7, ge=1)
    media_directory: Path = ROOT / ".local-media"
    cos_bucket: str = ""
    cos_region: str = ""
    cos_secret_id: SecretStr = SecretStr("")
    cos_secret_key: SecretStr = SecretStr("")
    wechat_subscription_template_id: str = ""
    wechat_subscription_dishes_field: str = ""
    wechat_subscription_sender_field: str = ""
    wechat_callback_token: SecretStr = SecretStr("")
    wechat_callback_aes_key: SecretStr = SecretStr("")
    retention_delete_enabled: bool = False

    @model_validator(mode="after")
    def validate_environment(self) -> "Settings":
        if not self.database_url.get_secret_value().startswith("mysql+pymysql://"):
            raise ValueError("DATABASE_URL must use mysql+pymysql")
        if self.app_env != "local" and not (
            self.wechat_app_id and self.wechat_app_secret.get_secret_value()
        ):
            raise ValueError("WECHAT_APP_ID and WECHAT_APP_SECRET are required")
        return self
