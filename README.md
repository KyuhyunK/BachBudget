# Munich + Mayrhofen · February 2027

A small website with our flights, places to stay and an estimated cost per person.

**Plan:** fly in Feb 19–20 → Mayrhofen Feb 21–24 (4 of us, skiing) → Munich Feb 24–27 (6 of us) → fly home Feb 27.

## What's on the site
- **Flights**: the *Best* and *Cheapest* round trip for each group (Atlanta week-long, Seattle week-long, Atlanta half-week).
- **Places to stay**: the *Best* and *Cheapest* place in Mayrhofen (week-long crew) and Munich (everyone).
- **Cost per person**: flights + your share of rooms + food + trains/transit (+ optional skiing), with toggles.

## Where the prices come from
Skyscanner and Booking.com block automated price checks, so the scraper runs the **same searches**
(routes, dates, travellers, rooms) on **Google Flights** and **Google Hotels**. Google Hotels includes
Booking.com's prices. Each card links back to Skyscanner and Booking.com so you can compare before booking.

- *Best flight* = Google Flights' "Best" pick (price + convenience). *Cheapest* = lowest fare.
- *Best place to stay* = the cheapest place rated 4.5★+ with 100+ reviews. *Cheapest* = lowest total price
  (hostel dorm beds are left out because our searches are for private rooms, 2 people per room).
- Food and transport are estimates. Edit the numbers at the top of `app.js`.

## Refresh the prices
Prices refresh **automatically every day at 9:00 AM** (or when the Mac next wakes up) from our trip Mac, and the
site updates a minute later. Checks stop after the trip (Feb 27, 2027). The log is in `scraper/update.log`.

To refresh by hand:
```bash
./update.sh
```
A Chrome window opens for a few minutes. Leave it alone until it closes. The new prices are saved to
`data.js` and pushed to GitHub, and the website updates about a minute later.
Screenshots of every search are saved in `scraper/debug/` if you want to check what was read.

## Files
- `index.html`, `app.js`: the website
- `data.js`: the latest prices (written by the scraper)
- `scraper/scrape.py`: the scraper
- `update.sh`: re-check prices and publish
