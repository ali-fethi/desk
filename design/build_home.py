"""Construit le Desk « design d'origine » (web/public/dc/) à partir des sources Claude Design (design/src), sans réécrire leur rendu.

Principe : Claude Design possède l'interface, le Desk possède les données. Ce script :
  - reprend tels quels le gabarit, le moteur (support.js), React et les polices, sous leurs noms d'origine ;
  - relie les données du Desk par des liaisons du gabarit ({{ … }}) et l'état du composant, jamais par du texte remplacé
    après rendu (dans un SVG, une valeur passée en liste est rendue en texte nu : le moteur n'ajoute pas de <span>) ;
  - compose la page d'événement et « Mes recherches » uniquement avec des fragments du gabarit d'origine (mêmes styles) ;
  - garde visible la nature de chaque chiffre : vérifié (source), calculé (formule), saisi à la main (non vérifié).
Chaque remplacement est vérifié : si le design change, la construction s'arrête au lieu de deviner.
Le pont de données (méthodes deskBoot, deskVals…) est dans design/dc_bridge.js.

Usage : python design/build_home.py
"""
from __future__ import annotations

import base64
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src" / "Desk v11.dc.html"
EXPORT = ROOT / "Desk_v11.html"
OUT = ROOT.parent / "web" / "public" / "dc"
SP = r"[\s  ]"  # espaces, y compris insécables


def sub(text, old, new, count=1):
    n = text.count(old)
    assert n >= count, f"motif introuvable dans le design ({n}/{count}) : {old[:90]!r}"
    return text.replace(old, new, count)


def rsub(text, pattern, new, count=1):
    out, n = re.subn(pattern, lambda m: new, text, count=count)
    assert n == count, f"motif introuvable dans le design ({n}/{count}) : {pattern[:90]!r}"
    return out


def frag(t, pattern):
    m = re.search(pattern, t)
    assert m, f"fragment introuvable : {pattern[:80]!r}"
    return m.group(0)


def assets():
    s = EXPORT.read_text(encoding="utf-8")
    man = json.loads(re.search(r'<script type="__bundler/manifest">(.*?)</script>', s, re.S).group(1))
    ext = json.loads(re.search(r'<script type="__bundler/ext_resources">(.*?)</script>', s, re.S).group(1))
    OUT.mkdir(parents=True, exist_ok=True)
    for uid, e in man.items():
        b = base64.b64decode(e["data"])
        if str(e.get("compressed")) == "True":
            b = gzip.decompress(b)
        (OUT / uid).write_bytes(b)
    return {r["id"].split("/")[3].split("@")[0]: r["uuid"] for r in ext}


