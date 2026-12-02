from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace

import pandas as pd
import pytest

from src.dataset_loading import Dataset
from src.transformer_training import (
    TransformerTrainingError,
    fine_tune_transformer,
    prepare_transformer_splits,
    validate_transformer_plan,
    validate_transformer_training_data,
)


def _dataset(data_kind: str, size: int = 60) -> Dataset:
    rows = []
    for index in range(size):
        label = "spam" if index % 2 else "ham"
        rows.append(
            {
                "message": f"Synthetic fixture {label} groupword{index} https://example.test/{index}",
                "label": label,
                "group": f"synthetic-campaign-{index}",
                "data_kind": data_kind,
                "source": "synthetic-test",
                "category": "other",
                "language": "taglish",
                "received_at": "",
            }
        )
    return Dataset(frame=pd.DataFrame(rows))


def test_transformer_split_uses_existing_grouped_membership_and_keeps_test_separate():
    dataset = _dataset("public")

    train, validation, test, split = prepare_transformer_splits(
        dataset,
        val_size=0.15,
        test_size=0.15,
        seed=17,
        split_by="group",
    )

    assert split.grouped
    assert split.method == "stratified_group_kfold"
    assert train.frame["group"].is_unique
    assert validation.frame["group"].is_unique
    assert test.frame["group"].is_unique
    train_groups = set(train.groups)
    validation_groups = set(validation.groups)
    test_groups = set(test.groups)
    assert not train_groups & validation_groups
    assert not train_groups & test_groups
    assert not validation_groups & test_groups
    assert len(train) + len(validation) + len(test) == len(dataset)


def test_transformer_refuses_random_split_that_can_leak_groups():
    with pytest.raises(TransformerTrainingError, match="group-aware split"):
        prepare_transformer_splits(_dataset("public"), split_by="random")


def test_synthetic_only_training_requires_explicit_demo_opt_in():
    train, _validation, _test, _split = prepare_transformer_splits(_dataset("synthetic"))

    with pytest.raises(TransformerTrainingError, match="--allow-synthetic-demo"):
        validate_transformer_training_data(train, allow_synthetic_demo=False)


def test_synthetic_demo_outputs_are_explicitly_labeled():
    train, _validation, _test, _split = prepare_transformer_splits(_dataset("synthetic"))

    evidence = validate_transformer_training_data(train, allow_synthetic_demo=True)

    assert evidence == {"evidence_class": "synthetic_demo", "demo_quality": True}


def test_importing_linear_training_does_not_import_transformer_dependencies():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import src.train; assert 'torch' not in sys.modules; assert 'transformers' not in sys.modules",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, "linear training imported optional transformer dependencies"


