"""
King's Capital - Sector Momentum Rotation
=========================================

Every month-end:
  1. Rank the 9 original SPDR sector ETFs by their total return over the
     last LOOKBACK months.
  2. Buy the TOP_N winners, equal weight.
  3. Hold for one month, then repeat.

Compared against:
  - Equal weight in all 9 sectors (same code, TOP_N = 9)
  - SPY buy-and-hold

Based on the QuantStrat write-up:
https://quantstr.at/quant-strategies/sector-momentum-rotation/

Run:  python sector_momentum.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yfinance as yf

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
BENCHMARK = "SPY"

START = "1998-12-01"   # first full month of data for all 9 sector ETFs
END = "2026-11-01"     # yfinance's end date is exclusive -> last month is Oct 2026

LOOKBACK = 12          # months of past return used to rank sectors
TOP_N = 3              # number of sectors to hold
COST = 0.0010          # 10 bps charged on every dollar traded

DATA_FILE = Path("data/prices.csv")
RESULTS_DIR = Path("results")

# Chart colours (one per strategy, fixed so a line never changes colour)
COLOURS = {"Momentum": "#257de0", "Equal weight": "#f47230", "SPY": "#7a7a7a"}


# --------------------------------------------------------------------------
# 1. Data
# --------------------------------------------------------------------------
def load_monthly_prices():
    """Download daily adjusted closes once, cache them, return month-end prices."""
    if DATA_FILE.exists():
        daily = pd.read_csv(DATA_FILE, index_col=0, parse_dates=True)
    else:
        tickers = SECTORS + [BENCHMARK]
        daily = yf.download(tickers, start=START, end=END, auto_adjust=True,
                            progress=False)["Close"]
        DATA_FILE.parent.mkdir(exist_ok=True)
        daily.to_csv(DATA_FILE)

    # Keep the last trading day of each month
    monthly = daily.resample("ME").last()
    return monthly.dropna()


# --------------------------------------------------------------------------
# 2. Signal -> target weights
# --------------------------------------------------------------------------
def momentum_weights(prices, lookback, top_n):
    """
    Return a DataFrame of target weights decided at each month-end close.
    Row t only uses prices up to and including month t (no look-ahead).
    """
    momentum = prices / prices.shift(lookback) - 1

    # Rank 1 = best performer. "first" breaks ties by column order.
    ranks = momentum.rank(axis=1, ascending=False, method="first")
    weights = (ranks <= top_n).astype(float) / top_n

    # Only start once every sector has a full lookback of history
    return weights[momentum.notna().all(axis=1)]


# --------------------------------------------------------------------------
# 3. Backtest
# --------------------------------------------------------------------------
def backtest(prices, weights, cost):
    """
    Hold the weights chosen at month t during month t+1.

    Costs: before rebalancing we let last month's weights drift with prices,
    then pay `cost` on the total amount traded to get back to the target.
    So even keeping the same 3 sectors costs a little (we re-balance them
    back to 1/3 each).
    """
    returns = prices.pct_change()
    dates = weights.index

    current = pd.Series(0.0, index=prices.columns)   # start 100% in cash
    rows = []

    for signal_date, next_date in zip(dates[:-1], dates[1:]):
        target = weights.loc[signal_date]
        turnover = (target - current).abs().sum()

        month_ret = returns.loc[next_date]
        gross = (target * month_ret).sum()
        net = gross - cost * turnover

        rows.append({"date": next_date, "gross": gross, "net": net,
                     "turnover": turnover})

        # Let the weights drift with this month's returns
        current = target * (1 + month_ret) / (1 + gross)

    return pd.DataFrame(rows).set_index("date")


# --------------------------------------------------------------------------
# 4. Performance stats
# --------------------------------------------------------------------------
def max_drawdown(monthly_returns):
    equity = (1 + monthly_returns).cumprod()
    equity = pd.concat([pd.Series([1.0]), equity])   # starting value counts
    return (equity / equity.cummax() - 1).min()


def performance(monthly_returns, turnover=None):
    years = len(monthly_returns) / 12
    growth = (1 + monthly_returns).prod()
    stats = {
        "$100 becomes": 100 * growth,
        "CAGR": growth ** (1 / years) - 1,
        "Volatility": monthly_returns.std() * np.sqrt(12),
        "Sharpe (rf=0)": monthly_returns.mean() / monthly_returns.std() * np.sqrt(12),
        "Max drawdown": max_drawdown(monthly_returns),
        "% up months": (monthly_returns > 0).mean(),
        "Avg turnover": turnover.mean() if turnover is not None else 0.0,
    }
    return pd.Series(stats)


def format_table(table):
    out = table.copy().astype(object)
    for col in table.columns:
        for row in table.index:
            value = table.loc[row, col]
            out.loc[row, col] = f"${value:,.0f}" if row == "$100 becomes" else (
                f"{value:.2f}" if row == "Sharpe (rf=0)" else f"{value:.1%}")
    return out


# --------------------------------------------------------------------------
# 5. Sensitivity: does it only work for one lucky setting?
# --------------------------------------------------------------------------
def sensitivity_grid(prices, lookbacks, top_ns, first_date):
    sectors = prices[SECTORS]
    grid = pd.DataFrame(index=lookbacks, columns=top_ns, dtype=float)
    for lb in lookbacks:
        for n in top_ns:
            w = momentum_weights(sectors, lb, n)
            w = w[w.index >= first_date]          # same months for every cell
            result = backtest(sectors, w, COST)
            grid.loc[lb, n] = performance(result["net"])["Sharpe (rf=0)"]
    grid.index.name = "Lookback (months)"
    grid.columns.name = "Sectors held"
    return grid


# --------------------------------------------------------------------------
# 6. Charts
# --------------------------------------------------------------------------
def plot_equity(curves):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 1.3]})
    for name, rets in curves.items():
        equity = 100 * (1 + rets).cumprod()
        start = equity.index[0] - pd.offsets.MonthEnd(1)
        equity = pd.concat([pd.Series([100.0], index=[start]), equity])  # start at $100
        drawdown = equity / equity.cummax() - 1
        ax1.plot(equity, color=COLOURS[name], lw=2,
                 label=f"{name}  (${equity.iloc[-1]:,.0f})")
        ax2.plot(drawdown, color=COLOURS[name], lw=1.5)

    ax1.set_yscale("log")
    ax1.set_title("Growth of $100 (log scale, after costs)", loc="left")
    ax1.legend(frameon=False, loc="upper left")
    ax2.set_title("Drawdown", loc="left")
    ax2.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"{y:.0%}"))
    for ax in (ax1, ax2):
        ax.grid(alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "equity_curve.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_heatmap(grid, baseline_sharpe):
    fig, ax = plt.subplots(figsize=(6, 4.5))
    im = ax.imshow(grid.values.astype(float), cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(grid.columns)), grid.columns)
    ax.set_yticks(range(len(grid.index)), grid.index)
    ax.set_xlabel(grid.columns.name)
    ax.set_ylabel(grid.index.name)
    mid = np.nanmean(grid.values.astype(float))
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            value = grid.iloc[i, j]
            ax.text(j, i, f"{value:.2f}", ha="center", va="center",
                    color="white" if value > mid else "black",
                    fontweight="bold" if value > baseline_sharpe else "normal")
    ax.set_title(f"Sharpe by setting (bold = beats equal weight {baseline_sharpe:.2f})",
                 loc="left", fontsize=10)
    fig.colorbar(im, ax=ax, shrink=0.8)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "sensitivity_heatmap.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main():
    RESULTS_DIR.mkdir(exist_ok=True)
    prices = load_monthly_prices()
    sectors = prices[SECTORS]

    # Strategy and equal-weight benchmark use the exact same machinery
    momentum = backtest(sectors, momentum_weights(sectors, LOOKBACK, TOP_N), COST)
    equal = backtest(sectors, momentum_weights(sectors, LOOKBACK, len(SECTORS)), COST)
    spy = prices[BENCHMARK].pct_change().loc[momentum.index]   # no costs

    first, last = momentum.index[0], momentum.index[-1]
    print(f"\nBacktest: {first:%b %Y} to {last:%b %Y} ({len(momentum)} months)")
    print(f"Rule: top {TOP_N} of {len(SECTORS)} sectors by {LOOKBACK}-month return, "
          f"monthly rebalance, {COST * 1e4:.0f} bps costs\n")

    table = pd.DataFrame({
        f"Momentum top {TOP_N}": performance(momentum["net"], momentum["turnover"]),
        f"Momentum (no costs)": performance(momentum["gross"], momentum["turnover"]),
        "Equal weight 9": performance(equal["net"], equal["turnover"]),
        "SPY": performance(spy),
    })
    print(format_table(table).to_string())
    table.to_csv(RESULTS_DIR / "performance.csv")

    # Calendar-year returns
    yearly = pd.DataFrame({
        "Momentum": momentum["net"], "Equal weight": equal["net"], "SPY": spy,
    }).groupby(lambda d: d.year).apply(lambda x: (1 + x).prod() - 1)
    wins = (yearly["Momentum"] > yearly["Equal weight"]).sum()
    print(f"\nMomentum beat equal weight in {wins} of {len(yearly)} calendar years")
    yearly.to_csv(RESULTS_DIR / "yearly_returns.csv")

    # Robustness check
    grid = sensitivity_grid(prices, [3, 6, 9, 12], [1, 2, 3, 4],
                            first_date=momentum_weights(sectors, LOOKBACK, TOP_N).index[0])
    baseline = table.loc["Sharpe (rf=0)", "Equal weight 9"]
    print("\nSharpe ratio by lookback (rows) x sectors held (columns):")
    print(grid.round(2).to_string())
    grid.to_csv(RESULTS_DIR / "sensitivity_sharpe.csv")

    # What would we hold right now?
    latest = momentum_weights(sectors, LOOKBACK, TOP_N).iloc[-1]
    past_return = sectors.iloc[-1] / sectors.iloc[-1 - LOOKBACK] - 1
    print(f"\nSignal at {sectors.index[-1]:%b %Y} close -> hold next month:")
    for ticker in latest[latest > 0].index:
        print(f"  {ticker}  ({LOOKBACK}m return {past_return[ticker]:+.1%})")

    plot_equity({"Momentum": momentum["net"], "Equal weight": equal["net"], "SPY": spy})
    plot_heatmap(grid, baseline)
    print(f"\nCharts and CSVs saved to {RESULTS_DIR}/")


if __name__ == "__main__":
    main()
