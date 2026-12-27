"""Tests for settings persistence and safe fallback on invalid TOML."""

from pathlib import Path

from ruvi.settings import RuviSettings, SettingsManager


def test_settings_round_trip(tmp_path: Path):
    cfg = tmp_path / "settings.toml"
    mgr = SettingsManager(config_path=cfg)
    mgr.settings.accent = "lavender"
    mgr.settings.volume = 0.55
    mgr.settings.reduced_motion = True
    mgr.save()

    mgr2 = SettingsManager(config_path=cfg)
    assert mgr2.settings.accent == "lavender"
    assert mgr2.settings.volume == 0.55
    assert mgr2.settings.reduced_motion is True


def test_corrupt_settings_falls_back_safely(tmp_path: Path):
    cfg = tmp_path / "settings.toml"
    cfg.write_text("this = [not valid toml", encoding="utf-8")
    mgr = SettingsManager(config_path=cfg)
    assert mgr.settings.accent == "lavender"
    assert 0.0 <= mgr.settings.volume <= 1.0


def test_out_of_range_values_are_clamped():
    s = RuviSettings.from_dict(
        {
            "appearance": {"accent": "neon-green", "animation_intensity": 99.0, "window_width": 50},
            "voice": {"volume": -4.0, "max_record_seconds": 999},
        }
    )
    assert s.accent == "lavender"
    assert s.animation_intensity == 1.0
    assert s.window_width == 360
    assert s.volume == 0.0
    assert s.max_record_seconds == 45
