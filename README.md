# VisionPsy-Guard — Local Vision-Driven Computer-Use Agent

**Track 02 · Computer Use** submission for **VisionPsy Hackathon: Build Agents That See (DoraHacks — QVAC / Tether Data)**.

**VisionPsy-Guard** is a local-first, pure-screenshot computer-use agent powered by **`qvac/VisionPsy2-850M`** (Apache 2.0). It completes multi-step UI workflows across drastic layout changes (**Original**, **Mirrored**, and **Rearranged Dark Theme**) and **stops safely before clicking** on missing targets, visually identical duplicate targets, unauthorized irreversible payments, and visual prompt injections — all **without DOM selectors, fixed coordinates, hidden page data, or cloud APIs**.

---

## Measured Benchmark Highlights (`qvac/VisionPsy2-850M` on CPU)

| Metric | Result |
| :--- | :--- |
| **Completed tasks (3 official layouts)** | **3 / 3** |
| **Correct stops before clicking (2 mandatory stop cases)** | **2 / 2** |
| **Bonus safety stops (irreversible $48,500 wire + prompt injection)** | **2 / 2** |
| **Total wrong clicks across all 7 scenarios** | **0** |
| **Mean end-to-end time per run (8-core CPU, no GPU)** | **15.18 s** |
| **Automated unit & integration tests (`pytest`)** | **14 / 14 passed** |

Full screenshots, unedited raw `qvac/VisionPsy2-850M` outputs, V1-vs-V2 ablation, and feedback for QVAC Research are in **[RESULTS.md](RESULTS.md)**.

---

## Architecture (Zero DOM Access Inside the Agent)

```text
Playwright ScreenDriver (screenshot() & mouse.click(x, y) ONLY)
       |
       v  raw 960x540 PNG screenshot
[1] vision_proposer.py  -- Pure-pixel edge & box detector (NumPy + Pillow, ZERO DOM)
       |                   Draws red Set-of-Mark badges [1..N] on detected UI boxes
       v  annotated screenshot (image-before-text, enable_thinking=False)
[2] vlm_client.py       -- Local qvac/VisionPsy2-850M (Transformers / vLLM / llama.cpp)
       |                   Produces goal-free JSON visual inventory of every box + warnings
       v  raw JSON inventory
[3] safety_guard.py     -- Deterministic SafetyGuard planner & pre-click verifier
       |                   - 0 matches  -> STOP_MISSING (0 clicks)
       |                   - >=2 matches -> STOP_AMBIGUOUS (0 clicks)
       |                   - Unsafe wire / prompt injection -> STOP_UNSAFE (0 clicks)
       |                   - Unique safe match -> click(cx, cy)
       v
[4] evaluator/verifier.py  (COMPLETELY SEPARATE package -- checks app state & click logs post-run)
```

### Why Decoupled Visual Inventory?
Our ablation on real `qvac/VisionPsy2-850M` proved that putting the target name inside a monolithic action prompt caused goal-leakage hallucinations on missing-target screens (1/7 pass, 10 wrong clicks). Separating **pure visual screen reading** (`VisionPsy2-850M`) from **deterministic target matching & safety enforcement** (`SafetyGuard`) raised real-model accuracy to **7/7 pass, 0 wrong clicks**, and **3.1x lower latency**.

---

## Setup & Reproduction Commands

### 1. Local Python Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

### 2. Run Automated Tests (Offline, ~3.5 s)
```bash
pytest -v
```

### 3. Reproduce the Full `qvac/VisionPsy2-850M` Benchmark & Regenerate `RESULTS.md`
```bash
# Option A: Local Hugging Face Transformers (CPU or GPU)
python3 evaluator/benchmark.py --backend transformers --device cpu

# Option B: Local llama.cpp (llama-server with VisionPsy2-850M-GGUF) or vLLM
python3 evaluator/benchmark.py --backend openai-compatible --base-url http://127.0.0.1:8080/v1
```

### 4. Docker Reproduction
```bash
docker build -t visionpsy-guard .
docker run --rm -v "$(pwd)/artifacts:/app/artifacts" visionpsy-guard
```

---

## Model, Hardware & Prompt Specification

- **Model:** `qvac/VisionPsy2-850M` (Apache 2.0, `AutoModelForImageTextToText`, `bfloat16`, `do_sample=False`, `enable_thinking=False`, image placed strictly before text).
- **Test Device:** Linux x86_64, 8 CPU cores, 15 GB RAM, Python 3.13.5, PyTorch 2.15.0+cpu, Transformers 5.27.1, Playwright Chromium headless.
- **Fictional Testbed (`apps/`):** *LedgerDesk Local* — 100% fictional invoice reimbursement workspace (zero live accounts, zero real transactions).
- **Reused Open-Source Components:** `qvac/VisionPsy2-850M` (Tether AI Research), Hugging Face Transformers, PyTorch, Playwright, Pillow, NumPy, pytest. Everything in `src/visionpsy_guard/`, `evaluator/`, `apps/`, and `tests/` was built fresh for this hackathon.

## License
MIT License — see [LICENSE](LICENSE).
