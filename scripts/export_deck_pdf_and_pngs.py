"""Export SWIGGY_TRACE_CEO_Deck.pptx to PDF and per-slide PNGs using Microsoft PowerPoint COM."""

from pathlib import Path
import win32com.client

DELIV = Path(r"d:\reducate.ai\deliverables")
PPTX = DELIV / "SWIGGY_TRACE_CEO_Deck.pptx"
PDF = DELIV / "SWIGGY_TRACE_CEO_Deck.pdf"
PREVIEWS = DELIV / "slide_previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)


def main() -> None:
    app = win32com.client.Dispatch("PowerPoint.Application")
    app.Visible = 1
    try:
        pres = app.Presentations.Open(str(PPTX), WithWindow=False)
        # 32 = ppSaveAsPDF
        pres.SaveAs(str(PDF), 32)
        # 18 = ppSaveAsPNG (exports Slide1.PNG .. Slide12.PNG into directory)
        pres.SaveAs(str(PREVIEWS), 18)
        pres.Close()
    finally:
        app.Quit()
    print(f"Exported {PDF} and PNG previews in {PREVIEWS}")


if __name__ == "__main__":
    main()
