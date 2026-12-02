import sys
from pathlib import Path

sys.path.insert(0, '/Users/khangtran/Documents/sms-spam-detector')

def test_root_patch_works(tmp_path, monkeypatch):
    """Test if patching ROOT works for import module"""
    # First import the module
    import src.import_public_dataset as import_module
    
    # Check current ROOT
    from src.data import ROOT
    print(f"Original ROOT: {ROOT}")
    
    # Patch it
    monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)
    
    # Check again
    from src.data import ROOT as ROOT2
    print(f"Data module ROOT after patch: {ROOT2}")
    
    # Check module's ROOT
    print(f"Import module ROOT after patch: {import_module.ROOT}")
    
    # Actually, we need to re-import after patch
    import importlib
    importlib.reload(import_module)
    
    print(f"Import module ROOT after reload: {import_module.ROOT}")
    
    # Create data/raw under tmp_path
    (tmp_path / "data" / "raw").mkdir(parents=True, exist_ok=True)
    
    # Create test CSV
    csv_path = tmp_path / "test.csv"
    csv_path.write_text("message,label\nHello,ham\n")
    
    output_path = tmp_path / "data" / "raw" / "output.csv"
    
    # Try to import
    try:
        result = import_module.import_dataset(csv_path, output_path)
        print(f"✓ Success: {result}")
    except Exception as e:
        print(f"✗ Failed: {e}")

if __name__ == "__main__":
    import tempfile

    import pytest_monkeypatch
    
    # Simulate the test
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        monkeypatch = pytest_monkeypatch.MonkeyPatch()
        
        test_root_patch_works(tmp_path, monkeypatch)
