import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import wrds
import os

print("Testing environment imports...")
try:
    import scipy
    import seaborn
    print("Scipy and Seaborn imported successfully.")
except Exception as e:
    print(f"Import failed: {e}")

try:
    db = wrds.Connection(wrds_username='giovanni_ghegin')
    print("WRDS connection successful.")
    res = db.raw_sql("SELECT count(*) FROM crsp.msf WHERE date >= '2007-01-01' AND date <= '2007-01-31'")
    print(f"Data retrieval test successful: {res.iloc[0,0]} rows found.")
except Exception as e:
    print(f"WRDS Test failed: {e}")
