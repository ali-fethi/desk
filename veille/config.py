"""Réglages de la veille : sources, seuils, modèles, tarifs, plafond. Tout ce qui se règle est ici."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "veille"
DATA.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.environ.get("DESK_VEILLE_DB") or DATA / "veille.db")
CACHE_DIR = DATA / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# ---------- budget ----------
VEILLE_CAP_USD = float(os.environ.get("DESK_VEILLE_CAP_USD", "30"))   # plafond mensuel de la veille automatique
TOTAL_CREDITS_USD = 100.0                                               # crédits mensuels annoncés (non lisibles par l'API)

# ---------- modèles (tarifs en $ par million de tokens, vérifiés le 12/11/2026 dans la doc de l'API) ----------
TRIAGE_MODEL = "claude-haiku-5-5"
ANALYSIS_MODEL = "claude-sonnet-5-5"
PRICES = {
    # entrée, sortie, lecture de cache, écriture de cache (5 min)
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),       # prompt ≤ 100 k tokens
    "claude-haiku-5-5>100k": (0.50, 2.50, 0.05, 0.625),
    "claude-sonnet-5-5": (2.0, 10.0, 0.20, 2.50),
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
}

# ---------- ordonnancement ----------
RUN_EVERY_HOURS = float(os.environ.get("DESK_VEILLE_EVERY_H", "3"))
MAX_ANALYSES_PER_RUN = int(os.environ.get("DESK_VEILLE_MAX_ANALYSES", "6"))
PUBLISH_MIN_IMPORTANCE = 6          # note du tri (0-10) à partir de laquelle un élément part en analyse
LOOKBACK_HOURS = 72                 # fenêtre de collecte au premier passage

# ---------- sources ----------
GENERIC_UA = "Desk/0.1 (veille financiere personnelle)"
WATCHLIST_SIZE = 400                # sociétés suivies sur EDGAR : les 400 premières du fichier SEC company_tickers (ordre ≈ capitalisation)
# (id, éditeur, url, nature, zone). Nature : official = institution (source primaire) ; wire = communiqué de l'entreprise elle-même
# (source primaire) ; press = presse : découverte ; publiée seulement après vérification (source primaire retrouvée, ou information
# rapportée par un titre de référence, attribuée) ; le niveau de chaque lien (officiel, référence, secondaire) est donné par veille.web.tier_of.
RSS = [
    ("fed-monetary", "Réserve fédérale", "https://www.federalreserve.gov/feeds/press_monetary.xml", "official", "États-Unis"),
    ("fed-all", "Réserve fédérale", "https://www.federalreserve.gov/feeds/press_all.xml", "official", "États-Unis"),
    ("fed-speeches", "Réserve fédérale", "https://www.federalreserve.gov/feeds/speeches.xml", "official", "États-Unis"),
    ("bea", "Bureau of Economic Analysis", "https://apps.bea.gov/rss/rss.xml", "official", "États-Unis"),
    ("sec-press", "SEC", "https://www.sec.gov/news/pressreleases.rss", "official", "États-Unis"),
    ("ecb", "Banque centrale européenne", "https://www.ecb.europa.eu/rss/press.html", "official", "Europe"),
    ("boe", "Banque d'Angleterre", "https://www.bankofengland.co.uk/rss/news", "official", "Europe"),
    ("ec", "Commission européenne", "https://ec.europa.eu/commission/presscorner/api/rss?language=en", "official", "Europe"),
    ("cma-uk", "CMA (Royaume-Uni)", "https://www.gov.uk/cma-cases.atom?case_type%5B%5D=mergers", "official", "Europe"),
    ("eba", "Autorité bancaire européenne", "https://www.eba.europa.eu/rss.xml", "official", "Europe"),
    ("esma", "ESMA", "https://www.esma.europa.eu/rss.xml", "official", "Europe"),
    ("bis", "Banque des règlements internationaux", "https://www.bis.org/doclist/all_pressrels.rss", "official", "Monde"),
    ("prn-ma", "PR Newswire", "https://www.prnewswire.com/rss/financial-services-latest-news/acquisitions-mergers-and-takeovers-list.rss", "wire", "Monde"),
    ("prn-fin", "PR Newswire", "https://www.prnewswire.com/rss/financial-services-latest-news/financial-services-latest-news-list.rss", "wire", "Monde"),
    ("prn-tech", "PR Newswire", "https://www.prnewswire.com/rss/technology-latest-news/technology-latest-news-list.rss", "wire", "Monde"),
    ("bw", "Business Wire", "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeEFtRWA==", "wire", "Monde"),
    ("thenational", "The National", "https://www.thenationalnews.com/arc/outboundfeeds/rss/category/business/?outputType=xml", "press", "Golfe"),
    # ---- presse financière de référence : découverte de l'actualité qui compte (titres et chapeaux ; murs payants respectés)
    ("ft", "Financial Times", "https://www.ft.com/rss/home/international", "press", "Monde"),
    ("ft-companies", "Financial Times", "https://www.ft.com/companies?format=rss", "press", "Monde"),
    ("wsj-markets", "Wall Street Journal", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", "press", "États-Unis"),
    ("wsj-business", "Wall Street Journal", "https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml", "press", "États-Unis"),
    ("bloomberg-markets", "Bloomberg", "https://feeds.bloomberg.com/markets/news.rss", "press", "Monde"),
    ("bloomberg-tech", "Bloomberg", "https://feeds.bloomberg.com/technology/news.rss", "press", "Monde"),
    ("bloomberg-economics", "Bloomberg", "https://feeds.bloomberg.com/economics/news.rss", "press", "Monde"),
    ("bloomberg-industries", "Bloomberg", "https://feeds.bloomberg.com/industries/news.rss", "press", "Monde"),
    ("cnbc-business", "CNBC", "https://www.cnbc.com/id/10001147/device/rss/rss.html", "press", "États-Unis"),
    ("cnbc-finance", "CNBC", "https://www.cnbc.com/id/10000664/device/rss/rss.html", "press", "États-Unis"),
    ("marketwatch", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "press", "États-Unis"),
    ("lemonde-eco", "Le Monde", "https://www.lemonde.fr/economie/rss_full.xml", "press", "Europe"),
    ("bbc-business", "BBC", "https://feeds.bbci.co.uk/news/business/rss.xml", "press", "Europe"),
    ("guardian-business", "The Guardian", "https://www.theguardian.com/uk/business/rss", "press", "Europe"),
    ("handelsblatt", "Handelsblatt", "https://www.handelsblatt.com/contentexport/feed/finanzen", "press", "Europe"),
    ("economist-finance", "The Economist", "https://www.economist.com/finance-and-economics/rss.xml", "press", "Monde"),
    ("economist-business", "The Economist", "https://www.economist.com/business/rss.xml", "press", "Monde"),
    ("nikkei-asia", "Nikkei Asia", "https://asia.nikkei.com/rss/feed/nar", "press", "Asie"),
    ("techcrunch", "TechCrunch", "https://techcrunch.com/feed/", "press", "Monde"),
    ("semafor", "Semafor", "https://www.semafor.com/rss.xml", "press", "Monde"),
    ("cityam", "City AM", "https://www.cityam.com/feed/", "press", "Europe"),
    # ---- agrégateur (niveau secondaire : détection seulement, jamais une source de fait) : élargit la couverture par thème
    ("gnews-ma", "Google Actualités", "https://news.google.com/rss/search?q=(acquisition+OR+merger+OR+takeover+OR+%22private+equity%22)+when:1d&hl=en-US&gl=US&ceid=US:en", "press", "Monde"),
    ("gnews-gulf", "Google Actualités", "https://news.google.com/rss/search?q=(Saudi+OR+UAE+OR+%22Abu+Dhabi%22+OR+Dubai+OR+Qatar)+(deal+OR+IPO+OR+fund+OR+sukuk+OR+stake)+when:1d&hl=en-US&gl=US&ceid=US:en", "press", "Golfe"),
    ("gnews-fr", "Google Actualités", "https://news.google.com/rss/search?q=(rachat+OR+acquisition+OR+lev%C3%A9e+OR+introduction+en+bourse+OR+OPA)+when:1d&hl=fr&gl=FR&ceid=FR:fr", "press", "Europe"),
    ("gnews-ai", "Google Actualités", "https://news.google.com/rss/search?q=(AI+OR+%22artificial+intelligence%22)+(funding+OR+valuation+OR+capex+OR+%22data+center%22)+when:1d&hl=en-US&gl=US&ceid=US:en", "press", "Monde"),
]
# Essayés le 13/11/2026 et refusés aux robots (403/503) ou sans flux : Les Échos, L'Agefi, Zawya, Arabian Business, Gulf News, Axios. Non contournés ;
# ces titres restent lisibles quand la recherche web les trouve et que leur site l'autorise.
# Sources officielles du Golfe essayées le 12/11/2026 et inaccessibles sans navigateur ou bloquées pour les robots (403) :
# Banque centrale des Émirats, Tadawul (Saudi Exchange), ADX, DFM (page dynamique), CMA saoudienne, SAMA, QCB. Non contournées.
EDGAR_FORMS = ["8-K", "FWP"]
# rubriques 8-K qui portent un fait financier ; les autres (5.07 votes, 5.03 statuts…) sont écartées d'office
EDGAR_ITEMS_KEEP = {"1.01", "1.02", "1.03", "2.01", "2.02", "2.03", "2.04", "2.05", "2.06", "3.01", "3.02", "3.03", "4.02",
                    "5.01", "5.02", "7.01", "8.01"}
GDELT_DOMAINS = ["reuters.com", "cnbc.com", "apnews.com", "ft.com", "wsj.com", "bloomberg.com", "marketwatch.com", "barrons.com",
                 "thenationalnews.com", "arabnews.com", "gulfnews.com", "khaleejtimes.com", "zawya.com", "agbi.com"]
GDELT_QUERIES = [  # deux requêtes seulement : GDELT limite à une requête toutes les 5 s et renvoie 429 au-delà
    '("bond offering" OR "notes offering" OR "debt offering" OR "convertible" OR "to acquire" OR "acquisition of" OR "merger" OR "takeover")',
    '("cuts forecast" OR "raises forecast" OR "guidance" OR "downgrade" OR "credit rating" OR "rate decision" OR "Treasury yields")',
    '(Saudi OR UAE OR "Abu Dhabi" OR Dubai OR Qatar OR Kuwait) ("bond" OR "sukuk" OR "IPO" OR "acquisition" OR "stake" OR "fund")',
]
# communiqués de fils sans valeur financière (écartés avant tout modèle)
WIRE_SKIP = ["class action", "securities fraud", "investors know", "law offices", "shareholder alert", "investor alert", "lawsuit",
             "deadline", "inventhelp", "reminds investors", "encourages investors", "rosen law", "pomerantz", "bragar", "levi & korsinsky",
             "webinar", "award", "recognized as", "named a leader", "celebrates", "anniversary", "sponsorship", "unveils", "launches app"]
WIRE_KEEP = ["acqui", "merger", "to buy", "takeover", "stake", "private equity", "fund", "capital", "offering", "notes", "bond", "sukuk",
             "ipo", "listing", "results", "earnings", "guidance", "revenue", "dividend", "buyback", "repurchase", "financing", "credit",
             "loan", "investment", "invests", "raises", "valuation", "rating", "billion", "million", "debt", "spin-off", "divest"]
# communiqués officiels sans valeur d'analyse (écartés avant tout modèle)
OFFICIAL_SKIP = ["enforcement action", "termination of enforcement", "announces approval of", "minutes of the board's discount rate",
                 "agencies announce", "request for comment", "issues statement on", "joint press release on", "seeks comment"]

# séries FRED que les mécanismes peuvent afficher (liste fermée)
FRED_ALLOWED = {
    "DGS2": "Rendement du Treasury à 2 ans", "DGS10": "Rendement du Treasury à 10 ans", "DGS30": "Rendement du Treasury à 30 ans",
    "DGS3MO": "Rendement du Treasury à 3 mois", "T10Y2Y": "Écart 10 ans - 2 ans", "DFF": "Taux effectif des fonds fédéraux",
    "DFEDTARU": "Fed funds, borne haute", "DFEDTARL": "Fed funds, borne basse", "SOFR": "SOFR",
    "CPIAUCSL": "Indice des prix à la consommation", "CPILFESL": "IPC hors alimentation et énergie", "PCEPILFE": "PCE hors alimentation et énergie",
    "UNRATE": "Taux de chômage", "PAYEMS": "Emplois non agricoles", "ICSA": "Inscriptions hebdomadaires au chômage",
    "GDPC1": "PIB réel", "T10YIE": "Inflation anticipée à 10 ans (point mort)", "BAMLC0A0CM": "Spread des obligations d'entreprise IG",
    "BAMLH0A0HYM2": "Spread des obligations à haut rendement", "MORTGAGE30US": "Taux hypothécaire à 30 ans", "DTWEXBGS": "Dollar, indice large",
    "DCOILWTICO": "Pétrole WTI", "VIXCLS": "VIX", "WALCL": "Bilan de la Fed", "RRPONTSYD": "Prises en pension inversées de la Fed",
    "DEXUSEU": "Dollar par euro", "M2SL": "Masse monétaire M2", "INDPRO": "Production industrielle", "RSAFS": "Ventes au détail",
}
