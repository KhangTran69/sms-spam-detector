import re

with open('tests/test_metrics_comprehensive.py') as f:
    content = f.read()

# Remove n_bootstrap parameter from campaign_bootstrap_intervals calls
# Pattern: campaign_bootstrap_intervals(..., n_bootstrap=XXX)
pattern1 = r'campaign_bootstrap_intervals\(([^)]+),\s*n_bootstrap=(\w+)\)'
replacement1 = r'campaign_bootstrap_intervals(\1)'
content = re.sub(pattern1, replacement1, content)

# Pattern: campaign_bootstrap_intervals(..., n_bootstrap=n_bootstrap)
pattern2 = r'campaign_bootstrap_intervals\(([^,]+,[^,]+,[^,]+),\s*n_bootstrap=(\w+)\)'
replacement2 = r'campaign_bootstrap_intervals(\1)'
content = re.sub(pattern2, replacement2, content)

with open('tests/test_metrics_comprehensive.py', 'w') as f:
    f.write(content)
    
print("Fixed campaign_bootstrap_intervals calls")
