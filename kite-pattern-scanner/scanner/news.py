"""News, corporate filings, upcoming events and basic fundamentals for shortlisted stocks.

Sources (all fetched in parallel, all failure-tolerant: a dead source = neutral):
  * Google News RSS            - recent headlines about the company
  * NSE corporate announcements - exchange filings (orders, results, pledges, ...)
  * NSE event calendar          - upcoming board meetings / results that can set the day's trend
  * NSE quote-equity            - P/E, sector P/E, industry, surveillance flags
"""
import datetime as dt
import email.utils
import math
import re
import threading
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import requests

from . import config as C

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}

POS = {
    r"\border(s)? (win|won|bag|secure)": 2.0, r"\bbags?\b": 1.5, r"\bwins?\b": 1.0, r"\bsecures?\b": 1.2,
    r"\bupgrade": 1.5, r"\btarget (raised|hike)": 1.5, r"\bbuy rating|\boutperform|\boverweight": 1.2,
    r"\brecord (high|profit|revenue|sales)": 1.5, r"profit (rises|jumps|surges|soars|up)": 1.5,
    r"\bbeats?\b": 1.2, r"\bstrong\b": 0.6, r"\bsurge|\bsoar|\brall(y|ies)|\bjumps?\b": 0.8,
    r"\bbuyback": 1.5, r"\bbonus\b": 1.0, r"\bdividend": 0.6, r"\bsplit\b": 0.5,
    r"\bacqui(re|sition)": 0.8, r"\bapproval|\bapproves?\b|\bclearance": 1.0, r"\bexpansion|\bcapex": 0.6,
    r"\bstake (buy|hike|increase)": 1.0, r"\bpartnership|\bjoint venture|\bmou\b": 0.6,
    r"\b52-week high|\ball-time high": 0.8, r"\bmargin(s)? (expand|improve)": 1.0,
}
NEG = {
    r"\bfraud|\bscam|\bforensic": 3.0, r"\braid|\bsearch(es)? by|\bed\b|\bcbi\b|\bincome tax": 2.0,
    r"\bsebi (order|ban|notice|probe)|\bprobe\b|\binvestigat": 2.0, r"\bdowngrade": 1.5,
    r"\bsell rating|\bunderperform|\bunderweight": 1.2, r"\bloss(es)?\b|\bnet loss": 1.2,
    r"profit (falls|drops|declines|slumps|plunges|down)": 1.5, r"\bmiss(es)?\b": 1.0,
    r"\bweak\b": 0.6, r"\bplunge|\bslump|\btank|\bcrash|\bslide|\btumble": 1.0,
    r"\bresign|\bquits?\b|\bexit of": 1.2, r"\bdefault|\binsolven|\bnclt": 2.0,
    r"\bpledge": 1.0, r"\bpenalt|\bfine[sd]?\b": 1.0, r"\bblock deal|\bstake sale|\bofs\b|\boffer for sale": 1.0,
    r"\busfda (warning|observation)|\bform 483|\bwarning letter|\bimport alert": 2.0,
    r"\bshutdown|\bstrike\b|\bfire at|\baccident": 1.0, r"\bcut (target|rating|guidance)": 1.5,
}
_GNEWS_SLOTS = threading.Semaphore(4)  # Google News throttles bursts
EVENT_WORDS = re.compile(r"result|financial|board meeting|dividend|bonus|split|buyback|fund raising|agm|egm", re.I)


def headline_score(text):
    t = text.lower()
    s = sum(w for p, w in POS.items() if re.search(p, t)) - sum(w for p, w in NEG.items() if re.search(p, t))
    return s


@dataclass
class NewsReport:
    symbol: str
    sentiment: float = 0.0                       # -1 .. +1
    headlines: list = field(default_factory=list)  # (age_hours, score, title, source)
    filings: list = field(default_factory=list)
    events: list = field(default_factory=list)   # upcoming events that may set the trend
    pe: float = float("nan")
    sector_pe: float = float("nan")
    industry: str = ""
    flags: list = field(default_factory=list)


