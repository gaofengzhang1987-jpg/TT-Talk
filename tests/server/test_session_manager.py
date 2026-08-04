import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from server.session_manager import (
    create_session, get_session, list_sessions,
    update_session_status, set_session_summary, append_session_log,
)

def test_create_and_get_session():
    sid = create_session("Test Topic", "debate", 3, ["P-AI01", "P-AI02", "P-CN01"])
    rec = get_session(sid)
    assert rec is not None
    assert rec.topic == "Test Topic"
    assert rec.mode_id == "debate"
    assert rec.status == "created"

def test_list_sessions():
    sid1 = create_session("Topic A", "debate", 2, ["P-AI01"])
    sid2 = create_session("Topic B", "brainstorm", 4, ["P-CN01"])
    sessions = list_sessions()
    assert len(sessions) >= 2

def test_update_status():
    sid = create_session("T", "debate", 2, ["P-AI01"])
    update_session_status(sid, "running")
    assert get_session(sid).status == "running"

def test_append_log():
    sid = create_session("T", "debate", 2, ["P-AI01"])
    append_session_log(sid, {"turn": 1, "speaker": "Test"})
    assert get_session(sid).turns_completed == 1

def test_set_summary():
    sid = create_session("T", "debate", 2, ["P-AI01"])
    set_session_summary(sid, {"max_consensus": "yes"})
    assert get_session(sid).summary == {"max_consensus": "yes"}
