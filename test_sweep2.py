import sys

sys.path.insert(0, 'src')

from metrics import threshold_sweep

labels = ["ham", "spam", "spam", "spam"]
probabilities = [0.1, 0.9, 0.4, 0.6]

sweep = threshold_sweep(labels, probabilities)
print("Threshold sweep for data with 3 spam, 1 ham:")
for row in sweep:
    if 0.4 <= row['threshold'] <= 0.45:
        print(f"Threshold {row['threshold']:.2f}: Precision={row['precision']:.2f}, Recall={row['recall']:.2f}")
