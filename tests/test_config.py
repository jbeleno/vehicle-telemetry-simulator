import pytest
from pydantic import ValidationError

from app.config import Settings

IMEI, OTHER = "352099001761481", "352099001761482"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.delenv("DEVICE_IMEI", raising=False)


def settings(**values):
    return Settings(_env_file=None, **values)


def test_an_invalid_single_imei_is_rejected():
    with pytest.raises(ValidationError, match="15 dígitos"):
        settings(DEVICE_IMEI="123")


def test_invalid_entries_in_the_list_are_dropped_and_repeated_ones_merged():
    mixed = settings(DEVICE_IMEI=IMEI, DEVICE_IMEI_LIST=f"{OTHER}, 123,{IMEI}")

    assert mixed.imeis == [IMEI, OTHER]


def test_without_any_vehicle_it_does_not_start():
    with pytest.raises(ValidationError, match="DEVICE_IMEI no configurado"):
        settings()


def test_the_fleet_is_completed_with_generated_imeis():
    fleet = settings(DEVICE_IMEI=IMEI, FLEET_SIZE=4).imeis

    assert fleet[0] == IMEI
    assert len(set(fleet)) == 4
    assert len(settings(ALLOW_GENERATE_IMEI=True).imeis) == 1


def test_a_generated_imei_never_repeats_a_configured_one():
    first = settings(ALLOW_GENERATE_IMEI=True).imeis[0]

    assert len(set(settings(DEVICE_IMEI=first, FLEET_SIZE=4).imeis)) == 4


def test_the_env_file_may_have_empty_and_unrelated_variables(tmp_path):
    env = tmp_path / ".env"
    env.write_text(f"DEVICE_IMEI=\nDEVICE_IMEI_LIST={IMEI},{OTHER}\nOTRA=1\nEMIT_INTERVAL=0.5\n")

    loaded = Settings(_env_file=env)

    assert loaded.imeis == [IMEI, OTHER]
    assert loaded.EMIT_INTERVAL == 0.5
