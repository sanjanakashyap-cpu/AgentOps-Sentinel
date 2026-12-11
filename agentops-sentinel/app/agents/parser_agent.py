"""Parser Agent: Extracts clean text/code diffs from uploaded PDFs or GitHub PR snippets.

Uses pypdf for PDF text extraction and provides chunking functionality
for processing large documents.
"""

import io
from typing import List, Tuple, Optional

try:
    import pypdf
except ImportError:
    pypdf = None


class ParsedSection:
    """Represents a parsed section of a document with its content and metadata."""

    def __init__(
        self,
        content: str,
        section_type: str,  # "title", "text", "code", "table", etc.
        page_number: Optional[int] = None,
        chunk_index: Optional[int] = None,
    ):
        self.content = content
        self.section_type = section_type
        self.page_number = page_number
        self.chunk_index = chunk_index

    def __repr__(self):
        return f"ParsedSection(type={self.section_type}, page={self.page_number}, chunk={self.chunk_index})"


class ParserAgent:
    """Agent responsible for extracting and chunking text from various sources."""

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.pdf_available = pypdf is not None

    def extract_from_pdf(self, pdf_bytes: bytes) -> List[ParsedSection]:
        """Extract text content from a PDF file.

        Args:
            pdf_bytes: Raw bytes of the PDF file

        Returns:
            List of ParsedSection objects containing extracted text
        """
        if not self.pdf_available:
            raise RuntimeError("pypdf is not installed")

        try:
            reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
            sections: List[ParsedSection] = []

            for page_index, page in enumerate(reader.pages):
                try:
                    text = page.extract_text()
                    if text and text.strip():
                        # Normalize whitespace
                        text = " ".join(text.split())
                        sections.append(
                            ParsedSection(
                                content=text,
                                section_type="text",
                                page_number=page_index + 1,
                            )
                        )
                except Exception as e:
                    # Skip pages that can't be extracted
                    continue

            return sections

        except Exception as e:
            raise RuntimeError(f"Failed to parse PDF: {e}")

    def extract_from_text(self, text: str) -> List[ParsedSection]:
        """Parse raw text into sections for chunking.

        Args:
            text: Raw text content

        Returns:
            List of ParsedSection objects
        """
        # Normalize whitespace
        text = " ".join(text.split())

        if not text.strip():
            return []

        # Split into initial sections based on sentence boundaries
        # Simple heuristic: split on periods followed by spaces
        sentences = text.split(". ")
        sections = []

        for i, sentence in enumerate(sentences):
            sentence = sentence.strip()
            if sentence:
                # Re-add the period if it was split
                if not sentence.endswith("."):
                    sentence += "."
                sections.append(
                    ParsedSection(
                        content=sentence,
                        section_type="sentence",
                        chunk_index=i,
                    )
                )

        return sections

    def chunk_sections(
        self, sections: List[ParsedSection]
    ) -> List[ParsedSection]:
        """Chunk document sections into manageable pieces for LLM processing.

        Args:
            sections: List of parsed sections to chunk

        Returns:
            Chunked sections, possibly splitting large ones into multiple pieces
        """
        chunked = []

        for section in sections:
            content = section.content
            chunk_index = 0

            if len(content) <= self.chunk_size:
                # Small enough to fit in one chunk
                section.chunk_index = chunk_index
                chunked.append(section)
            else:
                # Need to split into multiple chunks
                start = 0
                while start < len(content):
                    end = start + self.chunk_size
                    # Try to break at a sentence boundary
                    chunk_end = min(end, len(content))
                    chunk_content = content[start:end]

                    # Add a new section for this chunk
                    new_section = ParsedSection(
                        content=chunk_content,
                        section_type="chunk",
                        page_number=section.page_number,
                        chunk_index=chunk_index,
                    )
                    chunked.append(new_section)
                    chunk_index += 1
                    start = end - self.chunk_overlap  # overlap for context

        return chunked

    def parse_pdf(self, pdf_bytes: bytes) -> Tuple[List[ParsedSection], dict]:
        """Parse a PDF and return extracted sections plus metadata.

        Args:
            pdf_bytes: Raw bytes of the PDF

        Returns:
            Tuple of (list of ParsedSection, metadata dict)
        """
        sections = self.extract_from_pdf(pdf_bytes)

        metadata = {
            "total_pages": len(reader.pages) if (reader := None) else 0,
            "total_sections": len(sections),
            "total_characters": sum(len(s.content) for s in sections),
        }

        # If we got a reader in the extract, use it; otherwise estimate
        try:
            reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
            metadata["total_pages"] = len(reader.pages)
            reader.close()
        except Exception:
            pass

        # Chunk the sections
        chunked_sections = self.chunk_sections(sections)

        return chunked_sections, metadata


# Create a default instance for convenience
default_parser = ParserAgent()


def parse_pdf_bytes(pdf_bytes: bytes) -> Tuple[List[ParsedSection], dict]:
    """Convenience function to parse PDF bytes.

    Args:
        pdf_bytes: Raw bytes of the PDF

    Returns:
        Tuple of (list of ParsedSection, metadata dict)
    """
    return default_parser.parse_pdf(pdf_bytes)