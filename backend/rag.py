import io
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from typing import List, Dict, Any

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "did", "do", "does", "doing", "done", "for", "from", "had", "has",
    "have", "having", "he", "her", "here", "hers", "him", "his", "how", "i",
    "if", "in", "into", "is", "it", "its", "just", "me", "more", "most", "my",
    "no", "not", "of", "on", "or", "our", "out", "over", "she", "should", "so",
    "some", "such", "than", "that", "the", "their", "them", "then", "there",
    "these", "they", "this", "those", "to", "too", "under", "up", "very", "was",
    "we", "were", "what", "when", "where", "which", "who", "whom", "why", "will",
    "with", "would", "you", "your", "about", "above", "after", "all", "also",
    "any", "because", "before", "between", "both", "but", "each", "few", "give",
    "tell", "explain", "describe", "summarize", "summary", "document", "file",
    "pdf", "text", "page", "please", "using", "based", "read", "show", "every",
    "detail", "details", "entire", "full", "everything", "overview", "tabular",
    "table", "format", "list", "extract", "content", "contents", "organize",
    "organized", "code", "script", "program",
}

WHOLE_DOC_PATTERNS = (
    "read this",
    "read the file",
    "read the code",
    "explain this",
    "explain the code",
    "review this",
    "review the code",
    "what does this",
    "every detail",
    "all detail",
    "entire ",
    "full ",
    "everything",
    "summarize",
    "summary",
    "overview",
    "tabular",
    "in a table",
    "as a table",
)


