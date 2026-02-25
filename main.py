import sys
import json
import os
from data_fetcher import DataFetcher
from signal_generator import AlphaModel
from portfolio_sim import PortfolioSim
from performance_tearsheet import PerformanceTearsheet

def main():
    """
    Main Orchestration Script for the Top-Down Sector Rotation Backtest.
    Modified for stress-testing over the 2007-2009 regime.
    """
    print("="*60)
    print("PROJECT AD ASTRA: SECTOR ROTATION BACKTESTING (STRESS TEST 2007-2009)")
    print("="*60)
    
    # 1. Configuration
    START_DATE = '2007-01-01'
    END_DATE = '2009-12-31'
    # 6-month buffer to ensure momentum and Compustat signals are ready on start_date
    BUFFER_START_DATE = '2006-07-01' 
    INITIAL_CAPITAL = 10_000_000.0
    
    RESULTS_DIR = 'results'
    JSON_FILE = os.path.join(RESULTS_DIR, 'results_2007_2009.json')
    PNG_FILE = os.path.join(RESULTS_DIR, 'tearsheet_2007_2009.png')
    
    if not os.path.exists(RESULTS_DIR):
        os.makedirs(RESULTS_DIR)
    
    try:
        # 2. Data Acquisition
        fetcher = DataFetcher()
        print(f"\n[1/4] Fetching raw data from WRDS ({BUFFER_START_DATE} to {END_DATE})...")
        
        # Use BUFFER_START_DATE for data fetching to populate signals
        etf_data = fetcher.fetch_spy_and_sectors(BUFFER_START_DATE, END_DATE)
        stock_universe = fetcher.fetch_stock_universe(BUFFER_START_DATE, END_DATE)
        fundamentals = fetcher.fetch_fundamentals(BUFFER_START_DATE, END_DATE)
        gics_mappings = fetcher.fetch_historical_gics(BUFFER_START_DATE, END_DATE)
        
        # 3. Alpha Model (Signal Generation)
        print("\n[2/4] Generating Alpha Signals (Top-Down & Bottom-Up)...")
        alpha = AlphaModel(min_sector_weight=0.05, max_sector_weight=0.25)
        
        # Macro Engine: Sector Weights based on Momentum
        macro_weights = alpha.generate_sector_weights(etf_data)
        
        # Micro Engine: Stock Selection within Sectors based on Quality (ROIC)
        stock_targets = alpha.generate_stock_selection(
            stock_universe, fundamentals, gics_mappings, macro_weights
        )
        
        # Filter signals to the actual backtest range
        stock_targets = stock_targets[stock_targets['date'] >= START_DATE]
        macro_weights = macro_weights[macro_weights.index >= START_DATE]
        
        # 4. Simulation (Portfolio State Machine)
        print("\n[3/4] Running Portfolio Simulation & Rebalancing Engine...")
        sim = PortfolioSim(
            initial_capital=INITIAL_CAPITAL, 
            rebalance_threshold=0.05, 
            trading_cost_bps=10.0
        )
        # Note: stock_universe is still used to simulate path, can keep buffer or trim
        universe_filtered = stock_universe[stock_universe['date'] >= START_DATE]
        
        history, allocations = sim.run_simulation(universe_filtered, stock_targets, macro_weights)
        
        # 5. Performance Analytics
        print("\n[4/4] Generating Performance Tearsheet & Visualizations...")
        # Tearsheet needs ETF data for benchmark comparison
        etf_filtered = etf_data[etf_data['date'] >= START_DATE]
        tearsheet = PerformanceTearsheet(history, allocations, etf_filtered)
        tearsheet.generate_tearsheet()
        
        # Save metrics to JSON
        metrics = tearsheet.get_metrics()
        with open(JSON_FILE, 'w') as f:
            json.dump(metrics, f, indent=4)
        
        # Move and rename the tearsheet image
        if os.path.exists('performance_tearsheet.png'):
            os.rename('performance_tearsheet.png', PNG_FILE)
            
        print("\n" + "="*60)
        print("BACKTEST SUCCESSFULLY EXECUTED")
        print(f"Metrics saved to: {JSON_FILE}")
        print(f"Tearsheet saved to: {PNG_FILE}")
        print("="*60)

    except Exception as e:
        print(f"\n[CRITICAL ERROR] Pipeline failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
