"""HandBrakeCLI option allowlist and version gating."""

import pytest

from handbrake_mcp.services.cli_options import (
    ALLOWED_OPTIONS,
    DENIED,
    RENAMED,
    SINCE_1_12,
    option_error,
    parse_version,
    supports_no_stdin,
)
from handbrake_mcp.services.handbrake import HandBrakeService


def test_parse_version():
    assert parse_version("1.12.0") == (1, 12, 0)
    assert parse_version("1.11.2") == (1, 11, 2)
    assert parse_version("unknown") == ()
    assert parse_version(None) == ()


def test_sets_are_consistent():
    assert SINCE_1_12 <= ALLOWED_OPTIONS
    assert not (ALLOWED_OPTIONS & set(DENIED))
    assert not (ALLOWED_OPTIONS & set(RENAMED))


@pytest.mark.parametrize("name", ["encoder", "quality", "nlmeans", "mixdown", "multi-pass", "maxWidth"])
def test_common_options_allowed(name):
    assert option_error(name, "1.11.2") is None


def test_new_filters_need_1_12():
    assert option_error("deband", "1.12.0") is None
    assert option_error("loudnorm", "1.12.1") is None
    err = option_error("deband", "1.11.2")
    assert err is not None and "1.12" in err
    # unknown version: do not block, the CLI is the final judge
    assert option_error("bm3d", "unknown") is None


@pytest.mark.parametrize("name", ["use-nvenc", "use-qsv", "acodec", "scodec", "two-pass"])
def test_fake_options_rejected_with_hint(name):
    err = option_error(name, "1.12.0")
    assert err is not None and "not a HandBrakeCLI option" in err


@pytest.mark.parametrize("name", ["input", "output", "preset", "preset-import-file", "queue-import-file"])
def test_denied_options(name):
    err = option_error(name, "1.12.0")
    assert err is not None and "not allowed" in err


def test_no_stdin_gate():
    assert supports_no_stdin("1.12.0")
    assert not supports_no_stdin("1.11.2")
    assert not supports_no_stdin("unknown")


def test_sanitize_raises_listing_every_problem():
    svc = HandBrakeService.__new__(HandBrakeService)
    svc._max_option_value_length = 1000
    with pytest.raises(ValueError) as exc:
        svc._sanitize_options({"use-nvenc": True, "deband": "medium", "quality": 22}, "1.11.2")
    msg = str(exc.value)
    assert "use-nvenc" in msg and "deband" in msg and "quality" not in msg


def test_sanitize_accepts_valid_and_strips_dashes():
    svc = HandBrakeService.__new__(HandBrakeService)
    svc._max_option_value_length = 1000
    out = svc._sanitize_options({"--encoder": "nvenc_av1", "quality": 30, "deband": "medium"}, "1.12.0")
    assert out == {"encoder": "nvenc_av1", "quality": 30, "deband": "medium"}
