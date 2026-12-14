# Secondhand

Secondhand clears small Manhattan offices that are moving out by a deadline and resells their mid-range furniture as matched sets to startups moving in. Lugg delivers office to office, so Secondhand owns no trucks.

This repo is the clickable prototype used in the pitch. It is one self-contained page: open `index.html` by double-clicking it, or use the GitHub Pages link. Everything resets on reload.

## What is simulated

Lugg booking through the partner API, the SMS code (always `123456`), payments and payouts, live truck tracking and the AI camera. Prices and fees are estimates. The page says this in its footer and at booking.

## Demo walkthrough

1. Explore: open a listing, then the seller profile link.
2. Choose Local delivery, a 1-hour window, address `125 W 26th St`, ZIP `10001`, then Reserve.
3. Verify phone: any 10-digit number, code `123456`.
4. On the tracker, press Auto-play. At Arrived, tick both items and confirm. The payout shows the seller's 50% share and Secondhand's 50%.
5. Rate and post a review, then open the seller profile.
6. My Page, Clear-out: the seller's side for a 15-person office ($1,200 fee, about $1,090 back, net cost about $110).
7. Sell: take a photo, review the listing, the move-out deadline and the clear-out quote, then publish.

The map needs the Leaflet library from cdnjs (internet). Without it, the map shows a short message and the rest of the flow still works.

## Tests

```
pip install playwright && python -m playwright install chromium
python tools/e2e_test.py index.html        # full flow, 49 checks
python tools/viewport_check.py index.html  # buyer and seller flows at 1280x720, 1440x900, 1920x1080, 390x844
```

Screenshots go to `tools/screenshots/`. `tools/build_map.py` rebuilds the Manhattan street map embedded in `index.html`; see its header.
