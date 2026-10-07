"""Explanations for Watch rows the workbook's Indicator Guide tab predates
(the tab covers the original core; these sections were added 6/5+ per the
Update Log). Written 2026-07-19 in the guide tab's WHAT/WHY format. The
workbook's own guide text always wins when both exist — these fill gaps only.
Keyed by regex against the indicator label.
"""

SUPPLEMENT = [
    (r"^Brent Crude", """WHAT: Global benchmark crude price (North Sea). Sets the worldwide oil price that everything downstream keys off.

WHY IT MATTERS: First link in the thesis chain — supply shock shows up here before the pump. Sustained >$80 = fuel-cost pressure feeding into gas prices and consumer budgets."""),
    (r"^WTI Crude", """WHAT: US benchmark crude (West Texas Intermediate) — the input price American refiners actually pay.

WHY IT MATTERS: >$75 sustained squeezes US refining economics into pump prices. Tracks Brent but reflects domestic supply/logistics."""),
    (r"^US Avg Gasoline", """WHAT: AAA national average price of regular, confirmed against EIA's weekly retail survey when they agree within 5¢.

WHY IT MATTERS: The linchpin of the thesis — this is the price consumers feel weekly. $4.00 is the psychological and budgetary line; what matters is DURATION above it, not the spike (see the months clock)."""),
    (r"^Strait of Hormuz Status", """WHAT: Your 0-to-1 judgment scale on the strait: 0 = open/normal, 0.5 = threatened, 0.75 = deteriorating/attacks, 1 = closed. Manual entry only — this is an assessment, not a feed.

WHY IT MATTERS: ~20% of global oil transits Hormuz. This is the supply-shock driver behind the whole gas thesis; the transit count row is its objective cross-check."""),
    (r"^XLY vs SPY", """WHAT: Consumer Discretionary sector ETF (XLY) return minus S&P 500 (SPY) return over the trailing ~30 days.

WHY IT MATTERS: The market's live, money-weighted vote on whether the consumer is cracking. Discretionary underperforming by 5%+ means investors are pricing in the pullback before it shows in government data."""),
    (r"^Discretionary Earnings Cuts", """WHAT: Running count of major consumer-discretionary companies cutting guidance THIS QUARTER citing consumer weakness (2-source verification rule; LULU 6/5 and DG 3/13 so far). Manual entry.

WHY IT MATTERS: Companies saying it out loud. Five or more in a quarter = broad corporate confirmation of the squeeze. Feeds falsifier #1 (fewer than 3 by Aug 15 argues the thesis is wrong)."""),
    (r"^Real Personal Spending", """WHAT: Real (inflation-adjusted) personal consumption expenditure, year over year — computed from FRED PCEC96.

WHY IT MATTERS: The hard-data verdict on the squeeze. Sentiment can be terrible while spending holds (that's falsifier #2's argument); if THIS goes below +0.5%, consumers aren't just scared — they've stopped."""),
    (r"^Months Gas Avg", """WHAT: Consecutive months the AAA national average has held at or above $4.00 — computed automatically from stored price history, never hand-maintained. Clock ran 4/2→6/17 (~2.5 months), then stopped when gas fell below.

WHY IT MATTERS: The thesis mechanism is a SUSTAINED squeeze, not a spike — 3+ months is where household budgets actually restructure. A re-cross of $4.00 restarts the clock (and fires a banner alert). Feeds falsifier #5's reopening-clock question."""),
    (r"Michigan Consumer Sentiment", """WHAT: University of Michigan's monthly consumer sentiment survey (preliminary mid-month, final end-of-month).

WHY IT MATTERS: How consumers FEEL about their finances — fear precedes pullback. Below 70 warns; the all-time record low is 44.8, which is where the July print now sits. Feeds falsifier #4: if sentiment recovers while gas stays high, the fear-transmission link of the thesis is broken."""),
    (r"^Kalshi: US Recession 2026$", """WHAT: Kalshi prediction-market odds of a 2026 US recession under the two-consecutive-negative-GDP-quarters definition.

WHY IT MATTERS: Data, not assessment — what people betting real money think. Tracked as information alongside your own indicator-based view, never as a substitute for it. (Ticker currently unidentified/no liquidity — shows seed value.)"""),
    (r"^Kalshi: US Recession \(NBER\)", """WHAT: Kalshi odds of an NBER-declared US recession (wired to KXRECSSNBER-26).

WHY IT MATTERS: Same data-not-assessment framing. NBER declarations lag reality by months, so this market prices the OFFICIAL call, not the economy's real-time state. Currently no liquidity — value is the seed reading until it trades."""),
    (r"^Kalshi: US Gas", """WHAT: Kalshi monthly market on whether the AAA national gas average exceeds $4/gal.

WHY IT MATTERS: A live market price on the exact linchpin of your thesis — worth watching as an odds-check on the duration clock. (Ticker unidentified yet; manual/seed value meanwhile.)"""),
    (r"^Polymarket", """WHAT: Polymarket odds of an NBER-declared US recession by end of 2026 (live via their public API).

WHY IT MATTERS: Second, independent prediction market — data, not assessment. Divergence between Kalshi and Polymarket is itself information about uncertainty."""),
    (r"^Credit Card Debt YoY", """WHAT: Total revolving consumer credit, year-over-year growth — computed from FRED REVOLSL.

WHY IT MATTERS: How the squeeze is being financed. Fast growth (>7%) means spending is running on borrowed money — the resilience is fake and has an expiration date."""),
    (r"Carrying CC Balance", """WHAT: Survey share of consumers carrying a card balance to pay for ESSENTIALS (groceries, gas, utilities). Manual entry — survey-sourced.

WHY IT MATTERS: Debt for wants is normal; debt for needs is late-stage stress. Above 60% = the cushion is gone for a majority of households."""),
    (r"^Total Household Debt Delinquency", """WHAT: NY Fed Household Debt & Credit report: share of ALL household debt (cards, auto, mortgage, student) in some stage of delinquency. Quarterly, manual entry.

WHY IT MATTERS: The broadest measure of consumer payment failure — your notes flag it rising toward pre-2008 territory. Feeds falsifier #3 (flat/down delinquency argues the thesis is wrong)."""),
    (r"^Existing Home Sales", """WHAT: Annualized resale volume of existing homes (NAR via FRED), in millions.

WHY IT MATTERS: Housing is the most rate-sensitive sector and historically leads the cycle. Below 4M = frozen resale market — mobility and the renovation/furnishing economy stall with it."""),
    (r"^New Home Sales", """WHAT: Annualized new single-family home sales (Census via FRED), in thousands.

WHY IT MATTERS: Builders' ACTUAL sales — purer demand signal than resales because builders cut price/incentives fast. Below 600K = demand cracking at current mortgage rates."""),
    (r"^30-Year Mortgage", """WHAT: Freddie Mac's weekly average 30-year fixed mortgage rate.

WHY IT MATTERS: The affordability chokepoint that transmits Fed policy to the biggest purchase households make. Above 7% historically freezes the market."""),
    (r"^NAHB Housing Market", """WHAT: NAHB/Wells Fargo builder-confidence survey. Above 50 = more builders rate conditions good than poor.

WHY IT MATTERS: Builder sentiment leads housing activity by months — they see foot traffic dry up before closings do. At 37, builders are pessimistic."""),
    (r"^Continuing Jobless Claims", """WHAT: People who lost jobs and are STILL collecting unemployment — they haven't found new work. Weekly (Thursdays), FRED CCSA.

WHY IT MATTERS: THE tiebreaker for falsifier #6, your central open question. Initial claims count the layoff; continuing claims count the failure to re-land. If AI-era layoffs are being ABSORBED, this stays flat while initial claims churn. If it grinds toward 2.0M, the labor market is LAGGING and the soft-landing story breaks. This is the single row you pre-committed to trust most."""),
    (r"^Hormuz Daily Transits", """WHAT: Actual daily ship transits through the Strait of Hormuz, counted from satellite AIS data by IMF PortWatch. Baseline ~83/day; threshold 42 = 50% recovery. Publication lags a few days.

WHY IT MATTERS: The objective cross-check on the Strait status judgment row — no narrative, just a count of ships. Currently ~10/day: the physical disruption is real and worse than the last manual reading (34 on 7/5)."""),
    (r"^Fertilizer Prices", """WHAT: BLS Producer Price Index for fertilizer materials (WPU0652 via FRED), year over year. Monthly, ~2-week release lag. Nitrogenous fertilizer (urea family) is tracked in the note — it's the natural-gas-linked component.

WHY IT MATTERS: The second consumer-squeeze channel alongside gas. Urea is made from natural gas, so the same energy shock driving pump prices flows into fertilizer, then into food prices with a ~6-12 month lag. Gas hits the consumer's wallet this week; fertilizer tells you what groceries do next spring. Added 7/19/26 as a data row — no warning threshold ruled yet."""),
    (r"Crack Spread", """WHAT: The 3-2-1 crack spread — refining margin per barrel: (2×RBOB gasoline + 1×ULSD diesel − 3×WTI)/3, all in $/bbl, computed live from NYMEX futures.

WHY IT MATTERS: THE transmission mechanism between crude and the pump. At a record ~$62, refiners are passing scarcity straight through — gas can stay $4+ even if crude eases. Falling back below $30 is your pre-registered NORMALIZATION signal (banner alert) and feeds the gas-side falsifier clock."""),
    # ---- FOLK INDICATORS block (external, data-only) — added 2026-09-06 07:10 PDT
    (r"^Ulta vs SPY", """WHAT: Ulta Beauty (ULTA) return minus S&P 500 (SPY) return over the trailing ~30 days, refreshed every 30 min on trading days. Your proxy for the 'lipstick indicator' — Sam tracks Ulta specifically. Quarterly comparable-sales figures go in the note by hand.

WHY IT MATTERS: The folk theory says cheap cosmetics OUTPERFORM in downturns (Lauder, 2001) — but Ulta's 2024-25 softness was read as consumer STRESS. The direction is contested, so this row is informational: read it alongside XLY vs SPY, don't score it."""),
    (r"^Cardboard Box", """WHAT: Industrial production of paperboard containers (FRED IPN32221S, NAICS 32221, seasonally adjusted), year over year. Volume, not price.

WHY IT MATTERS: The one folk indicator with a real mechanism — nearly everything shipped goes in a box, so box output tracks goods production and shipping demand. Mostly COINCIDENT with industrial production and ISM Manufacturing, and it is monthly with a ~6-week lag, so treat it as confirmation rather than warning."""),
    (r"^Men's Underwear", """WHAT: PROXY ONLY — advance retail sales at clothing and clothing-accessory stores (FRED RSCCAS, SA), year over year. No public men's-underwear series exists; Circana/NPD panels are paid.

WHY IT MATTERS: Greenspan's claim that men stop replacing underwear first has never been systematically shown. Clothing-store sales YoY is the closest free read on the same 'deferrable basics' behavior — negative YoY is the folk 'trigger' if you want one."""),
    (r"^McDonald's", """WHAT: Manual quarterly entry — McDonald's US comparable sales and the company's own commentary on low-income traffic (earnings calls). No automatable feed.

WHY IT MATTERS: The genuinely useful one for a trade-down thesis: in 2024-25 the company itself flagged low-income visits falling. Quarterly and backward-looking, but it is a large sample of real consumer behavior rather than survey sentiment."""),
    (r"^Champagne", """WHAT: Manual entry — US champagne shipments (Comité Champagne, annual) and/or Census sparkling-wine imports (HS 2204.10, monthly).

WHY IT MATTERS: Celebration spending tracks the wealth effect and tends to LAG downturns rather than lead them. Color, not signal."""),
    (r"^Stripper Index", """WHAT: Manual entry — anecdotal reports of falling club spend/tips. No data source exists; this is internet folklore (circulating since 2022).

WHY IT MATTERS: It is an anecdote about discretionary cash spending. XLY vs SPY is the same idea with actual money-weighted data behind it."""),
    # ---- Phase 2 supply rows + cut ledger — added 2026-10-07 09:15 PDT
    (r"^Gulf crude output", """WHAT: Oil output of Saudi Arabia, Iraq, Kuwait and Iran (crude) plus the UAE and Qatar (all liquids), from EIA's monthly Short-Term Energy Outlook, as a share of the February 2026 pre-war level. Auto-updates; EIA restates history each edition.

WHY IT MATTERS: THE controlling supply number. A 'closed' Strait no longer means oil is cut off — Saudi barrels go by pipeline to the Red Sea, UAE barrels to Fujairah, the rest crosses under escort or dark and changes ships offshore. If output climbs back toward 95% while Hormuz stays 'closed', the shock is fading; if pipeline or Red Sea attacks keep output shut in, it is real whatever Tehran says. Below 90% warns. Sept 2026: 75%."""),
    (r"^Global oil inventory draw", """WHAT: Cumulative change in observed global oil stocks since February 2026, million barrels, from the IEA's monthly Oil Market Report (positive = drawn down). Manual, mid-month.

WHY IT MATTERS: The one number that nets everything — production lost, bypass gains, demand destroyed, stock released. Inventories have been covering the gap at ~2.8 million b/d; when the draw stops, the shock is over regardless of Hormuz. Above 250 M bbl warns. Aug 2026: 507."""),
    (r"^Discretionary Earnings Cuts", """WHAT: Trailing-90-day score of verified consumer-discretionary guidance CUTS on consumer, demand, fuel or affordability grounds. Rules (Sam): two independent sources per name; revenue ≥ $5B; a cut or withdrawal = 1.0, a withheld outlook = 0.5; non-US names only with significant US share. Recomputed daily from the events ledger, so it decays as cuts age out.

WHY IT MATTERS: Companies saying it out loud, with the quarter-reset artifact removed so it reads as a trend. Threshold 5 (above warns) = broad corporate confirmation. History: Q2 2026 = 2, Q3 2026 = 7.5 (this-quarter counting)."""),
    (r"^Hemline", """WHAT: Manual entry — the 1926 Taylor claim that skirt lengths track the economy. Kept on the record as folklore.

WHY IT MATTERS: It doesn't. Van Baardwijk & Franses (2010) found hemlines FOLLOW the economy with roughly a three-year lag, which makes this useless as a warning. Listed so the folk set is complete, not because it carries information."""),
]


def lookup(label):
    import re
    for pat, text in SUPPLEMENT:
        if re.search(pat, label, re.I):
            return text
    return None
