"""Construit l'article interactif Nvidia (web/public/dc/article-nvidia.html) à partir du gabarit Claude Design repris tel quel
(design/src/Desk Article Nvidia.template.html), des ressources de l'accueil (moteur support.js, React, polices locales) et de la logique
du Desk (design/article_logic.js + web/src/live/models.js).

Chaque modification du gabarit est listée ici et vérifiée (le motif doit exister). Elles ne changent pas l'apparence ; elles :
- branchent les chiffres écrits en dur sur les données du Desk ;
- corrigent les calculs faux du design (EBITDA implicite, lecture inverse sans flux, « −80 Md$ ») et étiquettent l'écart pondéré comme
  découlant des réglages ;
- corrigent les chevauchements (titres des scénarios, grand « Md$ », « ? » des boutons du professeur) ;
- rendent les effets de survol (attribut style-hover, ignoré par le moteur) par une règle CSS équivalente.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "web" / "public" / "dc"


def sub(t, old, new, count=1):
    n = t.count(old)
    assert n == count, f"motif introuvable dans le gabarit ({n}/{count}) : {old[:100]!r}"
    return t.replace(old, new)


def build():
    t = (ROOT / "src" / "Desk Article Nvidia.template.html").read_text(encoding="utf-8")
    home = (OUT / "index.html").read_text(encoding="utf-8")
    head = home[:home.index("<x-dc>")].replace("<title>Desk</title>", "<title>Sans Jensen Huang, que vaut Nvidia ? — Desk</title>")
    fonts = re.search(r"<style>/\* cyrillic-ext \*/.*?</style>", home, re.S).group(0)   # polices locales de l'accueil (mêmes familles)

    # 1. polices : les mêmes familles, servies en local comme pour l'accueil, au lieu de Google Fonts
    t = re.sub(r'<link href="https://fonts\.googleapis\.com/css2\?[^"]*" rel="stylesheet">', lambda m: fonts, t, count=1)
    # 2. liens de l'en-tête : vers l'accueil du Desk
    t = sub(t, 'href="Desk v11.dc.html"', 'href="/dc/"', 2)
    # 3. bandeau : l'écart découle des réglages ; la réaction du marché est un rendement anormal sur la fenêtre d'événement
    t = sub(t, '{{ expTxt }}</span> exposés à Huang</span>', '{{ expTxt }}</span> {{ expLabel }}</span>')
    t = sub(t, 'Marché le 13 nov. : <span style="color:#B4440F;font-weight:600">−80 Md$</span>', '{{ mktLabel }} <span style="color:#B4440F;font-weight:600">{{ mktTxt }}</span>')
    # 4. légende de provenance : chiffres du Desk
    t = sub(t, '<span style="font-weight:500;border-bottom:1.5px solid #1A1410;color:#1A1410">162,85 $</span>', '<span style="font-weight:500;border-bottom:1.5px solid #1A1410;color:#1A1410">{{ px }}</span>')
    t = sub(t, '<span style="color:#B4440F;font-weight:600">202 Md$</span>calculé à partir des faits', '<span style="color:#B4440F;font-weight:600">{{ legendCalc }}</span>calculé à partir des faits')
    # 5. fiche du 13 nov. : chiffres du Desk ; « Valeur effacée ≈ 80 Md$ » remplacé par le rendement anormal
    t = sub(t, "L'action recule de <span style=\"font-weight:500;border-bottom:1.5px solid #1A1410\">2,01 %</span> et clôture à <span style=\"font-weight:500;border-bottom:1.5px solid #1A1410\">162,85 $</span>",
            "L'action recule de <span style=\"font-weight:500;border-bottom:1.5px solid #1A1410\">{{ chg13 }}</span> et clôture à <span style=\"font-weight:500;border-bottom:1.5px solid #1A1410\">{{ px }}</span>")
    t = sub(t, "d'environ <span style=\"font-weight:500;border-bottom:1.5px solid #1A1410\">3 925 Md$</span>.</p>", "d'environ <span style=\"font-weight:500;border-bottom:1.5px solid #1A1410\">{{ capTxt }}</span>.</p>")
    t = sub(t, 'Valeur effacée : <span style="color:#B4440F;font-weight:600">≈ 80 Md$</span>', 'Veille, 12 nov. : <span style="color:#B4440F;font-weight:600">−{{ chg12 }}</span>')
    # 6. fiche valorisation : vrai EBITDA, et passage VE → capitalisation par la trésorerie nette (au lieu de 3 925 ÷ 19,4)
    t = sub(t, '<span style="font-weight:500;border-bottom:1.5px solid #1A1410">19,4×</span> l\'', '<span style="font-weight:500;border-bottom:1.5px solid #1A1410">{{ multTxt }}</span> l\'')
    t = sub(t, 'un EBITDA en hausse de <span style="font-weight:500;border-bottom:1.5px solid #1A1410">52 %</span> sur un an.', 'un EBITDA en hausse de <span style="font-weight:500;border-bottom:1.5px solid #1A1410">{{ growthTxt }}</span> sur un an.')
    t = sub(t, 'EBITDA implicite : 3 925 ÷ 19,4 = <span style="color:#B4440F;font-weight:600">202 Md$</span>', '{{ ebitdaLine }}')
    # 7. fiche trimestre : chiffres déposés
    t = sub(t, '<span style="font-weight:600">Trimestre clos le 26 juil.</span>', '<span style="font-weight:600">{{ qDate }}</span>')
    t = sub(t, '<span style="font-weight:500;border-bottom:1.5px solid #1A1410">96,2 Md$</span> de chiffre d\'affaires, <span style="font-weight:500;border-bottom:1.5px solid #1A1410">66,2 %</span> de',
            '<span style="font-weight:500;border-bottom:1.5px solid #1A1410">{{ qRev }}</span> de chiffre d\'affaires, <span style="font-weight:500;border-bottom:1.5px solid #1A1410">{{ qMargin }}</span> de')
    # 8. nouvelle fiche « Réaction du marché » (style des fiches existantes) : méthode du rendement anormal et ses limites
    card = ('<div style="background:#FFFFFF;border:1px solid #EADFD4;border-radius:10px;padding:16px 18px;display:flex;flex-direction:column;gap:8px">'
            '<div style="display:flex;justify-content:space-between;gap:8px;font-size:12px"><span style="font-weight:600">Réaction du marché</span>'
            '<span style="color:#B4440F;border:1px solid #F3D0B8;border-radius:999px;padding:1px 8px;white-space:nowrap">Calculé</span></div>'
            '<p style="margin:0;font:400 15.5px/1.5 \'Newsreader\', serif;text-wrap:pretty">{{ reactLine }}</p>'
            '<button onClick="{{ tg.react }}" style="cursor:help;align-self:flex-start;border:0;background:transparent;padding:0;font:400 12.5px \'Geist\', sans-serif;color:#5C524A;border-bottom:1px dotted #B4440F">Méthode et limites</button>'
            '<sc-if value="{{ op.react }}" hint-placeholder-val="{{ false }}"><div style="background:#FFF6EF;border-radius:8px;padding:8px 10px;font-size:13px;line-height:1.5;animation:rise .2s">{{ reactBody }} {{ def.react }} '
            'Le bêta n\'est pas estimé (pas d\'historique de cours), d\'autres nouvelles ont pu tomber ces jours-là, et Nvidia pèse elle-même dans l\'indice et le fonds sectoriel.</div></sc-if>'
            '</div>\n        ')
    anchor = '<div style="background:#FFFFFF;border:1px solid #EADFD4;border-radius:10px;padding:16px 18px;display:flex;flex-direction:column;gap:8px">\n          <div style="display:flex;justify-content:space-between;gap:8px;font-size:12px"><span style="font-weight:600">Valorisation</span>'
    t = sub(t, anchor, card + anchor)
    # 9. bloc sombre : capitalisation du Desk ; grand nombre sur une ligne (chevauchement du « Md$ ») ; sous-titre qui dit d'où vient l'écart
    t = sub(t, 'Quelle part des 3 925 Md$ dépend de Huang ?', 'Quelle part des {{ capTxt }} dépend de Huang ?')
    t = sub(t, "letter-spacing:-0.03em;color:#FFB07A;font-variant-numeric:tabular-nums\">{{ expTxt }}</span>",
            "letter-spacing:-0.03em;color:#FFB07A;font-variant-numeric:tabular-nums;white-space:nowrap\">{{ expTxt }}</span>")
    t = sub(t, '<span style="font-size:15px;color:#E2D6CB">soit {{ expPct }} de la capitalisation</span>', '<span style="font-size:15px;color:#E2D6CB">{{ expSub }}</span>')
    # 10. section 1 : la phrase et la note disent ce que le calcul mesure (avec les flux) et ce qu'il ignore
    t = sub(t, "Pour justifier 19,4×, l'EBITDA doit croître de <span style=\"color:#B4440F;font-weight:500\">{{ gETxt }} par an</span>",
            "Avec la trésorerie produite en route, le prix est compatible avec un EBITDA qui croît de <span style=\"color:#B4440F;font-weight:500\">{{ gETxt }} par an</span>")
    t = sub(t, "puis être valorisé <span", "puis une sortie à <span")
    t = sub(t, "Calcul simplifié : on traite la capitalisation comme la valeur de l'entreprise et on ignore la trésorerie versée entre-temps. On suppose que la marge d'EBITDA suit la marge opérationnelle.", "{{ s1Note }}")
    t = sub(t, "On le lit à l'envers : quelle croissance faut-il pour que payer 19,4× aujourd'hui reste raisonnable ?", "On le lit à l'envers : quelle croissance rend le prix d'aujourd'hui cohérent, sous des hypothèses que tu règles ?")
    t = sub(t, "<span style=\"color:#B5A79A\">1</span> Ce que 19,4× suppose sur l'avenir", "<span style=\"color:#B5A79A\">1</span> Ce que {{ multTxt }} suppose sur l'avenir")
    t = sub(t, "1 · Ce que 19,4× suppose", "1 · Ce que {{ multTxt }} suppose")
    # 11. section 3 : la méthode des scénarios (même DCF, chaque risque compté une fois) ; repères de l'échelle
    t = re.sub(r'Chaque valeur = EBITDA <span style="color:#B4440F;font-weight:500">202 Md\$</span> × effet sur la croissance × \(marge ÷ <span style="font-weight:500;border-bottom:1\.5px solid #1A1410">66,2 %</span>\) × multiple\. Continuité réglée par défaut sur le prix actuel\.',
               "{{ s3Intro }}", t, count=1)
    assert "{{ s3Intro }}" in t, "introduction des scénarios introuvable"
    t = sub(t, ">avant le 13 nov.</text>", ">{{ preLab }}</text>")
    t = sub(t, ">aujourd'hui 3 925</text>", ">{{ nowLab }}</text>")
    # 12. chevauchements : titres des scénarios (le bloc titre prend la largeur disponible) ; « ? » des boutons du professeur
    t = sub(t, '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">\n                <div>',
            '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">\n                <div style="flex:1 1 auto;min-width:0">')
    t = sub(t, '<span style="font:400 22px/1.1 \'Newsreader\', serif;letter-spacing:-0.015em">{{ c.name }}</span>',
            '<span style="font:400 22px/1.15 \'Newsreader\', serif;letter-spacing:-0.015em;display:block">{{ c.name }}</span>')
    t = sub(t, 'border-radius:999px;padding:7px 14px;font:500 13px \'Geist\', sans-serif" style-hover="border-color:#1A1410">Ces hypothèses',
            'border-radius:999px;padding:7px 14px;font:500 13px \'Geist\', sans-serif;white-space:nowrap;max-width:100%" style-hover="border-color:#1A1410">Ces hypothèses')
    t = sub(t, 'border-radius:999px;padding:7px 14px;font:500 13px \'Geist\', sans-serif" style-hover="border-color:#1A1410">Que penses-tu',
            'border-radius:999px;padding:7px 14px;font:500 13px \'Geist\', sans-serif;white-space:nowrap;max-width:100%" style-hover="border-color:#1A1410">Que penses-tu')
    t = sub(t, "Ces hypothèses sont-elles réalistes, professeur ?", "Ces hypothèses sont-elles réalistes, professeur&nbsp;?")
    t = sub(t, "Que penses-tu de mes scénarios, professeur ?", "Que penses-tu de mes scénarios, professeur&nbsp;?")
    # 13. survol : style-hover (ignoré par le moteur) → classe et règle :hover équivalente
    hovers = {}

    def hov(m):
        css = m.group(1)
        cls = hovers.setdefault(css, f"dch{len(hovers)}")
        return f'class="{cls}"'
    t = re.sub(r'style-hover="([^"]*)"', hov, t)
    hover_css = "\n".join(f".{c}:hover{{{';'.join(x.strip() + ' !important' for x in css.split(';') if x.strip())}}}" for css, c in hovers.items())
    t = sub(t, "</style>\n</helmet>", hover_css + "\n</style>\n</helmet>")
    # 14. attributs camelCase (onClick, viewBox…) encodés comme dans l'export de l'accueil (même règle que le moteur, encodeCamelAttrs) :
    #     sinon le navigateur les met en minuscules avant que le moteur ne les lise
    t = re.sub(r"(\s)([a-z]+[A-Z][A-Za-z0-9]*)(\s*=)", lambda m: m.group(1) + "sc-camel-" + re.sub(r"[A-Z]", lambda c: "-" + c.group(0).lower(), m.group(2)) + m.group(3), t)
    models = (ROOT.parent / "web" / "src" / "live" / "models.js").read_text(encoding="utf-8").replace("export function", "function")
    logic = (ROOT / "article_logic.js").read_text(encoding="utf-8")
    page = head + "<x-dc>\n" + t + "</x-dc>\n<script type=\"text/x-dc\" data-dc-script=\"\">\n" + models + "\n" + logic + "\n</script>\n</body>\n</html>\n"
    (OUT / "article-nvidia.html").write_text(page, encoding="utf-8")
    print(f"écrit {OUT / 'article-nvidia.html'} ({len(page)} caractères, {len(hovers)} survols)")


if __name__ == "__main__":
    build()
