import os
import re
import json
import random
import sqlite3
import uuid
import zipfile
import urllib.request
import shutil
import html as html_lib
from datetime import datetime

from flask import Flask, request, jsonify, send_from_directory, send_file, abort
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.platypus import (
    BaseDocTemplate, SimpleDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
    Image as RLImage, Table, TableStyle, PageBreak, KeepTogether, NextPageTemplate,
    HRFlowable,
)
from reportlab.lib import colors

from docx import Document as DocxDocument
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION_START
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "enem.db")
IMAGES_DIR = os.path.join(BASE_DIR, "images")
GENERATED_DIR = os.path.join(BASE_DIR, "generated")
os.makedirs(GENERATED_DIR, exist_ok=True)
os.makedirs(IMAGES_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Auto-download assets from GitHub Release zip
# ---------------------------------------------------------------------------
GITHUB_ZIP_URL = "https://github.com/unopardaniel2017-arch/simulado-enem/archive/refs/tags/v1.0.0.1.zip"

def ensure_assets():
    db_exists = os.path.exists(DB_PATH)
    images_empty = not os.path.exists(IMAGES_DIR) or not os.listdir(IMAGES_DIR)
    
    if not db_exists or images_empty:
        print("Baixando assets e imagens do GitHub...")
        try:
            zip_path = os.path.join(BASE_DIR, "temp_assets.zip")
            urllib.request.urlretrieve(GITHUB_ZIP_URL, zip_path)
            
            extract_dir = os.path.join(BASE_DIR, "temp_extracted")
            os.makedirs(extract_dir, exist_ok=True)
            
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
            
            # Varredura profunda: acha qualquer arquivo de imagem e joga direto em /images/
            for root, dirs, files in os.walk(extract_dir):
                for file in files:
                    src_file = os.path.join(root, file)
                    if file.endswith(".db") and not os.path.exists(DB_PATH):
                        shutil.copy(src_file, DB_PATH)
                    elif file.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp')):
                        dest_file = os.path.join(IMAGES_DIR, file)
                        if not os.path.exists(dest_file):
                            shutil.copy(src_file, dest_file)
                            
            shutil.rmtree(extract_dir, ignore_errors=True)
            if os.path.exists(zip_path):
                os.remove(zip_path)
            print("Assets processados com sucesso!")
        except Exception as e:
            print(f"Aviso ao tentar baixar assets automaticamente: {e}")

ensure_assets()

app = Flask(__name__, static_folder="static", static_url_path="")

DISCIPLINE_LABELS = {
    "linguagens": "Linguagens, Códigos e suas Tecnologias",
    "matematica": "Matemática e suas Tecnologias",
    "ciencias-humanas": "Ciências Humanas e suas Tecnologias",
    "ciencias-natureza": "Ciências da Natureza e suas Tecnologias",
}

COLOR_NAMES = ["Amarela", "Azul", "Rosa", "Cinza", "Verde", "Laranja", "Roxa", "Branca"]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


IMG_MD_RE = re.compile(r"!\[\]\(([^)]*)\)")
SUB_MAP = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
SUP_MAP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")
HTML_TAG_RE = re.compile(r"</?[a-zA-Z][a-zA-Z0-9]*(\s[^<>]*)?>")


def clean_text(text):
    if not text:
        return text
    text = re.sub(
        r"<sub>(.*?)</sub>", lambda m: m.group(1).translate(SUB_MAP),
        text, flags=re.IGNORECASE | re.DOTALL,
    )
    text = re.sub(
        r"<sup>(.*?)</sup>", lambda m: m.group(1).translate(SUP_MAP),
        text, flags=re.IGNORECASE | re.DOTALL,
    )
    text = html_lib.unescape(text)
    text = HTML_TAG_RE.sub("", text)
    return text.strip()


BOLD_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
ITALIC_RE = re.compile(r"(?<!_)_([^_]+)_(?!_)", re.DOTALL)


def _split_italic_runs(segment, bold):
    runs = []
    pos = 0
    for m in ITALIC_RE.finditer(segment):
        if m.start() > pos:
            runs.append({"text": segment[pos:m.start()], "bold": bold, "italic": False})
        runs.append({"text": m.group(1), "bold": bold, "italic": True})
        pos = m.end()
    if pos < len(segment):
        runs.append({"text": segment[pos:], "bold": bold, "italic": False})
    return runs


def parse_markdown_runs(text):
    if not text:
        return []
    runs = []
    pos = 0
    for m in BOLD_RE.finditer(text):
        if m.start() > pos:
            runs.extend(_split_italic_runs(text[pos:m.start()], bold=False))
        runs.extend(_split_italic_runs(m.group(1), bold=True))
        pos = m.end()
    if pos < len(text):
        runs.extend(_split_italic_runs(text[pos:], bold=False))
    return runs


def markdown_to_reportlab(text):
    from xml.sax.saxutils import escape
    runs = parse_markdown_runs(text)
    parts = []
    for r in runs:
        t = escape(r["text"])
        if r["bold"]:
            t = f"<b>{t}</b>"
        if r["italic"]:
            t = f"<i>{t}</i>"
        parts.append(t)
    return "".join(parts).replace("\n", "<br/>")


def split_context_segments(context, url_to_local):
    if not context:
        return []

    segments = []
    last_end = 0
    for m in IMG_MD_RE.finditer(context):
        text_before = context[last_end:m.start()]
        if text_before.strip():
            segments.append({"type": "text", "value": clean_text(text_before.strip())})
        url = m.group(1)
        # Extrai apenas o nome do arquivo da imagem para garantir compatibilidade
        filename = os.path.basename(url)
        local = filename if os.path.exists(os.path.join(IMAGES_DIR, filename)) else url_to_local.get(url)
        if local:
            segments.append({"type": "image", "path": filename})
        last_end = m.end()

    tail = context[last_end:]
    if tail.strip():
        segments.append({"type": "text", "value": clean_text(tail.strip())})

    merged = []
    for seg in segments:
        if merged and merged[-1]["type"] == "text" and seg["type"] == "text":
            merged[-1]["value"] += " " + seg["value"]
        else:
            merged.append(seg)
    return merged


# ---------------------------------------------------------------------------
# Static frontend
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/images/<path:filename>")
def serve_image(filename):
    # Garante que busca o arquivo direto na pasta de imagens, ignorando subpastas antigas
    safe_name = os.path.basename(filename)
    return send_from_directory(IMAGES_DIR, safe_name)


# ---------------------------------------------------------------------------
# Meta info (years / disciplines available)
# ---------------------------------------------------------------------------

@app.route("/api/meta")
def meta():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT year FROM questions ORDER BY year")
    years = [r["year"] for r in cur.fetchall()]

    disciplines = []
    for value, label in DISCIPLINE_LABELS.items():
        cur.execute(
            "SELECT COUNT(*) c FROM questions WHERE discipline=? AND cancelled=0",
            (value,),
        )
        count = cur.fetchone()["c"]
        disciplines.append({"value": value, "label": label, "available": count})

    conn.close()
    return jsonify({"years": years, "disciplines": disciplines})


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------

def fetch_question_full(conn, qid):
    q = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
    imgs = conn.execute(
        "SELECT local_path, original_url FROM question_images WHERE question_id=?",
        (qid,),
    ).fetchall()
    alts = conn.execute(
        "SELECT letter, text, image_path, is_correct FROM alternatives "
        "WHERE question_id=? ORDER BY letter",
        (qid,),
    ).fetchall()

    url_to_local = {r["original_url"]: os.path.basename(r["local_path"]) for r in imgs}
    segments = split_context_segments(q["context"], url_to_local)

    used_locally = {s["path"] for s in segments if s["type"] == "image"}
    leftover_images = [os.path.basename(r["local_path"]) for r in imgs if os.path.basename(r["local_path"]) not in used_locally]

    return {
        "id": q["id"],
        "year": q["year"],
        "index_num": q["index_num"],
        "discipline": q["discipline"],
        "language": q["language"],
        "content": segments,
        "images": leftover_images,
        "alternatives_introduction": clean_text(q["alternatives_introduction"]),
        "correct_alternative": q["correct_alternative"],
        "alternatives": [
            {
                "letter": a["letter"],
                "text": clean_text(a["text"]),
                "image": os.path.basename(a["image_path"]) if a["image_path"] else None,
                "is_correct": bool(a["is_correct"]),
            }
            for a in alts
        ],
    }


@app.route("/api/generate", methods=["POST"])
def generate():
    body = request.get_json(force=True)

    title = (body.get("title") or "Simulado ENEM").strip()
    year_min = int(body.get("year_min", 2009))
    year_max = int(body.get("year_max", 2023))
    language = body.get("language", "ingles")
    num_versions = max(1, min(int(body.get("num_versions", 1)), len(COLOR_NAMES)))
    shuffle_alternatives = bool(body.get("shuffle_alternatives", False))
    counts = body.get("counts") or {}

    conn = get_db()

    selected_ids = []
    warnings = []
    for discipline, n in counts.items():
        n = int(n)
        if n <= 0:
            continue
        params = [discipline, year_min, year_max]
        lang_clause = ""
        if discipline == "linguagens":
            lang_clause = "AND (language IS NULL OR language=?)"
            params.append(language)
        rows = conn.execute(
            f"""SELECT id FROM questions
                WHERE discipline=? AND cancelled=0
                  AND year BETWEEN ? AND ?
                  {lang_clause}
                ORDER BY RANDOM()""",
            params,
        ).fetchall()
        ids = [r["id"] for r in rows]
        if len(ids) < n:
            warnings.append(
                f"Só há {len(ids)} questões disponíveis de "
                f"{DISCIPLINE_LABELS.get(discipline, discipline)} nesse intervalo de anos "
                f"(pedidas {n})."
            )
        selected_ids.extend(ids[:n])

    if not selected_ids:
        return jsonify({"error": "Nenhuma questão selecionada. Escolha ao menos uma área."}), 400

    base_questions = [fetch_question_full(conn, qid) for qid in selected_ids]
    conn.close()

    sim_id = uuid.uuid4().hex[:10]
    versions = []
    for v in range(num_versions):
        order = base_questions[:]
        random.shuffle(order)
        version_questions = []
        for q in order:
            qcopy = json.loads(json.dumps(q))
            if shuffle_alternatives and qcopy["alternatives"]:
                random.shuffle(qcopy["alternatives"])
            version_questions.append(qcopy)
        versions.append({
            "color": COLOR_NAMES[v],
            "questions": version_questions,
        })

    sim_data = {
        "id": sim_id,
        "title": title,
        "created_at": datetime.utcnow().isoformat(),
        "year_min": year_min,
        "year_max": year_max,
        "language": language,
        "versions": versions,
    }
    with open(os.path.join(GENERATED_DIR, f"{sim_id}.json"), "w", encoding="utf-8") as f:
        json.dump(sim_data, f, ensure_ascii=False)

    return jsonify({
        "id": sim_id,
        "title": title,
        "num_questions": len(base_questions),
        "versions": [{"index": i, "color": v["color"]} for i, v in enumerate(versions)],
        "warnings": warnings,
    })


def load_simulado(sim_id):
    path = os.path.join(GENERATED_DIR, f"{sim_id}.json")
    if not os.path.exists(path):
        abort(404)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@app.route("/api/simulados/<sim_id>")
def get_simulado(sim_id):
    sim = load_simulado(sim_id)
    return jsonify(sim)


@app.route("/api/simulados/<sim_id>/versions/<int:v>")
def get_version(sim_id, v):
    sim = load_simulado(sim_id)
    if v < 0 or v >= len(sim["versions"]):
        abort(404)
    version = sim["versions"][v]
    safe_questions = []
    for q in version["questions"]:
        qc = json.loads(json.dumps(q))
        qc.pop("correct_alternative", None)
        for a in qc["alternatives"]:
            a.pop("is_correct", None)
        safe_questions.append(qc)
    return jsonify({
        "title": sim["title"],
        "color": version["color"],
        "questions": safe_questions,
    })


@app.route("/api/simulados/<sim_id>/versions/<int:v>/submit", methods=["POST"])
def submit_version(sim_id, v):
    sim = load_simulado(sim_id)
    if v < 0 or v >= len(sim["versions"]):
        abort(404)
    body = request.get_json(force=True)
    answers = body.get("answers", {})

    version = sim["versions"][v]
    results = []
    correct_count = 0
    for i, q in enumerate(version["questions"]):
        given = answers.get(str(i))
        correct = q["correct_alternative"]
        ok = given == correct
        if ok:
            correct_count += 1
        results.append({
            "index": i,
            "given": given,
            "correct": correct,
            "is_correct": ok,
            "discipline": q["discipline"],
        })

    return jsonify({
        "score": correct_count,
        "total": len(version["questions"]),
        "results": results,
    })


# ---------------------------------------------------------------------------
# PDF generation
# ---------------------------------------------------------------------------

def build_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverTitle", parent=styles["Title"], fontSize=26, spaceAfter=6,
        alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="CoverSub", parent=styles["Normal"], fontSize=14, alignment=TA_CENTER,
        spaceAfter=4, textColor=colors.HexColor("#173b40"),
    ))
    styles.add(ParagraphStyle(
        name="QNumber", parent=styles["Heading3"], fontSize=12, spaceBefore=14,
        spaceAfter=6, textColor=colors.HexColor("#173b40"),
    ))
    styles.add(ParagraphStyle(
        name="QContext", parent=styles["Normal"], fontSize=10.5, alignment=TA_JUSTIFY,
        spaceAfter=6, leading=14,
    ))
    styles.add(ParagraphStyle(
        name="QAlt", parent=styles["Normal"], fontSize=10.5, leftIndent=14,
        spaceAfter=3, leading=13,
    ))
    return styles


