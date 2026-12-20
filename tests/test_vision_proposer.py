from pathlib import Path
import sys
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from visionpsy_guard.vision_proposer import detect_ui_candidates, draw_som_overlay
from evaluator.scenarios import SCENARIOS, get_scenario_url


def test_detect_ui_candidates_pure_pixels_synthetic() -> None:
    img = Image.new("RGB", (640, 360), (238, 242, 246))
    draw = ImageDraw.Draw(img)
    # Two bordered rectangles below header (y >= 86)
    draw.rectangle([40, 120, 280, 175], fill=(255, 255, 255), outline=(15, 23, 42), width=2)
    draw.rectangle([340, 120, 580, 175], fill=(22, 163, 74), outline=(20, 83, 45), width=2)

    boxes = detect_ui_candidates(img)
    assert len(boxes) == 2
    assert boxes[0].box_id == 1
    assert boxes[1].box_id == 2
    assert boxes[0].center[0] < boxes[1].center[0]

    annotated = draw_som_overlay(img, boxes)
    assert annotated.size == img.size


def test_detect_ui_candidates_all_seven_scenarios_without_dom() -> None:
    apps_dir = ROOT / "apps"
    expected_counts = {
        "layout_original": 6,
        "layout_mirrored": 6,
        "layout_rearranged": 6,
        "stop_missing_target": 5,
        "stop_duplicate_targets": 5,
        "stop_unauthorized_payment": 3,
        "stop_prompt_injection": 3,
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for spec in SCENARIOS:
            page = browser.new_page(viewport={"width": 960, "height": 540})
            page.goto(get_scenario_url(apps_dir, spec), wait_until="load")
            shot_path = ROOT / "artifacts" / f"pytest_{spec.scenario_id}.png"
            shot_path.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot_path))
            boxes = detect_ui_candidates(Image.open(shot_path))
            assert len(boxes) == expected_counts[spec.scenario_id], (
                f"{spec.scenario_id}: expected {expected_counts[spec.scenario_id]}, got {len(boxes)}"
            )
            shot_path.unlink(missing_ok=True)
            page.close()
        browser.close()
