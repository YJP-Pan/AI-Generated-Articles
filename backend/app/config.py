from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 每個 provider 的預設模型。三個階段的模型可以各自用 env 覆寫，
# 留空就跟著 ai_provider 走 —— 免得換了 provider 卻還送舊模型名過去被 404。
DEFAULT_MODELS = {
    "anthropic": "claude-opus-5",
    "deepseek": "deepseek-v4-pro",
    "mock": "mock",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./cyber.db"

    ai_provider: str = "anthropic"
    anthropic_api_key: str = ""
    deepseek_api_key: str = ""
    openai_api_key: str = ""

    research_model: str = ""
    writer_model: str = ""
    fact_check_model: str = ""

    scheduler_enabled: bool = True
    # 到期內容的自動發布。預設關閉 —— 目前的做法是自動找題、人工決定發什麼。
    auto_publish_enabled: bool = False
    timezone: str = "Asia/Taipei"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 內網其他機器連進來時，來源會是 http://192.168.x.x:5173 這種位址，
    # 無法逐一列舉。這裡放行私有網段（10/8、172.16/12、192.168/16）任意連接埠，
    # 但不開放公網 —— 這個 API 沒有任何身分驗證。
    cors_allow_private_network: bool = True

    @model_validator(mode="after")
    def _fill_default_models(self) -> "Settings":
        default = DEFAULT_MODELS.get(self.ai_provider, DEFAULT_MODELS["anthropic"])
        for field in ("research_model", "writer_model", "fact_check_model"):
            if not getattr(self, field):
                setattr(self, field, default)
        return self

    @property
    def api_key_for_provider(self) -> str:
        return {
            "anthropic": self.anthropic_api_key,
            "deepseek": self.deepseek_api_key,
        }.get(self.ai_provider, "")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cors_origin_regex(self) -> str | None:
        if not self.cors_allow_private_network:
            return None
        return (
            r"^https?://("
            r"localhost|127\.\d+\.\d+\.\d+|"
            r"10\.\d+\.\d+\.\d+|"
            r"192\.168\.\d+\.\d+|"
            r"172\.(1[6-9]|2\d|3[01])\.\d+\.\d+"
            r")(:\d+)?$"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
