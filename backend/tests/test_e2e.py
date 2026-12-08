import asyncio

from app.analyzer import analyze_pr
from app.handoff import render_html, render_markdown


def test_full_analysis_against_mock(mock_bitbucket):
    url = f"{mock_bitbucket}/projects/PAY/repos/payments-service/pull-requests/42/overview"
    r = asyncio.run(analyze_pr(url, use_llm=False))

    files = {f["path"]: f for f in r["files"]}
    assert r["pr"]["merge_base"].startswith("1a2b3c")
    assert files["src/payments/currency.py"]["type"] == "ADD"
    assert files["src/payments/legacy_export.py"]["type"] == "DELETE"
    assert files["docs/getting-started.md"]["type"] == "MOVE"
    assert files["docs/getting-started.md"]["src_path"] == "docs/setup.md"

    svc = files["src/payments/service.py"]
    assert "refund" in svc["symbols"]["added"]
    assert svc["conflict"]["regions"][0]["target"] == ["MAX_RETRIES = 5  # raised after INC-1042"]
    assert svc["conflict"]["regions"][0]["pr"] == ["MAX_RETRIES = 4"]
    cfg = files["config/app.yaml"]["conflict"]["regions"][0]
    assert cfg["target"] == ["  timeout_seconds: 60"] and cfg["pr"] == ["  timeout_seconds: 45"]
    assert "validators.py" in "".join(files) and files["src/payments/validators.py"]["conflict"] is None

    assert r["stats"]["conflicted_files"] == 2
    assert r["merge"]["conflicted"] is True
    assert r["comments"][0]["path"] == "config/app.yaml"
    assert files["src/payments/legacy_export.py"]["source"].startswith("import csv")

    md = render_markdown(r)
    assert "## Conflicts" in md and "def refund" in md and "PR wants to replace it with" in md
    html = render_html(r)
    assert "<h2 id=\"conflicts\">" in html and "&lt;" not in r["pr"]["title"]
