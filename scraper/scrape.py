"""
Munich + Mayrhofen trip price scraper.

Skyscanner and Booking.com block automated browsers, so this reads the SAME searches
(same routes, dates, travellers and rooms) from Google Flights and Google Hotels instead.
Google Hotels includes Booking.com's prices among its sellers.

Run it with:   ./update.sh        (or: .venv/bin/python scraper/scrape.py)
It writes data.js, which the website (index.html) reads.
"""
import datetime as dt
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROFILE = ROOT / "scraper" / ".chrome-profile"
OUT = ROOT / "data.js"

# ---------------------------------------------------------------- what to search
FLIGHTS = [
    {
        "id": "atl_week", "who": "Week-long crew flying from Atlanta",
        "from": "ATL", "from_name": "Atlanta", "out": "2027-02-20", "back": "2027-02-27",
        "skyscanner": "https://www.skyscanner.com/transport/flights/atla/muc/270220/270227/?adultsv2=1&cabinclass=economy&rtn=1&preferdirects=false",
    },
    {
        "id": "sea_week", "who": "Week-long crew flying from Seattle",
        "from": "SEA", "from_name": "Seattle", "out": "2027-02-19", "back": "2027-02-27",
        "skyscanner": "https://www.skyscanner.com/transport/flights/seaa/muc/270219/270227/?adultsv2=1&cabinclass=economy&rtn=1&preferdirects=false",
    },
    {
        "id": "atl_half", "who": "Half-week crew flying from Atlanta",
        "from": "ATL", "from_name": "Atlanta", "out": "2027-02-24", "back": "2027-02-27",
        "skyscanner": "https://www.skyscanner.com/transport/flights/atla/muc/270224/270227/?adultsv2=1&cabinclass=economy&rtn=1&preferdirects=false",
    },
]

HOTELS = [
    {
        "id": "mayrhofen", "city": "Mayrhofen", "query": "hotels in Mayrhofen Austria",
        "checkin": "2027-02-21", "checkout": "2027-02-24", "people": 4, "rooms": 2,
        "booking": "https://www.booking.com/searchresults.html?ss=Mayrhofen&dest_id=-1985009&dest_type=city&checkin=2027-02-21&checkout=2027-02-24&group_adults=4&no_rooms=2&group_children=0&lang=en-us&selected_currency=USD",
    },
    {
        "id": "munich", "city": "Munich", "query": "hotels in Munich Germany",
        "checkin": "2027-02-24", "checkout": "2027-02-27", "people": 6, "rooms": 3,
        "booking": "https://www.booking.com/searchresults.html?ss=Munich&dest_id=-1829149&dest_type=city&checkin=2027-02-24&checkout=2027-02-27&group_adults=6&no_rooms=3&group_children=0&lang=en-us&selected_currency=USD",
    },
]

# A "best" hotel = the cheapest place that guests rate excellent (with enough reviews to trust it).
BEST_RATING_STEPS = [4.5, 4.3, 4.0]
BEST_MIN_REVIEWS = 100
# Booking searches are for private rooms, so skip hostel dorm beds (priced per bed, not per room).
MIN_ROOM_NIGHTLY_USD = 45   # dorm beds showed up at $26-36 a night
HOTEL_PAGES = 3             # pages of "lowest price" results to read (about 20 places each)
DEBUG = ROOT / "scraper" / "debug"   # a screenshot of every search lands here, for checking


# ---------------------------------------------------------------- helpers
def nice_date(iso):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%a %b ") + str(d.day)


def long_date(iso):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%B ") + str(d.day) + d.strftime(" %Y")


def money(s):
    return int(s.replace(",", "")) if s else None


def log(*a):
    print(*a, flush=True)


def eur_to_usd():
    for url in ("https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD",
                "https://api.frankfurter.app/latest?from=EUR&to=USD"):
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                return round(json.load(r)["rates"]["USD"], 4)
        except Exception:
            pass
    return None


