"""Application settings (D6 §2).

Task 2 holds only what the health check needs. Task 3 adds the rest of D6 §2.2 here.
"""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PFMS_")

    environment: Literal["development", "test", "production"]
    database_url: SecretStr
