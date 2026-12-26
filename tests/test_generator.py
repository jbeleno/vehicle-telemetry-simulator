import random

import pytest

from app.config import Settings
from app.simulator.generator import TelemetryGenerator


def test_values_stay_coherent_over_many_packets():
    random.seed(7)
    generator = TelemetryGenerator()

    for _ in range(500):
        data = generator.generate_telemetry_data()
        if not data.ignition_status:
            assert (data.speed, data.rpm, data.movement_status) == (0, 0, 0)
        else:
            assert data.rpm >= 700


def test_invalid_single_imei_is_rejected():
    with pytest.raises(ValueError, match="15 dígitos"):
        Settings(DEVICE_IMEI="123", _env_file=None)


def test_invalid_entries_in_the_list_are_dropped():
    settings = Settings(
        DEVICE_IMEI=None, DEVICE_IMEI_LIST="352099001761482, 123", _env_file=None
    )

    assert settings.imei_list == ["352099001761482"]


def test_without_any_imei_configuration_fails():
    settings = Settings(DEVICE_IMEI=None, DEVICE_IMEI_LIST=None, _env_file=None)

    with pytest.raises(RuntimeError):
        settings.validate_imei_config()
