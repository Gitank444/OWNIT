"""Run with: python -m scripts.rebuild_index"""

from app.rag.store import build_index


def main():
    count = build_index()
    print(f"Indexed {count} chunks")


if __name__ == "__main__":
    main()
