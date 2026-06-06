from __future__ import annotations

from pathlib import Path

import pytest
import tomllib
from typer.testing import CliRunner

import daisy_sdk.cli as cli


def test_cli_help() -> None:
    runner = CliRunner()
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    assert "run" in result.output
    assert "projects" in result.output


def test_projects_add_help() -> None:
    runner = CliRunner()
    result = runner.invoke(cli.app, ["projects", "add", "--help"])
    assert result.exit_code == 0
    assert "dbt project entry" in result.output
    assert "dbt_project.yml" in result.output


@pytest.fixture
def cli_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(cli.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(cli, "DEFAULT_PROJECT_CONFIG_PATH", home / ".daisy" / "projects.toml")
    return home


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _read_projects(path: Path) -> dict[str, object]:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def test_projects_add_happy_path_with_numeric_target(cli_home: Path) -> None:
    runner = CliRunner()
    project_path = cli_home / "workspace" / "analytics"
    project_path.mkdir(parents=True)
    _write_text(
        project_path / "dbt_project.yml",
        "name: acme_analytics\nprofile: acme\n",
    )
    _write_text(
        project_path / "profiles.yml",
        "acme:\n  outputs:\n    dev: {}\n    prod: {}\n",
    )
    bi_path = cli_home / "workspace" / "bi"
    bi_path.mkdir(parents=True)

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{project_path}\n1\ny\n{bi_path}\nn\ny\n",
    )

    assert result.exit_code == 0
    assert "Found dbt project: acme_analytics" in result.output
    assert "1. dev" in result.output
    data = _read_projects(cli.DEFAULT_PROJECT_CONFIG_PATH)
    assert data["acme_analytics"] == {
        "project_path": str(project_path),
        "project_type": "dbt",
        "profile_target": "dev",
        "bi_paths": [str(bi_path)],
    }


def test_projects_add_accepts_target_name(cli_home: Path) -> None:
    runner = CliRunner()
    project_path = cli_home / "workspace" / "analytics"
    project_path.mkdir(parents=True)
    _write_text(
        project_path / "dbt_project.yml",
        "name: acme_analytics\nprofile: acme\n",
    )
    _write_text(
        project_path / "profiles.yml",
        "acme:\n  outputs:\n    dev: {}\n    prod: {}\n",
    )

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{project_path}\nprod\nn\ny\n",
    )

    assert result.exit_code == 0
    data = _read_projects(cli.DEFAULT_PROJECT_CONFIG_PATH)
    assert data["acme_analytics"]["profile_target"] == "prod"


def test_projects_add_prefers_local_profiles_over_home(cli_home: Path) -> None:
    runner = CliRunner()
    project_path = cli_home / "workspace" / "analytics"
    project_path.mkdir(parents=True)
    _write_text(
        project_path / "dbt_project.yml",
        "name: acme_analytics\nprofile: acme\n",
    )
    _write_text(
        project_path / "profiles.yml",
        "acme:\n  outputs:\n    local: {}\n",
    )
    _write_text(
        cli_home / ".dbt" / "profiles.yml",
        "acme:\n  outputs:\n    shared: {}\n",
    )

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{project_path}\n1\nn\ny\n",
    )

    assert result.exit_code == 0
    assert "1. local" in result.output
    assert "shared" not in result.output
    data = _read_projects(cli.DEFAULT_PROJECT_CONFIG_PATH)
    assert data["acme_analytics"]["profile_target"] == "local"


def test_projects_add_reprompts_for_invalid_project_path(cli_home: Path) -> None:
    runner = CliRunner()
    project_path = cli_home / "workspace" / "analytics"
    project_path.mkdir(parents=True)
    _write_text(
        project_path / "dbt_project.yml",
        "name: acme_analytics\nprofile: acme\n",
    )
    _write_text(
        project_path / "profiles.yml",
        "acme:\n  outputs:\n    dev: {}\n",
    )

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"relative/path\n{project_path}\n1\nn\ny\n",
    )

    assert result.exit_code == 0
    assert "Path must be absolute." in result.output
    data = _read_projects(cli.DEFAULT_PROJECT_CONFIG_PATH)
    assert "acme_analytics" in data


def test_projects_add_reprompts_for_missing_dbt_project(cli_home: Path) -> None:
    runner = CliRunner()
    bad_path = cli_home / "workspace" / "bad"
    bad_path.mkdir(parents=True)
    good_path = cli_home / "workspace" / "analytics"
    good_path.mkdir(parents=True)
    _write_text(
        good_path / "dbt_project.yml",
        "name: acme_analytics\nprofile: acme\n",
    )
    _write_text(
        good_path / "profiles.yml",
        "acme:\n  outputs:\n    dev: {}\n",
    )

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{bad_path}\n{good_path}\n1\nn\ny\n",
    )

    assert result.exit_code == 0
    assert f"Could not find {bad_path / 'dbt_project.yml'}" in result.output


