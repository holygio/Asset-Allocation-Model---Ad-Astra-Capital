import pandas as pd
import numpy as np

class AlphaModel:
    """
    Module 2: AlphaModel
    Top-Down Macro Engine: Sector momentum for capital allocation.
    Bottom-Up Micro Engine: ROIC stock selection within sectors.
    """
    
    # Standard mapping for the 8 sector ETFs
    ETF_TO_GICS = {
        'XLE': 10,  # Energy
        'XLI': 20,  # Industrials
        'XLY': 25,  # Consumer Discretionary
        'XLP': 30,  # Consumer Staples
        'XLV': 35,  # Health Care
        'XLF': 40,  # Financials
        'XLK': 45,  # Information Technology
        'XLU': 55   # Utilities
    }
    
    def __init__(self, min_sector_weight=0.05, max_sector_weight=0.25):
        self.min_weight = min_sector_weight
        self.max_weight = max_sector_weight

    def generate_sector_weights(self, etf_data: pd.DataFrame) -> pd.DataFrame:
        """
        Calculates 1m, 3m, and 6m momentum relative to SPY.
        Returns a time-series dataframe of Target Weights for each sector, and the raw momentum scores.
        """
        print("Processing Macro Engine Sector Momentum...")
        # etf_data columns: date, ticker, ret
        df = etf_data.copy()
        df['date'] = pd.to_datetime(df['date'])
        
        df['log_ret'] = np.log1p(df['ret'].astype(float).fillna(0))
        log_ret_pivot = df.pivot(index='date', columns='ticker', values='log_ret')
        log_ret_pivot = log_ret_pivot.resample('M').sum()
        
        if 'SPY' not in log_ret_pivot.columns:
            raise ValueError("SPY data is required for benchmark relative momentum.")
        
        sectors = [t for t in ['XLK', 'XLF', 'XLV', 'XLE', 'XLI', 'XLY', 'XLP', 'XLU'] if t in log_ret_pivot.columns]
        
        ret_1m = np.expm1(log_ret_pivot.rolling(1).sum())
        ret_3m = np.expm1(log_ret_pivot.rolling(3).sum())
        ret_6m = np.expm1(log_ret_pivot.rolling(6).sum())
        
        scores = pd.DataFrame(index=log_ret_pivot.index, columns=sectors)
        
        for sector in sectors:
            xs_1m = ret_1m[sector] - ret_1m['SPY']
            xs_3m = ret_3m[sector] - ret_3m['SPY']
            xs_6m = ret_6m[sector] - ret_6m['SPY']
            scores[sector] = 0.2 * xs_1m + 0.5 * xs_3m + 0.3 * xs_6m
            
        scores = scores.dropna(how='all')
        
        # CRO Fix: Cross-sectional Z-score instead of rolling vol
        scores = scores.apply(lambda x: (x - x.mean()) / x.std(), axis=1)
        
        target_weights = []
        
        for date, row in scores.iterrows():
            if row.isna().any():
                continue
                
            # Cross-sectional ranking: 1 (Highest) to 8 (Lowest)
            ranks = row.rank(ascending=False)
            
            # Target Weight Allocation: Distribute linearly based on rank
            N = len(sectors)
            inverted_ranks = (N + 1) - ranks
            raw_weights = inverted_ranks / inverted_ranks.sum()
            
            # Apply strict clipping & ensure they sum to exactly 1.0
            final_weights = self._normalize_weights(raw_weights)
            final_weights.name = date
            target_weights.append(final_weights)
            
        weights_df = pd.DataFrame(target_weights)
        return weights_df, scores

    def _normalize_weights(self, weights: pd.Series) -> pd.Series:
        """
        Applies a clipping function (5% to 25%) and iteratively 
        normalizes so the weights sum exactly to 1.0.
        """
        w = weights.copy()
        for _ in range(10): 
            w_clipped = w.clip(lower=self.min_weight, upper=self.max_weight)
            diff = 1.0 - w_clipped.sum()
            
            if abs(diff) < 1e-6:
                w = w_clipped
                break
                
            at_min = w_clipped <= self.min_weight
            at_max = w_clipped >= self.max_weight
            free_mask = ~(at_min | at_max)
            
            if not free_mask.any():
                w = w_clipped
                break
                
            w_clipped[free_mask] += diff / free_mask.sum()
            w = w_clipped
            
        return w / w.sum() 

    def generate_stock_selection(self, universe: pd.DataFrame, fundamentals: pd.DataFrame, gics: pd.DataFrame, sector_target_weights: pd.DataFrame) -> pd.DataFrame:
        """
        Filters and ranks ROIC stocks in each sector.
        Assigns normalized target weights to Top 5 stocks from the Macro Engine.
        """
        import pandas as pd
        print("Processing Micro Engine ROIC logic & Stock Selection...")
        univ = universe.copy()
        print(f"DEBUG: univ columns: {univ.columns.tolist()}")
        # Robust Liquidity Filter
        univ['prc'] = pd.to_numeric(univ.get('prc', 0), errors='coerce')
        univ['shrout'] = pd.to_numeric(univ.get('shrout', 0), errors='coerce')
        univ['vol'] = pd.to_numeric(univ.get('vol', 0), errors='coerce')
        
        # shrout is in thousands, prc in dollars -> mcap in millions
        univ['mcap_m'] = univ['prc'].abs() * univ['shrout'] / 1000.0
        # vol is monthly shares. (vol * prc) / 21 days = Daily Dollar Vol. In millions:
        univ['adv_m'] = (univ['prc'].abs() * univ['vol'] / 21.0) / 1000000.0
        
        pre_filter_size = len(univ)
        univ = univ[(univ['mcap_m'] >= 500) & (univ['adv_m'] >= 5.0)].copy()
        print(f"DEBUG: Liquidity Filter: {pre_filter_size} -> {len(univ)} (Mcap >= 500M, ADV >= 5M)")

        univ['date'] = pd.to_datetime(univ['date']).dt.tz_localize(None)
        univ = univ.dropna(subset=['date', 'permno'])
        univ['permno'] = univ['permno'].astype(int)
        univ['year_month'] = univ['date'].dt.to_period('M')
        
        gics = gics.copy()
        gics['indfrom'] = pd.to_datetime(gics['indfrom']).dt.tz_localize(None)
        gics['gsector'] = pd.to_numeric(gics['gsector'], errors='coerce')
        gics = gics.dropna(subset=['indfrom', 'permno', 'gsector'])
        gics['permno'] = gics['permno'].astype(int)
        
        # Robust group-wise merge_asof for GICS
        print("Merging GICS via group-wise loop...")
        merged_list = []
        gics_groups = dict(list(gics.groupby('permno')))
        for p, group in univ.groupby('permno'):
            if p in gics_groups:
                g_group = gics_groups[p].sort_values('indfrom')
                m = pd.merge_asof(
                    group.sort_values('date'),
                    g_group[['indfrom', 'gsector']],
                    left_on='date',
                    right_on='indfrom',
                    direction='backward'
                )
                merged_list.append(m)
            else:
                group = group.copy()
                group['gsector'] = np.nan
                group['indfrom'] = np.nan
                merged_list.append(group)
        merged = pd.concat(merged_list, ignore_index=True)
        
        funds = fundamentals.copy()
        funds['datadate'] = pd.to_datetime(funds['datadate'])
        funds['rdq'] = pd.to_datetime(funds['rdq'])
        funds = funds.dropna(subset=['permno'])
        funds['permno'] = funds['permno'].astype(int)
        funds['datadate'] = pd.to_datetime(funds['datadate'])
        funds['rdq'] = pd.to_datetime(funds['rdq'])
        
        # Enforce Look-Ahead Bias Guardrail: Lag 2 months if rdq is missing
        funds['signal_date'] = funds['rdq'].fillna(funds['datadate'] + pd.DateOffset(months=2))
        # Prepare fundamentals/funds
        funds['datadate'] = pd.to_datetime(funds['datadate'])
        funds['rdq'] = pd.to_datetime(funds['rdq'])
        funds = funds.dropna(subset=['permno'])
        funds['permno'] = funds['permno'].astype(int)
        funds['signal_date'] = funds['rdq'].fillna(funds['datadate'] + pd.DateOffset(months=2)).dt.tz_localize(None)
        
        funds['piq'] = pd.to_numeric(funds['piq'], errors='coerce').fillna(0)
        funds['txtq'] = pd.to_numeric(funds['txtq'], errors='coerce').fillna(0)
        
        conditions = [funds['piq'] > 0, funds['piq'] <= 0]
        choices = [(funds['txtq'] / funds['piq']).clip(0, 1), 0.21]
        funds['tax_rate'] = np.select(conditions, choices, default=0.21)
        
        funds['oiadpq'] = pd.to_numeric(funds['oiadpq'], errors='coerce')
        funds['dlttq'] = pd.to_numeric(funds['dlttq'], errors='coerce').fillna(0)
        funds['dlcq'] = pd.to_numeric(funds.get('dlcq', 0), errors='coerce').fillna(0)
        funds['ceqq'] = pd.to_numeric(funds['ceqq'], errors='coerce').fillna(0)
        funds['cheq'] = pd.to_numeric(funds['cheq'], errors='coerce').fillna(0)
        funds['atq'] = pd.to_numeric(funds.get('atq', 0), errors='coerce').fillna(0)
        
        nopat = funds['oiadpq'] * (1 - funds['tax_rate'])
        invested_capital = funds['dlttq'] + funds['ceqq'] - funds['cheq']
        invested_capital = invested_capital.replace(0, np.nan)
        mask = (invested_capital > 0).fillna(False)
        funds['roic'] = np.where(mask, nopat / invested_capital, np.nan)
        
        # CRO Fix: Hard filter on leverage before ROIC sort
        # Leverage = Total Debt / Total Assets (or Equity if Assets is missing)
        total_debt = funds['dlttq'] + funds['dlcq']
        denominator = funds['atq'].replace(0, np.nan).fillna(funds['ceqq'].replace(0, np.nan))
        funds['leverage'] = total_debt / denominator
        
        # Drop bottom quintile of universe by leverage (highest leverage = bottom quality)
        def drop_high_leverage(df):
            if len(df) < 5: return df
            cutoff = df['leverage'].quantile(0.80)
            return df[df['leverage'] <= cutoff]
            
        funds = funds.dropna(subset=['roic', 'signal_date']).groupby('signal_date', group_keys=False).apply(drop_high_leverage)
        
        # Robust group-wise merge_asof for ROIC
        print("Merging ROIC via group-wise loop...")
        final_list = []
        funds_groups = dict(list(funds.groupby('permno')))
        for p, group in merged.groupby('permno'):
            if p in funds_groups:
                f_group = funds_groups[p].sort_values('signal_date')
                m = pd.merge_asof(
                    group.sort_values('date'),
                    f_group[['signal_date', 'roic']],
                    left_on='date',
                    right_on='signal_date',
                    direction='backward'
                )
                final_list.append(m)
            else:
                group = group.copy()
                group['signal_date'] = np.nan
                group['roic'] = np.nan
                final_list.append(group)
        final_univ = pd.concat(final_list, ignore_index=True)
        
        gics_to_etf = {v: k for k, v in self.ETF_TO_GICS.items()}
        final_univ['sector_etf'] = final_univ['gsector'].map(gics_to_etf)
        if final_univ.empty:
            print("WARNING: final_univ is empty after merging ROIC and GICS!")
        else:
            final_univ = final_univ.dropna(subset=['roic', 'sector_etf'])
            print(f"DEBUG: final_univ has {len(final_univ)} rows with valid ROIC and GICS sector mappings.")
            
        final_univ['year_month'] = final_univ['date'].dt.to_period('M')
        sector_target_weights['year_month'] = sector_target_weights.index.to_period('M')
        portfolio_targets = []
        
        for ym, group in final_univ.groupby('year_month'):
            if ym not in sector_target_weights['year_month'].values:
                continue
                
            macro_weights = sector_target_weights[sector_target_weights['year_month'] == ym].iloc[0]
            
            for sector, s_group in group.groupby('sector_etf'):
                if sector not in macro_weights.index:
                    continue
                    
                sector_target_w = sum([float(macro_weights[k]) for k in macro_weights.index if k == sector])
                
                # Top 5 Stocks by ROIC
                top_stocks = s_group.sort_values(by='roic', ascending=False).head(5)
                
                num_stocks = len(top_stocks)
                if num_stocks == 0:
                    continue
                
                stock_w = sector_target_w / num_stocks
                for _, stock_row in top_stocks.iterrows():
                    portfolio_targets.append({
                        'date': group['date'].max(), 
                        'year_month': ym,
                        'permno': stock_row['permno'],
                        'sector': sector,
                        'roic': stock_row['roic'],
                        'target_weight': stock_w
                    })
                    
        df_out = pd.DataFrame(portfolio_targets)
        if df_out.empty:
            print("WARNING: portfolio_targets is empty! Returning empty DataFrame with columns.")
            return pd.DataFrame(columns=['date', 'year_month', 'permno', 'sector', 'roic', 'target_weight'])
            
        print(f"Pipeline: Generated {len(df_out)} stock target weights.")
        return df_out