# ---------------------------------------------------------------- flights (Google Flights)
FLIGHT_RE = {
    "price": re.compile(r"From ([\d,]+) US dollars round trip total"),
    "stops": re.compile(r"(Nonstop|\d+ stops?) flight with (.+?)\.\s"),
    "leg": re.compile(r"Leaves (.+?) at (.+?) on (.+?) and arrives at (.+?) at (.+?) on (.+?)\."),
    "duration": re.compile(r"Total duration (.+?)\."),
    "layover": re.compile(r"is a (.+?) layover at (.+?) in (.+?)\."),
}


def parse_flight(label):
    f = {"raw": label}
    m = FLIGHT_RE["price"].search(label)
    f["price_usd"] = money(m.group(1)) if m else None
    m = FLIGHT_RE["stops"].search(label)
    if m:
        f["stops"] = m.group(1)
        f["airlines"] = m.group(2)
    m = FLIGHT_RE["leg"].search(label)
    if m:
        f["depart_airport"], f["depart_time"], f["depart_day"] = m.group(1), m.group(2), m.group(3)
        f["arrive_airport"], f["arrive_time"], f["arrive_day"] = m.group(4), m.group(5), m.group(6)
    m = FLIGHT_RE["duration"].search(label)
    f["duration"] = m.group(1) if m else None
    f["layovers"] = [f"{d} in {c}" for d, _ap, c in FLIGHT_RE["layover"].findall(label)]
    f.pop("raw")
    return f


VISIBLE_FLIGHTS_JS = """
() => [...document.querySelectorAll('[aria-label^="From "][aria-label*="round trip total"]')]
      .filter(e => e.checkVisibility ? e.checkVisibility() : e.offsetParent !== null)
      .map(e => e.getAttribute('aria-label'))
"""


def wait_for_flights(page, timeout=45):
    end = time.time() + timeout
    while time.time() < end:
        labels = page.evaluate(VISIBLE_FLIGHTS_JS)
        if labels:
            time.sleep(2)  # let the list settle
            return page.evaluate(VISIBLE_FLIGHTS_JS)
        time.sleep(1)
    return []


def scrape_flight(ctx, f):
    q = f"Flights from {f['from']} to MUC on {f['out']} through {f['back']}"
    url = "https://www.google.com/travel/flights?" + urllib.parse.urlencode(
        {"q": q, "curr": "USD", "hl": "en", "gl": "us"})
    rec = {
        "id": f["id"], "who": f["who"], "from": f["from"], "from_name": f["from_name"],
        "route": f"{f['from']} ⇄ MUC", "dates": f"{nice_date(f['out'])} → {nice_date(f['back'])}, 2027",
        "out": f["out"], "back": f["back"], "search_url": url, "skyscanner_url": f["skyscanner"],
    }
    page = ctx.new_page()
    try:
        best_labels = []
        for attempt in range(3):  # Google Flights sometimes says "Oops, something went wrong"
            if attempt:
                log(f"    Google showed an error, retrying {f['id']} (attempt {attempt + 1})")
                time.sleep(10)
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            best_labels = wait_for_flights(page, timeout=30)
            if best_labels:
                break
        if not best_labels:
            raise RuntimeError("no flight results showed up (Google may have changed the page)")
        rec["best"] = parse_flight(best_labels[0])
        page.screenshot(path=str(DEBUG / f"{f['id']}_best.png"))

        # The "Best" tab lists every flight, and its "Cheapest from $X" header names the lowest fare,
        # so the cheapest flight can be read without opening the Cheapest tab (which often errors).
        listed = [c for c in (parse_flight(l) for l in best_labels) if c.get("price_usd")]
        cheapest = min(listed, key=lambda c: c["price_usd"])
        header = page.evaluate("""() => ([...document.querySelectorAll('[role="tab"]')]
                                   .map(e => e.innerText).find(t => /Cheapest/.test(t)) || '')""")
        m = re.search(r"\$([\d,]+)", header)
        header_price = money(m.group(1)) if m else None
        if header_price and header_price < cheapest["price_usd"]:
            log(f"    cheapest fare ${header_price} is not in the list, opening the Cheapest tab")
            try:
                page.get_by_role("tab", name=re.compile("Cheapest")).first.click(timeout=8000)
                time.sleep(3)
                more = [c for c in (parse_flight(l) for l in wait_for_flights(page, 25)) if c.get("price_usd")]
                page.screenshot(path=str(DEBUG / f"{f['id']}_cheapest.png"))
                if more:
                    cheapest = min(more + [cheapest], key=lambda c: c["price_usd"])
            except Exception:
                pass
            if header_price < cheapest["price_usd"]:  # still no details: keep Google's number
                cheapest = {"price_usd": header_price, "airlines": "see Google Flights for details"}
        rec["cheapest"] = cheapest
        rec["status"] = "ok"
        log(f"  {f['from']} {f['out']}: best ${rec['best']['price_usd']} ({rec['best'].get('airlines')}),"
            f" cheapest ${rec['cheapest']['price_usd']} ({rec['cheapest'].get('airlines')})")
    except Exception as e:
        rec["status"] = "error"
        rec["error"] = str(e)[:300]
        log(f"  {f['from']} {f['out']}: FAILED - {e}")
        page.screenshot(path=str(DEBUG / f"{f['id']}_FAILED.png"))
    finally:
        page.close()
    return rec