def test_finetune_uses_train_and_validation_only_and_writes_content_free_demo_metadata(monkeypatch, tmp_path):
    from src import transformer_training

    dataset = _dataset("synthetic")
    train, validation, test, split = prepare_transformer_splits(dataset, seed=9)
    seen_train: list[str] = []
    seen_validation: list[str] = []

    class FakeTokenizer:
        @classmethod
        def from_pretrained(cls, _path, **kwargs):
            assert kwargs["local_files_only"] is True
            return cls()

        def __call__(self, messages, **_kwargs):
            return {"input_ids": [[1, 2] for _ in messages]}

        def save_pretrained(self, destination):
            (destination / "tokenizer.json").write_text("synthetic tokenizer fixture", encoding="utf-8")

    class FakeModel:
        config = SimpleNamespace(model_type="xlm-roberta")

        @classmethod
        def from_pretrained(cls, _path, **kwargs):
            assert kwargs["local_files_only"] is True
            return cls()

        def save_pretrained(self, destination, *, safe_serialization):
            assert safe_serialization is True
            (destination / "model.safetensors").write_bytes(b"synthetic model fixture")

    class FakeTrainer:
        def __init__(self, *, model, args, train_dataset, eval_dataset, data_collator, processing_class):
            self.model = model
            self.train_dataset = train_dataset
            self.eval_dataset = eval_dataset
            self.data_collator = data_collator
            self.processing_class = processing_class
            seen_train.extend(train_dataset.messages)
            seen_validation.extend(eval_dataset.messages)
            assert args.use_cpu is True
            assert args.report_to == []

        def train(self):
            self.data_collator([self.train_dataset[0]])
            self.data_collator([self.eval_dataset[0]])

        def predict(self, dataset):
            predictions = [[0.9, 0.1] if label == 0 else [0.1, 0.9] for label in dataset.labels]
            return SimpleNamespace(predictions=predictions)

    class FakeProbabilities:
        def __init__(self, logits):
            self.logits = logits

        def __getitem__(self, index):
            assert index == (slice(None), 1)
            scores = [0.83 if row[1] == 1 else 0.16 for row in self.logits]
            return SimpleNamespace(tolist=lambda: scores)

    fake_torch = SimpleNamespace(
        __version__="test",
        long="long",
        tensor=lambda values, dtype: values,
        as_tensor=lambda values: values,
        softmax=lambda logits, dim: FakeProbabilities(logits),
    )
    fake_transformers = SimpleNamespace(
        AutoTokenizer=FakeTokenizer,
        AutoModelForSequenceClassification=FakeModel,
        TrainingArguments=lambda **kwargs: SimpleNamespace(**kwargs),
        Trainer=FakeTrainer,
    )
    monkeypatch.setattr(
        transformer_training.importlib,
        "import_module",
        lambda name: {"torch": fake_torch, "transformers": fake_transformers}[name],
    )
    base_model = tmp_path / "base-xlm-roberta"
    base_model.mkdir()
    (base_model / "config.json").write_text("synthetic base config", encoding="utf-8")
    output = tmp_path / "fine-tuned"

    metadata = fine_tune_transformer(
        dataset,
        split,
        base_model_path=base_model,
        output_dir=output,
        allow_synthetic_demo=True,
    )

    assert metadata["evidence_class"] == "synthetic_demo"
    assert metadata["demo_quality"] is True
    assert metadata["test_metrics"] is None
    assert len(metadata["model_content_sha256"]) == 64
    assert metadata["threshold_selection_split"] == "validation"
    assert 0.0 < metadata["decision_threshold"] < 1.0
    assert set(seen_train) == set(train.messages)
    assert set(seen_validation) == set(validation.messages)
    assert not set(test.messages) & (set(seen_train) | set(seen_validation))
    provenance = (output / "smsd-provenance.json").read_text(encoding="utf-8")
    assert "Synthetic fixture" not in provenance


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda split: setattr(split, "method", "random"), "group-aware split"),
        (lambda split: setattr(split, "train_idx", split.train_idx[:-1]), "partition every dataset row"),
        (
            lambda split: setattr(split, "train_idx", [split.val_idx[0], *split.train_idx[:-1]]),
            "partition every dataset row",
        ),
        (
            lambda split: setattr(split, "test_idx", [split.train_idx[0], *split.test_idx[1:]]),
            "partition every dataset row",
        ),
    ],
)
def test_grouped_split_validation_refuses_bad_membership_or_group_overlap(mutate, message):
    dataset = _dataset("public")
    *_, split = prepare_transformer_splits(dataset, seed=5)
    mutate(split)

    with pytest.raises(TransformerTrainingError, match=message):
        validate_transformer_plan(dataset, split, allow_synthetic_demo=True)


@pytest.mark.parametrize(
    ("frame", "message"),
    [
        (pd.DataFrame(), "non-empty"),
        (pd.DataFrame({"message": ["fixture"], "label": ["ham"]}), "required provenance"),
        (
            pd.DataFrame(
                {
                    "message": ["fixture"],
                    "label": ["ham"],
                    "data_kind": ["unknown"],
                }
            ),
            "unknown provenance",
        ),
    ],
)
def test_training_data_refuses_empty_missing_or_unknown_provenance(frame, message):
    with pytest.raises(TransformerTrainingError, match=message):
        validate_transformer_training_data(Dataset(frame=frame), allow_synthetic_demo=True)


@pytest.mark.parametrize(
    ("kinds", "expected", "demo_quality"),
    [
        (["public"], "public", False),
        (["consented"], "consented", False),
        (["public", "consented"], "public_and_consented", False),
        (["public", "synthetic"], "mixed_demo", True),
        (["consented", "synthetic"], "mixed_demo", True),
    ],
)
def test_training_data_marks_provenance_combination(kinds, expected, demo_quality):
    frame = pd.DataFrame(
        {
            "message": [f"fixture {index}" for index in range(len(kinds))],
            "label": ["ham", "spam"][: len(kinds)],
            "data_kind": kinds,
        }
    )
    assert validate_transformer_training_data(Dataset(frame=frame), allow_synthetic_demo=False) == {
        "evidence_class": expected,
        "demo_quality": demo_quality,
    }


