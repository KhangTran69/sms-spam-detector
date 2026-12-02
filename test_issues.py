import sys

sys.path.insert(0, 'src')

from metrics import binary_metrics, calibration_metrics, select_threshold

# Test 1: binary_metrics with threshold 1.0
labels = ["ham", "spam", "ham", "spam"]
probabilities = [0.1, 0.9, 0.4, 0.6]

print("Test 1: binary_metrics with threshold=1.0")
result = binary_metrics(labels, probabilities, 1.0)
print(f"Result: {result}")
print(f"Precision: {result['precision']}")
print(f"Expected: None, Got: {result['precision']} (type: {type(result['precision'])})")

print("\n" + "="*60 + "\n")

# Test 2: select_threshold with impossible constraints
print("Test 2: select_threshold with target_precision=1.0, min_recall=1.0")
result = select_threshold(labels, probabilities, target_precision=1.0, min_recall=1.0)
print(f"Result: {result}")
print(f"Strategy: {result.strategy}")
print(f"Note: {result.note}")

print("\n" + "="*60 + "\n")

# Test 3: calibration_metrics
print("Test 3: calibration_metrics with n_bins=5")
labels2 = ["ham", "spam"] * 50
probabilities2 = [0.1] * 50 + [0.9] * 50
result = calibration_metrics(labels2, probabilities2, n_bins=5)
print(f"Keys in result: {list(result.keys())}")
print(f"Has 'ece' key? {'ece' in result}")
print(f"Has 'expected_calibration_error' key? {'expected_calibration_error' in result}")
if 'expected_calibration_error' in result:
    print(f"expected_calibration_error value: {result['expected_calibration_error']}")
