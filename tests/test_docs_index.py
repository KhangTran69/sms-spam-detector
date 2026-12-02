from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_docs_index  # noqa: E402


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_transitive_links_are_reachable_and_orphans_are_reported(tmp_path):
    _write(tmp_path / "docs" / "README.md", "[A](a.md)\n")
    _write(tmp_path / "docs" / "a.md", "[B](sub/b.md)\n")
    _write(tmp_path / "docs" / "sub" / "b.md", "# B\n")
    _write(tmp_path / "docs" / "c.md", "# C\n")

    assert [path.name for path in check_docs_index.unreachable_docs(tmp_path)] == ["c.md"]


def test_external_anchor_and_parent_links_are_ignored(tmp_path):
    _write(
        tmp_path / "docs" / "README.md",
        "[X](https://example.test/x.md) [Y](#section) [Z](../outside.md)\n",
    )

    assert check_docs_index.unreachable_docs(tmp_path) == []


def test_broken_links_accept_existing_parent_relative_target(tmp_path):
    _write(tmp_path / "README.md", "# Root\n")
    _write(tmp_path / "docs" / "README.md", "[Root](../README.md)\n")

    assert check_docs_index.broken_index_links(tmp_path) == []


def test_parent_link_does_not_extend_traversal(tmp_path):
    _write(tmp_path / "outside.md", "[C](docs/c.md)\n")
    _write(tmp_path / "docs" / "README.md", "[Outside](../outside.md)\n")
    _write(tmp_path / "docs" / "c.md", "# C\n")

    assert [path.name for path in check_docs_index.unreachable_docs(tmp_path)] == ["c.md"]


def test_cycles_terminate(tmp_path):
    _write(tmp_path / "docs" / "README.md", "[A](a.md)\n")
    _write(tmp_path / "docs" / "a.md", "[B](b.md)\n")
    _write(tmp_path / "docs" / "b.md", "[A](a.md)\n")

    assert check_docs_index.unreachable_docs(tmp_path) == []


def test_superpowers_directory_is_exempt(tmp_path):
    _write(tmp_path / "docs" / "README.md", "# Docs\n")
    _write(tmp_path / "docs" / "superpowers" / "plan.md", "# Plan\n")

    assert check_docs_index.unreachable_docs(tmp_path) == []


def test_broken_index_link_is_reported(tmp_path, capsys):
    _write(tmp_path / "docs" / "README.md", "[Missing](missing.md)\n")

    assert check_docs_index.main(["--root", str(tmp_path)]) == 1
    assert "broken documentation link" in capsys.readouterr().err


def test_missing_index_fails(tmp_path, capsys):
    assert check_docs_index.main(["--root", str(tmp_path)]) == 2
    assert "docs/README.md" in capsys.readouterr().err


def test_current_docs_are_all_reachable():
    assert check_docs_index.unreachable_docs(check_docs_index.ROOT) == []
