import time

import pytest

from dash_downloader.signing import ExpiredTicket, InvalidTicket, TicketSigner

SECRET = "test-secret-key-that-is-at-least-32-bytes"


def test_ticket_round_trip_and_tamper_detection() -> None:
    signer = TicketSigner(SECRET)
    ticket = signer.sign({"provider": "local", "key": "report.csv"}, 60)

    assert signer.verify(ticket)["key"] == "report.csv"
    with pytest.raises(InvalidTicket):
        signer.verify(ticket[:-1] + ("A" if ticket[-1] != "A" else "B"))


def test_expired_ticket_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    signer = TicketSigner(SECRET)
    monkeypatch.setattr(time, "time", lambda: 10)
    ticket = signer.sign({"provider": "generator"}, 1)
    monkeypatch.setattr(time, "time", lambda: 11)

    with pytest.raises(ExpiredTicket):
        signer.verify(ticket)


def test_signer_rejects_short_secrets() -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        TicketSigner("too-short")