class NewsFetcher:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(UA)
        self._nse_ready = False
        self._lock = threading.Lock()
        self._calendar = None

    # ---------- NSE needs a cookie from the home page first
    def _nse(self, path, params=None):
        with self._lock:
            if not self._nse_ready:
                try:
                    self.s.get("https://www.nseindia.com", timeout=C.NEWS_TIMEOUT)
                except requests.RequestException:
                    pass
                self._nse_ready = True
        r = self.s.get("https://www.nseindia.com/api/" + path, params=params, timeout=C.NEWS_TIMEOUT,
                       headers={"Referer": "https://www.nseindia.com/"})
        r.raise_for_status()
        return r.json()

    def calendar(self):
        with self._lock:
            if self._calendar is not None:
                return self._calendar
        try:
            cal = self._nse("event-calendar")
        except Exception:
            cal = []
        with self._lock:
            self._calendar = cal if isinstance(cal, list) else []
        return self._calendar

    def google_news(self, name, symbol):
        q = f'"{name}" OR "{symbol}" share when:{C.NEWS_LOOKBACK_DAYS}d'
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
        with _GNEWS_SLOTS:
            r = requests.get(url, headers=UA, timeout=C.NEWS_TIMEOUT)
        r.raise_for_status()
        now = dt.datetime.now(dt.timezone.utc)
        out = []
        for it in ET.fromstring(r.content).iter("item"):
            title = (it.findtext("title") or "").strip()
            src = it.findtext("source") or ""
            try:
                age = (now - email.utils.parsedate_to_datetime(it.findtext("pubDate"))).total_seconds() / 3600
            except Exception:
                age = 48.0
            out.append((age, headline_score(title), title, src))
        return out[:25]

    def filings(self, symbol):
        data = self._nse("corporate-announcements", {"index": "equities", "symbol": symbol})
        out = []
        for a in (data or [])[:10]:
            text = f"{a.get('desc', '')}: {a.get('attchmntText', '')}"
            out.append((a.get("an_dt", ""), headline_score(text), text[:200]))
        return out

    def fundamentals(self, symbol):
        d = self._nse("quote-equity", {"symbol": symbol})
        meta, info = d.get("metadata", {}), d.get("industryInfo", {})
        flags = []
        surv = (d.get("securityInfo") or {}).get("surveillance") or {}
        if surv.get("surv"):
            flags.append(f"surveillance:{surv.get('surv')}")
        return _num(meta.get("pdSymbolPe")), _num(meta.get("pdSectorPe")), info.get("basicIndustry", ""), flags

    def report(self, symbol, name):
        rep = NewsReport(symbol)
        try:
            rep.headlines = self.google_news(name, symbol)
        except Exception:
            pass
        try:
            rep.filings = self.filings(symbol)
        except Exception:
            pass
        try:
            rep.pe, rep.sector_pe, rep.industry, rep.flags = self.fundamentals(symbol)
        except Exception:
            pass
        today = dt.date.today()
        for ev in self.calendar():
            if ev.get("symbol") != symbol:
                continue
            try:
                d = dt.datetime.strptime(ev.get("date", ""), "%d-%b-%Y").date()
            except ValueError:
                continue
            if 0 <= (d - today).days <= 7:
                rep.events.append(f"{d:%d-%b}: {ev.get('purpose', '')}".strip())

        # recency-weighted sentiment: half-life 24h for headlines, filings weigh 1.5x
        total = 0.0
        for age, sc, *_ in rep.headlines:
            total += sc * 0.5 ** (max(age, 0) / 24)
        for _, sc, _ in rep.filings[:5]:
            total += 1.5 * sc
        rep.sentiment = math.tanh(total / 6)
        return rep

    def reports(self, items):
        """items: [(symbol, company_name)] -> {symbol: NewsReport}"""
        self.calendar()
        with ThreadPoolExecutor(12) as ex:
            return {r.symbol: r for r in ex.map(lambda x: self.report(*x), items)}


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")
