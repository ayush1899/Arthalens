"""Optional local Ollama market-brief service."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings


class OllamaService:
    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model

    def health(self) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=8) as client:
                response = client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                models = response.json().get("models", [])
        except Exception as exc:
            return {
                "available": False,
                "model": self.model,
                "provider": "local-ollama",
                "error": str(exc),
            }
        available_names = {str(model.get("name", "")) for model in models}
        model_available = self.model in available_names or self.model.split(":")[0] in {
            name.split(":")[0] for name in available_names
        }
        return {
            "available": True,
            "model_available": model_available,
            "model": self.model,
            "provider": "local-ollama",
            "models": sorted(available_names),
            "base_url": self.base_url,
        }

    def generate_market_brief(self, report: dict[str, Any], learning: dict[str, Any]) -> dict[str, Any]:
        health = self.health()
        if not health["available"] or not health.get("model_available"):
            return {
                "available": False,
                "model": self.model,
                "text": (
                    "Local Ollama model is unavailable. Numeric forecasts and outcome scoring "
                    "remain the source of truth; no AI market claim is generated."
                ),
                "provider": "local-ollama",
            }

        positive = report.get("breadth", {}).get("positive", 0)
        negative = report.get("breadth", {}).get("negative", 0)
        abstained = report.get("breadth", {}).get("abstained_or_flat", 0)
        prompt = (
            "Write a concise educational Indian-market research brief. "
            "Do not recommend buys or sells. "
            f"Report breadth: positive open={positive}, negative open={negative}, abstained_or_flat={abstained}. "
            f"Learning score={learning.get('accuracy_percent')}, scored={learning.get('scored_predictions')}, "
            f"pending={learning.get('pending_predictions')}, status={learning.get('learning_status')}. "
            "Explain that forecasts are uncertain, evidence may be insufficient, and gold/silver are proxies."
        )
        try:
            with httpx.Client(timeout=90) as client:
                response = client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0.2, "num_predict": 220},
                    },
                )
                response.raise_for_status()
                text = str(response.json().get("response", "")).strip()
        except Exception as exc:
            return {
                "available": False,
                "model": self.model,
                "provider": "local-ollama",
                "error": str(exc),
                "text": "Local Ollama brief generation failed; numeric forecast evidence remains unchanged.",
            }
        return {
            "available": True,
            "model": self.model,
            "provider": "local-ollama",
            "text": text,
        }


ollama_service = OllamaService()
