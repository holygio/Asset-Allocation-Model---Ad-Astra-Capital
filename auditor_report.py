import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from fpdf import FPDF
import tempfile
import scipy.stats as stats
import os

class AllocationAuditor:
    """
    Lead Quantitative Infrastructure Auditor and Risk Analyst Module.
    Focuses specifically on the mechanical behavior, stability, and signal efficacy 
    of the asset allocation model ("The Chassis"), strictly ignoring absolute returns.
    """
    
    def __init__(self, target_weights_df: pd.DataFrame, 
                 drifted_weights_df: pd.DataFrame, 
                 momentum_scores_df: pd.DataFrame, 
                 etf_returns_df: pd.DataFrame,
                 target_allocations_df: pd.DataFrame):
        
        self.target_w = target_weights_df.copy()
        if 'year_month' in self.target_w.columns:
            self.target_w.set_index('year_month', inplace=True)
            
        self.drifted_w = drifted_weights_df.copy()
        if 'year_month' in self.drifted_w.columns:
            self.drifted_w = self.drifted_w.drop(columns=['year_month'])
        if isinstance(self.drifted_w.index, pd.DatetimeIndex):
            self.drifted_w.index = self.drifted_w.index.to_period('M')
            
        self.scores = momentum_scores_df.copy()
        if 'year_month' in self.scores.columns:
            self.scores.set_index('year_month', inplace=True)
        if isinstance(self.scores.index, pd.DatetimeIndex):
            self.scores.index = self.scores.index.to_period('M')
            
        # Ensure only float columns exist in these dataframes
        self.target_w = self.target_w.select_dtypes(include=[np.number])
        self.drifted_w = self.drifted_w.select_dtypes(include=[np.number])
        self.scores = self.scores.select_dtypes(include=[np.number])
        
        # Merge etf_returns slightly to enforce month-end alignments
        self.etf = etf_returns_df.copy()
        if 'date' in self.etf.columns:
            self.etf['date'] = pd.to_datetime(self.etf['date'])
            # Monthly forward returns creation
            self.etf['ym'] = self.etf['date'].dt.to_period('M')
            
        self.target_allocs = target_allocations_df.copy()
        
        self.temp_dir = tempfile.mkdtemp()
        self.image_paths = []
        
        self.sectors = ['XLK', 'XLF', 'XLV', 'XLE', 'XLI', 'XLY', 'XLP', 'XLU']
        
    def _create_temp_chart(self, filename):
        path = os.path.join(self.temp_dir, filename)
        plt.savefig(path, bbox_inches='tight', dpi=300)
        plt.close()
        self.image_paths.append(path)
        return path
        
    def analyze_section_1_efficacy(self) -> dict:
        """Section 1: Top-Down Signal Efficacy (Macro Momentum)"""
        print("Auditing Section 1: Signal Efficacy...")
        
        # Shift ETF returns to represent forward 1-month relative performance
        # etf is stacked: date, ticker, ret
        etf_pivot = self.etf.pivot(index='ym', columns='ticker', values='ret')
        spy_ret = etf_pivot.get('SPY', pd.Series(0, index=etf_pivot.index))
        
        # Calculate Forward Relative Returns (Next month's return - Next month's SPY)
        fwd_ret = etf_pivot[self.sectors].shift(-1).sub(spy_ret.shift(-1), axis=0)
        
        # Calculate Information Coefficient (IC) & Rank IC
        # Align scores with fwd_ret
        common_idx = self.scores.index.intersection(fwd_ret.index)
        scores_aligned = self.scores.loc[common_idx]
        fwd_ret_aligned = fwd_ret.loc[common_idx]
        
        ic_list = []
        rank_ic_list = []
        
        for date in common_idx:
            s = scores_aligned.loc[date].dropna()
            r = fwd_ret_aligned.loc[date].dropna()
            common_tickers = s.index.intersection(r.index)
            if len(common_tickers) > 2:
                ic, _ = stats.pearsonr(s[common_tickers], r[common_tickers])
                rank_ic, _ = stats.spearmanr(s[common_tickers], r[common_tickers])
                ic_list.append(ic)
                rank_ic_list.append(rank_ic)
                
        avg_ic = np.nanmean(ic_list)
        avg_rank_ic = np.nanmean(rank_ic_list)
        
        # Top vs Bottom Spread
        # Rank 1 is the highest score
        ranks = scores_aligned.rank(axis=1, ascending=False)
        top_spreads = []
        for date in common_idx:
            row_ranks = ranks.loc[date]
            if row_ranks.isna().all(): continue
            top_sector = row_ranks.idxmin() # Rank 1
            bot_sector = row_ranks.idxmax() # Rank 8
            
            top_ret = fwd_ret_aligned.loc[date, top_sector]
            bot_ret = fwd_ret_aligned.loc[date, bot_sector]
            if pd.notna(top_ret) and pd.notna(bot_ret):
                top_spreads.append(top_ret - bot_ret)
                
        avg_top_bot_spread = np.nanmean(top_spreads) * 12 # Annualized
        
        # Rank Stability Transition Matrix
        transitions = {'stay_1': 0, 'drop_bottom_half': 0, 'total': 0}
        for i in range(len(common_idx)-1):
            curr_ranks = ranks.iloc[i]
            next_ranks = ranks.iloc[i+1]
            if curr_ranks.isna().all() or next_ranks.isna().all(): continue
            
            top_sector_curr = curr_ranks.idxmin()
            next_rank = next_ranks.get(top_sector_curr, np.nan)
            
            if pd.notna(next_rank):
                transitions['total'] += 1
                if next_rank == 1:
                    transitions['stay_1'] += 1
                elif next_rank >= 5: # Bottom half
                    transitions['drop_bottom_half'] += 1
                    
        prob_stay_1 = transitions['stay_1'] / (transitions['total'] or 1)
        prob_drop = transitions['drop_bottom_half'] / (transitions['total'] or 1)
        
        return {
            'avg_ic': avg_ic,
            'avg_rank_ic': avg_rank_ic,
            'top_bot_spread': avg_top_bot_spread,
            'prob_stay_1': prob_stay_1,
            'prob_drop': prob_drop
        }

    def analyze_section_2_dynamics(self) -> dict:
        """Section 2: Capital Allocation Dynamics & Concentration Constraints"""
        print("Auditing Section 2: Allocation Dynamics...")
        
        # 100% Stacked Area Chart
        plt.figure(figsize=(12, 6))
        
        # Convert index from Period to DateTime if necessary for plotting
        if isinstance(self.target_w.index, pd.PeriodIndex):
            plot_idx = self.target_w.index.to_timestamp()
        else:
            plot_idx = pd.to_datetime(self.target_w.index)
            
        plt.stackplot(plot_idx, self.target_w.T, labels=self.target_w.columns, alpha=0.8)
        plt.title('Target Sector Allocation Evolution (100% Stacked Area)', fontsize=14)
        plt.ylabel('Portfolio Weight')
        plt.margins(x=0)
        plt.legend(loc='center left', bbox_to_anchor=(1, 0.5))
        chart_path = self._create_temp_chart('allocation_heatmap.png')
        
        # Boundary Pinning
        min_bound = 0.05
        max_bound = 0.25
        # Allow tiny float tolerance
        pinned_min = (self.target_w <= min_bound + 1e-4).sum().sum()
        pinned_max = (self.target_w >= max_bound - 1e-4).sum().sum()
        total_allocations = self.target_w.size
        
        # HHI
        hhi_series = (self.target_w ** 2).sum(axis=1)
        avg_hhi = hhi_series.mean()
        baseline_hhi = 8 * (0.125 ** 2) # Equal weight
        
        return {
            'chart_path': chart_path,
            'pinned_min_pct': pinned_min / total_allocations,
            'pinned_max_pct': pinned_max / total_allocations,
            'avg_hhi': avg_hhi,
            'baseline_hhi': baseline_hhi,
            'max_hhi': hhi_series.max()
        }

    def analyze_section_3_drift(self) -> dict:
        """Section 3: Drift Mechanics & Rebalancing Friction"""
        print("Auditing Section 3: Drift Mechanics...")
        
        # Align target weights and drifted weights
        common_idx = self.target_w.index.intersection(self.drifted_w.index)
        t_w = self.target_w.loc[common_idx]
        d_w = self.drifted_w.loc[common_idx].fillna(0.0) # Fill missing sectors with 0
        
        # Add missing columns if any
        for col in t_w.columns:
            if col not in d_w.columns:
                d_w[col] = 0.0
                
        # Calculate Absolute Drift Matrix
        drift_matrix = (t_w - d_w).abs()
        
        # Plot Distribution of Absolute Drift
        plt.figure(figsize=(8, 5))
        sns.histplot(drift_matrix.values.flatten(), bins=50, kde=True, color='purple')
        plt.title('Distribution of Absolute Sector Drift (Pre-Rebalance)', fontsize=14)
        plt.xlabel('Absolute Drift |Target - Drifted|')
        plt.ylabel('Frequency')
        # Mark the 5% threshold
        plt.axvline(x=0.05, color='red', linestyle='--', label='5% Threshold')
        plt.legend()
        chart_path = self._create_temp_chart('drift_density.png')
        
        # Threshold Triggers
        # A rebalance is triggered if ANY sector crosses 5%
        max_drift_per_month = drift_matrix.max(axis=1)
        triggered_months = (max_drift_per_month >= 0.05).sum()
        total_months = len(max_drift_per_month)
        triggers_per_year = (triggered_months / total_months) * 12 if total_months > 0 else 0
        
        # Turnover Decomposition
        # Total turnover = sum of abs changes in w
        # Signal change = abs(Target_t - Target_{t-1})
        # Drift fight = Total turnover - Signal change
        
        t_w_prev = t_w.shift(1).fillna(0)
        signal_turnover = (t_w - t_w_prev).abs().sum(axis=1) / 2.0 # Divide by 2 because buying 1% and selling 1% is 1% turnover
        total_turnover = drift_matrix.sum(axis=1) / 2.0 # Total change executed to restore targets
        
        avg_monthly_turnover = total_turnover.mean()
        avg_signal_turnover = signal_turnover.mean()
        
        signal_pct = avg_signal_turnover / avg_monthly_turnover if avg_monthly_turnover > 0 else 0
        drift_pct = 1.0 - signal_pct
        
        return {
            'chart_path': chart_path,
            'triggers_per_year': triggers_per_year,
            'avg_monthly_turnover': avg_monthly_turnover,
            'signal_driven_pct': signal_pct,
            'drift_driven_pct': drift_pct
        }

    def analyze_section_4_micro(self) -> dict:
        """Section 4: Micro-Allocation & Structural Integrity"""
        print("Auditing Section 4: Micro-Allocation Integrity...")
        
        # Division Verification
        # Check if stocks within the same sector-month got exactly equal target weights
        # tolerance of 1e-6
        errors = 0
        total_groups = 0
        if not self.target_allocs.empty:
            if 'year_month' not in self.target_allocs:
                self.target_allocs['year_month'] = pd.to_datetime(self.target_allocs['date']).dt.to_period('M')
                
            for (ym, sector), group in self.target_allocs.groupby(['year_month', 'sector']):
                total_groups += 1
                w = group['target_weight'].values
                if len(w) > 0:
                    diffs = np.abs(w - w[0])
                    if np.any(diffs > 1e-6):
                        errors += 1
                        
        division_flawless = (errors == 0) and (total_groups > 0)
        
        # Cash Drag Guardrail
        # Sum of target weights each month must equal 1.0
        # Tolerances for float rounding
        sums = self.target_w.sum(axis=1)
        deviations = np.abs(sums - 1.0)
        max_deviation = deviations.max()
        
        structural_leaks = max_deviation > 1e-5
        
        return {
            'division_flawless': division_flawless,
            'division_errors': errors,
            'max_sum_deviation': max_deviation,
            'structural_leaks': structural_leaks
        }

    def generate_pdf_report(self, sec1: dict, sec2: dict, sec3: dict, sec4: dict, output_filename="Asset_Allocation_Audit_Report.pdf"):
        print("Stitching metrics into PDF Report...")
        
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", 'B', 16)
        
        # Title
        pdf.cell(0, 10, "Ad Astra Quantitative Framework", ln=True, align='C')
        pdf.set_font("Arial", 'B', 12)
        pdf.cell(0, 8, "Module Audit: System Chassis Mechanics & Structural Integrity", ln=True, align='C')
        pdf.ln(5)
        
        # Intro
        pdf.set_font("Arial", 'I', 10)
        pdf.multi_cell(0, 5, "CONFIDENTIAL AUDIT REPORT.\n"
                             "Objective: Independent forensic evaluation of the macro momentum signal efficacy, "
                             "capital allocation boundary stability, tracking error drift magnitude, and numerical "
                             "solvency of the model's structural constraints.")
        pdf.ln(5)
        
        # Section 1
        pdf.set_font("Arial", 'B', 12)
        pdf.cell(0, 8, "Section 1: Top-Down Signal Efficacy (Macro Momentum)", ln=True)
        pdf.set_font("Arial", '', 10)
        pdf.cell(0, 6, f"Average Information Coefficient (IC): {sec1['avg_ic']:.4f}", ln=True)
        pdf.cell(0, 6, f"Average Rank IC (Spearman): {sec1['avg_rank_ic']:.4f}", ln=True)
        pdf.cell(0, 6, f"Rank 1 vs Rank 8 Rel. Spread (Ann.): {sec1['top_bot_spread']:.2%}", ln=True)
        pdf.cell(0, 6, f"Rank Stability: Probability #1 Stays #1 next month: {sec1['prob_stay_1']:.2%}", ln=True)
        pdf.cell(0, 6, f"Rank Stability: Probability #1 Drops to Bottom Half: {sec1['prob_drop']:.2%}", ln=True)
        pdf.ln(5)
        
        # Section 2
        pdf.set_font("Arial", 'B', 12)
        pdf.cell(0, 8, "Section 2: Capital Allocation Dynamics & Guardrails", ln=True)
        pdf.set_font("Arial", '', 10)
        pdf.cell(0, 6, f"Time pinned against 5% min boundary: {sec2['pinned_min_pct']:.2%}", ln=True)
        pdf.cell(0, 6, f"Time pinned against 25% max boundary: {sec2['pinned_max_pct']:.2%}", ln=True)
        pdf.cell(0, 6, f"Average Portfolio HHI: {sec2['avg_hhi']:.4f} (Baseline Equal Weight: {sec2['baseline_hhi']:.4f})", ln=True)
        pdf.cell(0, 6, f"Maximum observed HHI (Concentration stress): {sec2['max_hhi']:.4f}", ln=True)
        pdf.image(sec2['chart_path'], x=10, w=190)
        pdf.ln(2)
        
        # Add new page to avoid cramped images
        pdf.add_page()
        
        # Section 3
        pdf.set_font("Arial", 'B', 12)
        pdf.cell(0, 8, "Section 3: Drift Mechanics & Rebalancing Friction", ln=True)
        pdf.set_font("Arial", '', 10)
        pdf.cell(0, 6, f"Rebalance 5% Threshold Breaches per Year (Avg): {sec3['triggers_per_year']:.2f} times", ln=True)
        pdf.cell(0, 6, f"Average Monthly Turnover Executed: {sec3['avg_monthly_turnover']:.2%}", ln=True)
        pdf.cell(0, 6, f"Turnover driven by Signal Change: {sec3['signal_driven_pct']:.1%}", ln=True)
        pdf.cell(0, 6, f"Turnover driven by countering Intramonth Drift: {sec3['drift_driven_pct']:.1%}", ln=True)
        pdf.image(sec3['chart_path'], x=10, w=150)
        pdf.ln(2)
        
        # Section 4
        pdf.set_font("Arial", 'B', 12)
        pdf.cell(0, 8, "Section 4: Micro-Allocation & Structural Checks", ln=True)
        pdf.set_font("Arial", '', 10)
        division_str = "PASSED" if sec4['division_flawless'] else f"FAILED ({sec4['division_errors']} errors)"
        pdf.cell(0, 6, f"Capital Division Math Verification (Equal distribution to stocks): {division_str}", ln=True)
        leak_str = "FAILED (Drift Extracted)" if sec4['structural_leaks'] else "PASSED (No numerical leaks)"
        pdf.cell(0, 6, f"Total Portfolio Capital Deployment Verification (Sum=100%): {leak_str}", ln=True)
        pdf.cell(0, 6, f"Maximum Floating Point Error / Cash Drag measured: {sec4['max_sum_deviation']:.8f}", ln=True)
        
        pdf.output(output_filename)
        print(f"\nAudit complete. Rigorous diagnostic PDF saved to: {output_filename}")


if __name__ == "__main__":
    # Test Mock Run capability to ensure auditor logic is impenetrable
    pass