def test_projects_add_reprompts_for_invalid_dbt_name(cli_home: Path) -> None:
    runner = CliRunner()
    bad_path = cli_home / "workspace" / "bad"
    bad_path.mkdir(parents=True)
    _write_text(bad_path / "dbt_project.yml", "profile: acme\n")
    good_path = cli_home / "workspace" / "analytics"
    good_path.mkdir(parents=True)
    _write_text(good_path / "dbt_project.yml", "name: good\nprofile: acme\n")
    _write_text(good_path / "profiles.yml", "acme:\n  outputs:\n    dev: {}\n")

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{bad_path}\n{good_path}\n1\nn\ny\n",
    )

    assert result.exit_code == 0
    assert "does not contain a valid `name`" in result.output


def test_projects_add_reprompts_for_invalid_profile_field(cli_home: Path) -> None:
    runner = CliRunner()
    bad_path = cli_home / "workspace" / "bad"
    bad_path.mkdir(parents=True)
    _write_text(bad_path / "dbt_project.yml", "name: bad\n")
    good_path = cli_home / "workspace" / "analytics"
    good_path.mkdir(parents=True)
    _write_text(good_path / "dbt_project.yml", "name: good\nprofile: acme\n")
    _write_text(good_path / "profiles.yml", "acme:\n  outputs:\n    dev: {}\n")

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{bad_path}\n{good_path}\n1\nn\ny\n",
    )

    assert result.exit_code == 0
    assert "does not contain a valid `profile`" in result.output


def test_projects_add_reprompts_when_profile_missing_everywhere(cli_home: Path) -> None:
    runner = CliRunner()
    bad_path = cli_home / "workspace" / "bad"
    bad_path.mkdir(parents=True)
    _write_text(bad_path / "dbt_project.yml", "name: bad\nprofile: acme\n")
    _write_text(cli_home / ".dbt" / "profiles.yml", "other:\n  outputs:\n    dev: {}\n")
    good_path = cli_home / "workspace" / "good"
    good_path.mkdir(parents=True)
    _write_text(good_path / "dbt_project.yml", "name: good\nprofile: acme\n")
    _write_text(good_path / "profiles.yml", "acme:\n  outputs:\n    prod: {}\n")

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{bad_path}\n{good_path}\n1\nn\ny\n",
    )

    assert result.exit_code == 0
    assert "Could not find profile `acme` in:" in result.output


def test_projects_add_reprompts_for_invalid_bi_path(cli_home: Path) -> None:
    runner = CliRunner()
    project_path = cli_home / "workspace" / "analytics"
    project_path.mkdir(parents=True)
    _write_text(project_path / "dbt_project.yml", "name: acme\nprofile: acme\n")
    _write_text(project_path / "profiles.yml", "acme:\n  outputs:\n    dev: {}\n")
    bi_path = cli_home / "workspace" / "bi"
    bi_path.mkdir(parents=True)

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{project_path}\n1\ny\nrelative/path\n{bi_path}\nn\ny\n",
    )

    assert result.exit_code == 0
    assert "Path must be absolute." in result.output
    data = _read_projects(cli.DEFAULT_PROJECT_CONFIG_PATH)
    assert data["acme"]["bi_paths"] == [str(bi_path)]


def test_projects_add_declining_confirmation_does_not_write(cli_home: Path) -> None:
    runner = CliRunner()
    project_path = cli_home / "workspace" / "analytics"
    project_path.mkdir(parents=True)
    _write_text(project_path / "dbt_project.yml", "name: acme\nprofile: acme\n")
    _write_text(project_path / "profiles.yml", "acme:\n  outputs:\n    dev: {}\n")

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{project_path}\n1\nn\nn\n",
    )

    assert result.exit_code == 0
    assert "Aborted. No changes written." in result.output
    assert not cli.DEFAULT_PROJECT_CONFIG_PATH.exists()


def test_projects_add_overwrite_existing_project(cli_home: Path) -> None:
    runner = CliRunner()
    project_path = cli_home / "workspace" / "analytics"
    project_path.mkdir(parents=True)
    _write_text(project_path / "dbt_project.yml", "name: acme\nprofile: acme\n")
    _write_text(project_path / "profiles.yml", "acme:\n  outputs:\n    dev: {}\n    prod: {}\n")
    cli.write_toml(
        cli.DEFAULT_PROJECT_CONFIG_PATH,
        {
            "acme": {
                "project_path": str(project_path),
                "project_type": "dbt",
                "profile_target": "dev",
            }
        },
    )

    result = runner.invoke(
        cli.app,
        ["projects", "add"],
        input=f"{project_path}\n2\nn\ny\ny\n",
    )

    assert result.exit_code == 0
    assert "already exists" in result.output
    data = _read_projects(cli.DEFAULT_PROJECT_CONFIG_PATH)
    assert data["acme"]["profile_target"] == "prod"
