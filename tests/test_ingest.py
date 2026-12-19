"""Local inbox filtering and publication, without a training run."""
import json

import pytest

from nanopipe.core import UsageError
from nanopipe.ingest import generations, ingest, rows


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    folder = tmp_path / "feedback"
    folder.mkdir()
    return folder


def add(folder, *records):
    with (folder / "feedback.jsonl").open("a") as out:
        for record in records:
            out.write(json.dumps(record) + "\n")


def test_generation_and_provenance(inbox):
    first = dict(license="MIT", prompt="Local greeting", answer="Hello", label_source="human")
    preference = dict(licence="Apache-2.0", prompt="Local colour", chosen="red", rejected="pink",
                      source="feedback")
    recent = dict(licence="MIT", split="heldout", messages=[
        dict(role="user", content="Local number"), dict(role="assistant", content="4")])
    add(inbox, first, preference, recent)
    result = ingest("tiny", inbox)
    assert result == dict(generation=1, accepted=3, heldout=1, reasons={}, rejected=0)
    a, b, c = rows("tiny", 1)
    assert a["provenance"]["line"] == 1 and a["label_source"] == "human"
    assert b["chosen"] == b["messages"][1]["content"] == "red"
    assert b["rejected"] == "pink" and b["provenance"]["source"] == "feedback"
    assert c["split"] == "heldout" and c["messages"] == recent["messages"]
    assert ingest("tiny", inbox)["generation"] is None
    add(inbox, dict(first, prompt="LOCAL GREETING!", answer="Changed"),
        dict(first, prompt="Local number"), dict(first, prompt="Added"))
    assert ingest("tiny", inbox)["reasons"] == {"duplicate": 2}
    assert generations("tiny") == [1, 2]
    assert rows("tiny", 1) == [a, b, c]
    assert [r["prompt"] for r in rows("tiny", 2)] == ["Added"]
    add(inbox, dict(first, prompt="Local greeting", answer="Third"))
    assert ingest("tiny", inbox)["generation"] is None


def test_filters(inbox):
    base = dict(prompt="My example", answer="yes", licence="MIT")
    add(inbox, dict(base, licence="unknown"), dict(base, answer="contact@example.invalid"),
        dict(base, prompt="Which shell command prints the working directory?"),
        dict(base, prompt="Write a bash script that prints the last line of events.txt."),
        dict(base, prompt="A square has how many sides?"),
        dict(base, answer="+1 (202) 555-0173"), {}, None)
    result = ingest("tiny", inbox)
    assert result["reasons"] == {"invalid": 1, "pii": 2, "licence": 2, "eval": 3}
    assert generations("tiny") == []
    assert ingest("tiny", inbox) == result
    log, = (inbox.parent / "ingest/tiny").glob("rejections*.json")
    assert len(json.loads(log.read_text())) == 8
    assert "contact" not in log.read_text()


def test_integrity(inbox):
    add(inbox, dict(prompt="A", answer="B", licence="MIT"))
    ingest("tiny", inbox)
    (inbox.parent / "ingest/tiny/00000001/rows.jsonl").write_text("changed")
    with pytest.raises(UsageError, match="invalid ingest shard"):
        ingest("tiny", inbox)
