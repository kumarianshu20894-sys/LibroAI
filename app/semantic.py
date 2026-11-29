from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from app.models import Book


def _book_text(book):
    parts = [book.title or "", book.author or "", book.publisher or "", book.description or ""]
    return " ".join(parts)


def semantic_search(query, limit=10):
    """Query se sabse milti-julti books, score (0-100) ke saath."""
    books = Book.query.all()
    if not books or not query.strip():
        return []

    docs = [_book_text(b) for b in books]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform(docs + [query])
    except ValueError:
        # Vocabulary khaali ho (sirf stop words), to koi result nahi
        return []

    scores = linear_kernel(matrix[-1], matrix[:-1]).flatten()
    ranked = sorted(zip(scores, books), key=lambda x: x[0], reverse=True)
    return [(book, round(float(score) * 100)) for score, book in ranked if score > 0][:limit]