# ---------------------------------------------------------------- hotels (Google Hotels)
HOTEL_CARDS_JS = r"""
() => {
  const labels = [...document.querySelectorAll('[aria-label^="Prices starting from"]')];
  const nameOf = el => { const m = (el.getAttribute('aria-label') || '').match(/^Prices starting from \$[\d,]+, (.+)$/); return m ? m[1].trim() : null; };
  const out = [], seen = new Set();
  for (const el of labels) {
    const name = nameOf(el);
    if (!name || seen.has(name)) continue;
    // climb up to the biggest box that is still only about this one hotel
    let card = el;
    while (card.parentElement) {
      const names = new Set([...card.parentElement.querySelectorAll('[aria-label^="Prices starting from"]')].map(nameOf));
      if (names.size > 1) break;
      card = card.parentElement;
      if (card.tagName === 'MAIN' || card.tagName === 'BODY') break;
    }
    seen.add(name);
    const cleanName = name.replace(/\s+(GREAT DEAL|DEAL)\b.*$/, '').trim();
    const deal = (name.match(/(\d+% less than usual)/) || [])[1] || null;
    const text = card.textContent || '';
    const nightly = (el.getAttribute('aria-label').match(/\$([\d,]+)/) || [])[1];
    const total = (text.match(/\$([\d,]+)\s*total/) || [])[1];
    const ratingEl = card.querySelector('[aria-label*="out of 5 stars"]');
    const rm = ratingEl ? ratingEl.getAttribute('aria-label').match(/([\d.]+) out of 5 stars from ([\d,]+) review/) : null;
    const stars = (text.match(/(\d)-star hotel/) || [])[1];
    const kind = stars ? `${stars}-star hotel` : ((text.match(/(Vacation rental|Apartment|Guest house|Hostel|Bed & breakfast|Inn)/i) || [])[1] || '');
    const a = card.querySelector('a[href*="/travel/"]') || card.closest('a');
    out.push({
      name: cleanName,
      deal,
      nightly_usd: nightly ? +nightly.replace(/,/g, '') : null,
      stay_total_usd: total ? +total.replace(/,/g, '') : null,
      rating: rm ? +rm[1] : null,
      reviews: rm ? +rm[2].replace(/,/g, '') : null,
      kind,
      link: a ? a.href : null,
      sponsored: /Sponsored/.test(text.slice(0, 60)),
    });
  }
  return out;
}
"""


def wait_for_hotels(page, timeout=45):
    end = time.time() + timeout
    while time.time() < end:
        cards = page.evaluate(HOTEL_CARDS_JS)
        if len(cards) >= 5:
            time.sleep(2)
            return page.evaluate(HOTEL_CARDS_JS)
        time.sleep(1)
    return page.evaluate(HOTEL_CARDS_JS)


