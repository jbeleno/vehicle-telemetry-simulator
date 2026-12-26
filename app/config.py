"""
Configuration settings for Telemetry Simulator
"""
import logging
import secrets
from itertools import count, islice
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.simulator.faults import FaultRates
from app.simulator.fleet import generated_imei

logger = logging.getLogger(__name__)

Rate = Annotated[float, Field(ge=0, le=1)]


class Settings(BaseSettings):
    """Application settings, from the environment or ``.env``"""

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
        env_ignore_empty=True,
        str_strip_whitespace=True,
    )

    DEVICE_IMEI: str | None = None
    DEVICE_IMEI_LIST: Annotated[list[str], NoDecode] = []
    ALLOW_GENERATE_IMEI: bool = False
    FLEET_SIZE: int | None = Field(None, ge=1, le=100_000)

    EMIT_INTERVAL: float = Field(5.0, ge=0.1, le=3600)
    SEED: str = Field(default_factory=lambda: secrets.token_hex(4))
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    FAULT_LOSS: Rate = 0.0
    FAULT_DUPLICATE: Rate = 0.0
    FAULT_LATE: Rate = 0.0
    FAULT_SENSOR: Rate = 0.0

    @field_validator("DEVICE_IMEI")
    @classmethod
    def validate_single_imei(cls, value: str | None) -> str | None:
        if value is not None and not _is_imei(value):
            raise ValueError(f"DEVICE_IMEI debe ser exactamente 15 dígitos. Recibido: '{value}'")
        return value

    @field_validator("DEVICE_IMEI_LIST", mode="before")
    @classmethod
    def split_list(cls, value: str | list[str]) -> list[str]:
        entries = value.split(",") if isinstance(value, str) else value
        imeis = [entry.strip() for entry in entries if entry.strip()]
        for imei in imeis:
            if not _is_imei(imei):
                logger.warning("IMEI inválido descartado: '%s' (debe ser 15 dígitos)", imei)
        return [imei for imei in imeis if _is_imei(imei)]

    @model_validator(mode="after")
    def require_a_vehicle(self) -> "Settings":
        if not self.imeis:
            raise ValueError(
                "DEVICE_IMEI no configurado: define DEVICE_IMEI, DEVICE_IMEI_LIST, "
                "FLEET_SIZE o ALLOW_GENERATE_IMEI=true"
            )
        return self

    @property
    def configured_imeis(self) -> list[str]:
        single = [self.DEVICE_IMEI] if self.DEVICE_IMEI else []
        return list(dict.fromkeys(single + self.DEVICE_IMEI_LIST))

    @property
    def imeis(self) -> list[str]:
        """One per vehicle: the configured ones first, then generated up to ``FLEET_SIZE``"""
        configured = self.configured_imeis
        size = self.FLEET_SIZE or len(configured) or int(self.ALLOW_GENERATE_IMEI)
        missing = max(0, size - len(configured))
        unused = (imei for imei in map(generated_imei, count(1)) if imei not in configured)
        return configured + list(islice(unused, missing))

    @property
    def fault_rates(self) -> FaultRates:
        return FaultRates(
            loss=self.FAULT_LOSS,
            duplicate=self.FAULT_DUPLICATE,
            late=self.FAULT_LATE,
            sensor=self.FAULT_SENSOR,
        )


def _is_imei(value: str) -> bool:
    return len(value) == 15 and value.isascii() and value.isdigit()
