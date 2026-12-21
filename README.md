# King's Capital Sector Momentum Project

A monthly sector rotation backtest: hold the US sectors that have gone up the most over the past year, rotate every month, and see whether that beats simply owning every sector.

It replicates the [QuantStrat sector momentum rotation](https://quantstr.at/quant-strategies/sector-momentum-rotation/) study, and the headline numbers match it exactly.

## The rule

At every month-end close:

1. Take the 9 original SPDR sector ETFs: `XLB XLE XLF XLI XLK XLP XLU XLV XLY`.
2. Rank them by total return over the last **12 months**.
3. Hold the **top 3**, one third each, for the next month.
4. Pay **10 bps** on every dollar traded.

Benchmarks: an equal-weight portfolio of all 9 sectors (the same code with `TOP_N = 9`) and SPY buy-and-hold.

## Results (Jan 2000 to Oct 2026, 322 months, after costs)

| | Momentum top 3 | Equal weight 9 | SPY |
|---|---|---|---|
| $100 becomes | $937 | $989 | $823 |
| CAGR | 8.7% | 8.9% | 8.2% |
| Volatility | 14.8% | 14.7% | 15.1% |
| Sharpe (rf = 0) | 0.64 | 0.66 | 0.60 |
| Max drawdown | **-39.2%** | -49.2% | -50.8% |
| Avg monthly turnover | 46% | 3% | 0% |

![Equity curve](results/equity_curve.png)

**Takeaways**

- Momentum beat SPY but **did not beat plain equal weight** on return or Sharpe. Most of the edge over SPY comes from diversifying across sectors, not from the ranking.
- What momentum did buy is a **smaller max drawdown** (-39% vs -49%). It moved out of the crashing sectors in 2008 (-27% vs -36%) and into energy in 2022 (+8.7% while SPY fell 18%).
- It won only **10 of 27** calendar years against equal weight.
- Costs take about 0.6% a year off returns (9.3% before costs vs 8.7% after), because the portfolio turns over about 46% a month.

## Is it a lucky setting? (sensitivity)

![Sensitivity](results/sensitivity_heatmap.png)

Sharpe ratio for every lookback in {3, 6, 9, 12} months and number of sectors held in {1, 2, 3, 4}. Only 2 of 16 settings beat equal weight, and holding a single sector is worst everywhere. Longer lookbacks and more holdings help, which points to diversification doing the work.

## Design choices

- **No look-ahead.** The signal uses the month-end close; the position earns the *next* month's return.
- **Realistic turnover.** Weights drift with prices during the month, so rebalancing back to 1/3 each costs money even when the 3 sectors don't change.
- **Fair benchmark.** Equal weight runs through the same backtest function with the same costs.
- **Reproducible data.** Prices are downloaded once and cached in `data/prices.csv`, since Yahoo sometimes revises adjusted prices. Delete the file to download fresh data.

## Run it

```bash
pip install -r requirements.txt
python sector_momentum.py
```

Change `LOOKBACK`, `TOP_N`, `COST` or `END` at the top of `sector_momentum.py` to try other settings. If you move `END` forward, delete `data/prices.csv` first, and keep `END` on the first day of a month so the last month is complete.

Outputs go to `results/`: `performance.csv`, `yearly_returns.csv`, `sensitivity_sharpe.csv` and the two charts.

## Limitations

- Close-to-close execution with a flat 10 bps cost. No taxes, spreads or market impact.
- Only the 9 original sectors. Real estate (XLRE) and communication services (XLC) launched too late for the full sample.
- A single 27-year sample. The setting was taken from the source article, not fitted here.

*Educational project, not investment advice.*