def render_caderno_pdf(sim, version, out_path):
    styles = build_styles()
    page_w, page_h = A4
    margin = 1.7 * cm
    header_h = 0.9 * cm
    gutter = 0.9 * cm
    col_w = (page_w - 2 * margin - gutter) / 2
    col_h = page_h - 2 * margin - header_h

    frame_left = Frame(
        margin, margin, col_w, col_h, id="left",
        leftPadding=0, rightPadding=8, topPadding=0, bottomPadding=0,
    )
    frame_right = Frame(
        margin + col_w + gutter, margin, col_w, col_h, id="right",
        leftPadding=8, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    frame_cover = Frame(
        margin, margin, page_w - 2 * margin, page_h - 2 * margin, id="cover",
    )

    def draw_header(canvas, doc):
        canvas.saveState()
        y = page_h - margin + 0.35 * cm
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.setFillColor(colors.HexColor("#14213D"))
        canvas.drawString(margin, y, sim["title"].upper())
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(colors.HexColor("#667085"))
        canvas.drawRightString(page_w - margin, y, f"Versão {version['color']} · Página {doc.page}")
        canvas.setStrokeColor(colors.HexColor("#E3E6EA"))
        canvas.setLineWidth(0.6)
        canvas.line(margin, page_h - margin, page_w - margin, page_h - margin)
        canvas.restoreState()

    two_col_template = PageTemplate(id="TwoCol", frames=[frame_left, frame_right], onPage=draw_header)
    cover_template = PageTemplate(id="Cover", frames=[frame_cover])

    doc = BaseDocTemplate(
        out_path, pagesize=A4, pageTemplates=[cover_template, two_col_template],
        topMargin=margin, bottomMargin=margin, leftMargin=margin, rightMargin=margin,
    )
    story = []

    story.append(Spacer(1, 6 * cm))
    story.append(Paragraph(sim["title"], styles["CoverTitle"]))
    story.append(Paragraph(f"Versão {version['color']}", styles["CoverSub"]))
    story.append(Paragraph(
        f"{sim['year_min']}–{sim['year_max']} · {len(version['questions'])} questões",
        styles["CoverSub"],
    ))
    story.append(Spacer(1, 1 * cm))
    story.append(Paragraph(
        "Nome: _________________________________________________    Turma: ______",
        styles["Normal"],
    ))
    story.append(NextPageTemplate("TwoCol"))
    story.append(PageBreak())

    col_img_w = col_w - 0.3 * cm
    for i, q in enumerate(version["questions"], start=1):
        block = []
        block.append(Paragraph(
            f"QUESTÃO {i} <font size=7.5 color='#888888'>(ENEM {q['year']})</font>",
            styles["QNumber"],
        ))

        def add_image_flowable(rel_path, max_w=col_img_w, max_h=9 * cm, _block=block):
            filename = os.path.basename(rel_path)
            full_path = os.path.join(IMAGES_DIR, filename)
            if not os.path.exists(full_path):
                return
            try:
                img = RLImage(full_path)
                if img.drawWidth > max_w:
                    ratio = max_w / img.drawWidth
                    img.drawWidth *= ratio
                    img.drawHeight *= ratio
                if img.drawHeight > max_h:
                    ratio = max_h / img.drawHeight
                    img.drawWidth *= ratio
                    img.drawHeight *= ratio
                _block.append(Spacer(1, 4))
                _block.append(img)
                _block.append(Spacer(1, 4))
            except Exception:
                pass

        for seg in q["content"]:
            if seg["type"] == "text":
                block.append(Paragraph(markdown_to_reportlab(seg["value"]), styles["QContext"]))
            elif seg["type"] == "image":
                add_image_flowable(seg["path"])

        for img_path in q["images"]:
            add_image_flowable(img_path)

        if q["alternatives_introduction"]:
            block.append(Paragraph(markdown_to_reportlab(q["alternatives_introduction"]), styles["QContext"]))

        for alt in q["alternatives"]:
            text = f"<b>{alt['letter']})</b> {markdown_to_reportlab(alt['text'] or '')}"
            block.append(Paragraph(text, styles["QAlt"]))
            if alt.get("image"):
                add_image_flowable(alt["image"], max_w=col_img_w * 0.6, max_h=5 * cm)

        block.append(Spacer(1, 4))
        block.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E3E6EA")))

        story.append(KeepTogether(block))
        story.append(Spacer(1, 8))

    doc.build(story)


def render_gabarito_pdf(sim, version, out_path):
    styles = build_styles()
    doc = SimpleDocTemplate(
        out_path, pagesize=A4,
        topMargin=2 * cm, bottomMargin=2 * cm, leftMargin=2 * cm, rightMargin=2 * cm,
    )
    story = []
    story.append(Paragraph(sim["title"], styles["CoverTitle"]))
    story.append(Paragraph(f"Gabarito — Versão {version['color']}", styles["CoverSub"]))
    story.append(Spacer(1, 1 * cm))

    data = [["Questão", "Área", "Resposta"]]
    for i, q in enumerate(version["questions"], start=1):
        data.append([
            str(i),
            DISCIPLINE_LABELS.get(q["discipline"], q["discipline"]),
            q["correct_alternative"] or "—",
        ])

    table = Table(data, colWidths=[3 * cm, 10 * cm, 3 * cm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173b40")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f2f2")]),
    ]))
    story.append(table)
    doc.build(story)


