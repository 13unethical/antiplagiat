import io
import zipfile

from docx import Document

from app.schemas.check import CheckOut
from app.services.billing import estimate_words
from app.services.parser import parse_file


def _docx_with_missing_image(path) -> None:
    buf = io.BytesIO()
    doc = Document()
    doc.add_paragraph("Hello broken image")
    doc.save(buf)
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zin, zipfile.ZipFile(path, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/_rels/document.xml.rels":
                text = data.decode()
                insert = (
                    '<Relationship Id="rIdBad" '
                    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
                    'Target="../NULL"/>'
                )
                data = text.replace("</Relationships>", insert + "</Relationships>").encode()
            zout.writestr(item, data)


def test_docx_missing_image_still_parses(tmp_path):
    path = tmp_path / "broken.docx"
    _docx_with_missing_image(path)
    parsed = parse_file(str(path), "broken.docx")
    assert "Hello broken image" in parsed.raw_text
    assert estimate_words(str(path), "broken.docx") == 3


def test_check_out_includes_error_message():
    assert "error_message" in CheckOut.model_fields
