"""Tests for tools/build_index.py."""

import build_index


def test_committed_index_is_current():
    built = build_index.build()
    for name, obj in built.items():
        committed = (build_index.INDEX_DIR / name).read_text(encoding="utf-8")
        assert committed == build_index.render(obj), f"index/{name} is stale; run tools/build_index.py"


def test_index_shape():
    built = build_index.build()
    jur = {j["id"]: j for j in built["jurisdictions.json"]["jurisdictions"]}
    assert jur["us/wa/king"]["ancestors"] == ["us/wa", "us", "int"]
    assert "us" in jur["int"]["children"]
    corpora = {c["id"]: c for c in built["catalog.json"]["corpora"]}
    for c in corpora.values():
        assert c["jurisdiction"] in jur
        for d in c["documents"]:
            assert d["path"].startswith(c["path"] + "/")
            assert d["bytes"] and d["bytes"] > 0
