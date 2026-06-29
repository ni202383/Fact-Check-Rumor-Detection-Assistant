from __future__ import annotations

from pathlib import Path

from docx import Document


DOCX_PATH = Path(r"F:\课程学习\大三下\NLP\课程设计\事实核查与谣言检测助手_课程报告.docx")


def main() -> None:
    doc = Document(DOCX_PATH)
    text_chars = sum(len(p.text) for p in doc.paragraphs)
    print(f"paragraphs={len(doc.paragraphs)}")
    print(f"tables={len(doc.tables)}")
    print(f"inline_shapes={len(doc.inline_shapes)}")
    print(f"text_chars={text_chars}")


if __name__ == "__main__":
    main()
