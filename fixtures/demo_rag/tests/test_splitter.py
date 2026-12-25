from app.ingest.splitter import split_text


def test_split_text_covers_everything():
    chunks = split_text("a" * 100, size=30, overlap=10)
    assert chunks[0] == "a" * 30
    assert len(chunks) == 5
