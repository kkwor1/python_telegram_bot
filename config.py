from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    BOT_TOKEN: str
    ADMIN_ID: int
    CHANNEL_ID: int
    DATABASE_URL: str
    TIMEZONE: str = "Asia/Bishkek"
    WORK_START: str = "09:00"
    WORK_END: str = "18:00"
    SLOT_INTERVAL: int = 60


settings = Settings()
