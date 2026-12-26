from app.config import Settings
from app.services.asr.base import language_for


def test_mixed_detection_requires_opt_in_for_uploads():
    assert Settings.model_fields["asr_mixed_detection"].default is False
    assert language_for("mixed") == "id"  # live
    assert language_for("mixed", detect_mixed=False) == "id"
    assert language_for("mixed", detect_mixed=True) == "mixed"


def test_mixed_detection_preserves_other_language_choices():
    for mode, expected in (("auto", None), ("id", "id"), ("en", "en")):
        assert language_for(mode, detect_mixed=True) == expected
