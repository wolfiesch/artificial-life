from __future__ import annotations

import json

from alien_garden.cli import main


def test_cli_defaults_to_project_info(capsys) -> None:
    assert main([]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["project"] == "Alien Garden"
    assert "validated .agtraj recording" in payload["implemented"]