def build():
    react = assets()
    t = SRC.read_text(encoding="utf-8")

    # ------------------------------------------------------------ fragments d'origine (styles exacts du design)
    s0 = t.index('<section id="sec-0"')
    sec0 = t[s0:t.index("</section>", s0)]
    F = {
        "section": frag(t, r'<section id="sec-0" style="[^"]*">').replace('id="sec-0" ', ""),
        "head": frag(sec0, r'<div style="padding:26px 32px 24px;border-bottom:1px solid #F3EAE1">'),
        "labelrow": frag(sec0, r'<div style="display:flex;justify-content:space-between;gap:12px;font-size:12.5px;color:#8C8077">'),
        "h2": frag(sec0, r'<h2 style="[^"]*">'),
        "p": frag(sec0, r'<p style="font:400 18px/1.5[^"]*">'),
        "body": frag(sec0, r'<div style="display:flex;flex-wrap:wrap">'),
        "left": frag(sec0, r'<div style="flex:1 1 360px;max-width:520px[^"]*">'),
        # colonne de droite : mêmes marges que la colonne de gauche d'origine, sans son filet de séparation
        "right": frag(sec0, r'<div style="flex:1 1 360px;max-width:520px[^"]*">').replace("max-width:520px;", "").replace("border-right:1px solid #F3EAE1;", ""),
        "block": '<div style="display:flex;flex-direction:column;gap:10px">',
        "h3": frag(sec0, r'<h3 style="[^"]*"><span style="[^"]*"></span>'),
        "ul": frag(sec0, r'<ul style="[^"]*">'),
        "li": frag(sec0, r'<li style="[^"]*"><span style="[^"]*"></span><span>'),
        "strong": frag(sec0, r'<strong style="[^"]*">'),
        "calcbox": frag(sec0, r'<div style="background:#FFF6EF[^"]*">'),
        "calcl": frag(sec0, r'<span style="display:block;font:500 13px[^"]*">'),
        "calcv": frag(sec0, r'<span style="font:400 19px[^"]*">'),
        "term": frag(sec0, r'<div style="margin-top:12px;background:#FFEBDD[^"]*">'),
        "termname": frag(sec0, r'<span style="font-weight:600;font-size:13.5px">'),
        "termdef": frag(sec0, r'<div style="font-size:14px;line-height:1.55;color:#2A2C31;margin-top:4px">'),
        "readrow": frag(sec0, r'<div style="display:grid;grid-template-columns:repeat\(3[^"]*">'),
        # libellé : deux lignes permises plutôt qu'une coupure (les chiffres du Desk ont des libellés plus longs que ceux de la maquette)
        "readlab": frag(sec0, r'<div style="font-size:12px;color:#8C8077;white-space:nowrap">').replace("white-space:nowrap", "white-space:normal;line-height:1.3"),
        "readval": frag(sec0, r"<div style=\"font:400 clamp\(18px, 1.7vw, 24px\)/1.2 'Newsreader', serif;white-space:nowrap;font-variant-numeric:tabular-nums;color:#D9561C\">"),
        "pill": frag(sec0, r'<button sc-camel-on-click="\{\{ reveal \}\}" style="[^"]*">').replace("{{ reveal }}", "{{ x.go }}")
                .replace("{{ revealLine }}", "{{ x.line }}").replace("{{ revealBg }}", "{{ x.bg }}").replace("{{ revealSh }}", "none").replace("{{ revealFg }}", "{{ x.fg }}"),
        "muted": '<span style="font-size:12px;color:#8C8077;white-space:nowrap">',
    }
    w0 = t.index('<sc-for list="{{ wire }}"')
    wire_tpl = t[w0:t.index("</sc-for>", w0) + len("</sc-for>")]
    p0 = t.index('<sc-for list="{{ oracleParts }}"')
    parts_tpl = t[p0:t.index("</sc-for>", p0) + len("</sc-for>")]
    white_sec = frag(t, r'<section style="background:#FFFFFF;border:1px solid #EADFD4;border-radius:10px;box-shadow:0 1px 0 rgba\(26,20,16,0.03\), 0 1px 2px rgba\(26,20,16,0.04\);padding:20px 24px 8px">')
    sec_title = '<span style="font-size:13.5px;font-weight:500">'

    # ------------------------------------------------------------ en-tête de page
    t = sub(t, '<script src="b3c53632-78dd-4d64-aa39-40d46eaff2a4"></script>',
            f'<script src="{react["react"]}"></script>\n<script src="{react["react-dom"]}"></script>\n'
            '<script src="b3c53632-78dd-4d64-aa39-40d46eaff2a4"></script>\n<title>Desk</title>')

    # ------------------------------------------------------------ gabarit : en-tête, apprentissage masqué
    t = sub(t, '<sc-if value="{{ isCase }}" hint-placeholder-val="{{ false }}">\n        <button sc-camel-on-click="{{ goHome }}"',
            '<sc-if value="{{ showBack }}" hint-placeholder-val="{{ false }}">\n        <button sc-camel-on-click="{{ goHome }}"')
    lex_start = t.index('      <button sc-camel-on-click="{{ goLexique }}"')
    lex_end = t.index("      </button>", lex_start) + len("      </button>")
    t = t[:lex_start] + '<sc-if value="{{ showLearning }}" hint-placeholder-val="{{ false }}">\n' + t[lex_start:lex_end] + "\n      </sc-if>" + t[lex_end:]
    side = t.index('<div style="flex:1 1 340px;min-width:0;display:flex;flex-direction:column;gap:20px">')
    first = t.index("<section", side)
    wsec = t.rindex("<section", side, t.index('<span style="font-size:13.5px;font-weight:500">Le fil</span>', side))
    t = t[:first] + '<sc-if value="{{ showLearning }}" hint-placeholder-val="{{ false }}">\n          ' + t[first:wsec] + "</sc-if>\n\n          " + t[wsec:]

    # ------------------------------------------------------------ accueil : l'événement phare de la veille
    t = sub(t, '<span style="width:6px;height:6px;border-radius:50%;background:#F06A2A;"></span>Dossier en cours</span>',
            '<span style="width:6px;height:6px;border-radius:50%;background:#F06A2A;"></span>{{ leadChip }}</span>')
    t = sub(t, '<span style="white-space:nowrap">Finance de l\'IA</span><span style="white-space:nowrap">4 novembre 2026</span>',
            '<span style="white-space:nowrap">{{ leadTheme }}</span><span style="white-space:nowrap">{{ leadDate }}</span>')
    t = sub(t, ">Oracle lève 20 milliards pour financer ses centres de données</button>", ">{{ leadTitle }}</button>")
    t = sub(t, ">Le capex de l'IA dépasse ce que l'exploitation rapporte. Les 20 milliards levés comblent presque exactement le trou.</p>", ">{{ leadDek }}</p>")
    t = sub(t, 'sc-camel-on-click="{{ openOracle }}"', 'sc-camel-on-click="{{ openLead }}"', 2)
    viz = t.index('<div style="flex:1 1 340px;min-width:0;max-width:480px">')
    viz_in = viz + len('<div style="flex:1 1 340px;min-width:0;max-width:480px">')
    viz_end = t.index("{{ bubCaption }}</div>", viz_in) + len("{{ bubCaption }}</div>")
    lead_figs = (F["readrow"] + '\n<sc-for list="{{ leadFigs }}" as="x" hint-placeholder-count="3"><div style="min-width:0" title="{{ x.title }}">'
                 + F["readlab"] + "{{ x.label }}</div>" + F["readval"].replace("color:#D9561C", "color:{{ x.color }}") + "{{ x.value }}</div></div></sc-for></div>")
    t = (t[:viz_in] + '\n<sc-if value="{{ leadIsOracle }}" hint-placeholder-val="{{ true }}">' + t[viz_in:viz_end] + "</sc-if>"
         + '\n<sc-if value="{{ leadNotOracle }}" hint-placeholder-val="{{ false }}">' + lead_figs + "</sc-if>" + t[viz_end:])
    chart = t.index('<div style="padding:8px 28px 22px;border-top:1px solid #F3EAE1;margin-top:10px">')
    parts_box = t.index('<div style="border-top:1px solid #F3EAE1;padding:6px 20px 10px">', chart)
    t = t[:chart] + '<sc-if value="{{ leadIsOracle }}" hint-placeholder-val="{{ true }}">' + t[chart:parts_box] + "</sc-if>\n          " + t[parts_box:]
    t = sub(t, '<sc-for list="{{ oracleParts }}"', '<sc-for list="{{ leadParts }}"')

    t = rsub(t, r">Trou : 23,68" + SP + r"Md\$</text>", ">{{ gapText }}</text>")
    t = rsub(t, r">Pire trimestre : −11,40</text>", ">{{ worstText }}</text>")
    t = rsub(t, r">31,98</text>", ">{{ cfoBubble }}</text>")
    t = rsub(t, r">Capex 55,66" + SP + r"Md\$ dépensés</text>", ">{{ capexBubble }}</text>")
    t = rsub(t, r">28,50" + SP + r"Md\$ en 3 mois</text>", ">{{ capexQText }}</text>")

    # ------------------------------------------------------------ vue dossier Oracle : chiffres du Desk, nature visible
    def num(key):
        return F["strong"].replace('">', '" title="{{ K.' + key + 'T }}">') + "{{ K." + key + " }}</strong>"
    st = re.escape(F["strong"])
    t = rsub(t, st + r"55,66" + SP + r"Md\$</strong>", num("capex"))
    t = rsub(t, st + r"31,98" + SP + r"Md\$</strong>", num("cfo"))
    t = rsub(t, st + r"28,50" + SP + r"Md\$</strong>", num("capexQ"))
    t = rsub(t, r"31,98 − 55,66 = <span style=\"color:#C2361D\">−23,68" + SP + r"Md\$</span>",
             '{{ K.cfoN }} − {{ K.capexN }} = <span style="color:#C2361D" title="{{ K.fcfT }}">{{ K.fcf }}</span>')
    t = rsub(t, r"il lui manque environ 24" + SP + r"Md\$\.", "il lui manque environ {{ K.gapRound }}.")
    t = rsub(t, r"Réponse : 57" + SP + r"%\. Calcul : 31,98 ÷ 55,66\. Il manque donc environ 24" + SP + r"Md\$,",
             "Réponse : {{ K.cover }}. Calcul : {{ K.cfoN }} ÷ {{ K.capexN }}. Il manque donc environ {{ K.gapRound }},")
    t = rsub(t, r"selon le jour choisi, 11,2" + SP + r"% ou 3,0" + SP + r"%\.", "selon le jour choisi, {{ K.d1 }} ou {{ K.d2 }}.")
    t = rsub(t, st + r"20" + SP + r"Md\$</strong> levés au total", num("total") + " levés au total")
    t = rsub(t, st + r"10" + SP + r"Md\$</strong> en obligations", num("bonds") + " en obligations")
    t = rsub(t, st + r"10" + SP + r"Md\$</strong> en actions vendues " + st + r"116" + SP + r"\$</strong>",
             num("equity") + " en actions vendues " + num("price"))
    t = rsub(t, r"\(130,67 − 116\) ÷ 130,67 = 11,2" + SP + "%", "({{ K.r1N }} − {{ K.priceN }}) ÷ {{ K.r1N }} = {{ K.d1 }}")
    t = rsub(t, r"Clôture du 30 oct\. \(130,67" + SP + r"\$\) : " + st + r"11,2" + SP + r"%</strong>",
             'Clôture du 30 oct. (<span title="{{ K.r1T }}">{{ K.r1 }}</span>) : ' + num("d1"))
    t = rsub(t, r"Clôture du 2 nov\. \(119,59" + SP + r"\$\) : " + st + r"3,0" + SP + r"%</strong>",
             'Clôture du 2 nov. (<span title="{{ K.r2T }}">{{ K.r2 }}</span>) : ' + num("d2") + " " + F["muted"] + "{{ K.r2Warn }}</span>")
    t = rsub(t, r"de décote : 116,00" + SP + r"\$ payés", "de décote : {{ K.price2 }} payés")
    t = rsub(t, r">116" + SP + r"\$ payés<", ">{{ K.price }} payés<")

    # ------------------------------------------------------------ vues composées : événement et « Mes recherches »
    t = sub(t, '<nav style="position:sticky;top:57px', '<sc-if value="{{ hasParts }}" hint-placeholder-val="{{ true }}">\n      <nav style="position:sticky;top:57px')
    nav_end = t.index("</nav>", t.index('<nav style="position:sticky;top:57px')) + len("</nav>")
    t = t[:nav_end] + "\n      </sc-if>" + t[nav_end:]
    pill = F["pill"] + "{{ x.label }}</button>"
    strong_t = F["strong"].replace('">', '" title="{{ x.title }}">')
    readval_c = F["readval"].replace("color:#D9561C", "color:{{ x.color }}")
    # « Apporter un article » : le bloc « Ce que je retiens » d'origine, réutilisé tel quel (zone de texte, libellé, état)
    n0 = t.index('<section style="margin-top:32px;background:#FFFFFF;border:1px solid #EADFD4;border-radius:10px;padding:22px 32px 24px')
    notes_src = t[n0:t.index("</section>", n0) + len("</section>")]
    notes_box = (notes_src.replace(">Ce que je retiens<", ">Apporter un article<").replace("{{ notesSaved }}", "{{ impStatus }}")
                 .replace('value="{{ notes }}"', 'value="{{ impText }}"').replace('sc-camel-on-change="{{ setNotes }}"', 'sc-camel-on-change="{{ setImpText }}"')
                 .replace("Réexplique avec tes mots ce que tu viens de lire.", "Colle ici un article que tu as lu, même d'une publication à laquelle tu es abonné : il reste privé, le Desk le lit, vérifie ce qui peut l'être et le relie à ce qu'il sait.")
                 .replace("margin-top:32px;", "margin-top:28px;"))
    assert notes_box.count("{{ impText }}") == 1 and notes_box.count("{{ setImpText }}") == 1
    notes_box = notes_box.replace("</section>", '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:12px"><sc-for list="{{ impActions }}" as="x" hint-placeholder-count="1">'
                                  + pill + "</sc-for></div></section>"
                                  + '\n          <sc-if value="{{ resHasImports }}" hint-placeholder-val="{{ false }}">'
                                  + white_sec.replace("padding:20px 24px 8px", "padding:12px 12px 8px;margin-top:20px")
                                  + '<div style="padding:8px 8px 0">' + sec_title + "Articles apportés</span></div>"
                                  + parts_tpl.replace('list="{{ oracleParts }}"', 'list="{{ resImports }}"') + "</section></sc-if>")
    event_view = f'''
      <sc-if value="{{{{ isEvent }}}}" hint-placeholder-val="{{{{ false }}}}">
          {F["section"].replace("<section ", '<section id="sec-0" ')}
            {F["head"]}
              {F["labelrow"]}<span>{{{{ evLabel }}}}</span><span style="color:#D9561C;white-space:nowrap">{{{{ evMark }}}}</span></div>
              {F["h2"]}{{{{ evH2 }}}}</h2>
              {F["p"]}{{{{ evLede }}}}</p>
            </div>
            {F["body"]}
              {F["left"]}
                <sc-for list="{{{{ evBlocks }}}}" as="b" hint-placeholder-count="2">{F["block"]}{F["h3"]}{{{{ b.title }}}}</h3>{F["ul"]}{F["li"]}{{{{ b.text }}}}</span></li></ul></div></sc-for>
                <sc-if value="{{{{ evHasComprendre }}}}" hint-placeholder-val="{{{{ false }}}}">{F["block"]}{F["h3"]}Comprendre</h3>{F["muted"]}{{{{ evAngle }}}}</span>{F["ul"]}
                  <sc-for list="{{{{ evComprendre }}}}" as="x" hint-placeholder-count="2">{F["li"]}{F["strong"]}{{{{ x.titre }}}}</strong> {{{{ x.texte }}}}</span></li></sc-for></ul></div></sc-if>
                <sc-if value="{{{{ evHasFigs }}}}" hint-placeholder-val="{{{{ true }}}}">{F["block"]}{F["h3"]}{{{{ evFigsTitle }}}}</h3>{F["ul"]}
                  <sc-for list="{{{{ evFigs }}}}" as="x" hint-placeholder-count="3">{F["li"]}{strong_t}{{{{ x.value }}}}</strong> {{{{ x.label }}}} {F["muted"]}{{{{ x.nature }}}}</span></span></li></sc-for></ul></div></sc-if>
                <sc-if value="{{{{ evHasCalcs }}}}" hint-placeholder-val="{{{{ false }}}}">{F["block"]}{F["h3"]}Le calcul</h3>
                  <sc-for list="{{{{ evCalcs }}}}" as="x" hint-placeholder-count="1">{F["calcbox"]}{F["calcl"]}{{{{ x.label }}}} = {{{{ x.formula }}}}</span>{F["calcv"]}{{{{ x.value }}}}</span></div></sc-for></div></sc-if>
              </div>
              {F["right"]}
                <sc-if value="{{{{ evHasFigs }}}}" hint-placeholder-val="{{{{ true }}}}">{F["readrow"]}<sc-for list="{{{{ evTop }}}}" as="x" hint-placeholder-count="3"><div style="min-width:0" title="{{{{ x.title }}}}">{F["readlab"]}{{{{ x.label }}}}</div>{readval_c}{{{{ x.value }}}}</div></div></sc-for></div></sc-if>
                <sc-if value="{{{{ evHasMech }}}}" hint-placeholder-val="{{{{ false }}}}"><iframe src="{{{{ evMechSrc }}}}" title="Mécanisme de l'événement" style="display:block;width:100%;border:0;margin-top:18px;height:{{{{ evMechH }}}}"></iframe></sc-if>
                <sc-if value="{{{{ evHasMech2 }}}}" hint-placeholder-val="{{{{ false }}}}"><iframe src="{{{{ evMech2Src }}}}" title="Second visuel de l'événement" style="display:block;width:100%;border:0;margin-top:18px;height:{{{{ evMech2H }}}}"></iframe></sc-if>
                <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:18px"><sc-for list="{{{{ evActions }}}}" as="x" hint-placeholder-count="3">{pill}</sc-for></div>
                <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:12px"><sc-for list="{{{{ evGestures }}}}" as="x" hint-placeholder-count="3">{pill}</sc-for></div>
              </div>
            </div>
            <sc-if value="{{{{ evHasCaveat }}}}" hint-placeholder-val="{{{{ false }}}}">{F["term"].replace("margin-top:12px;", "")}<div>{F["termname"]}À savoir</span></div>{F["termdef"]}{{{{ evCaveat }}}}</div></div></sc-if>
          </section>
          <sc-if value="{{{{ evHasData }}}}" hint-placeholder-val="{{{{ false }}}}">
          {white_sec.replace("padding:20px 24px 8px", "padding:20px 24px 18px;margin-top:20px")}
            <div style="display:flex;justify-content:space-between;align-items:baseline">{sec_title}Explorer les données</span>{F["muted"]}{{{{ evDataNote }}}}</span></div>
            <iframe src="{{{{ evExploreSrc }}}}" title="Explorer les données de l'événement" style="display:block;width:100%;border:0;margin-top:12px;height:{{{{ evExploreH }}}}"></iframe>
          </section></sc-if>
          <sc-if value="{{{{ stShow }}}}" hint-placeholder-val="{{{{ false }}}}">
          {F["section"].replace("<section ", '<section id="sec-histoire" ').replace('style="', 'style="margin-top:20px;', 1)}
            {F["head"]}
              {F["labelrow"]}<span>{{{{ stLabel }}}}</span><span style="color:#D9561C;white-space:nowrap">{{{{ stMark }}}}</span></div>
              {F["h2"]}{{{{ stH2 }}}}</h2>
              {F["p"]}{{{{ stLede }}}}</p>
            </div>
            {F["body"]}
              {F["left"]}
                <sc-for list="{{{{ stBlocks }}}}" as="b" hint-placeholder-count="2">{F["block"]}{F["h3"]}{{{{ b.title }}}}</h3>{F["ul"]}
                  <sc-for list="{{{{ b.items }}}}" as="x" hint-placeholder-count="2">{F["li"]}{{{{ x.text }}}} {F["muted"]}{{{{ x.nature }}}}</span></span></li></sc-for></ul></div></sc-for>
              </div>
              {F["right"]}
                <sc-if value="{{{{ stHasMech }}}}" hint-placeholder-val="{{{{ false }}}}"><iframe src="{{{{ stMechSrc }}}}" title="Chronologie de l'histoire" style="display:block;width:100%;border:0;height:{{{{ thMechH }}}}"></iframe></sc-if>
                <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:18px"><sc-for list="{{{{ stActions }}}}" as="x" hint-placeholder-count="1">{pill}</sc-for></div>
              </div>
            </div>
            <sc-if value="{{{{ stHasAlert }}}}" hint-placeholder-val="{{{{ false }}}}">{F["term"].replace("margin-top:12px;", "")}<div>{F["termname"]}À savoir</span></div>{F["termdef"]}{{{{ stAlert }}}}</div></div></sc-if>
          </section></sc-if>
          <sc-if value="{{{{ invShow }}}}" hint-placeholder-val="{{{{ false }}}}">
          {F["section"].replace("<section ", '<section id="sec-enquete" ').replace('style="', 'style="margin-top:20px;', 1)}
            {F["head"]}
              {F["labelrow"]}<span>{{{{ invLabel }}}}</span><span style="color:#D9561C;white-space:nowrap">{{{{ invMark }}}}</span></div>
              {F["h2"]}{{{{ invH2 }}}}</h2>
              {F["p"]}{{{{ invLede }}}}</p>
            </div>
            {F["body"]}
              {F["left"]}
                <sc-for list="{{{{ invQs }}}}" as="b" hint-placeholder-count="2">{F["block"]}{F["h3"]}{{{{ b.title }}}}</h3>{F["ul"]}
                  <sc-for list="{{{{ b.items }}}}" as="x" hint-placeholder-count="2">{F["li"]}<span title="{{{{ x.title }}}}">{{{{ x.text }}}}</span> {F["muted"]}{{{{ x.nature }}}}</span></span></li></sc-for></ul></div></sc-for>
                <sc-if value="{{{{ invHasSteps }}}}" hint-placeholder-val="{{{{ false }}}}">{F["block"]}{F["h3"]}{{{{ invStepsTitle }}}}</h3>{F["ul"]}
                  <sc-for list="{{{{ invSteps }}}}" as="x" hint-placeholder-count="3">{F["li"]}{{{{ x.text }}}} {F["muted"]}{{{{ x.nature }}}}</span></span></li></sc-for></ul></div></sc-if>
                <sc-if value="{{{{ invHasSources }}}}" hint-placeholder-val="{{{{ false }}}}">{F["block"]}{F["h3"]}Sources consultées</h3>{F["ul"]}
                  <sc-for list="{{{{ invSources }}}}" as="x" hint-placeholder-count="3">{F["li"]}{{{{ x.text }}}} {F["muted"]}{{{{ x.nature }}}}</span></span></li></sc-for></ul></div></sc-if>
              </div>
              {F["right"]}
                <sc-if value="{{{{ invHasTop }}}}" hint-placeholder-val="{{{{ false }}}}">{F["readrow"]}<sc-for list="{{{{ invTop }}}}" as="x" hint-placeholder-count="3"><div style="min-width:0" title="{{{{ x.title }}}}">{F["readlab"]}{{{{ x.label }}}}</div>{readval_c}{{{{ x.value }}}}</div></div></sc-for></div></sc-if>
                <sc-if value="{{{{ invHasMech }}}}" hint-placeholder-val="{{{{ false }}}}"><iframe src="{{{{ invMechSrc }}}}" title="Représentation de l'enquête" style="display:block;width:100%;border:0;margin-top:18px;height:{{{{ invMechH }}}}"></iframe></sc-if>
                <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:18px"><sc-for list="{{{{ invActions }}}}" as="x" hint-placeholder-count="1">{pill}</sc-for></div>
              </div>
            </div>
            <sc-if value="{{{{ invHasMissing }}}}" hint-placeholder-val="{{{{ false }}}}">{F["term"].replace("margin-top:12px;", "")}<div>{F["termname"]}Ce qui manque pour trancher</span></div>{F["termdef"]}{{{{ invMissing }}}}</div></div></sc-if>
          </section></sc-if>
          <sc-if value="{{{{ evHasLinks }}}}" hint-placeholder-val="{{{{ false }}}}">
          {white_sec.replace("padding:20px 24px 8px", "padding:20px 24px 8px;margin-top:20px")}
            <div style="display:flex;justify-content:space-between;align-items:baseline">{sec_title}Liens avec le fil</span></div>
            {wire_tpl.replace('list="{{ wire }}"', 'list="{{ evLinks }}"')}
          </section></sc-if>
      </sc-if>
      <sc-if value="{{{{ isThread }}}}" hint-placeholder-val="{{{{ false }}}}">
          <sc-if value="{{{{ isThread }}}}" hint-placeholder-val="{{{{ false }}}}">
          {F["section"].replace("<section ", '<section id="sec-0" ').replace('style="', 'style="margin-top:28px;', 1)}
            {F["head"]}
              {F["labelrow"]}<span>{{{{ stLabel }}}}</span><span style="color:#D9561C;white-space:nowrap">{{{{ stMark }}}}</span></div>
              {F["h2"]}{{{{ stH2 }}}}</h2>
              {F["p"]}{{{{ stLede }}}}</p>
            </div>
            {F["body"]}
              {F["left"]}
                <sc-for list="{{{{ stBlocks }}}}" as="b" hint-placeholder-count="2">{F["block"]}{F["h3"]}{{{{ b.title }}}}</h3>{F["ul"]}
                  <sc-for list="{{{{ b.items }}}}" as="x" hint-placeholder-count="2">{F["li"]}{{{{ x.text }}}} {F["muted"]}{{{{ x.nature }}}}</span></span></li></sc-for></ul></div></sc-for>
              </div>
              {F["right"]}
                <sc-if value="{{{{ stHasMech }}}}" hint-placeholder-val="{{{{ false }}}}"><iframe src="{{{{ stMechSrc }}}}" title="Chronologie de l'histoire" style="display:block;width:100%;border:0;height:{{{{ thMechH }}}}"></iframe></sc-if>
                <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:18px"><sc-for list="{{{{ stActions }}}}" as="x" hint-placeholder-count="1">{pill}</sc-for></div>
              </div>
            </div>
            <sc-if value="{{{{ stHasAlert }}}}" hint-placeholder-val="{{{{ false }}}}">{F["term"].replace("margin-top:12px;", "")}<div>{F["termname"]}À savoir</span></div>{F["termdef"]}{{{{ stAlert }}}}</div></div></sc-if>
          </section></sc-if>

          {white_sec.replace("padding:20px 24px 8px", "padding:20px 24px 8px;margin-top:20px")}
            <div style="display:flex;justify-content:space-between;align-items:baseline">{sec_title}Les épisodes</span>{F["muted"]}{{{{ thCount }}}}</span></div>
            {wire_tpl.replace('list="{{ wire }}"', 'list="{{ thEpisodes }}"')}
          </section>
          <sc-if value="{{{{ thHasLinks }}}}" hint-placeholder-val="{{{{ false }}}}">
          {white_sec.replace("padding:20px 24px 8px", "padding:20px 24px 8px;margin-top:20px")}
            <div style="display:flex;justify-content:space-between;align-items:baseline">{sec_title}Liens avec d'autres histoires</span></div>
            {wire_tpl.replace('list="{{ wire }}"', 'list="{{ thLinks }}"')}
          </section></sc-if>
      </sc-if>
      <sc-if value="{{{{ isResearch }}}}" hint-placeholder-val="{{{{ false }}}}">
          {notes_box}
          {white_sec.replace("padding:20px 24px 8px", "padding:20px 24px 8px;margin-top:28px")}
            <div style="display:flex;justify-content:space-between;align-items:baseline">{sec_title}Recherches sauvegardées</span>{F["muted"]}{{{{ resCount }}}}</span></div>
            {wire_tpl.replace('list="{{ wire }}"', 'list="{{ resSaved }}"')}
          </section>
          {white_sec.replace("padding:20px 24px 8px", "padding:12px 12px 8px;margin-top:20px")}
            <div style="padding:8px 8px 0">{sec_title}Questions posées au professeur</span></div>
            {parts_tpl.replace('list="{{ oracleParts }}"', 'list="{{ resQuestions }}"')}
          </section>
          {white_sec.replace("padding:20px 24px 8px", "padding:12px 12px 8px;margin-top:20px")}
            <div style="padding:8px 8px 0">{sec_title}Consultés récemment</span></div>
            {parts_tpl.replace('list="{{ oracleParts }}"', 'list="{{ resViewed }}"')}
          </section>
      </sc-if>
'''
    pend = t.index('<sc-for list="{{ pending }}"')
    t = t[:pend] + event_view + "\n      " + t[pend:]
    notes = t.index('<section style="margin-top:32px;background:#FFFFFF;border:1px solid #EADFD4;border-radius:10px;padding:22px 32px 24px')
    notes_end = t.index("</section>", notes) + len("</section>")
    t = t[:notes] + '<sc-if value="{{ showNotes }}" hint-placeholder-val="{{ true }}">' + t[notes:notes_end] + "</sc-if>" + t[notes_end:]
    # accueil : « Histoires suivies », juste avant le fil d'origine (même composant que le fil)
    fil = t.index('<span style="font-size:13.5px;font-weight:500">Le fil</span>')
    fil_sec = t.rindex("<section", 0, fil)
    t = (t[:fil_sec] + '<sc-if value="{{ homeHasThreads }}" hint-placeholder-val="{{ false }}">'
         + white_sec.replace("padding:20px 24px 8px", "padding:20px 24px 8px;margin-bottom:20px")
         + '<div style="display:flex;justify-content:space-between;align-items:baseline">' + sec_title + "Histoires suivies</span></div>"
         + wire_tpl.replace('list="{{ wire }}"', 'list="{{ homeThreads }}"') + "</section></sc-if>\n          " + t[fil_sec:])
    # accueil : le fil passe dans la colonne principale, sous la une (sinon la colonne gauche reste vide sous l'article à la une,
    # les panneaux d'apprentissage d'origine étant masqués) ; la colonne de droite garde les histoires suivies
    side = t.index('<div style="flex:1 1 340px;min-width:0;display:flex;flex-direction:column;gap:20px">')
    lead_start = t.rindex("<section", 0, side)
    lead_html = t[lead_start:side].rstrip()
    fil_label = t.index('<span style="font-size:13.5px;font-weight:500">Le fil</span>', side)
    fil_start = t.rindex("<section", side, fil_label)
    fil_end = t.index("</section>", fil_label) + len("</section>")
    fil_html = t[fil_start:fil_end]
    lead_html = lead_html.replace('<section style="flex:2 1 660px;min-width:0;', '<section style="', 1)
    t = (t[:lead_start] + '<div style="flex:2 1 660px;min-width:0;display:flex;flex-direction:column;gap:20px">\n          ' + lead_html
         + "\n          " + fil_html + "\n        </div>\n\n        " + t[side:fil_start] + t[fil_end:])

    # alerte de veille (sante.health) : en tête de la colonne principale quand aucun passage n'a réussi depuis plus de 6 h ;
    # l'en-tête du fil dit l'heure du dernier passage réussi et ce qu'il a publié (« rien de nouveau » n'est pas une panne)
    wrap = '<div style="flex:2 1 660px;min-width:0;display:flex;flex-direction:column;gap:20px">'
    t = sub(t, wrap, wrap + '\n          <sc-if value="{{ homeAlert }}" hint-placeholder-val="{{ false }}"><div role="status" style="background:#FFF1EA;border:1px solid #F2C9B5;'
            'border-left:3px solid #C2361D;border-radius:10px;padding:14px 18px;font-size:14px;line-height:1.5;color:#1A1410">'
            '<div style="font-weight:500;margin-bottom:2px">{{ homeAlertTitle }}</div><div style="color:#4A3F37">{{ homeAlertText }}</div>'
            '<div style="font-size:12px;color:#8C8077;margin-top:6px">{{ homeAlertMeta }}</div></div></sc-if>')
    t = sub(t, '<span style="font-size:13.5px;font-weight:500">Le fil</span>',
            '<span style="font-size:13.5px;font-weight:500">Le fil</span><span style="font-size:12px;color:#8C8077">{{ filStatus }}</span>')

    # ------------------------------------------------------------ script : pont de données (état du composant)
    t = sub(t, "class Component extends DCLogic {", (ROOT / "dc_bridge.js").read_text(encoding="utf-8") + "\nclass Component extends DCLogic {\n"
            + (ROOT / "dc_methods.js").read_text(encoding="utf-8"))
    t = sub(t, "  componentDidMount() {\n", "  componentDidMount() {\n    this.deskBoot();\n")
    t = sub(t, "    const s = this.state;\n    const isHome = s.view === \"home\";",
            "    const s = this.state;\n    const DK = s.desk;\n    const isHome = s.view === \"home\" && !!DK;")
    t = sub(t, "isHome, isCase: !isHome, isOracle: isOracle,",
            "isHome, isCase: !!DK && (s.view === \"case\" || s.view === \"event\" || s.view === \"research\" || s.view === \"thread\"), isOracle: s.view === \"case\" && isOracle,")
    t = sub(t, '''    const wire = ["fed", "svb"].map(id => {
      const c = CASES[id];
      return { theme: c.theme, date: c.date, title: c.title, dek: c.dek, spark: !!c.spark, go: () => this.openCase(id), status: "en préparation", statusFg: "#A89A8E" };
    });''', "    const wire = this.deskWire();")
    t = sub(t, "      tape: [...TAPE, ...TAPE],\n", "")
    # valeurs du Desk en fin d'objet : elles priment sur les valeurs écrites en dur du design
    t = sub(t, "this.ask(`Explique-moi simplement : « ${t} »`); }\n    };", "this.ask(`Explique-moi simplement : « ${t} »`); },\n      ...this.deskVals(), ...this.deskCaseVals()\n    };")
    t = sub(t, "readF: fmt(h ? h.o - h.c : -23.68)", "readF: fmt(h ? h.o - h.c : deskV(\"c_o_fcf_fy26\"))")
    t = sub(t, "readC: fmt(h ? h.c : 55.66), readO: fmt(h ? h.o : 31.98)", "readC: fmt(h ? h.c : deskV(\"o_capex_fy26\")), readO: fmt(h ? h.o : deskV(\"o_cfo_fy26\"))")
    t = sub(t, "const g = s.guess, diff = Math.abs(g - 57);", "const g = s.guess, diff = Math.abs(g - deskV(\"c_o_cfo_cover_fy26\"));")
    t = sub(t, "verdictTitle: diff <= 5 ? \"Bien vu.\" : g > 57 ?", "verdictTitle: diff <= 5 ? \"Bien vu.\" : g > deskV(\"c_o_cfo_cover_fy26\") ?")
    t = sub(t, "guessMd: fmt(55.66 * g / 100)", "guessMd: fmt(deskV(\"o_capex_fy26\") * g / 100)")
    t = sub(t, "const pd = Math.abs(s.pred - 28.5);", "const pd = Math.abs(s.pred - deskV(\"o_capex_q1fy27\"));")
    t = sub(t, "predTitle: pd <= 2 ? \"Dans le mille.\" : s.pred < 28.5 ?", "predTitle: pd <= 2 ? \"Dans le mille.\" : s.pred < deskV(\"o_capex_q1fy27\") ?")
    t = sub(t, "predText: `Le capex du T1 27 atteint 28,50 Md$ (tu avais prédit", "predText: `Le capex du T1 27 atteint ${fmt(deskV(\"o_capex_q1fy27\"))} (tu avais prédit")
    t = sub(t, "const p = s.refP, dec = (p - 116) / p * 100;", "const p = s.refP, dec = (p - deskV(\"o_eq_price\")) / p * 100;")
    t = sub(t, "paidPos: pos(116) + \"%\"", "paidPos: pos(deskV(\"o_eq_price\")) + \"%\"")
    t = sub(t, "snapA: pos(119.59) + \"%\", snapB: pos(130.67) + \"%\"", "snapA: pos(REFS[1].p) + \"%\", snapB: pos(REFS[0].p) + \"%\"")
    t = sub(t, "let v = Math.max(116.5, +e.target.value);", "let v = Math.max(deskV(\"o_eq_price\") + 0.5, +e.target.value);")
    t = sub(t, "bubCaption: BUB[s.bub || \"none\"],", "bubCaption: this.deskBub(s.bub || \"none\"),")
    t = sub(t, "      return { label, go: () => written ? this.openCase(id, i) : this.openCase(id),",
            "      return { label, go: () => (id === \"oracle\" && i >= 2) ? this.deskChapter(i) : written ? this.openCase(id, i) : this.openCase(id),")
    t = sub(t, "const written = i < CASES[id].written,", "const written = id === \"oracle\" || i < CASES[id].written,")
    t = sub(t, "    const pending = C.parts.map((label, i) => ({ label, num: i + 1 })).slice(C.written);",
            "    const pending = s.view === \"case\" && s.caseId !== \"oracle\" ? C.parts.map((label, i) => ({ label, num: i + 1 })).slice(C.written) : [];")
    t = sub(t, "      caseTheme: C.theme, caseDate: C.date, caseTitle: C.title, caseDek: C.dek,",
            "      caseTheme: C.theme, caseDate: C.date, caseTitle: C.title, caseDek: C.dek,")
    t = sub(t, "      notes: s.notes, setNotes: e => this.setState({ notes: e.target.value }), notesSaved: \"\",",
            "      notes: s.view === \"event\" ? (s.evNote || \"\") : s.notes, setNotes: e => s.view === \"event\" ? this.deskNote(e.target.value) : this.setState({ notes: e.target.value }), notesSaved: s.view === \"event\" ? (s.evNoteSaved || \"\") : \"\",")
    t = sub(t, "  openCase(caseId, part) {\n    this.setState({ view: \"case\", caseId,",
            "  openCase(caseId, part) {\n    if (location.hash !== \"#/dossier/\" + caseId) history.pushState(null, \"\", \"#/dossier/\" + caseId);\n    this.setState({ view: \"case\", caseId,")
    t = sub(t, "  goHome(anchor) {\n    this.setState({ view: \"home\",",
            "  goHome(anchor) {\n    if (location.hash && location.hash !== \"#/\") history.pushState(null, \"\", \"#/\");\n    this.setState({ view: \"home\",")
    ask_start = t.index("    let answer;\n    try {\n      answer = await window.claude.complete(")
    ask_end = t.index("    this.setState(s => ({ messages: [...s.messages, { role: \"prof\"", ask_start)
    t = t[:ask_start] + "    const answer = await this.deskAsk(q, convo);\n" + t[ask_end:]

    # ligne de métadonnées du fil : l'attribution peut être longue, elle passe à la ligne au lieu de déborder sur mobile
    t = sub(t, '<span style="white-space:nowrap">{{ c.theme }}, {{ c.date }}</span><span style="flex:none;white-space:nowrap">{{ c.status }}</span>',
            '<span style="min-width:0">{{ c.theme }}, {{ c.date }}</span><span style="min-width:0;max-width:100%">{{ c.status }}</span>', 6)
    # sur un téléphone, l'étiquette de chaque partie (« ce qui manque », « notion ») écrase le titre : on la masque sous 520 px
    t = sub(t, '<span style="font-size:12px;white-space:nowrap;color:{{ p.stFg }}">{{ p.status }}</span>',
            '<span class="dc-plab" style="font-size:12px;white-space:nowrap;color:{{ p.stFg }}">{{ p.status }}</span>', 4)
    t = sub(t, "<style>\nbody{margin:0;", "<style>\n@media (max-width:520px){.dc-plab{display:none}}\nbody{margin:0;")
    (OUT / "index.html").write_text(t, encoding="utf-8")
    print(f"écrit {OUT / 'index.html'} ({len(t)} caractères)")


if __name__ == "__main__":
    build()
