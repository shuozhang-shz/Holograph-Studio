import os

from p1.paths import texbin


def test_texbin_prefers_override_and_falls_back_to_path(tmp_path, monkeypatch):
    override = tmp_path / "override"
    on_path = tmp_path / "on_path"
    name = "xelatex.exe" if os.name == "nt" else "xelatex"
    for directory in (override, on_path):
        directory.mkdir()
        executable = directory / name
        executable.touch()
        executable.chmod(0o755)

    monkeypatch.setenv("FN_TEXBIN", str(override))
    monkeypatch.setenv("PATH", str(on_path))
    assert texbin() == str(override)

    (override / name).unlink()
    assert texbin() == str(on_path)