@app.route("/api/simulados/<sim_id>/versions/<int:v>/pdf")
def download_pdf(sim_id, v):
    mode = request.args.get("mode", "caderno")
    sim = load_simulado(sim_id)
    if v < 0 or v >= len(sim["versions"]):
        abort(404)
    version = sim["versions"][v]

    out_name = f"{sim_id}_{v}_{mode}.pdf"
    out_path = os.path.join(GENERATED_DIR, out_name)

    if mode == "gabarito":
        render_gabarito_pdf(sim, version, out_path)
        dl_name = f"gabarito_{version['color'].lower()}.pdf"
    else:
        render_caderno_pdf(sim, version, out_path)
        dl_name = f"caderno_{version['color'].lower()}.pdf"

    return send_file(out_path, as_attachment=True, download_name=dl_name)


# ---------------------------------------------------------------------------
# DOCX generation
# ---------------------------------------------------------------------------

def set_section_columns(section, num=2, space_cm=0.6):
    sectPr = section._sectPr
    cols = sectPr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        sectPr.append(cols)
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), str(int(space_cm * 566.9)))


def add_docx_image(doc, rel_path, width_cm):
    filename = os.path.basename(rel_path)
    full_path = os.path.join(IMAGES_DIR, filename)
    if not os.path.exists(full_path):
        return
    try:
        doc.add_picture(full_path, width=Cm(width_cm))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    except Exception:
        pass


