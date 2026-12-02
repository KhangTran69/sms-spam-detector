"""
Debug harness for pandas Series boolean assertion failures
"""
import pandas as pd

from src.metrics import jsonable


def test_minimal_series_issue():
    """Minimal test to reproduce the pandas Series boolean issue"""
    series = pd.Series([1, 2, 3])
    result = jsonable(series)
    
    print(f"Series: {series}")
    print(f"Result: {result}")
    print(f"Type of result: {type(result)}")
    
    # The problematic assertion that likely causes failure
    try:
        # This is what likely fails in test_jsonable_pandas_series
        assert result == [1, 2, 3], f"Expected [1, 2, 3], got {result}"
        assert isinstance(result, list), f"Expected list, got {type(result)}"
        print("✓ Assertions passed")
        return True
    except Exception as e:
        print(f"✗ Assertion failed: {e}")
        return False

def test_series_truth_value():
    """Test the actual truth value issue directly"""
    series = pd.Series([1, 2, 3])
    try:
        # This is what causes the ValueError
        if series:
            print("Series evaluated to True")
        else:
            print("Series evaluated to False")
    except ValueError as e:
        print(f"✓ Caught expected ValueError: {e}")
        return True
    
    print("✗ No ValueError raised")
    return False

if __name__ == "__main__":
    print("=" * 60)
    print("DEBUG: Testing pandas Series issues")
    print("=" * 60)
    
    print("\n1. Testing minimal series issue:")
    success1 = test_minimal_series_issue()
    
    print("\n2. Testing Series truth value:")
    success2 = test_series_truth_value()
    
    print("\n" + "=" * 60)
    print("DEBUG SUMMARY:")
    print(f"Test 1 (minimal): {'PASS' if success1 else 'FAIL'}")
    print(f"Test 2 (truth): {'PASS' if success2 else 'FAIL'}")
    print("=" * 60)