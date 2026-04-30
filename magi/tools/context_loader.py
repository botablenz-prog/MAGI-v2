"""
magi/tools/context_loader.py

ContextLoader: scan the data/ folder and load all supported files as
grounding context for agents.

Supported: .txt, .md, .csv, .pdf (pdf requires pypdf)
Each file is capped at MAX_CHARS_PER_FILE to prevent context overflow.
All files are combined into a single formatted string injected into
every agent's system prompt — the same "case files" for all agents.
"""

from __future__ import annotations

from pathlib import Path


MAX_CHARS_PER_FILE = 8_000
SUPPORTED_EXTENSIONS = {".txt", ".md", ".csv", ".pdf"}

_DATA_DIR = Path("data")

_HEADER = "\n\n=== Provided Documents (your case files) ===\n"
_FOOTER = "\n=== End of Documents ===\nUse these documents as primary grounding for your analysis.\n"
_FILE_SEP = "\n--- [{filename}] ---\n"
_TRUNCATION_NOTE = "\n[... truncated at {limit} characters ...]\n"

# Filenames to always skip
_SKIP_FILES = {"README.txt", "README.md", ".gitkeep"}


class ContextLoader:

    @staticmethod
    def load(data_dir: Path | str | None = None) -> tuple[str, list[str]]:
        """
        Scan data_dir for supported files and return a formatted context string.

        Args:
            data_dir: Path to the data folder. Defaults to data/ relative to cwd.

        Returns:
            (formatted_context_string, list_of_loaded_filenames)
            Returns ("", []) if the folder is empty or missing.
        """
        folder = Path(data_dir) if data_dir else _DATA_DIR

        if not folder.exists() or not folder.is_dir():
            return "", []

        files = sorted(
            f for f in folder.iterdir()
            if f.is_file()
            and f.suffix.lower() in SUPPORTED_EXTENSIONS
            and f.name not in _SKIP_FILES
        )

        if not files:
            return "", []

        sections: list[str] = [_HEADER]
        loaded_names: list[str] = []

        for file_path in files:
            content = ContextLoader._read_file(file_path)
            if content is None:
                continue

            if len(content) > MAX_CHARS_PER_FILE:
                content = content[:MAX_CHARS_PER_FILE] + _TRUNCATION_NOTE.format(
                    limit=MAX_CHARS_PER_FILE
                )

            sections.append(_FILE_SEP.format(filename=file_path.name))
            sections.append(content.strip())
            loaded_names.append(file_path.name)

        if not loaded_names:
            return "", []

        sections.append(_FOOTER)
        return "".join(sections), loaded_names

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    # S7: guard against enormous files hanging the process
    MAX_FILE_SIZE_BYTES = 50_000_000  # 50 MB

    @staticmethod
    def _read_file(path: Path) -> str | None:
        ext = path.suffix.lower()

        if ext in {".txt", ".md", ".csv"}:
            try:
                if path.stat().st_size > ContextLoader.MAX_FILE_SIZE_BYTES:
                    return f"[Skipped '{path.name}': file exceeds 50 MB size limit]\n"
                return path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                return None

        if ext == ".pdf":
            return ContextLoader._read_pdf(path)

        return None

    @staticmethod
    def _read_pdf(path: Path) -> str | None:
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            pages = [page.extract_text() or "" for page in reader.pages]
            return "\n".join(pages)
        except ImportError:
            return (
                f"[PDF file '{path.name}' found but pypdf is not installed. "
                "Run: pip install pypdf]"
            )
        except Exception as exc:
            return f"[Failed to read PDF '{path.name}': {exc}]"
