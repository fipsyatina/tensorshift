import socket
import subprocess
from pathlib import Path

import pytest
from pytest_socket import SocketConnectBlockedError


def test_exit_and_redaction(tmp_path):
    poison = "synthetic-8z557"
    bad = tmp_path / "bad.toml"
    bad.write_text(f'{poison} = "broken')
    for args, code in [
        (["--help"], 0),
        (["--version"], 0),
        (["doctor"], 0),
        (["doctor", "--profile", "config/offline.toml"], 0),
        (["doctor", "--profile", str(bad)], 1),
        ([poison], 2),
    ]:
        result = subprocess.run(["tensorshift", *args], capture_output=True, text=True)
        assert result.returncode == code
        assert poison not in result.stdout + result.stderr
    bad.write_text(Path("config/offline.toml").read_text().replace("false", "true"))
    assert subprocess.call(["tensorshift", "doctor", "--profile", bad]) == 1


def test_offline_socket_guard():
    with pytest.warns(UserWarning), pytest.raises(SocketConnectBlockedError):
        socket.create_connection(("192.0.2.1", 80), timeout=0.1)
