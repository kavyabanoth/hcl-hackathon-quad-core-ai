import io
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frontend import pipeline  # noqa: E402
from frontend.upload_validation import check_batch  # noqa: E402
from integration import config, get_backends  # noqa: E402
from integration.base import Target  # noqa: E402

COMPANIES = ["Alpha Test Co", "Beta Test Co", "Gamma Test Co"]


def make_pdf(text: str, pages: int = 2) -> bytes:
    """A small machine-readable PDF generated for testing."""
    from reportlab.pdfgen import canvas
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, invariant=1)  # same input, same bytes
    for number in range(1, pages + 1):
        pdf.drawString(72, 720, f"{text} - test page {number} with enough readable text.")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_scanned_pdf() -> bytes:
    """Pages that contain only a picture, like a scan."""
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, invariant=1)  # same input, same bytes
    for _ in range(2):
        pdf.drawImage(ImageReader(Image.new("RGB", (200, 200), "gray")), 72, 500, 200, 200)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def encrypt_pdf(data: bytes, user_password: str, owner_password: str = "owner") -> bytes:
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(data)).pages:
        writer.add_page(page)
    writer.encrypt(user_password, owner_password, algorithm="AES-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def files(count: int = 3) -> list[tuple[str, bytes]]:
    return [(f"report_{i}.pdf", make_pdf(f"Report {i}")) for i in range(1, count + 1)]


class FakeTeam:
    """Stand-ins for the teammates' modules, loaded through the REAL adapters.

    These are test doubles with test-only names. They are not the team's code.
    """

    def __init__(self):
        self.calls = {"extract": 0, "index": 0}
        self.fail_files: set[str] = set()

    def company(self, file_name):
        return COMPANIES[(int(file_name.split("_")[1].split(".")[0]) - 1) % 3]

    def extract(self, file_name, data):
        self.calls["extract"] += 1
        if file_name in self.fail_files:
            raise RuntimeError("cannot parse this report")
        return [{"company": self.company(file_name), "financial_year": "2024-25",
                 "report": file_name, "page": 1, "section": "Test",
                 "text": f"{self.company(file_name)} test revenue sentence."}]

    def index(self, records):
        self.calls["index"] += 1
        return {"status": "indexed",
                "indexed_reports": sorted({r["file_name"] for r in records})}

    def answer(self, question):
        if "revenue" not in question.lower():
            return {"status": "not_found", "answer": "Not found in the reports.",
                    "citations": [], "evidence": []}
        return {"status": "answered", "answer": "Test answer.",
                "citations": [{"company": COMPANIES[0], "report": "report_1.pdf", "page": 1}],
                "evidence": [f"{COMPANIES[0]} test revenue sentence."]}

    def compare(self, metric_key, records):
        return {"metric": "Revenue", "unit": "test units", "financial_year": "2024-25",
                "data": [{"company": c, "value": 10 * (i + 1), "page": 1,
                          "report": f"report_{i + 1}.pdf"} for i, c in enumerate(COMPANIES)]}


CONFIG_NAMES = {"extract": "MEMBER1_EXTRACT", "index": "MEMBER2_INDEX",
                "answer": "MEMBER2_ANSWER", "compare": "MEMBER3_COMPARE"}


@pytest.fixture(autouse=True)
def disconnected(monkeypatch):
    """Every test starts with nothing connected, even after config.py is filled in."""
    for name in CONFIG_NAMES.values():
        monkeypatch.setattr(config, name, Target())


@pytest.fixture
def connect(monkeypatch):
    """connect() wires all fake functions; connect('extract') wires only some."""
    def _connect(*names, team=None, timeout=5):
        team = team or FakeTeam()
        module = types.ModuleType("fake_team_module")
        for name in names or CONFIG_NAMES:
            setattr(module, name, getattr(team, name))
            monkeypatch.setattr(config, CONFIG_NAMES[name],
                                Target("fake_team_module", name, timeout))
        monkeypatch.setitem(sys.modules, "fake_team_module", module)
        return team
    return _connect


@pytest.fixture
def live():
    return get_backends("live")


def processed(backends, count: int = 3):
    workspace = pipeline.Workspace()
    pipeline.sync_selection(workspace, check_batch(files(count)))
    messages = pipeline.process(workspace, backends)
    return workspace, messages
