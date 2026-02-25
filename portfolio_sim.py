import pandas as pd
import numpy as np

class PortfolioSim:
    """
    Module 3: Portfolio State Machine (Rebalancing Engine)
    Simulates the passage of time, the execution of trades, and tracks capital.
    Checks drift at the sector level to trigger rebalances.
    """
    
    def __init__(self, initial_capital: float = 10000000.0, rebalance_threshold: float = 0.05, trading_cost_bps: float = 10.0):
        self.initial_capital = initial_capital
        self.rebalance_threshold = rebalance_threshold
        self.trading_cost_pct = trading_cost_bps / 10000.0
        
    def run_simulation(self, universe: pd.DataFrame, target_allocations: pd.DataFrame, target_sectors: pd.DataFrame) -> tuple:
        """
        Runs the simulation loop over the timeline.
        target_allocations: Top 5 stocks per sector with exact target weights (date, permno, sector, target_weight)
        target_sectors: Macro sector weights (index: date, columns: sectors)
        """
        print("Starting Portfolio Simulation & Rebalancing Engine...")
        
        univ = universe.copy()
        univ['date'] = pd.to_datetime(univ['date'])
        univ['year_month'] = univ['date'].dt.to_period('M')
        
        # Sort targets
        target_allocations = target_allocations.copy()
        target_allocations['date'] = pd.to_datetime(target_allocations['date'])
        target_allocations['year_month'] = target_allocations['date'].dt.to_period('M')
        
        target_sectors = target_sectors.copy()
        target_sectors.index = pd.to_datetime(target_sectors.index).to_period('M')
        
        # Determine timeline: sorted unique months available in both universe and targets
        available_months = sorted(target_allocations['year_month'].unique())
        
        # Pre-process returns for quick O(1) lookups: dict[year_month][permno] = float
        # In reality, month T returns occur DURING month T.
        # So holdings AT the beginning of month T encounter month T returns.
        ret_dict = {}
        for ym, group in univ.groupby('year_month'):
            ret_dict[ym] = dict(zip(group['permno'], group['ret'].fillna(0)))
            
        current_capital = self.initial_capital
        holdings = {}           # {permno: dollar_value}
        holding_sectors = {}    # {permno: sector}
        
        history = []
        turnover_history = []
        sector_allocations_history = []
        drift_history = []
        
        # Monthly state machine
        for i, current_month in enumerate(available_months):
            # 1. Drift Portfolio during this month using current_month's returns
            if current_month in ret_dict:
                m_rets = ret_dict[current_month]
            else:
                m_rets = {}
                
            drift_portfolio_value = 0.0
            drifted_holdings = {}
            for permno, init_val in holdings.items():
                r = float(m_rets.get(permno, 0.0))
                if np.isnan(r): 
                    r = 0.0
                updated_val = init_val * (1.0 + r)
                drifted_holdings[permno] = updated_val
                drift_portfolio_value += updated_val
                
            if drift_portfolio_value == 0.0:
                # Still sitting in cash
                drift_portfolio_value = current_capital
            
            # End of month value
            current_capital = drift_portfolio_value
            holdings = drifted_holdings
            
            # 2. Check Drift on Sector Level
            # Calculate Drifted Sector Weights
            sector_dollar_values = {}
            for permno, val in holdings.items():
                sector = holding_sectors.get(permno, 'Unknown')
                sector_dollar_values[sector] = sector_dollar_values.get(sector, 0.0) + val
                
            drifted_sector_weights = {
                sec: (val / current_capital if current_capital > 0 else 0) 
                for sec, val in sector_dollar_values.items()
            }
            
            drift_record = {'date': current_month.to_timestamp(how='end')}
            drift_record.update(drifted_sector_weights)
            drift_history.append(drift_record)
            
            # 3. Get Target Sector Weights Generated at the end of this month
            if current_month not in target_sectors.index:
                # If we don't have macro instructions, skip rebalance and just drift
                continue
                
            tgt_sec_w = target_sectors.loc[current_month]
            
            all_sectors = set(drifted_sector_weights.keys()).union(set(tgt_sec_w.index))
            if 'year_month' in all_sectors:
                all_sectors.remove('year_month')
                
            active_sectors = set()
            passive_sectors = set()
            
            # 1. Isolate Breachers and Compliant
            for sec in all_sectors:
                d_w = drifted_sector_weights.get(sec, 0.0)
                t_w = tgt_sec_w.get(sec, 0.0)
                drift = abs(d_w - t_w)
                
                if len(holdings) == 0:
                    if t_w > 0:
                        active_sectors.add(sec)
                else:
                    if drift >= self.rebalance_threshold:
                        active_sectors.add(sec)
                    else:
                        passive_sectors.add(sec)
                        
            needs_rebalance = len(active_sectors) > 0
            turnover = 0.0
            
            # 4. Trigger Rebalance
            if needs_rebalance:
                this_month_targets = target_allocations[target_allocations['year_month'] == current_month]
                
                nrc = 0.0
                new_holdings_pre_fee = {}
                new_holding_sectors = {}
                
                # Active Sectors: Snap to Target, Generate NRC
                for sec in active_sectors:
                    target_dollar = current_capital * tgt_sec_w.get(sec, 0.0)
                    drifted_dollar = sector_dollar_values.get(sec, 0.0)
                    
                    sec_target_stocks = this_month_targets[this_month_targets['sector'] == sec]
                    num_stocks = len(sec_target_stocks)
                    
                    if num_stocks == 0:
                        target_dollar = 0.0
                        
                    nrc += (drifted_dollar - target_dollar)
                    
                    if num_stocks > 0:
                        alloc_per_stock = target_dollar / num_stocks
                        for _, row in sec_target_stocks.iterrows():
                            p = row['permno']
                            new_holdings_pre_fee[p] = new_holdings_pre_fee.get(p, 0.0) + alloc_per_stock
                            new_holding_sectors[p] = sec
                            
                # Passive Sectors: Route Cash Flows
                underweight_shortfalls = {}
                overweight_excesses = {}
                
                for sec in passive_sectors:
                    t_w = tgt_sec_w.get(sec, 0.0)
                    d_w = drifted_sector_weights.get(sec, 0.0)
                    if t_w > d_w:
                        underweight_shortfalls[sec] = (t_w - d_w) * current_capital
                    elif d_w > t_w:
                        overweight_excesses[sec] = (d_w - t_w) * current_capital
                        
                total_shortfall = sum(underweight_shortfalls.values())
                total_excess = sum(overweight_excesses.values())
                
                for sec in passive_sectors:
                    flow = 0.0
                    if nrc > 0 and sec in underweight_shortfalls and total_shortfall > 0:
                        flow = nrc * (underweight_shortfalls[sec] / total_shortfall)
                    elif nrc < 0 and sec in overweight_excesses and total_excess > 0:
                        flow = - (abs(nrc) * (overweight_excesses[sec] / total_excess))
                        
                    existing_stocks = {p: val for p, val in holdings.items() if holding_sectors.get(p) == sec}
                    num_stocks = len(existing_stocks)
                    
                    if num_stocks > 0:
                        flow_per_stock = flow / num_stocks
                        for p, val in existing_stocks.items():
                            new_val = max(0.0, val + flow_per_stock)
                            new_holdings_pre_fee[p] = new_holdings_pre_fee.get(p, 0.0) + new_val
                            new_holding_sectors[p] = sec
                    else:
                        # Fallback for newly entering passive sectors lacking existing stocks
                        if flow > 0:
                            sec_target_stocks = this_month_targets[this_month_targets['sector'] == sec]
                            if len(sec_target_stocks) > 0:
                                alloc_per_stock = flow / len(sec_target_stocks)
                                for _, row in sec_target_stocks.iterrows():
                                    p = row['permno']
                                    new_holdings_pre_fee[p] = new_holdings_pre_fee.get(p, 0.0) + alloc_per_stock
                                    new_holding_sectors[p] = sec
                                    
                # Calculate Friction & Turnover on strictly traded dollars
                trade_dollars = 0.0
                all_assets = set(holdings.keys()).union(set(new_holdings_pre_fee.keys()))
                
                for p in all_assets:
                    c_val = holdings.get(p, 0.0)
                    n_val = new_holdings_pre_fee.get(p, 0.0)
                    trade_dollars += abs(n_val - c_val)
                    
                transaction_costs = trade_dollars * self.trading_cost_pct
                current_capital_old = current_capital
                current_capital -= transaction_costs
                
                turnover = trade_dollars / (current_capital_old if current_capital_old > 0 else 1)
                
                # Apply friction globally to maintain fractional 100% portfolio sum
                factor = current_capital / current_capital_old if current_capital_old > 0 else 0
                holdings = {}
                holding_sectors = {}
                
                for p, val in new_holdings_pre_fee.items():
                    if val > 0:
                        holdings[p] = val * factor
                        holding_sectors[p] = new_holding_sectors[p]
                        
            # Record state at Month End
            history.append({
                'date': current_month.to_timestamp(how='end'),
                'portfolio_value': current_capital,
                'rebalanced': needs_rebalance,
                'turnover': turnover
            })
            
            # Record sector allocations over time for visualization
            alloc = {'date': current_month.to_timestamp(how='end')}
            for sec, val in sector_dollar_values.items():
                alloc[sec] = val / current_capital if current_capital > 0 else 0.0
            sector_allocations_history.append(alloc)
            
            # If we rebalanced, we must record the new sector allocations properly for that night
            if needs_rebalance:
                new_dollar_values = {}
                for p, val in holdings.items():
                    sec = holding_sectors[p]
                    new_dollar_values[sec] = new_dollar_values.get(sec, 0.0) + val
                    
                new_alloc = {'date': current_month.to_timestamp(how='end')}
                for sec, val in new_dollar_values.items():
                    new_alloc[sec] = val / current_capital if current_capital > 0 else 0.0
                # Overwrite the drift layout with the post-rebalance snap layout for charting
                sector_allocations_history[-1] = new_alloc
            
        history_df = pd.DataFrame(history)
        allocations_df = pd.DataFrame(sector_allocations_history).fillna(0)
        
        drift_df = pd.DataFrame(drift_history).fillna(0)
        if not drift_df.empty:
            drift_df.set_index('date', inplace=True)
            
        return history_df, allocations_df, drift_df

