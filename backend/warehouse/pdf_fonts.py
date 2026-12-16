"""A PDF font that can write Azerbaijani.

ReportLab's built-in Helvetica and its bundled Vera have no "ə"/"Ə", and the
Docker image has no system fonts, so every PDF registers the Noto Sans files
shipped in ``warehouse/fonts`` (SIL Open Font License, see OFL.txt there).
"""

from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / 'fonts'
REGULAR = 'NotoSans'
BOLD = 'NotoSans-Bold'

_registered = False


def register():
    """Register the fonts once; returns ``(regular, bold)`` font names."""
    global _registered
    if not _registered:
        from reportlab.lib.fonts import addMapping
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        pdfmetrics.registerFont(TTFont(REGULAR, str(FONT_DIR / 'NotoSans-Regular.ttf')))
        pdfmetrics.registerFont(TTFont(BOLD, str(FONT_DIR / 'NotoSans-Bold.ttf')))
        # <b> inside a Paragraph picks the bold face
        addMapping(REGULAR, 0, 0, REGULAR)
        addMapping(REGULAR, 1, 0, BOLD)
        addMapping(REGULAR, 0, 1, REGULAR)
        addMapping(REGULAR, 1, 1, BOLD)
        _registered = True
    return REGULAR, BOLD
