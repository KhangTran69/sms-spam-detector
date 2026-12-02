"""
Debug harness for import_public_dataset failures
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '/Users/khangtran/Documents/sms-spam-detector')

from src.import_public_dataset import import_dataset


def test_actual_import():
    """Test import with correct path"""
    # Create temp directory inside data/raw to satisfy requirement
    root = Path(__file__).resolve().parents[1]
    raw_dir = root / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    
    # Create simple test CSV in temp directory
    csv_path = raw_dir / "test.csv"
    with open(csv_path, "w") as f:
        f.write("message,label\n")
        f.write("Hello,ham\n")
        f.write("Test message,spam\n")
    
    # Output path inside data/raw
    output_path = raw_dir / "output_test.csv"
    
    print(f"Input: {csv_path}")
    print(f"Output: {output_path}")
    
    try:
        result = import_dataset(csv_path, output_path)
        print(f"✓ Import successful: {result}")
        
        # Read output
        import pandas as pd
        output_df = pd.read_csv(result)
        print(f"Output data:\n{output_df}")
        
        # Clean up
        csv_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        
        return True
    except Exception as e:
        print(f"✗ Import failed: {e}")
        csv_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        return False

def test_wrong_output_path():
    """Test import with wrong output path (outside data/raw)"""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create simple test CSV
        csv_path = Path(tmpdir) / "test.csv"
        with open(csv_path, "w") as f:
            f.write("message,label\n")
            f.write("Hello,ham\n")
            f.write("Test message,spam\n")
        
        # Output path NOT inside data/raw
        output_path = Path(tmpdir) / "output.csv"
        
        print("\nTest with wrong output path:")
        print(f"Input: {csv_path}")
        print(f"Output: {output_path}")
        
        try:
            result = import_dataset(csv_path, output_path)
            print(f"✗ Should have failed but succeeded: {result}")
            return False
        except Exception as e:
            print(f"✓ Correctly failed: {e}")
            return True

if __name__ == "__main__":
    print("Testing import behavior...")
    test1 = test_actual_import()
    test2 = test_wrong_output_path()
    print(f"\nResults: test1={'PASS' if test1 else 'FAIL'}, test2={'PASS' if test2 else 'FAIL'}")
