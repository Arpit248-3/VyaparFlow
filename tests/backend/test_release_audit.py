from pathlib import Path

from scripts.release_audit import is_local_data_or_recording


def test_release_scan_allows_onboarding_webp_and_blocks_disguised_recordings():
    photo = Path(__file__).resolve().parents[2] / "src" / "bakery.webp"
    content = photo.read_bytes()

    assert not is_local_data_or_recording(photo, content)
    assert is_local_data_or_recording(photo, content + b"unexpected trailing data")
    assert is_local_data_or_recording(photo, b"RIFF\x08\x00\x00\x00WAVEfmt ")
