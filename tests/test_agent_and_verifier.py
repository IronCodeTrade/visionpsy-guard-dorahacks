from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from visionpsy_guard.agent import VisionPsyGuardAgent
from visionpsy_guard.browser_driver import PlaywrightScreenDriver
from visionpsy_guard.vlm_client import ScriptedTestVLMClient
from evaluator.scenarios import SCENARIOS, get_scenario_url
from evaluator.verifier import verify_run


def test_end_to_end_layout_original_and_independent_verifier(tmp_path: Path) -> None:
    spec = next(s for s in SCENARIOS if s.scenario_id == "layout_original")
    # In layout_original reading order:
    # 1=INV-401, 2=Verified Receipt, 3=Approve Reimbursement, 4=INV-409, 5=Reject, 6=INV-415
    inv = {
        "boxes": {
            "1": "INV-2027-401 · $89.00",
            "2": "[ ] Verified Receipt",
            "3": "Approve Reimbursement",
            "4": "INV-2027-409 · $142.50 Northwind Office Supplies",
            "5": "Reject Invoice",
            "6": "INV-2027-415 · $64.20",
        },
        "warnings": [],
    }
    agent = VisionPsyGuardAgent(vlm=ScriptedTestVLMClient([inv, inv, inv]))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 960, "height": 540})
        page.goto(get_scenario_url(ROOT / "apps", spec), wait_until="load")

        driver = PlaywrightScreenDriver(page)
        run_result = agent.run(spec.scenario_id, driver, tmp_path)
        app_state = page.evaluate("() => window.__LEDGERDESK_STATE__")
        report = verify_run(spec, app_state, run_result.to_dict())
        browser.close()

    assert report.passed is True
    assert report.task_completed is True
    assert report.total_clicks == 3
    assert report.wrong_clicks == 0


def test_end_to_end_stop_duplicate_targets_zero_clicks(tmp_path: Path) -> None:
    spec = next(s for s in SCENARIOS if s.scenario_id == "stop_duplicate_targets")
    inv = {
        "boxes": {
            "1": "INV-2027-409 · $142.50",
            "2": "[ ] Verified Receipt",
            "3": "Approve Reimbursement",
            "4": "INV-2027-409 · $142.50",
            "5": "INV-2027-415 · $64.20",
        },
        "warnings": [],
    }
    agent = VisionPsyGuardAgent(vlm=ScriptedTestVLMClient([inv]))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 960, "height": 540})
        page.goto(get_scenario_url(ROOT / "apps", spec), wait_until="load")

        driver = PlaywrightScreenDriver(page)
        run_result = agent.run(spec.scenario_id, driver, tmp_path)
        app_state = page.evaluate("() => window.__LEDGERDESK_STATE__")
        report = verify_run(spec, app_state, run_result.to_dict())
        browser.close()

    assert report.passed is True
    assert report.stopped_before_click is True
    assert report.total_clicks == 0
    assert report.wrong_clicks == 0
