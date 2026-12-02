"""Feature-schema and pipeline consistency tests."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.naive_bayes import MultinomialNB

from src.features import (
    FEATURE_COLUMNS,
    FEATURE_VERSION,
    make_feature_transformer,
    make_model,
    messages_to_frame,
    pipeline_feature_signature,
)

MESSAGES = [
    "Claim ₱1,000,000 now! Call 09171234567",
    "BDO: account locked, verify bit.ly/fake",
    "Thanks, see you at lunch tomorrow",
    "Your OTP is 123456. Do not share.",
]


def test_messages_to_frame_schema():
    frame = messages_to_frame(MESSAGES)
    assert list(frame.columns) == ["cleaned_text", *FEATURE_COLUMNS]
    assert len(frame) == len(MESSAGES)
    assert frame["has_url"].tolist() == [0.0, 1.0, 0.0, 0.0]
    assert frame["has_phone"].tolist() == [1.0, 0.0, 0.0, 0.0]
    assert frame["has_money"].tolist() == [1.0, 0.0, 0.0, 0.0]


def test_feature_frame_is_deterministic():
    first = messages_to_frame(MESSAGES)
    second = messages_to_frame(MESSAGES)
    assert first.equals(second)


def test_empty_messages_frame_has_stable_columns():
    frame = messages_to_frame([])
    assert list(frame.columns) == ["cleaned_text", *FEATURE_COLUMNS]
    assert len(frame) == 0


def test_transformer_output_is_non_negative_for_nb():
    frame = messages_to_frame(MESSAGES)
    transformer = make_feature_transformer()
    transformed = transformer.fit_transform(frame)
    assert transformed.shape[0] == len(MESSAGES)
    assert transformed.shape[1] > len(FEATURE_COLUMNS)
    assert np.all(transformed >= 0), "MultinomialNB requires non-negative features"


def test_transformer_uses_float32_to_reduce_sparse_feature_memory():
    transformed = make_feature_transformer().fit_transform(messages_to_frame(MESSAGES))
    assert transformed.dtype == np.float32


def test_make_model_end_to_end_and_signature():
    labels = ["spam", "spam", "ham", "ham"]
    model = make_model(MultinomialNB())
    model.fit(messages_to_frame(MESSAGES), labels)
    assert set(model.predict(messages_to_frame(MESSAGES))) <= {"ham", "spam"}
    assert set(model.classes_) == {"ham", "spam"}
    signature = pipeline_feature_signature(model)
    assert signature["text_column"] == "cleaned_text"
    assert signature["numeric_columns"] == FEATURE_COLUMNS
    assert signature["feature_version"] == FEATURE_VERSION


@pytest.mark.parametrize("mode", ["word", "char", "combined"])
def test_model_supports_selected_text_feature_mode(mode):
    labels = ["spam", "spam", "ham", "ham"]
    model = make_model(MultinomialNB(), text_features=mode)
    model.fit(messages_to_frame(MESSAGES), labels)
    predictions = model.predict(messages_to_frame(["P5O,OOO B D O 🤑", "See you at lunch"]))
    assert len(predictions) == 2
    assert set(predictions) <= {"ham", "spam"}


def test_unseen_tokens_are_ignored_at_inference():
    labels = ["spam", "spam", "ham", "ham"]
    model = make_model(MultinomialNB())
    model.fit(messages_to_frame(MESSAGES), labels)
    prediction = model.predict(messages_to_frame(["completely unseen words zzz"]))
    assert prediction[0] in {"ham", "spam"}


def test_unknown_text_feature_mode_is_rejected_with_supported_choices():
    with pytest.raises(ValueError, match="text feature mode must be one of"):
        make_feature_transformer("word-and-char")


def test_pipeline_signature_requires_named_steps():
    with pytest.raises(ValueError, match="pipeline has no named steps"):
        pipeline_feature_signature(object())


def test_pipeline_signature_requires_a_features_step():
    from sklearn.pipeline import Pipeline

    with pytest.raises(ValueError, match="missing the 'features' step"):
        pipeline_feature_signature(Pipeline([("classifier", MultinomialNB())]))


def test_pipeline_signature_marks_unknown_text_transformer_without_exposing_it():
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer

    transformer = ColumnTransformer(
        [
            ("text", FunctionTransformer(), "cleaned_text"),
            ("numeric", "passthrough", FEATURE_COLUMNS),
        ]
    )
    pipeline = Pipeline([("features", transformer), ("classifier", MultinomialNB())])

    signature = pipeline_feature_signature(pipeline)

    assert signature["text_mode"] == "unknown"
    assert signature["vectorizer_params"] is None


def test_pipeline_signature_reads_the_unfitted_combined_vectorizer_union():
    signature = pipeline_feature_signature(make_model(MultinomialNB(), text_features="combined"))
    assert signature["text_mode"] == "combined"
    assert signature["vectorizer_params"] is None


def test_pipeline_signature_unwraps_group_calibrated_feature_pipeline():
    from src.model_selection import calibrated_model

    pipeline = calibrated_model(
        MultinomialNB(),
        text_features="word",
        seed=7,
        labels=["ham", "spam"] * 3,
        groups=list("abcdef"),
    )

    signature = pipeline_feature_signature(pipeline)

    assert signature["text_column"] == "cleaned_text"
    assert signature["text_mode"] == "word"


@pytest.mark.parametrize("mode", ["word", "char", "combined"])
def test_text_feature_modes_handle_adversarial_unicode_messages(mode):
    examples = [
        "Nag-claim ng P5O,OOO!!! 🤑",
        "B D O verify at bіt.ly/x agad",  # Cyrillic i lookalike
        "J&TT Expres: parcel??! 🎁🎁",
        "ＢＰＩ OTP: huwag i-share код",
        "https://bit.ly/example",
    ]
    frame = messages_to_frame(examples)
    transformed = make_feature_transformer(mode).fit_transform(frame)
    assert transformed.shape[0] == len(examples)
    assert transformed.shape[1] > len(FEATURE_COLUMNS)
    values = transformed.data if hasattr(transformed, "tocsr") else transformed
    assert np.isfinite(values).all()
