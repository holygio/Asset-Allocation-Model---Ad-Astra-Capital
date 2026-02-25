"""
parameter_optimization.py
--------------------------
Threshold Sensitivity Analysis for the Ad Astra Quantitative Backtesting Framework.

Sweeps the rebalance threshold from 2% to 10% in 1% increments.
For each threshold, runs the full PortfolioSim and captures:
  - Average Annual Turnover (%)
  - Annualized Net Return (after friction)
  - Average Sector Tracking Error (Avg |Target - Drifted|)
  - Maximum Drawdown (%)

Produces a dual-axis chart: Net Return (line) vs Turnover (bar).
"""

import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import warnings
warnings.filterwarnings('ignore')

from data_fetcher import DataFetcher
from signal_generator import AlphaModel
from portfolio_sim import PortfolioSim

# ─────────────────────────────────────────────────────────
# Config
# ─────────────────────────────────────────────────────────
START_DATE   = '2010-01-01'
END_DATE     = '2023-12-31'
SWEEP_START  = 0.02   # 2%
SWEEP_END    = 0.10   # 10%
SWEEP_STEP   = 0.01   # 1%
THRESHOLDS   = [round(t, 2) for t in np.arange(SWEEP_START, SWEEP_END + SWEEP_STEP, SWEEP_STEP)]
TRADING_BPS  = 10.0
INITIAL_CAP  = 10_000_000.0
OUTPUT_CHART = 'threshold_sensitivity_chart.png'


def compute_metrics(history_df: pd.DataFrame, drift_df: pd.DataFrame, target_w: pd.DataFrame) -> dict:
    """
    Extract performance metrics from a completed simulation run.
    Deliberately ignores stock-level PnL — pure chassis audit.
    """
    history_df = history_df.copy()
    history_df['date'] = pd.to_datetime(history_df['date'])
    history_df = history_df.sort_values('date').set_index('date')

    # Monthly returns from portfolio value series
    portfolio_val = history_df['portfolio_value']
    monthly_ret   = portfolio_val.pct_change().dropna()

    # Annualized Net Return (geometric)
    n_months  = len(monthly_ret)
    n_years   = n_months / 12.0
    total_ret = (portfolio_val.iloc[-1] / portfolio_val.iloc[0]) - 1.0
    ann_ret   = (1 + total_ret) ** (1 / n_years) - 1 if n_years > 0 else np.nan

    # Annualized Turnover
    avg_monthly_turnover = history_df['turnover'].mean()
    avg_annual_turnover  = avg_monthly_turnover * 12

    # Max Drawdown
    cumulative = (1 + monthly_ret).cumprod()
    rolling_max = cumulative.cummax()
    drawdown  = (cumulative - rolling_max) / rolling_max
    max_dd    = drawdown.min()

    # Average Sector Tracking Error: mean |Target - Drifted| across all sectors/months
    sector_cols = [c for c in target_w.columns if c not in ('year_month',)]

    # Normalise both indexes to PeriodIndex(M) for reliable intersection
    target_w_copy = target_w.copy()
    if isinstance(target_w_copy.index, pd.DatetimeIndex):
        target_w_copy.index = target_w_copy.index.to_period('M')

    drift_df_copy = drift_df.copy()
    if not drift_df_copy.empty and isinstance(drift_df_copy.index, pd.DatetimeIndex):
        drift_df_copy.index = drift_df_copy.index.to_period('M')

    common_idx = target_w_copy.index.intersection(drift_df_copy.index)

    if len(common_idx) > 0 and not drift_df_copy.empty:
        t_aligned = target_w_copy.loc[common_idx, sector_cols].fillna(0)
        drift_sector_cols = [c for c in sector_cols if c in drift_df_copy.columns]
        d_aligned = drift_df_copy.reindex(common_idx).reindex(columns=drift_sector_cols).fillna(0)
        # Only compare columns present in both
        shared_cols = [c for c in sector_cols if c in d_aligned.columns]
        avg_te = (t_aligned[shared_cols] - d_aligned[shared_cols]).abs().values.mean()
    else:
        avg_te = np.nan

    return {
        'ann_ret'            : ann_ret,
        'avg_annual_turnover': avg_annual_turnover,
        'max_drawdown'       : max_dd,
        'avg_tracking_error' : avg_te
    }


