#!/usr/bin/env python3
"""Query JLCPCB's parts library: stock, price breaks, Basic/Extended, MPN.

One endpoint does everything we need -- the same one the parts search on
jlcpcb.com uses:

    POST https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood
         /selectSmtComponentList        {"currentPage":1,"pageSize":N,
                                         "keyword":"C42879" or free text}

Every answer is cached on disk WITH THE TIME IT WAS FETCHED, because the whole
point of the annotated BOM is to say what stock was at a stated moment.  Re-run
with --refresh to re-query; otherwise a cache entry younger than MAX_AGE_H is
reused so that building the release ten times does not hammer their server.

The cache file is written at the end of the run (atexit) and after every
SAVE_EVERY new answers on the way, not after each query: the file is hundreds of
MB, and rewriting it per query made one release refresh (~165 codes) write tens
of GB.  A crash loses at most SAVE_EVERY - 1 answers.  flush() writes at once.

Nothing here writes to the board or the schematic.  It is read-only.

    python3 tools/jlc_api.py C2286 "SN75161B"          search, Basic parts first
    python3 tools/jlc_api.py --refresh C2286           ignore the cache

(Copied from the ECP5-2ADC-2DAC project's tools/ via GPiBridge, where it was written;
search_ex() and sweep() were added for the halloween1 parts survey.)
"""
import atexit, json, os, sys, time, urllib.request, urllib.error, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "jlc_cache.json")
URL = ("https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood"
       "/selectSmtComponentList")
MAX_AGE_H = 24
# A plain client name: no browser-style header (the house rule on fetching; Schematic agent 4, 2026-12-01).  No
# project or person is named in it.
UA = "kicad-release-tooling/1.0"


