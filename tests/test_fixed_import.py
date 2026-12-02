"""
Test fixed import with ROOT patching
"""

import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, "/Users/khangtran/Documents/sms-spam-detector")

from src.data import DatasetError, load_dataset
from src.import_public_dataset import import_dataset as import_public_dataset


def test_import_public_dataset_basic_fixed(tmp_path: Path, monkeypatch) -> None:
    """Test basic public dataset import with ROOT patching."""
    # Patch ROOT to point to temp directory
    monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)

    # Create data/raw directory under temp path
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Create valid data
    rows = []
    for i in range(5):
        is_spam = i % 2 == 0
        rows.append(
            {
                "message": f"Public message {i} with promotion." if is_spam else f"Public legitimate message {i}.",
                "label": "spam" if is_spam else "ham",
                "source": "public_dataset_v1",
                "data_kind": "public",
            }
        )

    source = tmp_path / "public.csv"
    pd.DataFrame(rows).to_csv(source, index=False)

    # Output must be inside data/raw
    output_path = raw_dir / "imported.csv"

    result_path = import_public_dataset(source, output_path=output_path)

    assert result_path.exists()
    assert result_path == output_path

    # Verify output file can be loaded
    dataset = load_dataset(result_path, require_both_classes=True, min_class_count=0)
    assert len(dataset.frame) == 5
    assert dataset.class_counts.get("spam", 0) > 0
    assert dataset.class_counts.get("ham", 0) > 0
    print("✓ Basic test passed with ROOT patching")


def test_import_public_dataset_invalid_labels_fixed(tmp_path: Path, monkeypatch) -> None:
    """Test import with invalid label values - with ROOT patching."""
    # Patch ROOT
    monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)

    # Create data/raw directory
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Create data with invalid label
    rows = []
    for i in range(2):
        rows.append(
            {
                "message": f"Message {i}",
                "label": "invalid" if i == 0 else "ham",  # Invalid label
                "source": "test",
                "data_kind": "public",
            }
        )

    source = tmp_path / "invalid_labels.csv"
    pd.DataFrame(rows).to_csv(source, index=False)

    output_path = raw_dir / "output.csv"

    with pytest.raises(DatasetError) as exc:
        import_public_dataset(source, output_path=output_path)

    assert "label" in str(exc.value).lower() or "invalid" in str(exc.value).lower()
    print("✓ Invalid labels test passed with ROOT patching")


if __name__ == "__main__":
    # Run tests manually
    import pytest_monkeypatch

    print("Testing fixed import with ROOT patching...")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        mp = pytest_monkeypatch.MonkeyPatch()

        # Test basic import
        try:
            test_import_public_dataset_basic_fixed(tmp_path, mp)
            print("✓ Basic import: PASS")
        except Exception as e:
            print(f"✗ Basic import: FAIL - {e}")

        # Test invalid labels
        try:
            test_import_public_dataset_invalid_labels_fixed(tmp_path, mp)
            print("✓ Invalid labels: PASS")
        except Exception as e:
            print(f"✗ Invalid labels: FAIL - {e}")
