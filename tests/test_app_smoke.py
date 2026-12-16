"""Click through the Streamlit app offline, end to end, with AppTest."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("SCOUT_PROVIDER_OVERRIDE", "mock")
    monkeypatch.setenv("SCOUT_OFFLINE", "1")
    monkeypatch.setenv("SCOUT_RUNS_DIR", str(tmp_path / "runs"))


def button(at, label):
    return next(b for b in at.button if b.label.startswith(label))


def test_app_loads_without_keys():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("What are you selling" in t.value for t in at.title)


def test_full_offline_flow():
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["offline"] = True
    at.run()
    button(at, "Load example").click().run()
    assert at.text_area[0].value.strip()
    button(at, "Analyse my product").click().run()
    assert not at.exception, at.exception
    assert any("Checkpoint A" in t.value for t in at.title)
    seg_boxes = [c for c in at.checkbox if c.label == "Search this segment"]
    seg_boxes[0].check().run()
    button(at, "Search for prospects").click().run()  # -> searching step
    at.run()  # searching step runs the pipeline and reruns into checkpoint B
    assert not at.exception, at.exception
    assert any("Checkpoint B" in t.value for t in at.title)


def test_flow_reaches_briefs():
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["offline"] = True
    at.run()
    button(at, "Load example").click().run()
    button(at, "Analyse my product").click().run()
    [c for c in at.checkbox if c.label == "Search this segment"][0].check().run()
    button(at, "Search for prospects").click().run()
    at.run()
    run = at.session_state["run"]
    kept = [c for c in run.candidates if c.status == "kept"]
    assert kept, "offline run should keep at least one candidate"
    run.submit_checkpoint_b({kept[0].id: {"approve": True}})
    at.session_state["step"] = 5
    at.run()
    assert not at.exception, at.exception
    assert any("Checkpoint C" in t.value for t in at.title)
