# Data sources and terms

## Day-ahead electricity prices

- **Source:** California Independent System Operator (California ISO), OASIS, https://oasis.caiso.com/. Report `PRC_LMP`, market `DAM`, hubs `TH_NP15_GEN-APND` and `TH_SP15_GEN-APND`, October 2023 to November 2026.
- **Fetched:** 2026-12-30 with `scripts/fetch_prices.py`, through the documented download address, one request per month with a 5 second pause.
- **Terms:** read at https://www.caiso.com/privacy-terms-of-use on 2026-12-30 (last updated 10/02/2018).
  - "No material or information from this Website or the California ISO mobile application may be copied, reproduced, republished, uploaded, posted, transmitted or distributed except (i) as authorized in these Terms of Use, (ii) as expressly authorized in the materials and/or information contained on this Website, or (iii) as expressly authorized in writing by the California ISO."
  - Most materials "may be used by you provided that you keep intact all copyright, trademark and other proprietary notices and that you credit the California ISO when using such materials and/or information."
- **In the repo:** no California ISO prices. `study/results.json` and the demo page hold our own totals and averages from the backtest, by method and month. Credit: California ISO. The download goes to `data/`, which git ignores.

## Made-up prices

`examples/made-up-prices.csv` is synthetic. `scripts/make_prices.py` writes it from a hand-written daily shape and a fixed random seed. It reads no market data. It is part of our code and under the MIT licence.

The MIT licence covers our code and made-up data only, not California ISO prices.
