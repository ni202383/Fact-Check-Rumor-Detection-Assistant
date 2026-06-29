from __future__ import annotations

from pathlib import Path

import win32com.client


DOCX_PATH = Path(r"F:\课程学习\大三下\NLP\课程设计\事实核查与谣言检测助手_课程报告.docx")
PDF_PATH = DOCX_PATH.with_suffix(".pdf")


def main() -> None:
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(DOCX_PATH))
        doc.SaveAs(str(PDF_PATH), FileFormat=17)
        doc.Close(False)
    finally:
        word.Quit()
    print(PDF_PATH)


if __name__ == "__main__":
    main()