def _clean_extracted_text(text: str, preserve_indentation: bool = False) -> str:
    """Normalize extracted text; preserve indentation for source code files."""
    text = re.sub(r"\r\n?", "\n", text)
    if not preserve_indentation:
        # Rejoin words broken across PDF line wraps (e.g., "compu-\nting" -> "computing")
        text = re.sub(r"([A-Za-z])-\n([A-Za-z])", r"\1\2", text)
        # Collapse excessive horizontal spaces while preserving paragraph breaks
        text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_docx(raw_bytes: bytes, filename: str) -> str:
    """Extract plain text from a .docx archive without external dependencies."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise ValueError(f"Invalid DOCX file '{filename}'.")
            xml_bytes = zf.read("word/document.xml")
    except zipfile.BadZipFile:
        raise ValueError(f"Could not open '{filename}' as a valid DOCX file.")

    root = ET.fromstring(xml_bytes)
    paragraphs: List[str] = []
    for p in root.iter():
        if p.tag.endswith("}p"):
            texts = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
            line = "".join(texts).strip()
            if line:
                paragraphs.append(line)

    result = _clean_extracted_text("\n\n".join(paragraphs))
    if not result:
        raise ValueError(f"No extractable text found in DOCX '{filename}'.")
    return result


def extract_text(filename: str, raw_bytes: bytes) -> str:
    """Extract plain text from uploaded text/code files, DOCX, or PDFs."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError(
                "PDF support requires 'pypdf'. Install it with: pip install pypdf"
            )
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
        except Exception as e:
            raise ValueError(f"Failed to read PDF '{filename}': {e}")

        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            text = ""
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            if not text.strip():
                try:
                    text = page.extract_text(extraction_mode="layout") or ""
                except Exception:
                    text = ""
            cleaned = _clean_extracted_text(text)
            if cleaned:
                pages.append(f"[Page {idx}]\n{cleaned}")
        if not pages:
            raise ValueError(
                f"No extractable text found in PDF '{filename}'. "
                "If this is a scanned image PDF, OCR is required first."
            )
        return "\n\n".join(pages)

    if lower.endswith(".docx"):
        return _extract_docx(raw_bytes, filename)

    # Handle UTF-16 BOM text/code files (common on Windows) before binary null-byte check
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            text = raw_bytes.decode("utf-16")
            cleaned = _clean_extracted_text(text, preserve_indentation=True)
            if cleaned:
                return cleaned
            raise ValueError(f"File '{filename}' is empty.")
        except UnicodeDecodeError:
            pass

    # Guard against accidental binary uploads
    sample = raw_bytes[:4096]
    if b"\x00" in sample:
        raise ValueError(f"'{filename}' appears to be a binary file and cannot be indexed as text.")

    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            # Check for high ratio of non-printable control chars (excluding whitespace)
            non_printable = sum(1 for ch in text[:2000] if ord(ch) < 32 and ch not in "\n\r\t")
            if len(text[:2000]) > 0 and (non_printable / len(text[:2000])) > 0.1:
                raise ValueError(f"'{filename}' contains unreadable binary content.")
            cleaned = _clean_extracted_text(text, preserve_indentation=True)
            if cleaned:
                return cleaned
            raise ValueError(f"File '{filename}' is empty.")
        except UnicodeDecodeError:
            continue

    raise ValueError(f"Could not decode '{filename}' as text.")


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> List[str]:
    """Split text into overlapping chunks, preferring paragraph/line boundaries."""
    cleaned = _clean_extracted_text(text, preserve_indentation=True)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    length = len(cleaned)

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            for sep in ("\n\n", "\n", ". ", " "):
                pos = cleaned.rfind(sep, start + chunk_size // 2, end)
                if pos != -1:
                    end = pos + len(sep)
                    break

        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= length:
            break
        start = max(start + 1, end - overlap)

    return chunks


def _stem_token(token: str) -> str:
    """Lightweight suffix stripping for better keyword recall."""
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokenize(text: str, drop_stopwords: bool = True) -> List[str]:
    """Tokenize text into normalized, stemmed alphanumeric terms."""
    raw = re.findall(r"[a-z0-9_]+", text.lower())
    tokens: List[str] = []
    for t in raw:
        if len(t) <= 1:
            continue
        if drop_stopwords and t in STOPWORDS:
            continue
        tokens.append(_stem_token(t))
    return tokens


def _is_whole_document_query(query: str) -> bool:
    """Detect prompts asking to read, summarize, or tabulate the entire document."""
    q_lower = query.lower()
    if any(pat in q_lower for pat in WHOLE_DOC_PATTERNS):
        return True
    return len(_tokenize(query, drop_stopwords=True)) == 0


def _evenly_sample_chunks(chunks: List[Dict[str, Any]], max_chars: int) -> List[Dict[str, Any]]:
    """
    When a document exceeds max_chars, evenly sample chunks from start to end
    so summaries/overviews cover the entire multi-page document instead of only pages 1-3.
    """
    total_chars = sum(len(c.get("content", "")) for c in chunks)
    if total_chars <= max_chars:
        return [{**c, "score": 1.0} for c in chunks]

    n = len(chunks)
    avg_len = max(1, total_chars // n)
    target_count = max(2, min(n, max_chars // avg_len))

    if target_count >= n:
        indices = list(range(n))
    else:
        step = (n - 1) / (target_count - 1)
        indices = sorted({round(i * step) for i in range(target_count)})

    selected: List[Dict[str, Any]] = []
    used_chars = 0
    for idx in indices:
        c = chunks[idx]
        c_len = len(c.get("content", ""))
        if selected and used_chars + c_len > max_chars:
            continue
        selected.append({**c, "score": 1.0, "sampled": True})
        used_chars += c_len
    return selected


def retrieve_relevant_chunks(
    query: str,
    chunks: List[Dict[str, Any]],
    top_k: int = 6,
    max_whole_doc_chars: int = 10000,
) -> List[Dict[str, Any]]:
    """
    Rank document chunks against a query using BM25 + page-number & exact keyword boost.
    For whole-document prompts on large PDFs, fits all chunks if possible or evenly
    samples across all pages within max_whole_doc_chars.
    """
    if not chunks:
        return []

    if _is_whole_document_query(query):
        return _evenly_sample_chunks(chunks, max_whole_doc_chars)

    query_terms = _tokenize(query, drop_stopwords=True)
    if not query_terms:
        return _evenly_sample_chunks(chunks, max_whole_doc_chars)

    tokenized_docs = [_tokenize(c["content"], drop_stopwords=True) for c in chunks]
    num_docs = len(tokenized_docs)
    avg_dl = sum(len(d) for d in tokenized_docs) / max(1, num_docs)

    doc_freqs: Counter = Counter()
    for doc_tokens in tokenized_docs:
        doc_freqs.update(set(doc_tokens))

    k1 = 1.5
    b = 0.75
    scored: List[Dict[str, Any]] = []
    raw_query_words = [w for w in re.findall(r"[a-z0-9_]+", query.lower()) if len(w) > 2 and w not in STOPWORDS]
    page_refs = re.findall(r"\bpage\s*(\d+)\b", query.lower())

    for chunk, doc_tokens in zip(chunks, tokenized_docs):
        if not doc_tokens:
            continue
        tf = Counter(doc_tokens)
        dl = len(doc_tokens)
        score = 0.0
        for term in query_terms:
            if term not in tf:
                continue
            df = doc_freqs[term]
            idf = math.log((num_docs - df + 0.5) / (df + 0.5) + 1.0)
            freq = tf[term]
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * ((freq * (k1 + 1.0)) / denom)

        lower_content = chunk["content"].lower()
        for w in raw_query_words:
            if w in lower_content:
                score += 0.5

        for p_num in page_refs:
            if f"[page {p_num}]" in lower_content:
                score += 10.0

        scored.append({**chunk, "score": score})

    scored.sort(key=lambda item: item["score"], reverse=True)
    positive = [c for c in scored if c["score"] > 0]
    if positive:
        return positive[:top_k]

    return _evenly_sample_chunks(chunks, max_whole_doc_chars)


def build_rag_context(chunks: List[Dict[str, Any]]) -> str:
    """Format retrieved chunks cleanly by filename without noisy chunk labels."""
    if not chunks:
        return ""
    grouped: Dict[str, List[str]] = {}
    for ch in chunks:
        fname = ch.get("filename", "document")
        grouped.setdefault(fname, []).append(ch["content"])

    lines = ["Document content:"]
    for fname, parts in grouped.items():
        lines.append(f"\n--- {fname} ---\n" + "\n\n".join(parts))
    return "\n".join(lines)


def build_rag_user_message(user_message: str, chunks: List[Dict[str, Any]]) -> str:
    """Attach retrieved document content directly to the user prompt."""
    context_block = build_rag_context(chunks)
    if not context_block:
        return user_message
    return (
        f"{context_block}\n\n"
        f"Instructions: Answer using ONLY the document content above. "
        f"Organize the information cleanly by meaningful topic/section (do NOT group by chunk numbers or file chunks). "
        f"Follow the user's requested format exactly (if a table is requested, output a well-structured Markdown table with clear columns).\n\n"
        f"Request: {user_message}"
    )
