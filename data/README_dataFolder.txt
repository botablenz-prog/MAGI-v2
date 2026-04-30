MAGI v2 - Context Documents
===========================

Drop any files into this folder before running MAGI.
All supported files will be loaded and shared with all agents as case documents.

Supported formats:
  .txt   Plain text
  .md    Markdown
  .pdf   PDF (requires: pip install pypdf)
  .csv   CSV / spreadsheet data

How it works:
  - All agents read the same documents before answering
  - Documents are injected into each agent's context as grounding material
  - Agents treat them like a lawyer reads case files before arguing
  - Web search (if enabled) adds live data on top of the documents

Tips:
  - You can drop in multiple files - all will be loaded
  - Large files are truncated at 8,000 characters per file
  - Remove files from this folder when you no longer want them included
  - This folder is ignored by git (your documents stay private)
