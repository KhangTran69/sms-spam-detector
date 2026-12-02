"""
Debug harness for import_public_dataset failures
"""
import os
import tempfile

from src.import_public_dataset import import_dataset


def test_minimal_import():
    """Test minimal import functionality"""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create simple test CSV
        csv_path = os.path.join(tmpdir, "test.csv")
        with open(csv_path, "w") as f:
            f.write("message,label\n")
            f.write("Hello,ham\n")
            f.write("Test message,spam\n")
        
        output_path = os.path.join(tmpdir, "output.csv")
        
        try:
            result = import_dataset(csv_path, output_path)
            print(f"✓ Import successful: {result}")
            return True
        except Exception as e:
            print(f"✗ Import failed: {e}")
            return False

if __name__ == "__main__":
    print("Testing minimal import...")
    success = test_minimal_import()
    print(f"Result: {'PASS' if success else 'FAIL'}")
