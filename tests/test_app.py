from datetime import timedelta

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
    assert "<h1>Freigegeben</h1>" in reply.text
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


def test_new_exception_is_reported_once(client, monkeypatch):
    sent = []
    monkeypatch.setattr(unblock, "notify", sent.append)
    for _ in range(2):
        client.post("/unblock", data={"url": "https://shop.example.com"}, headers=SAME_ORIGIN)
    assert sent == ["shop.example.com freigegeben\nRegel: @@||shop.example.com^\nBlockiert durch: Test list"]


def test_broken_ntfy_is_only_logged(monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise unblock.requests.ConnectionError("http://secret@ntfy.invalid/topic")

    monkeypatch.setattr(unblock, "NTFY_URL", "http://ntfy.invalid/topic")
    monkeypatch.setattr(unblock.requests, "post", fail)
    unblock.send_ntfy("test")
    assert "ConnectionError" in caplog.text
    assert "secret" not in caplog.text


def remove(client, url, rule):
    return client.post("/remove", data={"url": url, "rule": rule}, headers=SAME_ORIGIN)


def test_existing_exception_can_be_deleted(client, adguard):
    before = list(adguard.rules)
    adguard.rules.append("@@||shop.example.com^")
    page = client.get("/?url=shop.example.com")
    assert "Ausnahme löschen" in page.text
    reply = remove(client, "https://shop.example.com", "@@||shop.example.com^")
    assert "Ausnahme entfernt." in reply.text
    assert adguard.rules == before


def test_parent_domain_exception_is_flagged(client, adguard):
    adguard.rules.append("@@||example.org^")
    page = client.get("/?url=www.example.org")
    assert "weitere Adressen" in page.text


def test_remove_only_deletes_the_matching_exception(client, adguard):
    adguard.rules += ["@@||shop.example.com^", "@@||elsewhere.example.net^"]
    before = list(adguard.rules)
    for rule in ("||other.example.net^", "@@||elsewhere.example.net^", "! comment"):
        assert remove(client, "https://shop.example.com", rule).status_code == 200
    assert adguard.rules == before


def test_exception_from_allowlist_subscription_has_no_delete_button(client, adguard, monkeypatch):
    monkeypatch.setattr(adguard, "_check", lambda name, client=None: {
        "reason": "NotFilteredWhiteList", "rules": [{"filter_list_id": 7, "text": "@@||listed.example.org^"}]})
    page = client.get("/?url=listed.example.org")
    assert "Steht bereits auf der Ausnahmeliste." in page.text
    assert "Ausnahme löschen" not in page.text



DEVICE = {"REMOTE_ADDR": "192.0.2.20"}
SHOP = "https://shop.example.com"


def unblock_shop(client, **choice):
    return client.post("/unblock", data={"url": SHOP, **choice}, headers=SAME_ORIGIN, environ_base=DEVICE)


def later(monkeypatch, **delta):
    now = unblock.utcnow() + timedelta(**delta)
    monkeypatch.setattr(unblock, "utcnow", lambda: now)


def test_form_offers_scope_and_duration(client):
    page = client.get("/?url=shop.example.com", environ_base=DEVICE).text
    assert "Nur dieses" in page and "192.0.2.20" in page and 'name="minutes"' in page


def test_no_device_choice_without_usable_address(client):
    assert "Nur dieses" not in client.get("/?url=shop.example.com").text  # loopback
    reply = client.post("/unblock", data={"url": SHOP, "scope": "device"}, headers=SAME_ORIGIN)
    assert reply.status_code == 400


@pytest.mark.parametrize("choice", [{"scope": "x"}, {"duration": "7d"}])
def test_unknown_choice_is_rejected(client, adguard, choice):
    before = list(adguard.rules)
    assert unblock_shop(client, **choice).status_code == 400
    assert adguard.rules == before


def test_device_rule_applies_to_this_device_only(client, adguard):
    reply = unblock_shop(client, scope="device")
    rule = "@@||shop.example.com^$client=192.0.2.20"
    assert adguard.rules[-1] == rule
    assert "<h1>Freigegeben</h1>" in reply.text
    other = client.get("/?url=shop.example.com", environ_base={"REMOTE_ADDR": "192.0.2.21"})
    assert "Blockiert" in other.text
    client.post("/undo", data={"url": SHOP, "rule": rule}, headers=SAME_ORIGIN, environ_base=DEVICE)
    assert rule not in adguard.rules


def test_device_rule_stays_preselected(client):
    unblock_shop(client, scope="device")
    page = client.get("/?url=shop.example.com", environ_base=DEVICE).text
    assert 'value="device" checked' in page


def test_important_block_gets_important_device_rule(client, adguard):
    adguard.blocked["shop.example.com"] = "||shop.example.com^$important"
    unblock_shop(client, scope="device")
    assert adguard.rules[-1] == "@@||shop.example.com^$important,client=192.0.2.20"


def test_temporary_rule_expires(client, adguard, monkeypatch):
    before = list(adguard.rules)
    reply = unblock_shop(client, duration="1h")
    assert "1 Stunde" in reply.text
    assert adguard.rules[-1] == "@@||shop.example.com^"
    assert adguard.rules[-2].startswith("! adguard-unblock bis ")
    assert unblock.expire_rules() == []
    later(monkeypatch, minutes=61)
    assert unblock.expire_rules() == ["@@||shop.example.com^"]
    assert adguard.rules == before


def test_expiry_leaves_moved_rules_alone(adguard, monkeypatch):
    line = unblock.timer_line(unblock.utcnow(), unblock.utcnow(), "@@||shop.example.com^")
    adguard.rules += [line, "||between.example.net^", "@@||shop.example.com^"]
    later(monkeypatch, seconds=1)
    assert unblock.expire_rules() == []
    assert line not in adguard.rules
    assert "@@||shop.example.com^" in adguard.rules


def test_permanent_rule_never_becomes_temporary(client, adguard):
    adguard.rules.append("@@||shop.example.com^")
    before = list(adguard.rules)
    reply = unblock_shop(client, duration="1h")
    assert "bestand schon dauerhaft" in reply.text
    assert adguard.rules == before


@pytest.mark.parametrize("choice, rule, timers", [
    ({"duration": "24h"}, "@@||shop.example.com^", 1),
    ({}, "@@||shop.example.com^", 0),
    ({"scope": "device", "duration": "1h"}, "@@||shop.example.com^$client=192.0.2.20", 1),
])
def test_temporary_rule_is_replaced_by_new_choice(client, adguard, choice, rule, timers):
    before = list(adguard.rules)
    unblock_shop(client, duration="1h")
    assert "Freigabe ändern" in client.get("/?url=shop.example.com", environ_base=DEVICE).text
    reply = unblock_shop(client, **choice)
    assert "Rückgängig" not in reply.text
    added = adguard.rules[len(before):]
    assert added[-1] == rule
    assert len(added) == 1 + timers


def test_deleting_exception_removes_timer(client, adguard):
    before = list(adguard.rules)
    unblock_shop(client, duration="24h")
    page = client.get("/?url=shop.example.com")
    assert "Noch 24 Std." in page.text
    remove(client, SHOP, "@@||shop.example.com^")
    assert adguard.rules == before


def test_report_names_device_and_duration(client, monkeypatch):
    sent = []
    monkeypatch.setattr(unblock, "notify", sent.append)
    unblock_shop(client, scope="device", duration="1h")
    assert "Nur für: 192.0.2.20" in sent[0] and "Dauer: 1 Stunde" in sent[0]


def test_custom_minutes(client, adguard, monkeypatch):
    before = list(adguard.rules)
    reply = unblock_shop(client, duration="custom", minutes="90")
    assert "90 Minuten" in reply.text
    assert "Noch 1 Std. 30 Min." in client.get("/?url=shop.example.com").text
    later(monkeypatch, minutes=89)
    assert unblock.expire_rules() == []
    later(monkeypatch, minutes=2)
    assert unblock.expire_rules() == ["@@||shop.example.com^"]
    assert adguard.rules == before


@pytest.mark.parametrize("minutes", ["", "0", "-5", "1.5", "abc", "10081", "999999999999"])
def test_invalid_minutes_change_nothing(client, adguard, minutes):
    before = list(adguard.rules)
    assert unblock_shop(client, duration="custom", minutes=minutes).status_code == 400
    assert adguard.rules == before


def test_device_ip_is_shown_after_unblocking_and_later(client):
    done = unblock_shop(client, scope="device", duration="1h").text
    later_page = client.get("/?url=shop.example.com", environ_base=DEVICE).text
    for page in (done, later_page):
        assert "<dd>Nur dieses Gerät</dd>" in page and "<dd>192.0.2.20</dd>" in page


def test_progress_and_timer_without_start(client, adguard, monkeypatch):
    unblock_shop(client, duration="custom", minutes="40")
    later(monkeypatch, minutes=10)
    assert 'style="width:75%"' in client.get("/?url=shop.example.com").text
    adguard.rules[-2] = adguard.rules[-2].split(" seit ")[0] + ": @@||shop.example.com^"
    page = client.get("/?url=shop.example.com").text
    assert "Noch 30 Min." in page and 'class="bar"' not in page


def test_font_is_served_locally(client):
    assert client.get("/static/geist.woff2").status_code == 200
    assert "fonts.googleapis.com" not in client.get("/").text


def test_version_links_to_changelog(client):
    page = client.get("/").text
    assert 'blob/main/CHANGELOG.md" target="_blank" rel="noopener noreferrer">Version ' in page


@pytest.mark.parametrize("addr", ["fe80::1%x$important", "fe80::1%eth0", "fe80::1%a|b"])
def test_ipv6_zone_never_reaches_a_rule(client, adguard, addr):
    before = list(adguard.rules)
    page = client.get("/?url=shop.example.com", environ_base={"REMOTE_ADDR": addr}).text
    assert "Nur dieses" not in page
    reply = client.post("/unblock", data={"url": SHOP, "scope": "device"}, headers=SAME_ORIGIN,
                        environ_base={"REMOTE_ADDR": addr})
    assert reply.status_code == 400
    assert adguard.rules == before


def test_plain_ipv6_device_rule(client, adguard):
    reply = client.post("/unblock", data={"url": SHOP, "scope": "device"}, headers=SAME_ORIGIN,
                        environ_base={"REMOTE_ADDR": "2001:db8::20"})
    assert reply.status_code == 200
    assert adguard.rules[-1] == "@@||shop.example.com^$client=2001:db8::20"


@pytest.fixture
def allowed_hosts(monkeypatch):
    monkeypatch.setattr(unblock, "ALLOWED_HOSTS", {"unblock.example.org"})


def test_dns_rebinding_is_rejected(client, adguard, allowed_hosts):
    before = list(adguard.rules)
    evil = {"Host": "evil.example:5443", "Origin": "http://evil.example:5443"}
    assert client.post("/unblock", data={"url": SHOP}, headers=evil).status_code == 400
    assert client.get("/?url=shop.example.com", headers={"Host": "evil.example"}).status_code == 400
    assert adguard.rules == before


def test_allowed_host_works_with_port_and_case(client, adguard, allowed_hosts):
    headers = {"Host": "Unblock.Example.org:443", "Origin": "https://Unblock.Example.org:443"}
    reply = client.post("/unblock", data={"url": SHOP}, headers=headers)
    assert reply.status_code == 200
    assert adguard.rules[-1] == "@@||shop.example.com^"


def test_healthcheck_ignores_allowed_hosts(client, allowed_hosts):
    assert client.get("/healthz", headers={"Host": "localhost:5000"}).status_code == 200


def test_page_has_security_headers_and_no_inline_script(client):
    reply = client.get("/?url=shop.example.com")
    assert "script-src 'self'" in reply.headers["Content-Security-Policy"]
    assert reply.headers["X-Content-Type-Options"] == "nosniff"
    assert "<script>" not in reply.text and "/static/app.js" in reply.text
    assert client.get("/static/app.js").status_code == 200


def test_adguard_error_hides_details(monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise unblock.requests.ConnectionError("https://adguard.internal.example/control/x")

    monkeypatch.setattr(unblock.requests, "request", fail)  # real api(), broken network
    reply = unblock.app.test_client().get("/?url=shop.example.com")
    assert reply.status_code == 502
    assert "nicht erreichbar" in reply.text
    assert "adguard.internal" not in reply.text
    assert "adguard.internal" in caplog.text
