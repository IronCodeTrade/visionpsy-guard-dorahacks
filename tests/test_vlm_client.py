from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from visionpsy_guard.vlm_client import (
    OpenAICompatibleVisionPsyClient,
    ScriptedTestVLMClient,
    TransformersVisionPsyClient,
    build_visionpsy_messages,
)


def test_image_comes_strictly_before_text() -> None:
    msgs = build_visionpsy_messages("/tmp/screen.png", "Read the screen.")
    assert len(msgs) == 1
    content = msgs[0]["content"]
    assert content[0]["type"] == "image"
    assert content[1]["type"] == "text"
    assert content[0]["url"] == "/tmp/screen.png"


def test_clients_default_to_visionpsy2_850m() -> None:
    t_client = TransformersVisionPsyClient()
    o_client = OpenAICompatibleVisionPsyClient()
    assert t_client.model_id == "qvac/VisionPsy2-850M"
    assert o_client.model_id == "qvac/VisionPsy2-850M"


def test_scripted_client_returns_json() -> None:
    client = ScriptedTestVLMClient([{"boxes": {"1": "Approve Reimbursement"}, "warnings": []}])
    out = client.query("/tmp/fake.png", "prompt")
    assert "Approve Reimbursement" in out
