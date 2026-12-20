"""QVAC VisionPsy2 850M client supporting local Transformers, OpenAI-compatible (vLLM/llama.cpp), and CI test mode."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Protocol

import httpx


class VLMClient(Protocol):
    backend_name: str
    model_id: str

    def query(self, image_path: str | Path, prompt: str) -> str:
        ...


def build_visionpsy_messages(image_path: str | Path, prompt: str) -> list[dict[str, Any]]:
    """Build QVAC VisionPsy2 chat messages with image strictly BEFORE text."""
    return [
        {
            "role": "user",
            "content": [
                {"type": "image", "url": str(image_path)},
                {"type": "text", "text": prompt},
            ],
        }
    ]


class TransformersVisionPsyClient:
    """Runs qvac/VisionPsy2-850M locally via Hugging Face Transformers."""

    def __init__(
        self,
        model_id: str = "qvac/VisionPsy2-850M",
        device: str = "cpu",
        max_new_tokens: int = 260,
    ) -> None:
        self.backend_name = "transformers-local"
        self.model_id = model_id
        self.device = device
        self.max_new_tokens = max_new_tokens
        self._processor: Any = None
        self._model: Any = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        dtype = torch.bfloat16
        self._processor = AutoProcessor.from_pretrained(self.model_id)
        self._model = AutoModelForImageTextToText.from_pretrained(
            self.model_id,
            dtype=dtype,
            device_map=self.device,
        )
        self._model.eval()

    def query(self, image_path: str | Path, prompt: str) -> str:
        import torch

        self._ensure_loaded()
        messages = build_visionpsy_messages(image_path, prompt)
        inputs = self._processor.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
            enable_thinking=False,
        )
        if self.device != "cpu":
            inputs = inputs.to(self._model.device)
        with torch.inference_mode():
            out = self._model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                do_sample=False,
            )
        gen_tokens = out[0, inputs["input_ids"].shape[1]:]
        return self._processor.decode(gen_tokens, skip_special_tokens=True).strip()


class OpenAICompatibleVisionPsyClient:
    """Connects to a local llama.cpp llama-server or vLLM server serving VisionPsy2-850M."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8080/v1",
        model_id: str = "qvac/VisionPsy2-850M",
        api_key: str = "local",
        max_tokens: int = 260,
        timeout: float = 120.0,
    ) -> None:
        self.backend_name = "openai-compatible-local"
        self.base_url = base_url.rstrip("/")
        self.model_id = model_id
        self.api_key = api_key
        self.max_tokens = max_tokens
        self.timeout = timeout

    def query(self, image_path: str | Path, prompt: str) -> str:
        raw = Path(image_path).read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        payload = {
            "model": self.model_id,
            "temperature": 0.0,
            "max_tokens": self.max_tokens,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "chat_template_kwargs": {"enable_thinking": False},
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"].strip()


class ScriptedTestVLMClient:
    """Deterministic stub client used strictly in unit tests without model weights."""

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.backend_name = "scripted-unit-test"
        self.model_id = "qvac/VisionPsy2-850M (unit-test-stub)"
        self._responses = list(responses)
        self._idx = 0

    def query(self, image_path: str | Path, prompt: str) -> str:
        if self._idx >= len(self._responses):
            return json.dumps({"status": "STOP_MISSING", "target_id": None, "matched_ids": [], "reason": "No scripted response left"})
        item = self._responses[self._idx]
        self._idx += 1
        return json.dumps(item)
