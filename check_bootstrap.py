import sys

sys.path.insert(0, 'src')

from metrics import bootstrap_metrics

try:
    result = bootstrap_metrics([], [], 0.5, n_bootstraps=10)
    print(f"Result: {result}")
except Exception as e:
    print(f"Error: {type(e).__name__}: {e}")
