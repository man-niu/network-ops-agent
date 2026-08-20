from app.knowledge_base_loader import build_document_id, chunk_text


def test_chunking_keeps_command_lines_and_has_stable_ids():
    text = "display vlan\n" * 40
    chunks = chunk_text(text, chunk_size=80, overlap=10)
    assert chunks
    assert all("display vlan" in chunk for chunk in chunks)
    first = build_document_id("huawei/vrp.md", 0, "abc123")
    assert first == build_document_id("huawei/vrp.md", 0, "abc123")


def test_overlap_cannot_be_larger_than_chunk_size():
    try:
        chunk_text("a\nb", chunk_size=10, overlap=10)
    except ValueError as exc:
        assert "overlap" in str(exc)
    else:
        raise AssertionError("invalid overlap was accepted")
