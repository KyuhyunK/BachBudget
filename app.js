// Trip website logic. Prices come from data.js (written by scraper/scrape.py).
// Everything in EST below is an estimate. Edit the numbers here to change the math.

const EST = {
  // Euros per person per day
  food: {
    budget:  { label: "Budget",    mountain: 45,  city: 35,  travel: 25 },
    mid:     { label: "Mid-range", mountain: 75,  city: 60,  travel: 35 },
    splurge: { label: "Splurge",   mountain: 115, city: 100, travel: 50 },
  },
  // Euros per person
  transport: {
    airportCity: 16,        // Munich Airport <-> city, S-Bahn S1/S8, one way
    airportToMayrhofen: 49, // S-Bahn to Munich Hbf + train via Jenbach + Zillertalbahn
    mayrhofenToMunich: 33,  // train via Jenbach, saver fare
    munichDay: 10,          // MVV day ticket, inner zone
  },
  ski: { passPerDay: 82, rentalPerDay: 40 },
};

// Who is travelling, and what each kind of traveller pays for.
const TRAVELERS = [
  {
    id: "atl_week", flight: "atl_week", title: "Week-long", from: "Atlanta", mayrhofen: true, munich: true,
    food: { mountain: 3, city: 3, travel: 1 },
    transport: [["airportToMayrhofen", 1], ["mayrhofenToMunich", 1], ["munichDay", 3], ["airportCity", 1]],
    transportText: "Airport → Mayrhofen by train, train back to Munich, 3 Munich day tickets, train to the airport",
  },
  {
    id: "sea_week", flight: "sea_week", title: "Week-long", from: "Seattle", mayrhofen: true, munich: true, extraNight: true,
    food: { mountain: 3, city: 3, travel: 2 },
    transport: [["airportToMayrhofen", 1], ["mayrhofenToMunich", 1], ["munichDay", 3], ["airportCity", 1]],
    transportText: "Airport → Munich → Mayrhofen by train, train back to Munich, 3 Munich day tickets, train to the airport",
  },
  {
    id: "atl_half", flight: "atl_half", title: "Half-week", from: "Atlanta", mayrhofen: false, munich: true,
    food: { mountain: 0, city: 2, travel: 1 },
    transport: [["airportCity", 2], ["munichDay", 2]],
    transportText: "Airport trains both ways and 2 Munich day tickets",
  },
];

const D = window.TRIP_DATA || { flights: [], hotels: [], eur_usd: 1.1 };
const FX = D.eur_usd || 1.1;
const state = { flight: "cheapest", hotel: "cheapest", food: "mid", ski: false, skiDays: 2, rent: true };

const $ = (s) => document.querySelector(s);
const usd = (n) => n == null || isNaN(n) ? "–" : n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const eur = (n) => "€" + n.toLocaleString("en-US", { maximumFractionDigits: 0 });
const e2u = (n) => n * FX;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const flightRec = (id) => D.flights.find((f) => f.id === id);
const hotelRec = (id) => D.hotels.find((h) => h.id === id);
const shortDay = (s) => (s || "").replace(/^(\w{3})\w*, (\w{3})\w* (\d+)$/, "$1 $2 $3");
const sameFlight = (a, b) => a && b && a.price_usd === b.price_usd && a.airlines === b.airlines && a.depart_time === b.depart_time;

// ------------------------------------------------------------------ per-person math
function personCost(t) {
  const rows = [];
  let missing = false;
  const fr = flightRec(t.flight);
  const f = fr && fr[state.flight];
  if (f) rows.push(["Flight", `${f.airlines || ""}${f.stops ? " · " + f.stops : ""}`, f.price_usd]);
  else { rows.push(["Flight", "price not available yet", null]); missing = true; }

  const stays = [["mayrhofen", t.mayrhofen], ["munich", t.munich]];
  for (const [id, on] of stays) {
    if (!on) continue;
    const h = hotelRec(id);
    const pick = h && h[state.hotel];
    if (pick) rows.push([`${h.city} stay`, `${pick.name} · your 1/${h.people} share of ${usd(pick.group_total_usd)}`, pick.group_total_usd / h.people]);
    else { rows.push([`${id === "munich" ? "Munich" : "Mayrhofen"} stay`, "price not available yet", null]); missing = true; }
  }

  if (t.extraNight) {
    const h = hotelRec("munich");
    const pick = h && h[state.hotel];
    if (pick) rows.push(["Extra night, Feb 20", `Your own room in Munich before Mayrhofen (estimate: one night at ${pick.name})`, pick.stay_total_usd / h.nights]);
  }

  const fs = EST.food[state.food];
  const foodEur = t.food.mountain * fs.mountain + t.food.city * fs.city + t.food.travel * fs.travel;
  const days = [t.food.mountain && `${t.food.mountain} days in Mayrhofen`, `${t.food.city} in Munich`, `${t.food.travel} travel day${t.food.travel > 1 ? "s" : ""}`].filter(Boolean).join(", ");
  rows.push([`Food (${fs.label.toLowerCase()})`, days, e2u(foodEur)]);

  const trEur = t.transport.reduce((s, [k, n]) => s + EST.transport[k] * n, 0);
  rows.push(["Getting around", t.transportText, e2u(trEur)]);

  if (state.ski && t.mayrhofen) {
    const skiEur = state.skiDays * (EST.ski.passPerDay + (state.rent ? EST.ski.rentalPerDay : 0));
    rows.push(["Skiing", `${state.skiDays}-day lift pass${state.rent ? " + ski rental" : ""}`, e2u(skiEur)]);
  }
  const total = rows.reduce((s, r) => s + (r[2] || 0), 0);
  return { rows, total, missing };
}

