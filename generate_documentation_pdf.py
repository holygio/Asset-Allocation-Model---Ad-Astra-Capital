from fpdf import FPDF

class DocPDF(FPDF):
    def header(self):
        self.set_font('Arial', 'B', 15)
        self.cell(0, 10, 'Ad Astra: Quantitative Asset Allocation Model Documentation', 0, 1, 'C')
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font('Arial', 'I', 8)
        self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')

    def chapter_title(self, title):
        self.set_font('Arial', 'B', 14)
        self.set_fill_color(200, 220, 255)
        self.cell(0, 10, title, 0, 1, 'L', fill=True)
        self.ln(4)

    def chapter_body(self, body):
        self.set_font('Arial', '', 11)
        # multi_cell allows text wrapping
        self.multi_cell(0, 6, body)
        self.ln()

    def add_section(self, title, body):
        self.add_page()
        self.chapter_title(title)
        self.chapter_body(body)

def generate_docs():
    pdf = DocPDF()

    # Introduction
    intro_text = (
        "This document provides a comprehensive, deep-dive explanation of the Ad Astra Quantitative Asset Allocation Model. "
        "The model is a systematic, Python-driven object-oriented framework designed to simulate an equity allocation strategy. "
        "The core strategy hinges on two distinct engines governing the investment lifecycle:\n\n"
        "1. Top-Down Macro Engine: Analyzes cross-sectional momentum of SPDR Sector ETFs relative to the SPY benchmark to determine optimal capital weightings across the 8 primary GICS sectors.\n"
        "2. Bottom-Up Micro Engine: Navigates the CRSP total equity universe to proxy 'Quality' via Return on Invested Capital (ROIC), selecting the top 5 distinct equities per targeted sector to absorb the momentum-defined capital allocations.\n\n"
        "The complete architecture is strictly segmented into five modules: DataFetcher, AlphaModel, PortfolioSim, PerformanceTearsheet, and AllocationAuditor. "
        "Each class module enforces rigorous quant principles: combating Look-Ahead Bias, guarding against Survivorship Bias, and modeling frictional reality via Transaction Costs."
    )
    pdf.add_section("1. Executive Mechanics & Philosophy", intro_text)

    # DataFetcher
    data_text = (
        "Module 1: DataFetcher (`data_fetcher.py`)\n\n"
        "The DataFetcher class handles the acquisition, structuring, and sanitization of raw historical financial data from the Wharton Research Data Services (WRDS) PostgreSQL database. "
        "It mandates the utilization of the secure ~/.pgpass authentication protocol to prevent hardcoded credential bleed.\n\n"
        "Key Data Pipelines:\n"
        "- Macro Engine Returns: Fetches monthly total returns for SPY and the 8 SPDR Sector ETFs directly from `crsp.msf`.\n"
        "- Micro Engine Universe: Extracts the CRSP Total Stock Universe. It does not actively filter delisted stocks at query time. This is a deliberate design choice structurally preventing Survivorship Bias (allowing the simulation to 'hold' stocks that went bankrupt).\n"
        "- Fundamentals (ROIC Proxy): Hits the `comp.fundq` table to extract quarterly fundamentals. Crucially, it fetches Operating Income After Depreciation (`oiadpq`), Total Long-Term Debt (`dlttq`), Common Equity (`ceqq`), Cash (`cheq`), and Income Taxes (`txtq`).\n"
        "- Historical GICS Mappings: Utilizes the `ccm_ccmxpf_lnkhist` table linking CRSP PERMNO identifiers to Compustat GVKEYs, strictly enforcing the `indfrom` timeline to map point-in-time GICS sector classifications and preventing retroactive bias."
    )
    pdf.add_section("2. DataFetcher & Data Integrity", data_text)

    # AlphaModel
    alpha_text = (
        "Module 2: AlphaModel (`signal_generator.py`)\n\n"
        "The AlphaModel orchestrates the logic determining 'What to buy?' and 'How much?'.\n\n"
        "Macro Target Generation:\n"
        "The model computes relative continuous momentum for all sectors against SPY. It relies on a blended signal averaging 1-month, 3-month, and 6-month trailing cumulative relative returns. "
        "Sectors are cross-sectionally ranked (1=Best, 8=Worst) and scored via Z-Scores. Capital is allocated linearly based on inverted rank percentiles, enforcing a hard mathematically clipped guardrail restricting any single sector from receiving less than 5% or more than 25% of the total portfolio weight. All weights are ultimately normalized to seamlessly sum to 1.0 (100%).\n\n"
        "Micro Target Generation (ROIC Proxy):\n"
        "The module applies strict liquidity filters ($500M Market Cap, $5M ADV) and aggressively drops the bottom 20% of the universe exhibiting the highest leverage (Debt / Assets) to filter out toxic balance sheets. "
        "Next, ROIC is calculated as NOPAT / Invested Capital. To definitively prevent Look-Ahead bias, the point-in-time signal date is derived from the official SEC Report Date (`rdq`), or forcefully lagged by 2 full months if `rdq` is missing. "
        "The valid ROIC signals are then temporally stitched onto the monthly pricing universe using a `pandas.merge_asof` protocol traversing strictly backward in time. The top 5 stocks by ROIC in each GICS sector divide the sector's allocated capital fractionally."
    )
    pdf.add_section("3. AlphaModel & Signal Generation", alpha_text)

    # PortfolioSim
    sim_text = (
        "Module 3: PortfolioSim (`portfolio_sim.py`)\n\n"
        "The Portfolio State Machine is the temporal engine that executes the backtest over the chronological timeline. It initializes with $10,000,000 in cash.\n\n"
        "Drift Math:\n"
        "At the start of every month `T`, the existing nominal dollar holdings of the portfolio are exposed to the actual market returns of month `T`. Individual stock weights naturally float and deviate. The engine dynamically groups the intra-month dollar values back into macro-sector cohorts to calculate the 'Drifted Sector Weights'.\n\n"
        "Rebalancing Threshold Engine:\n"
        "The state machine queries the AlphaModel to obtain the new 'Target Sector Weights'. The system calculates the absolute deviation |Target - Drifted|. If any sector breaches a rigid 5.0% absolute deviation, a total portfolio rebalance event is triggered.\n\n"
        "Frictional Costs:\n"
        "Upon a triggered rebalance, the system compares current stock dollar values to intended target stock dollar values, mapping exact required trade flow dollars. A harsh 10 basis points (bps) institutional transaction cost is actively deducted directly from the remaining floating capital pool, structurally simulating execution decay."
    )
    pdf.add_section("4. Portfolio Simulation State Machine", sim_text)

    # Analytics and Auditor
    analytics_text = (
        "Modules 4 & 5: PerformanceTearsheet & AllocationAuditor\n\n"
        "PerformanceTearsheet (`performance_tearsheet.py`):\n"
        "Quantifies standard operational metrics. It standardizes cumulative returns via Logarithmic mapping against the SPY baseline, calculates annualized portfolio volatility, Maximum Drawdowns iteratively across historical equity peaks, and measures Average Annual Turnover.\n\n"
        "AllocationAuditor (`auditor_report.py`):\n"
        "An isolated forensic evaluation sandbox mandated to audit the 'Chassis, Not the Engine'. It ignores total simulated PnL to strictly mathematically verify signal efficacy and logic loops. It validates:\n"
        "1. Spearson Information Coefficients (IC) demonstrating predictive variance between momentum scores and ETF returns.\n"
        "2. Stacked density distribution evaluations measuring chronological Tracking Error against boundary constraints.\n"
        "3. Herfindahl-Hirschman Index (HHI) quantifications of Portfolio Capital Concentration vs Baseline Equal Weight.\n"
        "4. Machine-level verification of floating-point division mechanics during micro-stock equity capitalization drops to isolate structural 'Cash Drag' leaks down to `1e-6` precision."
    )
    pdf.add_section("5. Analytics & Forensic Auditing", analytics_text)

    # Export
    output_filename = "Ad_Astra_Comprehensive_Methodology.pdf"
    pdf.output(output_filename)
    print(f"Documentation generated successfully at {output_filename}")

if __name__ == '__main__':
    generate_docs()
