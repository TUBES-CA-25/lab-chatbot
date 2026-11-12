"""
Komponen RAG (Retrieval-Augmented Generation) untuk mode hybrid.
Lihat docs/plan-hybrid-rag.md.

- text.py     : normalisasi & stemming ringan bahasa Indonesia
- chunks.py   : memecah knowledge base menjadi potongan teks yang bisa dicari
- bm25.py     : retriever BM25 (leksikal, tanpa dependency)
"""