function renderPeople() {
  let group = 0, partial = false;
  const counts = { atl_week: +$("#nAtlWeek").value || 0, sea_week: +$("#nSeaWeek").value || 0, atl_half: +$("#nAtlHalf").value || 0 };
  $("#people").innerHTML = TRAVELERS.map((t) => {
    const c = personCost(t);
    group += c.total * counts[t.id];
    if (c.missing && counts[t.id]) partial = true;
    return `<div class="card">
      <div class="who">${esc(t.title)} · from ${esc(t.from)}</div>
      <div class="total">${usd(c.total)} <small>per person${c.missing ? ", not counting missing prices" : ""}</small></div>
      <table class="brk">${c.rows.map(([a, sub, v]) => `<tr><td>${esc(a)}<span class="sub">${esc(sub)}</span></td><td>${usd(v)}</td></tr>`).join("")}</table>
    </div>`;
  }).join("");
  $("#groupTotal").textContent = usd(group) + (partial ? " (partial)" : "");
  const week = counts.atl_week + counts.sea_week, all = week + counts.atl_half;
  const mh = hotelRec("mayrhofen"), mu = hotelRec("munich");
  const wantWeek = mh ? mh.people : 4, wantAll = mu ? mu.people : 6;
  $("#groupWarn").textContent = (week !== wantWeek || all !== wantAll)
    ? `Heads up: room shares assume ${wantWeek} people in Mayrhofen and ${wantAll} in Munich, as in the searches. With ${week} and ${all}, the real room shares will differ.`
    : "";
}

// ------------------------------------------------------------------ flights
function flightOption(f, kind, rec) {
  if (!f) return "";
  const both = kind === "both";
  const tags = both ? `<span class="tag best">BEST</span> <span class="tag cheap">CHEAPEST</span>`
                    : `<span class="tag ${kind === "best" ? "best" : "cheap"}">${kind === "best" ? "BEST" : "CHEAPEST"}</span>`;
  const chosen = both || kind === state.flight;
  const lay = (f.layovers || []).length ? `<div class="meta">Layover${f.layovers.length > 1 ? "s" : ""}: ${f.layovers.map(esc).join(" · ")}</div>` : "";
  const times = f.depart_time ? `<div class="meta">Leaves ${esc(f.depart_time)} ${esc(shortDay(f.depart_day))} → lands ${esc(f.arrive_time)} ${esc(shortDay(f.arrive_day))}</div>` : "";
  return `<div class="opt ${chosen ? "chosen" : ""}">
    <div class="price">${usd(f.price_usd)}<small>round trip</small></div>
    ${tags}${rec.status === "stale" ? ` <span class="tag stale">from ${esc(rec.checked)}</span>` : ""}
    <h4>${esc(f.airlines || "")}</h4>
    <div class="meta">${esc([f.stops, f.duration].filter(Boolean).join(" · "))} (outbound)</div>
    ${times}${lay}
  </div>`;
}

function renderFlights() {
  $("#flightCards").innerHTML = TRAVELERS.map((t) => {
    const r = flightRec(t.flight);
    if (!r) return "";
    const body = (r.best || r.cheapest)
      ? (sameFlight(r.best, r.cheapest) ? flightOption(r.best, "both", r) : flightOption(r.best, "best", r) + flightOption(r.cheapest, "cheapest", r))
      : `<p class="err">Couldn't get prices this time. Use the links below.</p>`;
    return `<div class="card">
      <div class="routeh"><h3>${esc(r.route)}</h3><span class="meta">${esc(r.dates)}</span></div>
      <div class="who" style="margin-bottom:10px">${esc(r.who)}</div>
      ${body}
      <div class="meta" style="margin-top:10px;font-size:13px">You pick the return flight on the next screen. The round-trip price already includes one.</div>
      <div class="links"><a href="${esc(r.search_url)}" target="_blank" rel="noopener">Open on Google Flights ↗</a><a href="${esc(r.skyscanner_url)}" target="_blank" rel="noopener">Compare on Skyscanner ↗</a></div>
    </div>`;
  }).join("");
}

