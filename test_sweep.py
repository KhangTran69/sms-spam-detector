import sys

sys.path.insert(0, 'src')

from metrics import threshold_sweep

labels = ["ham", "spam", "ham", "spam"]
probabilities = [0.1, 0.9, 0.4, 0.6]

sweep = threshold_sweep(labels, probabilities)
print("Threshold sweep results:")
print("Threshold | Precision | Recall")
for row in sweep:
    if 0 < row['threshold'] < 1:
        print(f"{row['threshold']:.2f} | {row['precision']:.2f} | {row['recall']:.2f}")
