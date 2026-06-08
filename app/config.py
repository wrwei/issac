from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    model_name: str = "deepseek-chat"
    node_api_url: str = "http://localhost:3000"
    mongodb_uri: str = "mongodb://localhost:27017/principia"
    checkpoint_db: str = "issac"
    port: int = 8083
    contract_version: str = "1.0.0"
    recursion_limit: int = 15  # cohort-level: supervisor outer loop + each specialist's inner loop


settings = Settings()
