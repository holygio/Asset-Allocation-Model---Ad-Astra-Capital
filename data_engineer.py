import pandas as pd
import sys
from data_fetcher import DataFetcher
from signal_generator import AlphaModel
from portfolio_sim import PortfolioSim
from performance_tearsheet import PerformanceTearsheet
from auditor_report import AllocationAuditor

def main():
    print("="*60)
    print("INITIALIZING AD ASTRA QUANTITATIVE BACKTESTING PIPELINE")
    print("="*60)
    
    # Setup backtest timeline
    start_date = '2010-01-01'
    end_date = '2023-12-31'
    
    try:
        # 1. Fetch Data
        fetcher = DataFetcher()
        print(f"\nPulling historical datasets from WRDS ({start_date} to {end_date})...")
        print("Note: In a production environment, this should be cached via parquet.")
        
        etf_data = fetcher.fetch_spy_and_sectors(start_date, end_date)
        universe = fetcher.fetch_stock_universe(start_date, end_date)
        fundamentals = fetcher.fetch_fundamentals(start_date, end_date)
        gics = fetcher.fetch_historical_gics(start_date, end_date)
        
        print("\nData successfully acquired. Proceeding to Signal Generation.")
        
        # 2. Generate Signals
        alpha = AlphaModel(min_sector_weight=0.05, max_sector_weight=0.25)
        
        macro_targets, momentum_scores = alpha.generate_sector_weights(etf_data)
        print(f"Computed {len(macro_targets)} months of Top-Down Momentum Targets.")
        
        stock_targets = alpha.generate_stock_selection(universe, fundamentals, gics, macro_targets)
        print(f"Filtered Top 5 ROIC universe across {len(stock_targets['year_month'].unique())} target months.")
        
        # 3. Simulate Portfolio State Machine
        sim = PortfolioSim(initial_capital=10000000.0, rebalance_threshold=0.075, trading_cost_bps=10.0)
        history, allocations, drift_history = sim.run_simulation(universe, stock_targets, macro_targets)
        
        # 4. Generate Performance Analytics
        tearsheet = PerformanceTearsheet(history, allocations, etf_data)
        tearsheet.generate_tearsheet()
        
        # 5. Run Audit Protocol
        print("\n" + "="*50)
        print("RUNNING ALLOCATION AUDITOR (CHASSIS METRICS)")
        print("="*50)
        auditor = AllocationAuditor(macro_targets, drift_history, momentum_scores, etf_data, stock_targets)
        s1 = auditor.analyze_section_1_efficacy()
        s2 = auditor.analyze_section_2_dynamics()
        s3 = auditor.analyze_section_3_drift()
        s4 = auditor.analyze_section_4_micro()
        auditor.generate_pdf_report(s1, s2, s3, s4)
        
    except Exception as e:
        print(f"\nPipeline Exception Encountered: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
