import pytest

from app.generate import main
from app.models import TelemetryPacket


def test_it_writes_one_valid_packet_per_line(capsys):
    main(["--vehiculos", "3", "--minutos", "1", "--inicio", "2026-03-01T00:00:00-05:00"])
    out, err = capsys.readouterr()
    packets = [TelemetryPacket.model_validate_json(line) for line in out.splitlines()]

    assert len(packets) == 36
    assert packets[0].timestamp == "2026-03-01T05:00:00.000000Z"
    assert "36 paquetes generados, 36 escritos" in err


@pytest.mark.parametrize(
    "arguments",
    [["--vehiculos", "0"], ["--minutos", "nan"], ["--perdida", "2"], ["--inicio", "2026-01-01"]],
)
def test_bad_arguments_are_explained(arguments, capsys):
    with pytest.raises(SystemExit) as stopped:
        main(arguments)

    assert stopped.value.code == 2
    assert "error:" in capsys.readouterr().err