def sort_hotels_by_price(page):
    """Open Google Hotels' 'Sort by' menu and choose 'Lowest price'. Returns True if it worked."""
    try:
        page.locator('[aria-label^="Sort by"]').first.click(timeout=8000)
        time.sleep(1)
        page.get_by_text("Lowest price", exact=True).first.click(timeout=8000)
        time.sleep(1)
        page.keyboard.press("Escape")  # close the sort menu
        time.sleep(3)
        return True
    except Exception as e:
        log(f"    (could not sort by lowest price: {str(e)[:80]})")
        return False


def next_hotel_page(page):
    """Click Google Hotels' 'Next' button and wait for a new list. Returns the new cards ([] if none)."""
    try:
        before = page.evaluate(HOTEL_CARDS_JS)
        first = before[0]["name"] if before else None
        btn = page.get_by_role("button", name="Next", exact=True).last
        btn.scroll_into_view_if_needed(timeout=5000)
        btn.click(timeout=5000)
        for _ in range(25):
            time.sleep(1)
            now = page.evaluate(HOTEL_CARDS_JS)
            if now and now[0]["name"] != first:
                time.sleep(2)
                return page.evaluate(HOTEL_CARDS_JS)
    except Exception as e:
        log(f"    (no next page: {str(e)[:80]})")
    return []


def scrape_hotel(ctx, h):
    nights = (dt.date.fromisoformat(h["checkout"]) - dt.date.fromisoformat(h["checkin"])).days
    q = f"{h['query']} from {long_date(h['checkin'])} to {long_date(h['checkout'])}"
    url = "https://www.google.com/travel/search?" + urllib.parse.urlencode(
        {"q": q, "hl": "en", "gl": "us", "curr": "USD"})
    rec = {
        "id": h["id"], "city": h["city"], "checkin": h["checkin"], "checkout": h["checkout"],
        "dates": f"{nice_date(h['checkin'])} → {nice_date(h['checkout'])}, 2027",
        "nights": nights, "people": h["people"], "rooms": h["rooms"],
        "search_url": url, "booking_url": h["booking"],
    }
    page = ctx.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
        relevance = wait_for_hotels(page)
        page.screenshot(path=str(DEBUG / f"{h['id']}_relevance.png"))
        by_price = []
        if sort_hotels_by_price(page):
            by_price = wait_for_hotels(page)
            page.screenshot(path=str(DEBUG / f"{h['id']}_lowest_price.png"))
            for _ in range(HOTEL_PAGES - 1):
                more = next_hotel_page(page)
                if not more:
                    break
                by_price += more
        pool = {}
        for c in relevance + by_price:
            if c["sponsored"] or not c["nightly_usd"]:
                continue
            if c["nightly_usd"] < MIN_ROOM_NIGHTLY_USD or re.search(r"hostel", c["name"] + " " + c["kind"], re.I):
                continue
            if not c["stay_total_usd"]:  # fall back to nightly x nights (taxes not included)
                c["stay_total_usd"] = c["nightly_usd"] * nights
                c["taxes_included"] = False
            else:
                c["taxes_included"] = True
            c["group_total_usd"] = c["stay_total_usd"] * h["rooms"]
            c["per_person_usd"] = round(c["group_total_usd"] / h["people"])
            pool.setdefault(c["name"], c)
        places = list(pool.values())
        if not places:
            raise RuntimeError("no hotel results showed up (Google may have changed the page)")

        rated = [p for p in places if p["rating"]]
        cheapest_list = sorted(rated or places, key=lambda p: p["stay_total_usd"])
        best = None
        for step in BEST_RATING_STEPS:
            good = [p for p in rated if p["rating"] >= step and (p["reviews"] or 0) >= BEST_MIN_REVIEWS]
            if good:
                best = min(good, key=lambda p: p["stay_total_usd"])
                best["best_rule"] = f"cheapest place rated {step}+ stars with {BEST_MIN_REVIEWS}+ reviews"
                break
        if best is None:
            best = max(rated or places, key=lambda p: (p["rating"] or 0, -p["stay_total_usd"]))
            best["best_rule"] = "highest-rated place found"
        rec["cheapest"] = cheapest_list[0]
        rec["best"] = best
        rec["runners_up"] = [p for p in cheapest_list[1:6] if p["name"] != best["name"]][:4]
        rec["places_seen"] = len(places)
        rec["status"] = "ok"
        log(f"  {h['city']}: cheapest {rec['cheapest']['name']} ${rec['cheapest']['group_total_usd']},"
            f" best {best['name']} ({best['rating']}) ${best['group_total_usd']}  [{len(places)} places]")
    except Exception as e:
        rec["status"] = "error"
        rec["error"] = str(e)[:300]
        log(f"  {h['city']}: FAILED - {e}")
        page.screenshot(path=str(DEBUG / f"{h['id']}_FAILED.png"))
    finally:
        page.close()
    return rec


