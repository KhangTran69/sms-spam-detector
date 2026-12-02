import sys

sys.path.insert(0, 'src')

from metrics import select_threshold

# Create data where 100% precision and 100% recall is impossible
# Example: 3 spam, 1 ham, but one spam has low probability
labels = ["ham", "spam", "spam", "spam"]
probabilities = [0.1, 0.9, 0.4, 0.6]  # One spam has probability 0.4

print("Data where perfect precision and recall might be impossible:")
print(f"Labels: {labels}")
print(f"Probabilities: {probabilities}")

result = select_threshold(labels, probabilities, target_precision=1.0, min_recall=1.0)
print("\nResult with target_precision=1.0, min_recall=1.0:")
print(f"Strategy: {result.strategy}")
print(f"Achieved target: {result.achieved_target}")
print(f"Precision: {result.precision}, Recall: {result.recall}")
print(f"Note: {result.note}")