def add_markdown_paragraph(doc, text, size_pt=10.5, justify=True, space_before=None):
    p = doc.add_paragraph()
    if justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if space_before is not None:
        p.paragraph_format.space_before = Pt(space_before)
    runs = parse_markdown_runs(text) or [{"text": text or "", "bold": False, "italic": False}]
    for r in runs:
        run = p.add_run(r["text"])
        run.font.size = Pt(size_pt)
        run.bold = r["bold"]
        run.italic = r["italic"]
    return p


def render_caderno_docx(sim, version, out_path):
    doc = DocxDocument()

    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21.0)
    for attr in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, attr, Cm(2))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(180)
    run = p.add_run(sim["title"])
    run.bold = True
    run.font.size = Pt(26)
    run.font.color.rgb = RGBColor(0x14, 0x21, 0x3D)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run2 = p2.add_run(f"Versão {version['color']}")
    run2.font.size = Pt(14)
    run2.font.color.rgb = RGBColor(0x24, 0x36, 0x5C)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run3 = p3.add_run(f"{sim['year_min']}–{sim['year_max']} · {len(version['questions'])} questões")
    run3.font.size = Pt(11)
    run3.font.color.rgb = RGBColor(0x66, 0x70, 0x85)

    p4 = doc.add_paragraph()
    p4.paragraph_format.space_before = Pt(40)
    p4.add_run("Nome: _________________________________________________    Turma: ______")

    body_section = doc.add_section(WD_SECTION_START.NEW_PAGE)
    body_section.page_height, body_section.page_width = Cm(29.7), Cm(21.0)
    for attr in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(body_section, attr, Cm(1.7))
    set_section_columns(body_section, num=2, space_cm=0.6)

    col_img_w = 7.4

    for i, q in enumerate(version["questions"], start=1):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(10)
        h.paragraph_format.space_after = Pt(6)
        run = h.add_run(f"QUESTÃO {i}  ")
        run.bold = True
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(0x14, 0x21, 0x3D)
        run_year = h.add_run(f"(ENEM {q['year']})")
        run_year.font.size = Pt(8)
        run_year.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

        for seg in q["content"]:
            if seg["type"] == "text":
                add_markdown_paragraph(doc, seg["value"], size_pt=10.5)
            elif seg["type"] == "image":
                add_docx_image(doc, seg["path"], col_img_w)

        for img_path in q["images"]:
            add_docx_image(doc, img_path, col_img_w)

        if q["alternatives_introduction"]:
            add_markdown_paragraph(doc, q["alternatives_introduction"], size_pt=10.5)

        for alt in q["alternatives"]:
            ap = doc.add_paragraph()
            letter_run = ap.add_run(f"{alt['letter']}) ")
            letter_run.bold = True
            letter_run.font.size = Pt(10.5)
            for r in (parse_markdown_runs(alt["text"]) or [{"text": alt["text"] or "", "bold": False, "italic": False}]):
                run = ap.add_run(r["text"])
                run.font.size = Pt(10.5)
                run.bold = r["bold"]
                run.italic = r["italic"]
            if alt.get("image"):
                add_docx_image(doc, alt["image"], col_img_w * 0.55)

        div = doc.add_paragraph()
        div_run = div.add_run("─" * 38)
        div_run.font.size = Pt(7)
        div_run.font.color.rgb = RGBColor(0xE3, 0xE6, 0xEA)

    doc.save(out_path)


