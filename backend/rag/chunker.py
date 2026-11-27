# chunker.py
# Job of this file: cut long text into small, meaningful pieces ("chunks")
# that are good for embeddings and search.

# The "natural cut points", from biggest to smallest.
# We try to cut at paragraphs first, then lines, then sentences, then words.
SEPARATORS = ["\n\n", "\n", ". ", " "]
MIN_CHUNK_CHARS = 100   # chunks shorter than this are usually junk (titles, leftovers)


def _split_recursive(text: str, separators: list[str], chunk_size: int) -> list[str]:
    """
    Break text into small pieces, each no longer than chunk_size.
    "Recursive" means this function calls ITSELF with a smaller separator
    when a piece is still too big.
    (The "_" at the start of the name means "helper, used only inside this file".)
    """

    # Case 1: the text already fits. Nothing to cut. Return it as a single piece.
    if len(text) <= chunk_size:
        return [text]

    # Case 2: we've tried every separator and it's still too big
    # (e.g. one giant word or a long URL). Fall back to a hard cut every chunk_size characters.
    if not separators:
        # range(0, len(text), chunk_size) gives 0, 800, 1600... the start of each slice
        return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]

    # Case 3: try cutting with the biggest separator still available.
    sep = separators[0]            # e.g. "\n\n" on the first try
    parts = text.split(sep)        # cut the text everywhere that separator appears
    pieces = []

    for part in parts:
        if not part.strip():       # skip parts that are only spaces/newlines
            continue

        piece = part + sep         # add the separator back, so sentences keep their ". " etc.

        if len(piece) <= chunk_size:
            pieces.append(piece)   # small enough, keep it
        else:
            # Still too big, so call this same function again,
            # but now with the NEXT smaller separator (separators[1:] drops the first one).
            pieces.extend(_split_recursive(piece, separators[1:], chunk_size))

    return pieces


def _merge_pieces(pieces: list[str], chunk_size: int, overlap: int) -> list[str]:
    """
    The recursive split can give many tiny pieces (single sentences).
    Here we glue them back together until each chunk is close to chunk_size,
    and we copy the last `overlap` characters of each chunk into the next one.
    """

    chunks = []       # finished chunks go here
    current = ""      # the chunk we are currently filling up

    for piece in pieces:
        # If adding this piece still fits, just add it to the current chunk.
        if len(current) + len(piece) <= chunk_size:
            current += piece
            continue

        # Otherwise the current chunk is "full": save it.
        if current.strip():
            chunks.append(current.strip())

        # Build the overlap: take the last `overlap` characters of the full chunk.
        tail = current[-overlap:] if overlap > 0 else ""

        # Don't start the overlap in the middle of a word:
        # find the first space and start just after it.
        space = tail.find(" ")
        if space != -1:
            tail = tail[space + 1:]

        # Start the new chunk with the overlap + the new piece,
        # but only if that still fits; otherwise start fresh with just the piece.
        if len(tail) + len(piece) <= chunk_size:
            current = tail + piece
        else:
            current = piece

    # Don't forget the last chunk that was still being filled when the loop ended.
    if current.strip():
        chunks.append(current.strip())

    return chunks


def split_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    """
    Public function: cut one long text into chunks.
    chunk_size=800 characters ≈ 200 tokens. overlap=150 ≈ 2 sentences repeated.
    """
    pieces = _split_recursive(text, SEPARATORS, chunk_size)   # step A: cut at natural points
    return _merge_pieces(pieces, chunk_size, overlap)          # step B: glue into right-sized chunks


def chunk_pages(pages: list[dict], chunk_size: int = 800, overlap: int = 150) -> list[dict]:
    """
    Take the pages from loader.py and return chunks WITH metadata.
    We chunk each page separately so every chunk knows its exact page number.
    (Trade-off: a chunk never crosses a page boundary. That's fine for citations.)
    """

    all_chunks = []

    for page in pages:
        texts = split_text(page["text"], chunk_size, overlap)   # cut this page's text

        for idx, chunk_text in enumerate(texts):
            if len(chunk_text) < MIN_CHUNK_CHARS:
                continue
            all_chunks.append({
                # A unique ID like "security.pdf-p3-c0" = file, page 3, chunk 0.
                # f"..." is an f-string: values inside {} are filled in automatically.
                "id": f"{page['source']}-p{page['page']}-c{idx}",
                "text": chunk_text,          # the chunk's words (this gets embedded)
                "source": page["source"],    # metadata: file name
                "page": page["page"],        # metadata: page number
                "chunk_index": idx,          # metadata: position on the page
            })

    return all_chunks