"""Export Excel du modèle (openpyxl) : formules conservées, couleurs de nature, onglet Sources, onglet Légende."""
from __future__ import annotations

import io
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

FILL = {
    "original": "DCE8F5",      # donnée originale
    "calculated": "EEEEEE",    # donnée calculée
    "hypothesis": "FFF1CC",    # hypothèse
    "interpretation": "EADCF5",
    "simulation": "DDF2E3",    # simulation
}
NATURE_FR = {"original": "Donnée originale", "calculated": "Donnée calculée", "hypothesis": "Hypothèse",
             "interpretation": "Interprétation", "simulation": "Simulation"}
NUMFMT = {"M$": '#,##0;(#,##0)', "Md$": '#,##0.00', "%": '0.00', "pb": '0', "ans": '0.0', "": '0.00'}


def build(model: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Modèle"
    snap = model.get("snapshot", {})
    mono = Font(name="Consolas", size=10)
    ws.column_dimensions["A"].width = 58
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 7
    ws.column_dimensions["D"].width = 20
    ws.column_dimensions["E"].width = 80
    hdr = ["Libellé", "Valeur", "Unité", "Nature", "Source / commentaire"]
    ws.cell(row=3, column=1, value=f"Instantané {snap.get('id', '?')} — {snap.get('label', '')} (coupure {snap.get('cutoff', '')})").font = Font(italic=True, size=9)
    for i, h in enumerate(hdr, 1):
        c = ws.cell(row=3, column=i) if i > 1 else None
        if c:
            c.value = h
            c.font = Font(bold=True, size=9)
    sources_rows = []
    for cell in model["cells"]:
        r = cell["row"]
        a = ws.cell(row=r, column=1, value=cell["label"])
        if cell.get("style") == "title":
            a.font = Font(bold=True, size=13)
            continue
        if cell.get("style") == "section":
            a.font = Font(bold=True, size=10, color="333333")
            continue
        if cell.get("style") == "note":
            a.font = Font(italic=True, size=9, color="666666")
            continue
        b = ws.cell(row=r, column=2)
        f = cell.get("formula")
        if f:
            b.value = f
        elif cell.get("value") is not None:
            b.value = cell["value"]
        b.font = mono
        b.number_format = NUMFMT.get(cell.get("unit", ""), "0.00")
        nat = cell.get("nature", "original")
        b.fill = PatternFill("solid", fgColor=FILL.get(nat, "FFFFFF"))
        ws.cell(row=r, column=3, value=cell.get("unit", ""))
        nat_txt = NATURE_FR.get(nat, nat) + (f" — {cell['sim_kind']}" if cell.get("sim_kind") else "")
        ws.cell(row=r, column=4, value=nat_txt).font = Font(size=9)
        src = cell.get("source")
        comment = cell.get("note") or ""
        if src:
            comment = f"{src.get('title', '')} · publié {src.get('published_at', '')} · {src.get('verification_label', '')}"
            if cell.get("overridden"):
                comment = f"HYPOTHÈSE (valeur sourcée remplacée : {cell.get('original_value')}) — source d'origine : " + comment
            sources_rows.append((f"B{r}", cell, src))
            b.comment = Comment(f"Source : {src.get('title', '')}\n{src.get('url', '')}\nPériode : {src.get('period', '')}\nPublié : {src.get('published_at', '')}", "Desk")
        elif cell.get("unavailable"):
            comment = "Non disponible à la date de l'instantané : " + (cell.get("unavailable_reason") or "")
        ws.cell(row=r, column=5, value=comment).font = Font(size=9)
        ws.cell(row=r, column=5).alignment = Alignment(wrap_text=False)
    ws.freeze_panes = "B4"

    s2 = wb.create_sheet("Sources")
    cols = ["Cellule", "Libellé", "Valeur exportée", "Unité", "Statut", "Identifiant du fait / série", "Source", "URL", "URL archivée",
            "Ancre (bloc)", "Citation", "Période", "Date de publication", "Vérification", "Détail de vérification", "Définition"]
    for i, h in enumerate(cols, 1):
        c = s2.cell(row=1, column=i, value=h)
        c.font = Font(bold=True)
    for k, (addr, cell, src) in enumerate(sources_rows, 2):
        vals = [addr, cell["label"], cell.get("value"), cell.get("unit"),
                "Remplacée par une hypothèse" if cell.get("overridden") else "Liée à la source",
                src.get("id"), src.get("title"), src.get("url"), src.get("archive_url"), src.get("block_id"), src.get("quote"),
                src.get("period"), src.get("published_at"), src.get("verification_label"), src.get("verification_detail"), src.get("definition")]
        for i, v in enumerate(vals, 1):
            s2.cell(row=k, column=i, value=v)
    for i in range(1, len(cols) + 1):
        s2.column_dimensions[get_column_letter(i)].width = 22
    s2.freeze_panes = "A2"

    s3 = wb.create_sheet("Légende")
    s3["A1"] = "Desk V0 — export du modèle"
    s3["A1"].font = Font(bold=True, size=12)
    s3["A2"] = f"Exporté le {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · instantané {snap.get('id')} ({snap.get('cutoff')})"
    s3["A3"] = "Rien de postérieur à la coupure de l'instantané n'est inclus. Les formules sont recalculées par Excel à l'ouverture."
    for i, (k, lbl) in enumerate(NATURE_FR.items(), 5):
        c = s3.cell(row=i, column=1, value=lbl)
        c.fill = PatternFill("solid", fgColor=FILL[k])
    s3.cell(row=11, column=1, value="Simulation : approximation d'identités financières sous hypothèses ; ne déduit aucune réaction de marché.")
    s3.column_dimensions["A"].width = 100
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
