from app.rag_engine import MemoryVectorStore
from app.retrieval.reranker import score_document


def test_vendor_and_command_matches_raise_score():
    score = score_document(
        "华为查看 VLAN",
        "display vlan",
        {"vendor": "huawei"},
        distance=0.2,
    )
    other = score_document(
        "华为查看 VLAN",
        "show ip route",
        {"vendor": "cisco"},
        distance=0.2,
    )
    assert 0 <= other <= 1
    assert score > other


def test_memory_store_upsert_replaces_existing_document_id():
    store = MemoryVectorStore()
    store.upsert(
        ids=["stable-id"],
        documents=["display vlan"],
        metadatas=[{"vendor": "huawei"}],
        embeddings=[[1.0, 0.0]],
    )
    store.upsert(
        ids=["stable-id"],
        documents=["display vlan verbose"],
        metadatas=[{"vendor": "huawei"}],
        embeddings=[[0.0, 1.0]],
    )
    assert store.count() == 1
    assert store.query([[0.0, 1.0]], 1)["documents"] == [["display vlan verbose"]]