def run_sweep():
    print("=" * 60)
    print(" AD ASTRA — Threshold Sensitivity Analysis")
    print("=" * 60)

    # ── Fetch data once (will use Parquet cache after first run) ──
    print("\nInitializing data pipeline...")
    fetcher      = DataFetcher()
    etf_data     = fetcher.fetch_spy_and_sectors(START_DATE, END_DATE)
    universe     = fetcher.fetch_stock_universe(START_DATE, END_DATE)
    fundamentals = fetcher.fetch_fundamentals(START_DATE, END_DATE)
    gics         = fetcher.fetch_historical_gics(START_DATE, END_DATE)

    # ── Generate signals once (deterministic, threshold-independent) ──
    print("\nGenerating signals (done once, threshold-agnostic)...")
    alpha = AlphaModel(min_sector_weight=0.05, max_sector_weight=0.25)
    macro_targets, momentum_scores = alpha.generate_sector_weights(etf_data)
    stock_targets = alpha.generate_stock_selection(universe, fundamentals, gics, macro_targets)
    print(f"  -> {len(macro_targets)} months of macro targets, "
          f"{len(stock_targets['year_month'].unique())} months of stock targets.\n")

    # ── Sweep loop ──
    results = []

    for thresh in THRESHOLDS:
        pct = thresh * 100
        print(f"[Threshold = {pct:.0f}%]  Running simulation...")
        try:
            sim = PortfolioSim(
                initial_capital     = INITIAL_CAP,
                rebalance_threshold = thresh,
                trading_cost_bps    = TRADING_BPS
            )
            history, allocations, drift_history = sim.run_simulation(universe, stock_targets, macro_targets)

            metrics = compute_metrics(history, drift_history, macro_targets)
            metrics['threshold'] = pct

            print(f"  Ann. Return: {metrics['ann_ret']:>8.2%}   "
                  f"Turnover: {metrics['avg_annual_turnover']:>7.1%}   "
                  f"Max DD: {metrics['max_drawdown']:>8.2%}   "
                  f"Avg TE: {metrics['avg_tracking_error']:.4f}")
            results.append(metrics)
        except Exception as e:
            print(f"  [ERROR] threshold={pct:.0f}%: {e}")

    if not results:
        print("No results collected. Exiting.")
        sys.exit(1)

    df = pd.DataFrame(results).sort_values('threshold')

    # ── Identify optimal threshold ──
    # Criterion: maximize net return with avg tracking error <= 7% (0.07 TE cap)
    te_cap = 0.07
    eligible = df[df['avg_tracking_error'] <= te_cap]
    if eligible.empty:
        eligible = df  # relax constraint if nothing qualifies
        print("\n[NOTE] No threshold met the 7% TE cap — showing unconstrained optimum.")

    best_row = eligible.loc[eligible['ann_ret'].idxmax()]
    best_thresh = best_row['threshold']

    print("\n" + "=" * 60)
    print(f"  OPTIMAL THRESHOLD:  {best_thresh:.0f}%")
    print(f"  Ann. Net Return:    {best_row['ann_ret']:.2%}")
    print(f"  Annual Turnover:    {best_row['avg_annual_turnover']:.1%}")
    print(f"  Max Drawdown:       {best_row['max_drawdown']:.2%}")
    print(f"  Avg Tracking Error: {best_row['avg_tracking_error']:.4f}")
    print("=" * 60)

    # ── Chart ──
    fig, ax1 = plt.subplots(figsize=(11, 6))
    fig.patch.set_facecolor('#0f0f17')
    ax1.set_facecolor('#0f0f17')

    x = df['threshold'].values
    bar_colors = ['#e05c5c' if t == best_thresh else '#3a5070' for t in x]

    # Bar: Average Annual Turnover (right axis)
    ax2 = ax1.twinx()
    ax2.bar(x, df['avg_annual_turnover'] * 100, width=0.7, color=bar_colors,
            alpha=0.6, label='Annual Turnover (%)', zorder=2)
    ax2.set_ylabel('Average Annual Turnover (%)', color='#889aab', fontsize=11)
    ax2.tick_params(axis='y', colors='#889aab')
    ax2.set_facecolor('#0f0f17')
    ax2.spines['right'].set_color('#2a2a3a')
    ax2.spines['top'].set_visible(False)
    ax2.spines['left'].set_visible(False)

    # Line: Annualized Net Return (left axis)
    ax1.plot(x, df['ann_ret'] * 100, color='#4dd9ac', linewidth=2.5,
             marker='o', markersize=7, zorder=3, label='Ann. Net Return (%)')
    ax1.axvline(x=best_thresh, color='#f5c842', linestyle='--', linewidth=1.5,
                label=f'Optimal: {best_thresh:.0f}%')
    ax1.set_xlabel('Rebalance Threshold (%)', color='#c0c8d8', fontsize=12)
    ax1.set_ylabel('Annualized Net Return (%)', color='#4dd9ac', fontsize=11)
    ax1.tick_params(axis='x', colors='#c0c8d8')
    ax1.tick_params(axis='y', colors='#4dd9ac')
    ax1.set_xticks(x)
    ax1.xaxis.set_major_formatter(mticker.FormatStrFormatter('%g%%'))
    ax1.spines['left'].set_color('#2a2a3a')
    ax1.spines['bottom'].set_color('#2a2a3a')
    ax1.spines['top'].set_visible(False)
    ax1.spines['right'].set_visible(False)
    ax1.set_facecolor('#0f0f17')

    # Unified legend
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2,
               loc='lower right', framealpha=0.15, labelcolor='white', fontsize=10)

    plt.title('Ad Astra: Rebalance Threshold Sensitivity Analysis\n'
              'Net Return vs. Annual Turnover (2010–2023)',
              color='white', fontsize=13, pad=15)
    plt.tight_layout()
    plt.savefig(OUTPUT_CHART, dpi=180, bbox_inches='tight', facecolor=fig.get_facecolor())
    plt.close()
    print(f"\nChart saved to: {OUTPUT_CHART}")

    return df, best_row


if __name__ == '__main__':
    result_df, best = run_sweep()
