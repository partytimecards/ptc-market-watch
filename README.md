# PTC Market Watch

Free public Pokémon TCG market dashboard for Party Time Cards. Visitors do not need an account.

## Enable the website
In GitHub, open **Settings → Pages**. Select **Deploy from a branch**, choose **main** and **/(root)**, then Save. Expected URL: https://partytimecards.github.io/ptc-market-watch/

## Daily updates
GitHub Actions imports public TCGCSV Pokémon category exports daily and writes `data/market.json` plus dated snapshots under `data/history/`. To run manually, open **Actions → Daily Pokémon market data → Run workflow**.

## Pricing methodology and limitations
- Data source: TCGCSV's public community-maintained TCGplayer catalog and market-price exports.
- Values estimate raw singles, not sealed product prices or eBay sold prices. TCGplayer market prices can be missing, stale, thinly traded, and are not guaranteed Near Mint.
- The initial importer is a prototype. Product filtering, group-to-expansion mapping, finish selection, and era classification need validation.
- Master estimates currently sum available catalog price subtypes. They are **not verified master-set checklists**. A curated, expansion-by-expansion variant map is required before these can be called complete master-set values.
- Historical movement becomes meaningful only after daily snapshots accumulate. The normalized index is separate from the dollar market total.

## Roadmap
1. Validate product and price mappings against representative sets from each era.
2. Build an audited English set checklist and variant map.
3. Improve era classification and promo handling.
4. Add set-specific card and variant breakdowns.