// ------------------------------------------------------------------ hotels
function bookingLink(h, p) {
  const q = new URLSearchParams({ ss: `${p.name}, ${h.city}`, checkin: h.checkin, checkout: h.checkout, group_adults: h.people,
    no_rooms: h.rooms, group_children: 0, lang: "en-us", selected_currency: "USD" });
  return "https://www.booking.com/searchresults.html?" + q;
}

function hotelOption(h, p, kind) {
  if (!p) return "";
  const both = kind === "both";
  const tags = both ? `<span class="tag best">BEST</span> <span class="tag cheap">CHEAPEST</span>`
                    : `<span class="tag ${kind === "best" ? "best" : "cheap"}">${kind === "best" ? "BEST" : "CHEAPEST"}</span>`;
  const chosen = both || kind === state.hotel;
  const rating = p.rating ? `★ ${p.rating} (${(p.reviews || 0).toLocaleString()} reviews)` : "no rating yet";
  return `<div class="opt ${chosen ? "chosen" : ""}">
    <div class="price">${usd(p.group_total_usd)}<small>${h.rooms} rooms · ${h.nights} nights</small></div>
    ${tags}${h.status === "stale" ? ` <span class="tag stale">from ${esc(h.checked)}</span>` : ""}${p.deal ? ` <span class="tag cheap">${esc(p.deal)}</span>` : ""}
    <h4>${esc(p.name)}</h4>
    <div class="meta">${esc([rating, p.kind].filter(Boolean).join(" · "))}</div>
    <div class="meta">≈ <b>${usd(p.per_person_usd)} each</b> · ${usd(p.stay_total_usd / h.nights)}/night per room${p.taxes_included === false ? " (before taxes)" : ""}</div>
    <div class="links">${p.link ? `<a href="${esc(p.link)}" target="_blank" rel="noopener">Google Hotels ↗</a>` : ""}<a href="${esc(bookingLink(h, p))}" target="_blank" rel="noopener">Find on Booking.com ↗</a></div>
  </div>`;
}

function renderHotels() {
  $("#hotelCards").innerHTML = D.hotels.map((h) => {
    const who = h.id === "mayrhofen" ? "Week-long crew" : "Everyone (week-long + half-week)";
    let body;
    if (h.best || h.cheapest) {
      body = h.best && h.cheapest && h.best.name === h.cheapest.name
        ? hotelOption(h, h.best, "both")
        : hotelOption(h, h.best, "best") + hotelOption(h, h.cheapest, "cheapest");
      if ((h.runners_up || []).length) {
        body += `<details><summary>More cheap options</summary><ul>${h.runners_up.map((p) =>
          `<li><a href="${esc(p.link || bookingLink(h, p))}" target="_blank" rel="noopener">${esc(p.name)}</a> · ${usd(p.group_total_usd)} total${p.rating ? ` · ★ ${p.rating}` : ""}</li>`).join("")}</ul></details>`;
      }
    } else {
      body = `<p class="err">Couldn't get prices this time. Use the links below.</p>`;
    }
    return `<div class="card">
      <div class="routeh"><h3>${esc(h.city)}</h3><span class="meta">${esc(h.dates)}</span></div>
      <div class="who" style="margin-bottom:10px">${esc(who)} · ${h.people} people · ${h.rooms} rooms</div>
      ${body}
      <div class="links"><a href="${esc(h.search_url)}" target="_blank" rel="noopener">All results on Google Hotels ↗</a><a href="${esc(h.booking_url)}" target="_blank" rel="noopener">Our Booking.com search ↗</a></div>
    </div>`;
  }).join("");
}