# ---------------------------------------------------------------- main
def main():
    headless = "--headless" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
    DEBUG.mkdir(exist_ok=True)
    old = {}
    if OUT.exists():  # keep last good results if a search fails this time
        try:
            old = json.loads(OUT.read_text().split("=", 1)[1].rstrip().rstrip(";"))
        except Exception:
            old = {}

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PROFILE), channel="chrome", headless=headless, locale="en-US",
            viewport={"width": 1300, "height": 900})
        log("Flights (Google Flights):")
        flights = []
        for f in FLIGHTS:
            if not only or f["id"] in only:
                flights.append(scrape_flight(ctx, f))
                time.sleep(8)  # space the searches out
        log("Hotels (Google Hotels):")
        hotels = [scrape_hotel(ctx, h) for h in HOTELS if not only or h["id"] in only]
        # Google Flights often says "Oops" for back-to-back searches; give failed ones one more go later.
        failed = [i for i, r in enumerate(flights) if r["status"] != "ok"]
        if failed:
            log("Second try for flights that failed:")
            time.sleep(30)
            for i in failed:
                f = next(x for x in FLIGHTS if x["id"] == flights[i]["id"])
                flights[i] = scrape_flight(ctx, f)
                time.sleep(15)
        ctx.close()

    def keep_old(new, kind):
        if new["status"] == "ok":
            new["checked"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            return new
        prev = {r["id"]: r for r in old.get(kind, [])}.get(new["id"])
        if prev and prev.get("status") in ("ok", "stale"):
            prev = dict(prev, status="stale", error=new.get("error"))
            log(f"  -> keeping earlier result for {new['id']} from {prev.get('checked')}")
            return prev
        return new

    def merge(new, prev, order):  # with --only, keep the searches we did not redo
        got = {r["id"]: r for r in prev}
        got.update({r["id"]: r for r in new})
        return [got[o["id"]] for o in order if o["id"] in got]

    fresh = sum(r["status"] == "ok" for r in flights + hotels)
    if fresh == 0:  # nothing worked: keep the old file (and its old "last checked" time) untouched
        log("\nEvery search failed this time, so data.js was left as it was.")
        sys.exit(1)

    data = {
        "updated": dt.datetime.now().astimezone().isoformat(timespec="minutes"),  # includes time zone
        "eur_usd": eur_to_usd() or old.get("eur_usd") or 1.17,
        "flights": merge([keep_old(f, "flights") for f in flights], old.get("flights", []), FLIGHTS),
        "hotels": merge([keep_old(h, "hotels") for h in hotels], old.get("hotels", []), HOTELS),
    }
    OUT.write_text("window.TRIP_DATA = " + json.dumps(data, indent=2, ensure_ascii=False) + ";\n")
    ok = sum(r["status"] == "ok" for r in data["flights"] + data["hotels"])
    log(f"\nSaved {OUT.name}: {ok} of {len(FLIGHTS) + len(HOTELS)} searches fresh. EUR->USD {data['eur_usd']}")


if __name__ == "__main__":
    main()
