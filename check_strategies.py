import sys

sys.path.insert(0, 'src')
from metrics import select_threshold

labels = ["ham", "spam", "ham", "spam"]
probabilities = [0.1, 0.9, 0.4, 0.6]

print("Test target_precision=0.9:")
result = select_threshold(labels, probabilities, target_precision=0.9)
print(f"  Strategy: {result.strategy}")
print(f"  Note: {result.note}")

print("\nTest min_recall=0.8:")
result = select_threshold(labels, probabilities, min_recall=0.8)
print(f"  Strategy: {result.strategy}")
print(f"  Note: {result.note}")

print("\nTest cost-based:")
result = select_threshold(
    labels, probabilities,
    false_positive_cost=10.0,
    false_negative_cost=1.0
)
print(f"  Strategy: {result.strategy}")
print(f"  Note: {result.note}")