def render_gabarito_docx(sim, version, out_path):
    doc = DocxDocument()
    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21.0)
    for attr in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, attr, Cm(2))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(sim["title"])
    run.bold = True
    run.font.size = Pt(22)
    run.font.color.rgb = RGBColor(0x14, 0x21, 0x3D)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run2 = p2.add_run(f"Gabarito — Versão {version['color']}")
    run2.font.size = Pt(13)
    run2.font.color.rgb = RGBColor(0x24, 0x36, 0x5C)

    doc.add_paragraph()
    table = doc.add_table(rows=1, cols=3)
    table.style = "Light Grid Accent 1"
    hdr = table.rows[0].cells
    hdr[0].text, hdr[1].text, hdr[2].text = "Questão", "Área", "Resposta"

    for i, q in enumerate(version["questions"], start=1):
        row = table.add_row().cells
        row[0].text = str(i)
        row[1].text = DISCIPLINE_LABELS.get(q["discipline"], q["discipline"])
        row[2].text = q["correct_alternative"] or "—"

    doc.save(out_path)


@app.route("/api/simulados/<sim_id>/versions/<int:v>/docx")
def download_docx(sim_id, v):
    mode = request.args.get("mode", "caderno")
    sim = load_simulado(sim_id)
    if v < 0 or v >= len(sim["versions"]):
        abort(404)
    version = sim["versions"][v]

    out_name = f"{sim_id}_{v}_{mode}.docx"
    out_path = os.path.join(GENERATED_DIR, out_name)

    if mode == "gabarito":
        render_gabarito_docx(sim, version, out_path)
        dl_name = f"gabarito_{version['color'].lower()}.docx"
    else:
        render_caderno_docx(sim, version, out_path)
        dl_name = f"caderno_{version['color'].lower()}.docx"

    return send_file(out_path, as_attachment=True, download_name=dl_name)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
