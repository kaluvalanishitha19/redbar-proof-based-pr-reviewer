import os

from redbar.config import load_dotenv


def test_dotenv_sets_missing_values_and_keeps_existing(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nREDBAR_A="from file"\nREDBAR_B=from file\n')
    monkeypatch.delenv("REDBAR_A", raising=False)
    monkeypatch.setenv("REDBAR_B", "already set")
    load_dotenv(env_file)
    assert os.environ["REDBAR_A"] == "from file"
    assert os.environ["REDBAR_B"] == "already set"