// ------------------------------------------------------------------ estimates + notes
function renderEstimates() {
  $("#fx").textContent = `€1 = $${FX.toFixed(2)}`;
  const T = EST.transport, F = EST.food;
  const row = (a, b, e, src) => `<tr><td><b>${a}</b><span class="sub">${b}${src ? " · " + src : ""}</span></td><td class="n">${e}</td></tr>`;
  const src = (u, t) => `source: <a href="${u}" target="_blank" rel="noopener">${t}</a>`;
  const both = (n) => `${eur(n)} <span class="meta">(${usd(e2u(n))})</span>`;
  $("#estTable").innerHTML = `<tr><th>What</th><th style="text-align:right">Per person</th></tr>` +
    row("Munich Airport ↔ city", "S-Bahn S1/S8, one way", both(T.airportCity), src("https://www.mvv-muenchen.de/en/tickets-subscriptions-prices/airport-city-day-ticket/", "MVV")) +
    row("Airport → Mayrhofen", "S-Bahn + train via Jenbach + Zillertalbahn", both(T.airportToMayrhofen), src("https://www.thetrainline.com/en/train-times/munich-to-mayrhofen-im-zillertal", "Trainline")) +
    row("Mayrhofen → Munich", "Train via Jenbach, saver fare", both(T.mayrhofenToMunich), src("https://www.thetrainline.com/en/train-times/mayrhofen-im-zillertal-to-munich", "Trainline")) +
    row("Munich transit", "Day ticket, inner zone", both(T.munichDay) + "/day", src("https://www.mvv-muenchen.de/en/tickets-subscriptions-prices/single-day-ticket/", "MVV")) +
    row("Food in Mayrhofen", "Ski-resort prices: budget / mid / splurge", `${eur(F.budget.mountain)} / ${eur(F.mid.mountain)} / ${eur(F.splurge.mountain)}<span class="sub">a day</span>`, "") +
    row("Food in Munich", "Budget / mid / splurge (a beer hall dinner with a Maß is about €25–35)", `${eur(F.budget.city)} / ${eur(F.mid.city)} / ${eur(F.splurge.city)}<span class="sub">a day</span>`, src("https://radicalstorage.com/travel/is-munich-expensive/", "Munich costs 2026")) +
    row("Travel-day meals", "Airports and trains", `${eur(F.budget.travel)} / ${eur(F.mid.travel)} / ${eur(F.splurge.travel)}<span class="sub">a day</span>`, "") +
    row("Lift pass (optional)", "Mayrhofen day pass, 2026/27", both(EST.ski.passPerDay) + "/day", src("https://www.mayrhofen.at/en/stories/prices-and-opening-hours-winter", "mayrhofen.at")) +
    row("Ski + boot rental (optional)", "Typical resort rental", both(EST.ski.rentalPerDay) + "/day", "");

  const notes = [];
  const sea = flightRec("sea_week"), seaF = sea && sea[state.flight];
  if (seaF && seaF.arrive_day) notes.push(`<b>Seattle crew:</b> the ${state.flight} flight lands ${esc(seaF.arrive_time)} ${esc(shortDay(seaF.arrive_day))}, the night before Mayrhofen check-in (Feb 21). That night isn't in our searches, so it's estimated as one night in a Munich room.`);
  const half = flightRec("atl_half"), halfF = half && half[state.flight];
  if (halfF && halfF.arrive_day) notes.push(`<b>Half-week crew:</b> leaving Atlanta Feb 24 means landing ${esc(halfF.arrive_time)} ${esc(shortDay(halfF.arrive_day))}, but the Munich search starts Feb 24 for all 6 of us. Your room would sit empty the first night, so it may be cheaper to book your room for Feb 25–27 separately.`);
  notes.push(`Hotel prices assume 2 people per room. Check the room type before booking, since some cheap listings are small doubles.`);
  $("#notes").innerHTML = notes.map((n) => `<div class="note">${n}</div>`).join("");
}

function renderAll() {
  document.querySelectorAll(".seg").forEach((seg) => seg.querySelectorAll("button").forEach((b) =>
    b.setAttribute("aria-pressed", String(state[seg.dataset.key] === b.dataset.v))));
  $("#skiDays").disabled = !state.ski; $("#rentOn").disabled = !state.ski;
  renderPeople(); renderFlights(); renderHotels(); renderEstimates();
}

// ------------------------------------------------------------------ wiring
document.querySelectorAll(".seg").forEach((seg) => seg.addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  state[seg.dataset.key] = b.dataset.v; renderAll();
}));
$("#skiOn").addEventListener("change", (e) => { state.ski = e.target.checked; renderAll(); });
$("#skiDays").addEventListener("change", (e) => { state.skiDays = +e.target.value; renderAll(); });
$("#rentOn").addEventListener("change", (e) => { state.rent = e.target.checked; renderAll(); });
["#nAtlWeek", "#nSeaWeek", "#nAtlHalf"].forEach((id) => $(id).addEventListener("input", renderPeople));

if (D.updated) {
  const d = new Date(D.updated.includes("T") ? D.updated : D.updated.replace(" ", "T"));
  $("#updated").textContent = "Prices last checked " + d.toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
}
if (!window.TRIP_DATA) $("#updated").textContent = "No price data yet. Run ./update.sh";
renderAll();
