import pytest

from app.diff_analysis import diff_from_texts, find_replacements, merged_preview, three_way, touched_symbols
from app.url_parser import InvalidPrUrl, parse_pr_url


def test_parse_project_url_with_context_path():
    r = parse_pr_url("https://git.bank.com/bitbucket/projects/PAY/repos/pay-svc/pull-requests/123/overview")
    assert (r.base_url, r.project_key, r.repo_slug, r.pr_id) == ("https://git.bank.com/bitbucket", "PAY", "pay-svc", 123)


def test_parse_personal_repo_and_rest_url():
    r = parse_pr_url("https://git.bank.com/users/jdoe/repos/tools/pull-requests/7/diff#src/a.py")
    assert r.project_key == "~JDOE"
    r2 = parse_pr_url("https://git.bank.com/rest/api/1.0/projects/PAY/repos/x/pull-requests/9")
    assert (r2.base_url, r2.pr_id) == ("https://git.bank.com", 9)


def test_parse_rejects_cloud_url():
    with pytest.raises(InvalidPrUrl):
        parse_pr_url("https://bitbucket.org/team/repo/pull-requests/1")


def test_replacements_and_symbols():
    old = "def a():\n    return 1\n\ndef gone():\n    pass\n"
    new = "def a():\n    return 2\n\ndef fresh():\n    pass\n"
    hunks = diff_from_texts(old, new, 1)
    reps = find_replacements(hunks)
    assert any(r["old_lines"] == ["    return 1"] and r["new_lines"] == ["    return 2"] for r in reps)
    syms = touched_symbols(hunks)
    assert "fresh" in syms["added"] and "gone" in syms["removed"]


def test_three_way_conflict_and_clean_merge():
    base = "a\nretries = 3\nb\nc\nd\ntimeout = 1\n"
    target = "a\nretries = 5\nb\nc\nd\ntimeout = 1\n"
    pr = "a\nretries = 4\nb\nc\nd\ntimeout = 2\n"
    res = three_way(base, target, pr)
    assert len(res["conflicts"]) == 1
    c = res["conflicts"][0]
    assert c["base"] == ["retries = 3"] and c["target"] == ["retries = 5"] and c["pr"] == ["retries = 4"]
    assert res["clean_pr_changes"] == 1
    merged = merged_preview(base, target, pr)
    assert "<<<<<<< target branch" in merged and "timeout = 2" in merged


def test_three_way_no_conflict_when_same_change():
    base = "x = 1\n"
    assert three_way(base, "x = 2\n", "x = 2\n")["conflicts"] == []
