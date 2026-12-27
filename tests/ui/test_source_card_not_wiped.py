from source_card_identity import preserve_ambiguous_preview

def test_ambiguous_card_keeps_source_facts_but_not_target_authority():
    original = {"name": "Video Rip Studio", "version": "0.3.1", "technology": "Python + PySide6",
                "icon": "assets/app.ico", "app_id": "example.video", "_commit": "abcdef"}
    result = preserve_ambiguous_preview(original)
    for key in ("name", "version", "technology", "icon", "app_id", "_commit"):
        assert result[key] == original[key]
    assert result["_component_ambiguous"] is True
    assert result["_build_target_authorized"] is False
    assert original.get("_component_ambiguous") is None

def test_empty_fields_remain_unknown():
    result = preserve_ambiguous_preview({"name": "", "version": "", "technology": ""})
    assert result["name"] == result["version"] == result["technology"] == ""
