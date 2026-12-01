"""Complete verified lesson notes; Unicode PDF with Devanagari shaping."""
from __future__ import annotations
import os
import re
import tempfile
from pathlib import Path
import httpx
from fpdf import FPDF
from app.services.video import VideoAssemblyService


def full_notes(script: dict) -> str:
    blocks = [script["topic"], script["education_level"]]
    for scene in script["scenes"]:
        blocks.extend([scene["title"], scene["narration"], *scene["on_screen_text"],
                       "Visual explanation: " + scene["visual_description"],
                       "Sources: " + ", ".join(scene["citation_ids"])])
    blocks.append("Revision questions")
    for q in script["revision_questions"]:
        blocks.extend([q["question"], q["answer"], q["explanation"]])
    blocks.append("Source attribution")
    blocks.extend(f"{s['source_id']}: {s['title']} — {s['url']}" for s in script["citations"])
    return re.sub(r"</?formula>", "", "\n\n".join(blocks), flags=re.IGNORECASE)


def write_pdf(text: str, destination: Path, *, font_path: str | None = None, latin_font_path: str | None = None) -> None:
    font = font_path or os.getenv("PDF_DEVANAGARI_FONT", "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf")
    latin = latin_font_path or os.getenv("PDF_LATIN_FONT", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf")
    if not Path(font).is_file() or not Path(latin).is_file():
        raise RuntimeError("PDF Unicode fonts are missing; configure PDF_DEVANAGARI_FONT and PDF_LATIN_FONT and resume")
    pdf = FPDF()
    pdf.add_font("Hindi", fname=font)
    pdf.add_font("Latin", fname=latin)
    pdf.set_font("Hindi", size=11)
    fallbacks = ["Latin"]
    math_font = Path(os.getenv("PDF_MATH_FONT", "/usr/share/fonts/truetype/noto/NotoSansMath-Regular.ttf"))
    if math_font.is_file():
        pdf.add_font("Math", fname=str(math_font))
        fallbacks.append("Math")
    pdf.set_fallback_fonts(fallbacks)
    available = set().union(*(font.cmap.keys() for font in pdf.fonts.values()))
    missing = {ord(char) for char in text if not char.isspace() and ord(char) not in available}
    if missing:
        raise RuntimeError("PDF fonts lack required glyphs; configure Unicode fonts and resume: " +
                           ", ".join(f"U+{value:04X}" for value in sorted(missing)))
    pdf.set_text_shaping(True)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    for paragraph in text.split("\n\n"):
        # fpdf2 fallback selection mutates current_font while leaving font_family
        # unchanged. Isolate each paragraph so a Latin heading cannot leave the
        # next Devanagari run measured/rendered using the fallback font.
        with pdf.local_context():
            pdf.multi_cell(0, 7, text=paragraph, new_x="LMARGIN", new_y="NEXT", wrapmode="CHAR")
        pdf.ln(3)
    pdf.output(str(destination))


class NotesService:
    async def generate(self, job_id: str, script: dict) -> dict:
        text = full_notes(script)
        video = VideoAssemblyService()
        with tempfile.TemporaryDirectory(prefix="hat-notes-") as directory:
            path = Path(directory) / "notes.pdf"
            write_pdf(text, path)
            storage_path = f"{job_id}/notes/complete.pdf"
            async with httpx.AsyncClient(timeout=120) as client:
                await video._upload_object(client, storage_path, path, "application/pdf")
        return {"notes": text, "pdf_notes_path": storage_path}
