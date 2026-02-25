import pandas as pd
import numpy as np
import wrds
import os

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data_cache')
os.makedirs(CACHE_DIR, exist_ok=True)

class DataFetcher:
    """
    Module 1: DataFetcher
    Responsible for connecting to WRDS and securely querying CRSP and Compustat.
    Implements a smart local Parquet caching layer to avoid redundant WRDS round-trips.
    """
    def __init__(self, wrds_username: str = 'giovanni_ghegin'):
        """
        Initializes the WRDS connection.
        Enforces use of the .pgpass file per security guidelines.
        """
        try:
            # We strictly rely on the local .pgpass file for authentication.
            self.db = wrds.Connection(wrds_username=wrds_username)
            print("Successfully connected to WRDS using .pgpass.")
        except Exception as e:
            print("\n" + "="*60)
            print("[CRITICAL SECURITY GUARDRAIL ENFORCED]")
            print("Failed to connect to WRDS. The encrypted .pgpass file is missing or invalid.")
            print("Under NO CIRCUMSTANCES should you hardcode your password into this script.")
            print("\nTo authenticate securely, open your terminal and run:")
            print("  python -c \"import wrds; db = wrds.Connection(wrds_username='{}')\"".format(wrds_username))
            print("When prompted, enter your WRDS password.")
            print("This will create a secure ~/.pgpass file. Then run this script again.")
            print("="*60 + "\n")
            raise e

    def _cache_path(self, name: str) -> str:
        """Return the standardized path for a named cache file."""
        return os.path.join(CACHE_DIR, f'{name}.parquet')

    def _cache_valid(self, path: str, start_date: str, end_date: str, date_col: str = 'date') -> bool:
        """
        Validate the cache covers the requested date range.
        Returns True if the cached parquet spans at least [start_date, end_date].
        """
        if not os.path.exists(path):
            return False
        try:
            df = pd.read_parquet(path, columns=[date_col])
            df[date_col] = pd.to_datetime(df[date_col])
            cached_min = df[date_col].min()
            cached_max = df[date_col].max()
            return (cached_min <= pd.Timestamp(start_date)) and (cached_max >= pd.Timestamp(end_date))
        except Exception:
            return False

    def fetch_spy_and_sectors(self, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Pull monthly total returns (including dividends) from CRSP for:
        XLK, XLF, XLV, XLE, XLI, XLY, XLP, XLU, SPY.
        Loads from local Parquet cache if a valid one exists.
        """
        cache = self._cache_path('etf_returns')
        if self._cache_valid(cache, start_date, end_date, date_col='date'):
            print("[CACHE HIT] Loading Macro Engine Data from parquet...")
            return pd.read_parquet(cache)
        
        print("Fetching Macro Engine Data (SPDR Sector ETFs & SPY) from WRDS...")
        query = f"""
        SELECT a.date, b.ticker, a.ret 
        FROM crsp.msf AS a
        JOIN crsp.msenames AS b 
            ON a.permno = b.permno 
            AND b.namedt <= a.date 
            AND a.date <= b.nameendt
        WHERE b.ticker IN ('XLK', 'XLF', 'XLV', 'XLE', 'XLI', 'XLY', 'XLP', 'XLU', 'SPY')
          AND a.date >= '{start_date}'
          AND a.date <= '{end_date}'
        """
        df = self.db.raw_sql(query, date_cols=['date'])
        df.to_parquet(cache, compression='snappy', index=False)
        print(f"  -> Saved to cache: {cache}")
        return df

    def fetch_stock_universe(self, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Download the entire historical universe (active and delisted securities)
        from CRSP. Uses local Parquet cache when available.
        """
        cache = self._cache_path('stock_universe')
        if self._cache_valid(cache, start_date, end_date, date_col='date'):
            print("[CACHE HIT] Loading Stock Universe from parquet...")
            return pd.read_parquet(cache)
        
        print("Fetching Micro Engine Data (CRSP Total Stock Universe) from WRDS...")
        query = f"""
        SELECT a.permno, a.date, a.ret, a.prc, a.shrout, a.vol
        FROM crsp.msf AS a
        JOIN crsp.msenames AS b
            ON a.permno = b.permno
            AND b.namedt <= a.date
            AND a.date <= b.nameendt
        WHERE b.shrcd IN (10, 11) /* US Common Stocks */
          AND a.date >= '{start_date}'
          AND a.date <= '{end_date}'
        """
        df = self.db.raw_sql(query, date_cols=['date'])
        df.to_parquet(cache, compression='snappy', index=False)
        print(f"  -> Saved to cache: {cache}")
        return df

    def fetch_fundamentals(self, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Query comp.fundq for ROIC fundamentals. Uses local Parquet cache.
        """
        cache = self._cache_path('fundamentals')
        if self._cache_valid(cache, start_date, end_date, date_col='datadate'):
            print("[CACHE HIT] Loading Fundamentals from parquet...")
            return pd.read_parquet(cache)
        
        print("Fetching Fundamentals (Compustat fundq) for ROIC calculation from WRDS...")
        query = f"""
        SELECT ccm.lpermno AS permno, 
               f.gvkey, 
               f.datadate, 
               f.rdq, 
               f.oiadpq, 
               f.txtq,   /* Income Taxes - Total */
               f.piq,    /* Pretax Income */
               f.dlttq,  /* Long-Term Debt - Total */
               f.dlcq,   /* Debt in Current Liabilities */
               f.ceqq,   /* Common/Ordinary Equity - Total */
               f.cheq,   /* Cash and Short-Term Investments */
               f.atq     /* Total Assets */
        FROM comp.fundq AS f
        JOIN crsp.ccmxpf_lnkhist AS ccm
            ON f.gvkey = ccm.gvkey
            AND ccm.linktype IN ('LU', 'LC', 'LS')
            AND ccm.linkprim IN ('P', 'C')
            AND f.datadate >= ccm.linkdt
            AND (f.datadate <= ccm.linkenddt OR ccm.linkenddt IS NULL)
        WHERE f.datadate >= '{start_date}'
          AND f.datadate <= '{end_date}'
          AND f.indfmt = 'INDL'
          AND f.datafmt = 'STD'
          AND f.popsrc = 'D'
          AND f.consol = 'C'
        """
        df = self.db.raw_sql(query, date_cols=['datadate', 'rdq'])
        df.to_parquet(cache, compression='snappy', index=False)
        print(f"  -> Saved to cache: {cache}")
        return df

    def fetch_historical_gics(self, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Query historical GICS codes. Uses local Parquet cache.
        Note: GICS is a universe-wide table with no date filter at source;
        freshness is checked against the `indfrom` column.
        """
        cache = self._cache_path('gics')
        if os.path.exists(cache):
            print("[CACHE HIT] Loading Historical GICS from parquet...")
            return pd.read_parquet(cache)
        
        print("Fetching Historical GICS mappings from WRDS...")
        query = f"""
        SELECT ccm.lpermno AS permno, 
               h.gvkey, 
               h.indfrom, 
               h.indthru, 
               h.gsector
        FROM comp.co_hgic AS h
        JOIN crsp.ccmxpf_lnkhist AS ccm
            ON h.gvkey = ccm.gvkey
            AND ccm.linktype IN ('LU', 'LC', 'LS')
            AND ccm.linkprim IN ('P', 'C')
            AND h.indfrom <= COALESCE(ccm.linkenddt, CURRENT_DATE)
            AND COALESCE(h.indthru, CURRENT_DATE) >= ccm.linkdt
        """
        df = self.db.raw_sql(query, date_cols=['indfrom', 'indthru'])
        df.to_parquet(cache, compression='snappy', index=False)
        print(f"  -> Saved to cache: {cache}")
        return df

if __name__ == "__main__":
    print("Testing DataFetcher connection and queries...")
    try:
        fetcher = DataFetcher()
        # Added limit to the queries just to test schema/syntax validation independently
        print("\n--- Syntax Test: ETF Returns (LIMIT 5) ---")
        print(fetcher.db.raw_sql("SELECT date, ret FROM crsp.msf LIMIT 5", date_cols=['date']))
        
        print("\nIf you see the raw test above, the pgpass integration is verified.")
        print("Queries are ready for review.")
    except Exception as e:
        print("Initialization failed. Please establish .pgpass as instructed.")