def _load():
    if os.path.exists(CACHE):
        try:
            return json.load(open(CACHE, encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save(c):
    # Merge what other processes saved meanwhile (newest entry wins), and write
    # through a per-process temporary file, so that several scripts can query at
    # once without clobbering each other's answers.
    disk = _load()
    for k, v in disk.items():
        mine = c.get(k)
        if mine is None or (v.get("fetched_epoch") or 0) > (mine.get("fetched_epoch") or 0):
            c[k] = v
    tmp = "%s.%d.tmp" % (CACHE, os.getpid())
    json.dump(c, open(tmp, "w", encoding="utf-8"), separators=(",", ":"), sort_keys=True)
    os.replace(tmp, CACHE)


_cache = _load()

# (2026-12-18) Answers not yet written to disk, and how many may wait: each write is _save's merge-and-rename of the
# whole file, so it is done every SAVE_EVERY new answers and once more at exit (JLC_CACHE_SAVE_EVERY overrides; 1
# writes after every answer, as before).
SAVE_EVERY = max(1, int(os.environ.get("JLC_CACHE_SAVE_EVERY") or 20))
_unsaved = 0


def flush():
    """Write the cache now if it holds answers not yet on disk.  Runs at exit; call it before handing the file to
    another process."""
    global _unsaved
    if _unsaved:
        _save(_cache)
        _unsaved = 0


def _added():
    """One new answer in _cache: write the file when SAVE_EVERY of them are waiting."""
    global _unsaved
    _unsaved += 1
    if _unsaved >= SAVE_EVERY:
        flush()


atexit.register(flush)


def _post(keyword, page_size):
    body = json.dumps({"currentPage": 1, "pageSize": page_size,
                       "keyword": keyword}).encode()
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": UA,
        "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            if d.get("code") != 200:
                raise RuntimeError("API code %s for %r" % (d.get("code"), keyword))
            return d["data"]["componentPageInfo"].get("list") or []
        except Exception as e:
            if attempt == 3:
                raise
            time.sleep(2.0 * (attempt + 1))


def search(keyword, page_size=20, refresh=False):
    """Raw search.  Returns (list_of_parts, iso_timestamp_of_the_query)."""
    key = "s:%d:%s" % (page_size, keyword)
    ent = _cache.get(key)
    if ent and not refresh and ent.get("list") is not None:
        age = (time.time() - ent["fetched_epoch"]) / 3600.0
        if age < MAX_AGE_H:
            return ent["list"], ent["fetched"]
    lst = _post(keyword, page_size) or []
    now = datetime.datetime.now().astimezone()
    _cache[key] = {"list": lst, "fetched": now.isoformat(timespec="seconds"),
                   "fetched_epoch": time.time()}
    _added()
    time.sleep(0.35)                 # be polite to their server
    return lst, _cache[key]["fetched"]


def by_code(code, refresh=False):
    """Look one LCSC code up exactly.  Returns (part_dict_or_None, timestamp)."""
    lst, ts = search(code, page_size=5, refresh=refresh)
    for it in lst:
        if (it.get("componentCode") or "").upper() == code.upper():
            return it, ts
    # The exact code is nearly always ranked first, but not guaranteed: look deeper.
    lst, ts = search(code, page_size=50, refresh=refresh)
    for it in lst:
        if (it.get("componentCode") or "").upper() == code.upper():
            return it, ts
    return None, ts


def fresh(codes, hours=1.0):
    """Ask again, four at a time, for every code whose answer is older than `hours`; returns how many were asked.  A
    stock of yesterday is no stock: of one jack 337 were there at 16:57 and 1 was left at 22:57, and the release of
    the next afternoon still said that there were enough.  (BenchRF's tools/jlc_api.py, 2026-12-24.)"""
    from concurrent.futures import ThreadPoolExecutor
    key = lambda c: "s:5:%s" % c                                        # noqa: E731
    old = [c for c in sorted(set(codes))
           if (time.time() - (_cache.get(key(c)) or {}).get("fetched_epoch", 0)) / 3600.0 > hours]
    with ThreadPoolExecutor(4) as pool:
        for c, got in zip(old, pool.map(lambda c: _post(c, 5), old)):
            now = datetime.datetime.now().astimezone()
            _cache[key(c)] = {"list": got, "fetched": now.isoformat(timespec="seconds"), "fetched_epoch": time.time()}
    if old:
        _save(_cache)
    return len(old)


# ---------------------------------------------------------------------------
# Filtered, paged search (added for the halloween1 parts survey).
#
# The endpoint also honours these body fields (found by experiment, 2026-10-07):
#     "stockFlag": true                 only parts JLCPCB has in stock
#     "componentLibraryType": "base"    only Basic parts ("expand" = Extended)
# and the keyword matches model, brand AND the category name (but not the free
# text of the description), so a category name such as "LED Indication - Discrete"
# or "Ultraviolet LEDs" can be swept page by page and filtered locally.

SLIM_KEYS = ("componentCode", "componentModelEn", "componentBrandEn",
             "componentSpecificationEn", "describe", "attributes", "stockCount", "canPresaleNumber",
             "componentLibraryType", "preferredComponentFlag", "componentPrices",
             "dataManualUrl", "dataManualFileAccessId", "firstSortName",
             "secondSortName", "lcscGoodsUrl", "lossNumber", "minPurchaseNum",
             "initialPrice", "componentTypeEn")


def free_stock(it):
    """How many of a part an order can still take: the smaller of stockCount and canPresaleNumber, never below 0.
    canPresaleNumber is what is left once others' orders are counted, and it goes negative: on 2026-12-24 a part with
    1309 on the shelf had -372 (three lines of one board were like that, and a check that read stockCount passed them).
    An old cached answer without the field counts as its stockCount."""
    stock = int((it or {}).get("stockCount") or 0)
    left = (it or {}).get("canPresaleNumber")
    return max(0, stock if left is None else min(stock, int(left)))


def _slim(it):
    return {k: it.get(k) for k in SLIM_KEYS}


def _post_body(body):
    data = json.dumps(body).encode()
    req = urllib.request.Request(URL, data=data, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": UA,
        "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            if d.get("code") != 200 or not d.get("data"):
                raise RuntimeError("API code %s for %r" % (d.get("code"), body))
            cpi = d["data"]["componentPageInfo"]
            return cpi.get("list") or [], int(cpi.get("total") or 0)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2.0 * (attempt + 1))


def search_ex(keyword, page_size=100, page=1, refresh=False, slim=True, **filters):
    """Search with extra body fields (stockFlag=True, componentLibraryType="base", ...)
    and a page number.  Returns (list, iso_timestamp, total_hits).  Records are
    slimmed to SLIM_KEYS unless slim=False, to keep the cache file small."""
    body = {"currentPage": page, "pageSize": page_size, "keyword": keyword}
    body.update(filters)
    key = "x:%s:%s" % ("slim" if slim else "full", json.dumps(body, sort_keys=True))
    ent = _cache.get(key)
    if ent and not refresh and ent.get("list") is not None:
        age = (time.time() - ent["fetched_epoch"]) / 3600.0
        if age < MAX_AGE_H:
            return ent["list"], ent["fetched"], ent.get("total", 0)
    lst, total = _post_body(body)
    if slim:
        lst = [_slim(it) for it in lst]
    now = datetime.datetime.now().astimezone()
    _cache[key] = {"list": lst, "total": total,
                   "fetched": now.isoformat(timespec="seconds"),
                   "fetched_epoch": time.time()}
    _added()
    time.sleep(0.35)                 # be polite to their server
    return lst, _cache[key]["fetched"], total


def sweep(keyword, page_size=500, max_pages=60, refresh=False, **filters):
    """Every hit of a (filtered) search, all pages.  Returns (list, first_timestamp, total)."""
    out, ts0, total = [], None, 0
    for page in range(1, max_pages + 1):
        lst, ts, total = search_ex(keyword, page_size, page, refresh=refresh, **filters)
        ts0 = ts0 or ts
        out.extend(lst)
        if not lst or len(out) >= total:
            break
    return out, ts0, total


# ---------------------------------------------------------------------------
def library_type(part):
    """'Basic', 'Preferred' or 'Extended' -- what JLCPCB charges you for.

    A Basic part carries no per-part setup fee.  An Extended one does (about
    $3 at the time of writing) and that fee is per DISTINCT part, not per
    placement, which is why the annotated BOM counts distinct extended parts.
    Preferred parts are Extended parts JLCPCB keeps on the machine anyway, so
    they behave like Basic for the setup fee.
    """
    t = (part.get("componentLibraryType") or "").lower()
    if t == "base":
        return "Preferred" if part.get("preferredComponentFlag") else "Basic"
    return "Preferred" if part.get("preferredComponentFlag") else "Extended"


def unit_price(part, qty):
    """Price per piece at `qty`, from the componentPrices break table."""
    best = None
    for br in part.get("componentPrices") or []:
        lo = br.get("startNumber") or 0
        hi = br.get("endNumber")
        hi = float("inf") if hi in (None, -1) else hi
        if lo <= qty <= hi:
            return float(br["productPrice"])
        if best is None or lo <= qty:
            best = float(br["productPrice"])
    if best is not None:
        return best
    ip = part.get("initialPrice")
    return float(ip) if ip is not None else 0.0


def order_qty(part, need):
    """How many JLCPCB will actually charge for.

    They add `lossNumber` attrition pieces per distinct part and enforce a
    minimum purchase, so the invoice quantity is not simply the placement
    count.  Getting this right is the difference between an estimate and a
    number you can check against the quote.
    """
    loss = int(part.get("lossNumber") or 0)
    minp = int(part.get("minPurchaseNum") or 1)
    return max(need + loss, minp, 1)


if __name__ == "__main__":
    ref = "--refresh" in sys.argv
    QTY = 20
    for kw in [a for a in sys.argv[1:] if not a.startswith("-")]:
        lst, ts = search(kw, page_size=40, refresh=ref)
        lst.sort(key=lambda it: (library_type(it) == "Extended", -(it.get("stockCount") or 0)))
        print("%s   (queried %s, %d hits)" % (kw, ts, len(lst)))
        for it in lst[:14]:
            q = order_qty(it, QTY)
            print("  %-11s %-9s %-26s %-12s stock %-8d $%.4f@%d | %s" % (
                it["componentCode"], library_type(it),
                (it.get("componentModelEn") or "")[:26],
                (it.get("componentSpecificationEn") or "")[:12],
                it.get("stockCount") or 0, unit_price(it, q), q,
                (it.get("describe") or "")[:80]))
