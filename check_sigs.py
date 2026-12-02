import sys

sys.path.insert(0, 'src')
import inspect

from metrics import bootstrap_metrics, campaign_bootstrap_intervals

print("bootstrap_metrics signature:")
print(inspect.signature(bootstrap_metrics))
print("\ncampaign_bootstrap_intervals signature:")
print(inspect.signature(campaign_bootstrap_intervals))
