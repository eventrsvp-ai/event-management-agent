from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_FILE = Path(__file__).resolve().parents[1] / "app" / "main.py"


def test_app_starts_and_shows_azerbaijani_title():
    at = AppTest.from_file(str(APP_FILE)).run(timeout=30)
    assert not at.exception
    assert at.title[0].value == "Tədbir İdarəetmə Agenti"
