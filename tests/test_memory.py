import json

from mini_agent.memory import SessionStore, safe_session_id


def test_safe_session_id_removes_path_characters():
    assert safe_session_id("../bad session") == "bad-session"


def test_session_save_and_load(tmp_path):
    store = SessionStore(tmp_path / "data")
    session = store.load("exam-demo")
    store.append_message(session, "user", "hello")
    session["tasks"]["task-1"] = {"id": "task-1", "title": "demo"}
    store.save(session)

    loaded = store.load("exam-demo")

    assert loaded["session_id"] == "exam-demo"
    assert loaded["messages"][0]["content"] == "hello"
    assert loaded["tasks"]["task-1"]["title"] == "demo"


def test_corrupted_session_file_falls_back_to_new_session(tmp_path):
    store = SessionStore(tmp_path / "data")
    path = store.path_for("broken")
    path.write_text("{not valid json", encoding="utf-8")

    session = store.load("broken")

    assert session["session_id"] == "broken"
    assert session["messages"] == []
    assert "memory_warning" in session


def test_save_after_corruption_overwrites_with_valid_json(tmp_path):
    store = SessionStore(tmp_path / "data")
    path = store.path_for("broken")
    path.write_text("{not valid json", encoding="utf-8")

    session = store.load("broken")
    store.save(session)

    assert json.loads(path.read_text(encoding="utf-8"))["session_id"] == "broken"

