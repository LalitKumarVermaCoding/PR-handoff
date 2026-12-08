import asyncio
import json

from app import explainer
from app.analyzer import analyze_pr


def test_llm_output_is_merged_and_failures_fall_back(mock_bitbucket, monkeypatch):
    url = f"{mock_bitbucket}/projects/PAY/repos/payments-service/pull-requests/42"
    monkeypatch.setattr(explainer.settings, "llm_provider", "openai")
    monkeypatch.setattr(explainer.settings, "openai_api_key", "x")
    seen = {}

    async def fake(prompt):
        seen["prompt"] = prompt
        return "```json\n" + json.dumps({
            "overall_intent": "Adds refunds.",
            "files": {"src/payments/service.py": "Adds refund()."},
            "conflicts": {"config/app.yaml": "Keep 60s from main."},
        }) + "\n```"

    monkeypatch.setattr(explainer, "_call_openai", fake)
    r = asyncio.run(analyze_pr(url))
    assert r["explanation"]["overall_intent"] == "Adds refunds."
    assert "CONFLICT 1" in seen["prompt"] and "TARGET BRANCH" in seen["prompt"]
    cfg = next(f for f in r["files"] if f["path"] == "config/app.yaml")
    assert cfg["conflict"]["hint"] == "Keep 60s from main."

    async def boom(prompt):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(explainer, "_call_openai", boom)
    r2 = asyncio.run(analyze_pr(url))
    assert r2["explanation"]["provider"] == "heuristic" and "gateway down" in r2["explanation"]["llm_error"]
