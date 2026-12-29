"""Exercise the installed kb entry point, including argument parsing."""

import json
import shutil
import subprocess
import sysconfig

import pytest


@pytest.fixture
def kb(tmp_path, monkeypatch):
    executable = shutil.which("kb", path=sysconfig.get_path("scripts"))
    assert executable, "Install the project first: pip install -e '.[dev]'"
    monkeypatch.delenv("KB_ROOT", raising=False)
    monkeypatch.setenv("PYTHONUTF8", "1")

    def run(*args, expected=0):
        result = subprocess.run(
            [executable, *args],
            cwd=tmp_path,
            capture_output=True,
            encoding="utf-8",
            stdin=subprocess.DEVNULL,
            timeout=15,
        )
        assert result.returncode == expected, (result.stdout, result.stderr)
        return result

    return run


@pytest.fixture
def root(kb, tmp_path):
    path = tmp_path / "test library"
    result = kb("init", path, "--template", "3")
    assert "最小" in result.stdout
    assert (path / "kb" / "articles").is_dir()
    return path


def test_index_commands_and_json_search(kb, root):
    kb("--root", root, "build")
    initial = kb("status", "--root", root)
    assert "索引状态" in initial.stdout
    assert json.loads(kb("search", "bluebird", "--json", "--root", root).stdout) == []

    note = root / "kb" / "articles" / "birds.md"
    note.write_text("---\ntitle: Field guide\n---\nA bluebird.\n", encoding="utf-8")
    kb("update", f"--root={root}")
    result = kb("--root", root, "search", "bluebird", "--json")
    (hit,) = json.loads(result.stdout)
    assert hit["title"] == "Field guide"
    assert hit["type"] == "kb"
    assert (root / hit["path"]) == note
    assert "bluebird" in hit["snippet"]


def test_ingest_commit_by_id_and_remove_other_item(kb, root, tmp_path):
    def ingest(*args, expected=0):
        return kb("ingest", *args, "--root", root, expected=expected)

    for name in ("Keep", "Discard"):
        source = tmp_path / f"{name}.md"
        source.write_text(f"Body of {name}", encoding="utf-8")
        assert name in ingest("add-file", source, "--title", name).stdout

    raw = root / "kb" / "raw"
    listing = ingest("list").stdout
    ids = {}
    for path in raw.glob("*/metadata.json"):
        item = json.loads(path.read_text(encoding="utf-8"))
        ids[item["title"]] = item["id"]
        assert item["id"] in listing
    assert set(ids) == {"Keep", "Discard"}

    assert "Keep" in ingest("commit", ids["Keep"]).stdout
    (saved,) = (root / "kb").glob("*/Keep.md")
    assert "Body of Keep" in saved.read_text(encoding="utf-8")
    assert not list((root / "kb").glob("*/Discard.md"))

    assert "Discard" in ingest("remove", ids["Discard"]).stdout
    assert not (raw / ids["Discard"]).exists()
    assert saved.exists()

    error = ingest("remove", "unknown-id", expected=1)
    assert "unknown-id" in error.stderr
