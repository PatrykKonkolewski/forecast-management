import io
import re
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MAX_UNCOMPRESSED = 50 * 1024 * 1024

STAGES = {
    "prospecting": "prospecting",
    "proposal": "proposal",
    "negocjacje": "negotiation",
    "negotiation": "negotiation",
    "wygrany": "closed_won",
    "closed_won": "closed_won",
    "przegrany": "closed_lost",
    "closed_lost": "closed_lost",
}
QUARTER_RE = re.compile(r"^Q([1-4]) (\d{4})$")


class ImportFileError(Exception):
    pass


def _col(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def _text(el):
    return "".join(t.text or "" for t in el.iter(NS + "t"))


def read_workbook(data: bytes) -> dict:
    """Zwraca {nazwa_arkusza: {(wiersz, kolumna): wartość}}; wartość to str albo float."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ImportFileError("To nie jest plik .xlsx.")
    if sum(i.file_size for i in zf.infolist()) > MAX_UNCOMPRESSED:
        raise ImportFileError("Plik jest zbyt duży po rozpakowaniu.")
    try:
        shared = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.iter(NS + "si")]
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in rels}
        sheets = {}
        for sh in wb.iter(NS + "sheet"):
            target = targets[sh.get(RNS + "id")]
            path = target.lstrip("/") if target.startswith("/") else "xl/" + target
            cells = {}
            root = ET.fromstring(zf.read(path))
            for c in root.iter(NS + "c"):
                t = c.get("t")
                v = c.find(NS + "v")
                if t == "inlineStr":
                    is_el = c.find(NS + "is")
                    if is_el is None:
                        continue
                    val = _text(is_el)
                elif v is None or v.text is None:
                    continue
                elif t == "s":
                    val = shared[int(v.text)]
                elif t in ("str", "e"):
                    val = v.text
                elif t == "b":
                    val = v.text
                else:
                    val = float(v.text)
                if isinstance(val, str):
                    val = val.strip()
                    if val == "":
                        continue
                m = re.match(r"([A-Z]+)(\d+)", c.get("r"))
                cells[(int(m.group(2)), _col(m.group(1)))] = val
            sheets[sh.get("name")] = cells
        return sheets
    except (KeyError, ET.ParseError, ValueError, AttributeError, IndexError):
        raise ImportFileError("Nie udało się odczytać pliku - czy to szablon Forecast_szablon.xlsx?")


def _num(v):
    if isinstance(v, str):
        v = v.replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _date(v):
    if isinstance(v, float):
        if not 1 <= v < 2958466:
            return None
        return date(1899, 12, 30) + timedelta(days=int(v))
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except (ValueError, TypeError):
            pass
    return None


def _str(v):
    if v is None:
        return None
    if isinstance(v, float):
        return str(int(v)) if v == int(v) else str(v)
    return v


def quarter_index(q):
    m = QUARTER_RE.match(q or "")
    return int(m.group(2)) * 4 + int(m.group(1)) - 1 if m else None


def index_to_quarter(i):
    return f"Q{i % 4 + 1} {i // 4}"


def quarter_end(q):
    m = QUARTER_RE.match(q)
    month = int(m.group(1)) * 3
    return date(int(m.group(2)), month, 30 if month in (6, 9) else 31)


def parse(sheets: dict):
    """Zwraca (handlowiec, forecasty, rekurencyjne, błędy). Wiersze mają klucz 'row'."""
    errors = []
    f_cells = sheets.get("Forecasty")
    r_cells = sheets.get("Rekurencyjne")
    if f_cells is None or r_cells is None:
        raise ImportFileError("Brak arkuszy Forecasty / Rekurencyjne - użyj szablonu Forecast_szablon.xlsx.")
    owner = _str(f_cells.get((2, 2))) or ""

    def common(c, row, sheet, cols, errs):
        """cols: słownik pól -> numer kolumny. Zwraca dict wartości wspólnych albo None."""
        n0 = len(errs)
        g = lambda k: c.get((row, cols[k]))
        d = {}
        d["client_name"] = _str(g("client"))
        if not d["client_name"]:
            errs.append("Klient")
        elif len(d["client_name"]) > 255:
            errs.append("Klient (max 255 znaków)")
        d["project_name"] = _str(g("project"))
        value = _num(g("value")) if g("value") is not None else None
        if value is None or value <= 0:
            errs.append("Wartość")
        d["value"] = value.quantize(Decimal("0.01")) if value is not None and value > 0 else None
        margin = None
        if g("margin") is not None:
            margin = _num(g("margin"))
            if margin is None or margin < 0:
                errs.append("Marża")
                margin = None
            else:
                margin = margin.quantize(Decimal("0.01"))
        d["margin"] = margin
        prob = _num(g("prob")) if g("prob") is not None else None
        if prob is None or prob != prob.to_integral_value() or not 0 <= prob <= 100:
            errs.append("Prawdopodobieństwo (0-100)")
        else:
            d["probability"] = int(prob)
        stage = STAGES.get(str(_str(g("stage")) or "").lower())
        if not stage:
            errs.append("Etap")
        d["stage"] = stage
        wd = str(_str(g("impl")) or "nie").lower()
        if wd not in ("tak", "nie"):
            errs.append("Wdrożenie")
        d["wdrozenie"] = wd
        d["producent"] = _str(g("producer"))
        d["architektura"] = _str(g("arch"))
        d["notes"] = _str(g("notes"))
        for k in ("invoice", "payment"):
            if g(k) is not None:
                dt = _date(g(k))
                if dt is None:
                    errs.append("Data faktury" if k == "invoice" else "Data płatności")
                d["data_faktury" if k == "invoice" else "data_platnosci"] = dt.isoformat() if dt else None
            else:
                d["data_faktury" if k == "invoice" else "data_platnosci"] = None
        return d if len(errs) == n0 else None, d

    fcols = dict(client=1, project=2, value=3, margin=4, prob=5, stage=7, impl=8, producer=9,
                 arch=10, notes=11, invoice=12, payment=13)
    forecasts = []
    for row in range(4, 504):
        if not any(f_cells.get((row, c)) is not None for c in range(1, 14)):
            continue
        errs = []
        ok, d = common(f_cells, row, "Forecasty", fcols, errs)
        close = _date(f_cells.get((row, 6))) if f_cells.get((row, 6)) is not None else None
        if close is None:
            errs.append("Data zamknięcia")
        if errs:
            errors.append({"sheet": "Forecasty", "row": row, "message": "Do poprawy: " + ", ".join(errs)})
            continue
        d["expected_close_date"] = close
        d["row"] = row
        forecasts.append(d)

    rcols = dict(client=1, project=2, value=3, margin=4, prob=5, stage=8, impl=9, producer=10,
                 arch=11, notes=12, invoice=13, payment=14)
    recurring = []
    for row in range(4, 104):
        if not any(r_cells.get((row, c)) is not None for c in range(1, 15)):
            continue
        errs = []
        ok, d = common(r_cells, row, "Rekurencyjne", rcols, errs)
        q1, q2 = _str(r_cells.get((row, 6))), _str(r_cells.get((row, 7)))
        i1, i2 = quarter_index(q1), quarter_index(q2)
        if i1 is None:
            errs.append("Kwartał od")
        if i2 is None:
            errs.append("Kwartał do")
        if i1 is not None and i2 is not None and i2 < i1:
            errs.append("Kwartał do nie może być przed Kwartał od")
        if errs:
            errors.append({"sheet": "Rekurencyjne", "row": row, "message": "Do poprawy: " + ", ".join(errs)})
            continue
        d["q_from"], d["q_to"], d["i_from"], d["i_to"] = q1, q2, i1, i2
        d["row"] = row
        recurring.append(d)
    return owner, forecasts, recurring, errors