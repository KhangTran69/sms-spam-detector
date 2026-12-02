import sys

sys.path.insert(0, 'src')
from metrics import expected_calibration_error

labels = ["ham", "spam", "ham", "spam"]
probabilities = [0.1, 0.9, 0.2, 0.8]
result = expected_calibration_error(labels, probabilities)
print("Keys in expected_calibration_error result:")
for key in sorted(result.keys()):
    print(f"  - {key}: {type(result[key])}")