def test_message_dataset_maps_ham_and_other_labels_to_binary_values():
    from src.transformer_training import _MessageDataset

    dataset = _MessageDataset(["hello", "prize"], ["ham", "spam"])

    assert len(dataset) == 2
    assert dataset[0] == {"text": "hello", "labels": 0}
    assert dataset[1] == {"text": "prize", "labels": 1}


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"epochs": 0}, "epochs"),
        ({"epochs": float("inf")}, "epochs"),
        ({"max_length": 7}, "max_length"),
        ({"train_batch_size": 0}, "batch sizes"),
        ({"eval_batch_size": 0}, "batch sizes"),
        ({"target_precision": -0.1}, "target_precision"),
        ({"min_recall": 1.1}, "min_recall"),
    ],
)
def test_finetune_refuses_invalid_training_parameters_before_import(monkeypatch, tmp_path, kwargs, message):
    from src import transformer_training

    dataset = _dataset("synthetic")
    *_, split = prepare_transformer_splits(dataset, seed=5)
    base = tmp_path / "base"
    base.mkdir()
    monkeypatch.setattr(
        transformer_training.importlib,
        "import_module",
        lambda name: pytest.fail("optional dependencies must not load for invalid parameters"),
    )

    with pytest.raises(TransformerTrainingError, match=message):
        fine_tune_transformer(
            dataset,
            split,
            base_model_path=base,
            output_dir=tmp_path / "output",
            allow_synthetic_demo=True,
            **kwargs,
        )


def test_finetune_refuses_missing_base_and_nonempty_output(tmp_path):

    dataset = _dataset("synthetic")
    *_, split = prepare_transformer_splits(dataset, seed=5)
    output = tmp_path / "output"

    with pytest.raises(TransformerTrainingError, match="base-model"):
        fine_tune_transformer(
            dataset,
            split,
            base_model_path=tmp_path / "missing",
            output_dir=output,
            allow_synthetic_demo=True,
        )

    base = tmp_path / "base"
    base.mkdir()
    output.mkdir()
    (output / "existing.txt").write_text("preserve", encoding="utf-8")
    with pytest.raises(TransformerTrainingError, match="not empty"):
        fine_tune_transformer(
            dataset,
            split,
            base_model_path=base,
            output_dir=output,
            allow_synthetic_demo=True,
        )
    assert (output / "existing.txt").read_text(encoding="utf-8") == "preserve"


def test_finetune_missing_optional_dependency_and_output_are_explicit(monkeypatch, tmp_path):
    from src import transformer_training

    dataset = _dataset("synthetic")
    *_, split = prepare_transformer_splits(dataset, seed=5)
    base = tmp_path / "base"
    base.mkdir()

    def missing(name):
        raise ImportError(name)

    monkeypatch.setattr(transformer_training.importlib, "import_module", missing)
    output = tmp_path / "new-parent" / "output"

    with pytest.raises(TransformerTrainingError, match="optional 'transform' extra"):
        fine_tune_transformer(
            dataset,
            split,
            base_model_path=base,
            output_dir=output,
            allow_synthetic_demo=True,
        )
    assert not output.exists()


def test_finetune_refuses_non_xlm_roberta_checkpoint(monkeypatch, tmp_path):
    from src import transformer_training

    dataset = _dataset("synthetic")
    *_, split = prepare_transformer_splits(dataset, seed=5)
    base = tmp_path / "base"
    base.mkdir()
    (base / "config.json").write_text("{}", encoding="utf-8")

    class FakeTokenizer:
        @classmethod
        def from_pretrained(cls, *args, **kwargs):
            return cls()

    class WrongModel:
        config = SimpleNamespace(model_type="bert")

        @classmethod
        def from_pretrained(cls, *args, **kwargs):
            return cls()

    fake_transformers = SimpleNamespace(
        AutoTokenizer=FakeTokenizer,
        AutoModelForSequenceClassification=WrongModel,
    )
    monkeypatch.setattr(
        transformer_training.importlib,
        "import_module",
        lambda name: SimpleNamespace(__version__="fixture") if name == "torch" else fake_transformers,
    )

    with pytest.raises(TransformerTrainingError, match="XLM-RoBERTa"):
        fine_tune_transformer(
            dataset,
            split,
            base_model_path=base,
            output_dir=tmp_path / "output",
            allow_synthetic_demo=True,
        )
    assert not (tmp_path / "output").exists()
    assert not list(tmp_path.glob(".smsd-transformer-*"))


