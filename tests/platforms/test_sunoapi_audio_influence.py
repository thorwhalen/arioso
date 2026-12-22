"""An Audio Influence of 0 is a choice and is sent (mocked HTTP, nothing billed)."""

from unittest.mock import MagicMock, patch

import pytest

from arioso.platforms.sunoapi.adapter import Adapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG


@pytest.mark.parametrize(
    "source",
    [{"audio_input": "https://x/a.mp3"}, {"continue_from": "clip-1", "model": "V6"}],
)
@pytest.mark.parametrize("given", [{}, {"audio_input_strength": 0}])
def test_zero_is_sent_and_unset_is_not(monkeypatch, source, given):
    monkeypatch.setattr(Adapter, "tasks", property(lambda self: MagicMock()))
    session = MagicMock()
    session.post.return_value.json.return_value = {"code": 200, "data": {"taskId": "t"}}
    with patch("arioso.platforms._base_adapter.make_session", return_value=session):
        Adapter(PLATFORM_CONFIG).generate("folk", **source, **given)
    sent = session.post.call_args.kwargs["json"]
    assert sent.get("audioWeight") == given.get("audio_input_strength")
