from typer.testing import CliRunner

from browser_manager.cli import app


def _profile(path):
    path.write_text(
        '{"schema":1,"id":"x","tabs":[{"url":"https://example.com"}]}\n',
        encoding="utf-8",
    )


def test_status_reports_not_implemented(tmp_path):
    profile = tmp_path / "profile.json"
    _profile(profile)

    result = CliRunner().invoke(app, ["status", str(profile)])

    assert result.exit_code == 2
    assert "status is not implemented" in result.stderr


def test_export_reports_not_implemented(tmp_path):
    profile = tmp_path / "profile.json"
    _profile(profile)

    result = CliRunner().invoke(app, ["export", str(profile)])

    assert result.exit_code == 2
    assert "export is not implemented" in result.stderr