def test_finetune_wraps_dependency_failure_without_leaking_local_details(monkeypatch, tmp_path):
    from src import transformer_training

    dataset = _dataset("synthetic")
    *_, split = prepare_transformer_splits(dataset, seed=5)
    base = tmp_path / "base"
    base.mkdir()
    (base / "config.json").write_text("{}", encoding="utf-8")

    class FailingTokenizer:
        @classmethod
        def from_pretrained(cls, *args, **kwargs):
            raise OSError("private local checkpoint detail")

    monkeypatch.setattr(
        transformer_training.importlib,
        "import_module",
        lambda name: SimpleNamespace(
            __version__="fixture",
            AutoTokenizer=FailingTokenizer,
            AutoModelForSequenceClassification=SimpleNamespace(),
        ),
    )

    with pytest.raises(TransformerTrainingError) as error:
        fine_tune_transformer(
            dataset,
            split,
            base_model_path=base,
            output_dir=tmp_path / "output",
            allow_synthetic_demo=True,
        )

    assert "OSError" in str(error.value)
    assert "private local checkpoint detail" not in str(error.value)
    assert not (tmp_path / "output").exists()
    assert not list(tmp_path.glob(".smsd-transformer-*"))


def test_overlapping_groups_are_rejected_even_when_indices_partition_rows():
    from src.dataset_splits import Split

    dataset = Dataset(
        frame=pd.DataFrame(
            {
                "message": [f"fixture {index}" for index in range(6)],
                "label": ["ham", "ham", "spam", "spam", "ham", "spam"],
                "group": ["a", "a", "b", "b", "c", "d"],
                "data_kind": ["public"] * 6,
            }
        )
    )
    split = Split(
        train_idx=[0, 2],
        val_idx=[1, 3],
        test_idx=[4, 5],
        method="stratified_group_kfold",
        seed=7,
        requested_val_size=1 / 3,
        requested_test_size=1 / 3,
    )

    with pytest.raises(TransformerTrainingError, match="groups must not cross"):
        validate_transformer_plan(dataset, split, allow_synthetic_demo=False)


def test_train_and_validation_must_each_contain_both_classes(monkeypatch, tmp_path):
    from src import transformer_training
    from src.dataset_splits import Split

    dataset = Dataset(
        frame=pd.DataFrame(
            {
                "message": [f"fixture {index}" for index in range(6)],
                "label": ["ham", "ham", "spam", "spam", "ham", "spam"],
                "group": ["a", "b", "c", "d", "e", "f"],
                "data_kind": ["public"] * 6,
            }
        )
    )
    split = Split(
        train_idx=[0, 1],
        val_idx=[2, 3],
        test_idx=[4, 5],
        method="stratified_group_kfold",
        seed=7,
        requested_val_size=1 / 3,
        requested_test_size=1 / 3,
    )
    base = tmp_path / "base"
    base.mkdir()
    monkeypatch.setattr(
        transformer_training.importlib,
        "import_module",
        lambda name: SimpleNamespace(__version__="fixture"),
    )

    with pytest.raises(TransformerTrainingError, match="each contain ham and spam"):
        fine_tune_transformer(
            dataset,
            split,
            base_model_path=base,
            output_dir=tmp_path / "output",
            allow_synthetic_demo=False,
        )


