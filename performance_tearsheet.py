import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

class PerformanceTearsheet:
    """
    Module 4: Performance Analytics & Output
    Calculates Returns, Risk Metrics, Turnover, and Visualizations.
    """
    def __init__(self, history_df: pd.DataFrame, allocations_df: pd.DataFrame, etf_data: pd.DataFrame, risk_free_rate=0.03):
        self.history = history_df.copy()
        self.alloc = allocations_df.copy()
        self.rf = risk_free_rate
        
        # Extract SPY returns
        spy = etf_data[etf_data['ticker'] == 'SPY'].copy()
        spy['date'] = pd.to_datetime(spy['date'])
        
        # Standardize dates to Month End
        self.history['date'] = self.history['date'].dt.to_period('M').dt.to_timestamp('M')
        spy['date'] = spy['date'].dt.to_period('M').dt.to_timestamp('M')
        self.alloc['date'] = self.alloc['date'].dt.to_period('M').dt.to_timestamp('M')
        
        # Merge Strategy vs Benchmark
        self.history = pd.merge(self.history, spy[['date', 'ret']], on='date', how='inner')
        self.history.rename(columns={'ret': 'spy_ret'}, inplace=True)
        
        # Strategy returns
        self.history['strat_ret'] = self.history['portfolio_value'].pct_change().fillna(0)
        self.history.loc[0, 'strat_ret'] = 0.0 # First month has 0 return or actual return depending on initialization
        
        # Cumulative returns
        self.history['cum_strat_ret'] = (1 + self.history['strat_ret']).cumprod()
        self.history['cum_spy_ret'] = (1 + self.history['spy_ret']).cumprod()
        
    def generate_tearsheet(self):
        self._print_metrics()
        self._plot_visualizations()
        
    def get_metrics(self) -> dict:
        """
        Returns a dictionary of calculated metrics for logging.
        """
        months = len(self.history)
        
        # Total Return
        total_strat = self.history['cum_strat_ret'].iloc[-1] - 1
        
        # Annualized Volatility
        vol_strat = self.history['strat_ret'].std() * np.sqrt(12)
        
        # Sharpe Ratio
        mean_ret_strat = self.history['strat_ret'].mean() * 12
        sharpe_strat = (mean_ret_strat - self.rf) / vol_strat if vol_strat > 0 else 0
        
        # Max Drawdown
        roll_max_strat = self.history['cum_strat_ret'].cummax()
        drawdown_strat = (self.history['cum_strat_ret'] / roll_max_strat) - 1
        max_dd_strat = drawdown_strat.min()
        
        # Average Annual Turnover
        avg_monthly_turnover = self.history['turnover'].mean()
        annual_turnover = avg_monthly_turnover * 12
        
        return {
            "Total Return": float(total_strat),
            "Annualized Volatility": float(vol_strat),
            "Sharpe Ratio": float(sharpe_strat),
            "Max Drawdown": float(max_dd_strat),
            "Annualized Turnover": float(annual_turnover),
            "Months Simulated": int(months)
        }

    def _print_metrics(self):
        print("\n" + "="*50)
        print("PERFORMANCE TEARSHEET")
        print("="*50)
        
        # Convert daily/monthly stats to annualized
        # Assuming monthly data
        months = len(self.history)
        years = months / 12.0
        
        # Total Return
        total_strat = self.history['cum_strat_ret'].iloc[-1] - 1
        total_spy = self.history['cum_spy_ret'].iloc[-1] - 1
        
        # Annualized Volatility (Monthly std * sqrt(12))
        vol_strat = self.history['strat_ret'].std() * np.sqrt(12)
        vol_spy = self.history['spy_ret'].std() * np.sqrt(12)
        
        # Sharpe Ratio (Mean excess return / std)
        mean_ret_strat = self.history['strat_ret'].mean() * 12
        mean_ret_spy = self.history['spy_ret'].mean() * 12
        
        sharpe_strat = (mean_ret_strat - self.rf) / vol_strat if vol_strat > 0 else 0
        sharpe_spy = (mean_ret_spy - self.rf) / vol_spy if vol_spy > 0 else 0
        
        # Max Drawdown
        roll_max_strat = self.history['cum_strat_ret'].cummax()
        drawdown_strat = (self.history['cum_strat_ret'] / roll_max_strat) - 1
        max_dd_strat = drawdown_strat.min()
        
        roll_max_spy = self.history['cum_spy_ret'].cummax()
        drawdown_spy = (self.history['cum_spy_ret'] / roll_max_spy) - 1
        max_dd_spy = drawdown_spy.min()
        
        # Average Annual Turnover
        # turnover in history is total dollars traded / portfolio value
        avg_monthly_turnover = self.history['turnover'].mean()
        annual_turnover = avg_monthly_turnover * 12
        
        print(f"{'Metric':<25} | {'Strategy':<10} | {'Benchmark (SPY)':<10}")
        print("-" * 50)
        print(f"{'Total Return':<25} | {total_strat:>9.2%} | {total_spy:>14.2%}")
        print(f"{'Annualized Volatility':<25} | {vol_strat:>9.2%} | {vol_spy:>14.2%}")
        print(f"{'Sharpe Ratio (3% RF)':<25} | {sharpe_strat:>9.2f} | {sharpe_spy:>14.2f}")
        print(f"{'Max Drawdown':<25} | {max_dd_strat:>9.2%} | {max_dd_spy:>14.2%}")
        print(f"{'Average Annual Turnover':<25} | {annual_turnover:>9.2%} | {'N/A':>14}")
        print("="*50)
        
    def _plot_visualizations(self):
        sns.set_theme(style="whitegrid")
        fig, axes = plt.subplots(3, 1, figsize=(14, 18))
        
        # 1. Logarithmic Cumulative Return
        ax1 = axes[0]
        ax1.plot(self.history['date'], self.history['cum_strat_ret'], label='Strategy', color='darkblue', linewidth=2)
        ax1.plot(self.history['date'], self.history['cum_spy_ret'], label='SPY Benchmark', color='gray', linewidth=2, alpha=0.7)
        ax1.set_yscale('log')
        ax1.set_title('Logarithmic Cumulative Return', fontsize=16)
        ax1.set_ylabel('Cumulative Return (Log Scale)')
        ax1.legend()
        
        # 2. Underwater / Drawdown plot
        ax2 = axes[1]
        roll_max_strat = self.history['cum_strat_ret'].cummax()
        drawdown_strat = (self.history['cum_strat_ret'] / roll_max_strat) - 1
        
        roll_max_spy = self.history['cum_spy_ret'].cummax()
        drawdown_spy = (self.history['cum_spy_ret'] / roll_max_spy) - 1
        
        ax2.fill_between(self.history['date'], drawdown_strat, 0, color='red', alpha=0.3, label='Strategy Drawdown')
        ax2.plot(self.history['date'], drawdown_spy, color='gray', alpha=0.5, label='SPY Drawdown')
        ax2.set_title('Underwater / Drawdown Plot', fontsize=16)
        ax2.set_ylabel('Drawdown')
        ax2.legend()
        
        # 3. Stacked area chart of sector allocations
        ax3 = axes[2]
        alloc = self.alloc.set_index('date')
        
        # Plot stacked area
        ax3.stackplot(alloc.index, alloc.T, labels=alloc.columns, alpha=0.8)
        ax3.set_title('Historical Sector Allocations', fontsize=16)
        ax3.set_ylabel('Weight')
        ax3.set_ylim(0, 1)
        ax3.margins(x=0)
        # Move legend outside
        ax3.legend(loc='center left', bbox_to_anchor=(1, 0.5))
        
        plt.tight_layout()
        plt.savefig('performance_tearsheet.png')
        print("Visualizations saved to 'performance_tearsheet.png'.")
        # plt.show() # Disabled for headless runner

