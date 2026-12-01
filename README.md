# Attribution and Incrementality: Google Merchandise Store (GA4)

**[Read the write-up with charts →](https://karthick0111.github.io/attribution-incrementality/)**
(the same notebook is also viewable on GitHub at [`notebooks/attribution_incrementality.ipynb`](notebooks/attribution_incrementality.ipynb))

**Paid Search gets credit for 70 orders. At most about 7 of them look
incremental.**

- **Matched comparison:** users who clicked a paid ad bought no more than
  comparable users who didn't. The estimate is −21 incremental orders, with a
  95% interval of −48 to +7. That puts the incremental share of Paid Search's
  attributed orders at no more than 10%, and possibly zero.
- **Switch-off:** Paid Search was switched off on 22 Jan 2021. Orders did not
  fall, and Organic Search sessions rose the same day.
- **Geo test design:** a properly randomised state-level geo test could not
  have settled the question. Over 4 weeks it can only detect a 33% lift, while
  Paid Search's entire attributed share is 1.4%.

## Incrementality: how much of Paid Search's credit would have happened anyway?

Paid Search is the channel where the "would it have happened anyway" question
matters, because it is bought media. Three independent angles were used, each
with its own weakness, and they agree.

### A. The switch-off (natural experiment): `outputs/incr_A_switch_off.csv`

| | Before (4–21 Jan, 18 days) | After (22–25 Jan, 4 days) |
|---|---|---|
| Paid Search sessions per day | 88.6 | 2.3 |
| Orders per day | 32.4 | 54.5 |

- **Orders rose rather than fell:** +22.1 per day, with a 95% interval of
  −4.4 to +48.5.
- If every Paid-Search-attributed order were incremental, the switch-off
  should have cost about **0.56 orders a day**.
- The interval is **48 times wider** than that expected loss. This natural
  experiment cannot tell 0% incremental from 100%. The most it shows is that
  orders did not drop.
- **Organic Search sessions rose by 476 a day** on the same day, against 86
  lost paid sessions. That is consistent with paid clicks moving to organic,
  but the rise is 5.5 times larger than the paid loss, so something else
  changed as well.
- Only 4 clean days follow the switch-off. From 26 Jan, purchases in Google's
  export fall to near zero while sessions stay normal, so those days are
  excluded.

### B. Matched users (observational): `outputs/incr_B_matched.csv`

- **Comparison:** 7,630 users with at least one Paid Search session, against
  users who never clicked a paid ad. The groups were matched exactly on
  country, device and the week they were first seen; 7,608 treated users had
  a match.
- **Raw gap:** 0.0177 orders per paid user, against 0.0195 for everyone else.
- **Matched effect:** −0.0027 orders per user, with a 95% interval of −0.0063
  to +0.0009.
- **Incremental orders:** −21, with a 95% interval of −48 to +7. Last non-direct
  click credits these same users with **70** orders.
- **Incremental share of attributed orders:** −29%, with a 95% interval of
  −68% to +10%.

This is observational. Matching on country, device and cohort cannot remove
search intent. People who click ads may be more motivated buyers, which would
inflate this estimate, or they may be browsing on generic terms, which would
deflate it. The interval rules out large positive effects but does not prove
zero.

### C. A proper test: state-level geo holdout design: `outputs/incr_C_geo_power.csv`

- **Design:** randomise the 51 US states (states plus DC) into test and
  control, turn Paid Search off in the test states, and compare orders with a
  ratio difference-in-differences.
- **Power analysis:** 2,000 placebo tests on real daily state orders before
  the switch-off, with no real effect present. The false-positive rate is
  4–5%, so the tests are calibrated.

| Test length (after 4 weeks of pre-period) | Detectable lift, random split | Detectable lift, matched pairs |
|---|---|---|
| 1 week | 69% | 69% |
| 2 weeks | 50% | 49% |
| 4 weeks | 37% | **33%** |
| 6 weeks | 32% | 26% |

Detecting Paid Search's entire attributed share (1.44% of orders) would take
roughly **2,000 weeks**, assuming noise shrinks with the square root of test
length. **A geo holdout is the wrong tool for a channel this small at this
order volume.**

The test that could work is a user-level holdout run by the ad platform, such
as a Google Ads conversion lift study, which randomises ad exposure per person.
At the observed paid traffic (about 7,600 users over 3 months), even that would
need a long run. The practical decision is to cap Paid Search spend until a
lift study shows otherwise.

## Attribution: the model matters less than the measurement setup

**Changing the attribution model moves any channel's share of orders by at most
5.6 points. Fixing one GA4 setting moves it by 14.2.**

Seven models (last touch, last non-direct, first touch, linear, time decay,
position-based, and a data-driven Markov chain) were run over the same 4,903
reconciled orders. With the store's self-referral excluded, the largest swing
between models is Direct, at 17.4%–23.0% of orders. Leaving self-referral in,
as the GA4 property was configured, moves Direct's last-non-direct share from
17.4% to 3.2% (14.2 points) and Organic Search's from 43.3% to 34.9%
(8.4 points).

The reason is path structure. **Only 23% of converting journeys touch more
than one channel.** The other 77% are single-channel, and every model credits
them identically, so model choice can only reallocate credit on about a
quarter of orders.

### Share of orders by model (self-referral excluded, 95% bootstrap interval)

| Channel | Last touch | Last non-direct | First touch | Linear | Time decay | Position | Markov |
|---|---|---|---|---|---|---|---|
| Organic Search | 41.1 [39.6, 42.7] | 43.3 [41.8, 45.0] | 42.7 [41.1, 44.4] | 41.5 [40.1, 43.1] | 41.8 [40.4, 43.2] | 41.7 [40.1, 43.2] | 40.6 [39.3, 41.8] |
| Obfuscated in sample | 33.1 [31.5, 34.7] | 35.1 [33.5, 36.8] | 30.1 [28.4, 31.6] | 31.6 [30.2, 32.9] | 32.0 [30.8, 33.5] | 31.6 [30.3, 33.0] | 31.7 [30.5, 32.8] |
| Direct | 21.9 [20.5, 23.3] | 17.4 [16.2, 18.7] | 22.7 [21.3, 24.2] | 22.8 [21.6, 24.1] | 22.1 [20.8, 23.4] | 22.6 [21.3, 23.7] | 23.0 [22.1, 24.1] |
| Referral | 2.0 [1.6, 2.5] | 2.2 [1.8, 2.6] | 2.4 [1.8, 3.0] | 2.2 [1.8, 2.6] | 2.1 [1.7, 2.5] | 2.2 [1.8, 2.6] | 2.4 [2.0, 2.8] |
| Paid Search | 1.3 [1.0, 1.7] | 1.4 [1.1, 1.8] | 1.7 [1.3, 2.1] | 1.4 [1.1, 1.8] | 1.4 [1.1, 1.7] | 1.5 [1.2, 1.8] | 1.7 [1.4, 2.0] |

Email (0.4–0.5%) and Affiliates (≤0.2%) are omitted from the table. The full
results, including the as-configured run, are in `outputs/attribution_credit.csv`.

Where models do disagree, it is in the expected direction:
- **Last non-direct** gives Direct its lowest share (17.4%), because it moves
  Direct-ending journeys back to an earlier channel.
- **First touch** gives the obfuscated bucket its lowest share (30.1%).
- **Markov** sits close to linear.

## Data

- **Sessions:** `bigquery-public-data.ga4_obfuscated_sample_ecommerce`,
  1 Nov 2020 – 31 Jan 2021. There are 360,129 sessions from 270,154 users,
  extracted by `sql/01_sessions.sql`.
- **Orders:** the 4,903 reconciled orders ($339,515) from the
  `ga4-ecommerce-funnel` project. Orders are deduplicated on transaction ID,
  with IDs that were sent as integers recovered from the raw event.
- **Channels:** the same channel grouping as that project.

## Method

- **Journeys:** a user's sessions up to and including the session with an
  order. After each order a new journey starts. There are 4,435 converting
  journeys (some contain more than one order).
- **Self-referral sessions are dropped as touchpoints.** The previous project
  showed they are the store referring to itself. 10.5% of converting journeys
  consist only of self-referral sessions, and these fall back to Direct, as
  GA4 does.
- **`(not recorded)` sessions are treated as Direct.** That is how GA4 labels
  a session with no source.
- **Time decay** uses a 7-day half-life, GA4's documented setting.
- **Position-based** gives 40% to the first touch, 40% to the last, and splits
  20% across the middle.
- **Markov** is a first-order chain. Each channel's credit is its removal
  effect: the drop in conversion probability when that channel is removed
  from every path.
- **Intervals** come from a Poisson bootstrap over journeys, with 500
  resamples per model.

## Limitations

- 31–35% of orders are credited to "Obfuscated in sample", because Google
  replaced those source values. The real split of that bucket is unknown.
- Journeys only see sessions inside the 92-day export window, so first touch
  is truncated for users acquired before 1 Nov 2020.
- Attribution says which channel was *present* before a purchase, not which
  one *caused* it. That is why the incrementality analysis exists.
- **No incrementality analysis here is a randomised experiment.**
  - A is 4 days of a natural experiment, with a concurrent rise in organic
    traffic.
  - B counts matched users' orders across the whole window, including any
    orders before their first paid click, and cannot control for search
    intent.
  - C is a design and power calculation, not a test that was run.
- Paid Search campaign names are obfuscated in the sample (`<Other>`), so
  brand and non-brand search cannot be separated. Brand search is usually the
  least incremental.

## Repo

| Path | What it does |
|---|---|
| `sql/01_sessions.sql` | One row per session: channel, date, device, country, reconciled orders and revenue |
| `src/attribution.py` | Journey building, seven attribution models, bootstrap intervals |
| `src/incrementality.py` | Switch-off analysis, matched-user estimate, geo-holdout power simulation |
| `outputs/incr_*.csv` | Results of the three incrementality analyses, plus the daily series behind the switch-off chart |
| `notebooks/` | `build_notebook.py` writes the write-up notebook; the executed `.ipynb` renders on GitHub |
| `docs/index.html` | The notebook exported as a page, served by GitHub Pages |
| `src/run_queries.py` | BigQuery runner with dry-run estimate and byte cap |
| `tests/` | Attribution models on hand-built paths; incrementality estimators on synthetic data with known effects; SQL parse checks |
| `outputs/attribution_credit.csv` | Credit by channel × model × touchpoint rule, with intervals |

```bash
uv sync
cp .env.example .env                       # set GCP_PROJECT_ID
uv run python src/run_queries.py           # ~1.7 GB scanned
uv run python src/attribution.py --boot 500
uv run python src/incrementality.py        # ~15 s
uv run pytest

# Rebuild the published notebook (reads only outputs/*.csv, no BigQuery needed)
uv run python notebooks/build_notebook.py
uv run jupyter nbconvert --to notebook --execute --inplace notebooks/attribution_incrementality.ipynb
uv run jupyter nbconvert --to html --no-input notebooks/attribution_incrementality.ipynb --output-dir docs --output index
```
