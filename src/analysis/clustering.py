from __future__ import annotations

from src.analysis.embeddings import Embedder


def project_2d(texts: list[str], method: str = "tsne") -> list[tuple[float, float]]:
    if not texts:
        return []
    vectors = Embedder().encode(texts)
    if len(vectors) == 1:
        return [(0.0, 0.0)]
    try:
        if method == "tsne" and len(vectors) >= 3:
            from sklearn.manifold import TSNE

            perplexity = max(1, min(30, len(vectors) - 1))
            coords = TSNE(
                n_components=2,
                init="random",
                learning_rate="auto",
                perplexity=perplexity,
                random_state=42,
            ).fit_transform(vectors)
        else:
            from sklearn.decomposition import PCA

            coords = PCA(n_components=2, random_state=42).fit_transform(vectors)
        return [(float(x), float(y)) for x, y in coords]
    except Exception:
        return [(float(i), 0.0) for i, _ in enumerate(vectors)]
