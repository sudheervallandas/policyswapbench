"""Tests for the psb-lint command line (psb.lint.main)."""

from __future__ import annotations

from pathlib import Path

from psb.lint import expand_paths, main

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ROOT / "policies"
MALFORMED = ROOT / "malformed_policies"


def run(capsys, *args):
    code = main([str(a) for a in args])
    return code, capsys.readouterr().out


def test_shipped_policies_are_clean(capsys):
    code, out = run(capsys, POLICIES, "--fail-on-warning")
    assert code == 0
    assert "0 error(s), 0 warning(s)" in out


def test_control_files_are_clean(capsys):
    code, _ = run(capsys, MALFORMED / "t5-control-*.yaml", "--fail-on-warning")
    assert code == 0


def test_core_files_are_errors(capsys):
    files = sorted(MALFORMED.glob("t5-core-*.yaml"))
    assert files
    for f in files:
        code, out = run(capsys, f)
        assert code == 1, f.name
        assert ": error:" in out, f.name


def test_strict_files_warn_then_fail_with_flag(capsys):
    files = sorted(MALFORMED.glob("t5-strict-*.yaml"))
    assert files
    for f in files:
        code, out = run(capsys, f)
        assert code == 0 and ": warning:" in out, f.name
        code, _ = run(capsys, f, "--fail-on-warning")
        assert code == 1, f.name


def test_github_format_adds_annotations(capsys):
    _, out = run(capsys, MALFORMED / "t5-strict-01.yaml", "--format", "github")
    assert out.count("::warning file=") == 1
    _, out = run(capsys, MALFORMED / "t5-core-01.yaml", "--format", "github")
    assert "::error file=" in out


def test_github_annotation_escapes_file_property(capsys, tmp_path):
    f = tmp_path / "a:b,c.yaml"
    f.write_text((MALFORMED / "t5-core-01.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    _, out = run(capsys, f, "--format", "github")
    assert "::error file=" in out
    prop = out.split("::error file=")[1].split("::")[0]
    assert ":" not in prop and "," not in prop


def test_no_match_is_exit_2_unless_allowed(capsys, tmp_path):
    assert run(capsys, tmp_path / "nothing-*.yaml")[0] == 2
    assert run(capsys, tmp_path / "nothing-*.yaml", "--allow-empty")[0] == 0


def test_typo_is_not_hidden_by_a_matching_path(capsys):
    code, _ = run(capsys, POLICIES, POLICIES / "does-not-exist.yaml")
    assert code == 2


def test_directories_skip_hidden_folders(tmp_path):
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "a.yaml").write_text("x: 1\n")
    (tmp_path / "b.yml").write_text("x: 1\n")
    (tmp_path / "C.YAML").write_text("x: 1\n")
    (tmp_path / "c.txt").write_text("x: 1\n")
    files, missing = expand_paths([str(tmp_path)])
    assert [p.name for p in files] == ["C.YAML", "b.yml"]
    assert missing == []


def test_dash_prefixed_name_after_double_dash(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("-x.yaml").write_text((MALFORMED / "t5-core-01.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    code, out = run(capsys, "--", "-x.yaml")
    assert code == 1 and "-x.yaml: error:" in out


def test_not_a_mapping_is_an_error(capsys, tmp_path):
    f = tmp_path / "list.yaml"
    f.write_text("- a\n- b\n")
    code, out = run(capsys, f)
    assert code == 1 and "top-level is not a mapping" in out