def test_tuple_predictions(monkeypatch, tmp_path):
    from src import transformer_training
    from src.transformer_training import fine_tune_transformer, prepare_transformer_splits

    dataset = _dataset("synthetic")
    train, validation, test, split = prepare_transformer_splits(dataset, seed=9)

    class FakeTokenizer:
        @classmethod
        def from_pretrained(cls, _path, **kwargs):
            return cls()

        def __call__(self, messages, **_kwargs):
            return {}

        def save_pretrained(self, destination):
            (destination / "tokenizer.json").write_text("{}")

    class FakeModel:
        config = SimpleNamespace(model_type="xlm-roberta")

        @classmethod
        def from_pretrained(cls, _path, **kwargs):
            return cls()

        def save_pretrained(self, destination, *, safe_serialization):
            (destination / "model.safetensors").write_text("x")

    class FakeTrainer:
        def __init__(self, *, model, args, train_dataset, eval_dataset, data_collator, processing_class):
            self.model = model

        def train(self):
            pass

        def predict(self, dataset):
            return SimpleNamespace(predictions=([[0.9, 0.1] for _ in dataset],))

    class FakeProbabilities:
        def __init__(self, logits):
            self.logits = logits

        def __getitem__(self, index):
            return SimpleNamespace(tolist=lambda: [0.8 for _ in self.logits])

    fake_torch = SimpleNamespace(
        __version__="test",
        long="long",
        tensor=lambda values, dtype: values,
        as_tensor=lambda values: values,
        softmax=lambda logits, dim: FakeProbabilities(logits),
    )
    fake_transformers = SimpleNamespace(
        AutoTokenizer=FakeTokenizer,
        AutoModelForSequenceClassification=FakeModel,
        TrainingArguments=lambda **kwargs: SimpleNamespace(**kwargs),
        Trainer=FakeTrainer,
    )
    monkeypatch.setattr(
        transformer_training.importlib,
        "import_module",
        lambda name: {"torch": fake_torch, "transformers": fake_transformers}[name],
    )
    base = tmp_path / "base"
    base.mkdir()
    (base / "config.json").write_text("{}")
    output = tmp_path / "output"
    fine_tune_transformer(dataset, split, base_model_path=base, output_dir=output, allow_synthetic_demo=True)
    assert output.exists()


def test_training_replaces_an_existing_empty_output_directory(monkeypatch, tmp_path):
    from src import transformer_training
    from src.transformer_training import fine_tune_transformer, prepare_transformer_splits

    dataset = _dataset("synthetic")
    *_, split = prepare_transformer_splits(dataset, seed=9)

    class FakeTokenizer:
        @classmethod
        def from_pretrained(cls, *args, **kwargs):
            return cls()

        def __call__(self, messages, **_kwargs):
            return {}

        def save_pretrained(self, destination):
            (destination / "tokenizer.json").write_text("{}", encoding="utf-8")

    class FakeModel:
        config = SimpleNamespace(model_type="xlm-roberta")

        @classmethod
        def from_pretrained(cls, *args, **kwargs):
            return cls()

        def save_pretrained(self, destination, *, safe_serialization):
            (destination / "model.safetensors").write_text("fixture", encoding="utf-8")

    class FakeTrainer:
        def __init__(self, *, model, **kwargs):
            self.model = model

        def train(self):
            return None

        def predict(self, dataset):
            return SimpleNamespace(predictions=[[0.9, 0.1] if label == 0 else [0.1, 0.9] for label in dataset.labels])

    class FakeProbabilities:
        def __init__(self, logits):
            self.logits = logits

        def __getitem__(self, index):
            return SimpleNamespace(tolist=lambda: [0.8 for _ in self.logits])

    fake_torch = SimpleNamespace(
        __version__="fixture",
        long="long",
        tensor=lambda values, dtype: values,
        as_tensor=lambda values: values,
        softmax=lambda logits, dim: FakeProbabilities(logits),
    )
    fake_transformers = SimpleNamespace(
        AutoTokenizer=FakeTokenizer,
        AutoModelForSequenceClassification=FakeModel,
        TrainingArguments=lambda **kwargs: SimpleNamespace(**kwargs),
        Trainer=FakeTrainer,
    )
    monkeypatch.setattr(
        transformer_training.importlib,
        "import_module",
        lambda name: {"torch": fake_torch, "transformers": fake_transformers}[name],
    )
    base = tmp_path / "base"
    base.mkdir()
    (base / "config.json").write_text("{}", encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir()

    fine_tune_transformer(
        dataset,
        split,
        base_model_path=base,
        output_dir=output,
        allow_synthetic_demo=True,
    )

    assert (output / "smsd-provenance.json").is_file()
