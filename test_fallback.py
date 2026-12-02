import sys

sys.path.insert(0, 'src')
from metrics import select_threshold

labels = ["spam", "ham"]
probabilities = [0.4, 0.6]

result = select_threshold(labels, probabilities, target_precision=1.0, min_recall=1.0)
print(f"Strategy: {result.strategy}")
print(f"Note: {result.note}")
print(f"Achieved target: {result.achieved_target}")
