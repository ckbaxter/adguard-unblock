import pytest

import app as unblock

SAME_ORIGIN = {"Origin": "http://localhost"}


@pytest.mark.parametrize("value", ["a.example.com^\n@@||com^", "javascript:alert(1)", "192.0.2.1", "localhost"])
def test_rejects_unsafe_input(value):
    assert unblock.parse_shared(value) == (None, None)


def test_finds_url_inside_shared_text():
    assert unblock.parse_shared("", "Look: https://Shop.Example.com/a?b=1") == (
        "https://Shop.Example.com/a?b=1", "shop.example.com")


def test_share_shows_blocking_list(client):
    reply = client.post("/share", data={"text": "https://shop.example.com/"})
    assert reply.status_code == 200
    assert "Test list" in reply.text


def test_unblock_and_undo_keep_other_rules(client, adguard):
    before = list(adguard.rules)
    reply = client.post("/unblock", data={"url": "https://shop.example.com"}, headers=SAME_ORIGIN)
    assert "Freigegeben." in reply.text
    assert adguard.rules == before + ["@@||shop.example.com^"]
    client.post("/undo", data={"url": "https://shop.example.com", "rule": "@@||shop.example.com^"},
                headers=SAME_ORIGIN)
    assert adguard.rules == before


def test_foreign_origin_changes_nothing(client, adguard):
    before = list(adguard.rules)
    reply = client.post("/unblock", data={"url": "https://shop.example.com"},
                        headers={"Origin": "https://evil.example"})
    assert reply.status_code == 403
    assert adguard.rules == before


def test_block_via_redirect_is_read_from_query_log(client, adguard):
    adguard.log = [{
        "question": {"name": "www.example.org"}, "reason": "FilteredBlackList",
        "rules": [{"filter_list_id": 1, "text": "||top^"}],
        "original_answer": [{"type": "CNAME", "value": "host.example.top."}],
    }]
    reply = client.get("/?url=https://www.example.org/")
    assert "host.example.top" in reply.text


def test_query_log_failure_keeps_page_usable(client, adguard):
    adguard.log_fails = True
    reply = client.get("/?url=example.org")
    assert reply.status_code == 200
    assert "Trotzdem freigeben" in reply.text


def test_healthz_and_manifest(client):
    assert client.get("/healthz").json["status"] == "ok"
    assert client.get("/manifest.webmanifest").json["share_target"]["action"] == "/share"
