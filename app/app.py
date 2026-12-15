"""Share a blocked URL to this app and allow its domain in AdGuard Home."""
import ipaddress
import math
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import requests
from flask import Flask, abort, render_template, request, send_from_directory

ADGUARD_URL = os.environ["ADGUARD_URL"].rstrip("/")
AUTH = (os.environ["ADGUARD_USER"], os.environ["ADGUARD_PASSWORD"])
TIMEOUT = 10
# Optional: full topic URL, e.g. http://ntfy.example.org/adguard
NTFY_URL = os.environ.get("NTFY_URL", "").strip()
NTFY_TOKEN = os.environ.get("NTFY_TOKEN", "").strip()

VERSION = os.environ.get("ADGUARD_UNBLOCK_VERSION", "dev")
# Host names the app answers to, e.g. "unblock.example.org". Protects against DNS
# rebinding: a foreign site must not reach the app under its own name.
ALLOWED_HOSTS = {h.strip().lower().rstrip(".") for h in os.environ.get("ALLOWED_HOSTS", "").split(",")
                 if h.strip()}
# Address of the reverse proxy whose X-Forwarded-For is trusted ("*": any peer).
TRUSTED_PROXY = os.environ.get("TRUSTED_PROXY", "").strip() or "*"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
rules_lock = threading.Lock()

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
LABEL_RE = re.compile(r"^(?!-)[a-z0-9_-]{1,63}(?<!-)$")
CLIENT_RE = re.compile(r"[$,]client=([0-9a-f.:]+)$")
IP_RE = re.compile(r"[0-9a-f.:]+")
# Comment line directly above a temporary rule. It lives in AdGuard Home, so the
# container needs no storage and expiry survives restarts.
STAMP = r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)"
# "seit" (start) is only used for the progress bar and may be missing.
TIMER_RE = re.compile(rf"^! adguard-unblock bis {STAMP}(?: seit {STAMP})?: (@@\S+)$")
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
# Form value -> (lifetime, label)
DURATIONS = {"": (None, None), "1h": (timedelta(hours=1), "1 Stunde"),
             "24h": (timedelta(hours=24), "24 Stunden")}
MAX_MINUTES = 7 * 24 * 60  # longest custom duration
EXPIRY_INTERVAL = 30


class AdGuardError(Exception):
    """str(exc) is shown on the page, "detail" only goes to the log."""

    def __init__(self, message, detail=None):
        super().__init__(message)
        self.detail = detail

    def log_text(self):
        return f"{self} ({self.detail})" if self.detail else str(self)


def api(method, path, **kwargs):
    try:
        resp = requests.request(method, f"{ADGUARD_URL}/control/{path}",
                                auth=AUTH, timeout=TIMEOUT, **kwargs)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise AdGuardError("AdGuard Home ist nicht erreichbar oder der Login stimmt nicht.",
                           detail=f"{method} {path}: {type(exc).__name__}: {exc}") from exc
    return resp


def normalize_domain(host):
    """Return a safe ASCII domain or None (prevents rule injection)."""
    host = (host or "").strip().rstrip(".").lower()
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    try:
        ipaddress.ip_address(host)
        return None
    except ValueError:
        pass
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or not all(LABEL_RE.match(x) for x in labels):
        return None
    return host


def parse_shared(*values):
    """Android often puts the URL into 'text' instead of 'url'."""
    values = [v.strip() for v in values if v and v.strip()]
    for value in values:
        match = URL_RE.search(value)
        if match:
            url = match.group(0)
            try:
                domain = normalize_domain(urlsplit(url).hostname)
            except ValueError:
                continue
            if domain:
                return url, domain
    for value in values:
        domain = normalize_domain(value)
        if domain:
            return f"https://{domain}", domain
    return None, None


def logged_block(domain):
    """Latest blocked query log entry. check_host misses blocks via CNAME."""
    # No "search" parameter: searching a large log can exceed the timeout.
    # The block just happened, so the newest entries are enough.
    data = api("GET", "querylog", params={"limit": 1000}).json()
    names = {domain, f"www.{domain}"}
    for entry in data.get("data") or []:  # newest first
        name = (entry.get("question") or {}).get("name", "").rstrip(".").lower()
        if name in names and entry.get("reason", "").startswith("Filtered"):
            return entry
    return None


def utcnow():
    return datetime.now(timezone.utc)


def client_ip():
    """Address of the requesting device (from the proxy's X-Forwarded-For, see serve())."""
    try:
        addr = ipaddress.ip_address(request.remote_addr or "")
    except ValueError:
        return None
    addr = getattr(addr, "ipv4_mapped", None) or addr
    # An IPv6 zone ("fe80::1%eth0") may hold any character and would end up in the rule.
    if addr.is_loopback or addr.is_unspecified or getattr(addr, "scope_id", None):
        return None
    text = str(addr)
    return text if IP_RE.fullmatch(text) else None


def check_params(domain, client):
    """With "client", check_host also applies the rules for that device."""
    return {"name": domain, "client": client} if client else {"name": domain}


def timer_line(since, until, rule):
    return (f"! adguard-unblock bis {until.strftime(TIME_FORMAT)}"
            f" seit {since.strftime(TIME_FORMAT)}: {rule}")


def parse_time(value):
    return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=timezone.utc)


def parse_timer(line):
    """Return (expiry, rule, start or None) for a timer comment, else None."""
    match = TIMER_RE.match(line.strip())
    if not match:
        return None
    until, since, rule = match.groups()
    try:
        return parse_time(until), rule, parse_time(since) if since else None
    except ValueError:
        return None


def timed_rules(rules):
    """Temporary rules as {rule: (expiry, start)}. A timer only counts if its
    rule follows right below it."""
    timed = {}
    for line, following in zip(rules, rules[1:]):
        timer = parse_timer(line)
        if timer and following.strip() == timer[1]:
            timed[timer[1]] = (timer[0], timer[2])
    return timed


def without_rules(rules, drop):
    """Copy of rules without these rules and their timer lines."""
    return [r for r in rules
            if r.strip() not in drop and (parse_timer(r) or (None, None))[1] not in drop]


def time_left(until):
    minutes = max(1, math.ceil((until - utcnow()).total_seconds() / 60))
    if minutes <= 60:
        return f"noch {minutes} Min."
    hours, rest = divmod(minutes, 60)
    return f"noch {hours} Std." + (f" {rest} Min." if rest else "")


def timer_info(until, since):
    """What the page shows about a running temporary rule."""
    percent = None
    if since and until > since:
        percent = max(0, min(100, round(100 * ((until - utcnow()) / (until - since)))))
    return {"until": until, "left": time_left(until), "percent": percent}


def parse_duration(choice, minutes):
    """Return (lifetime, label) for the form values, or None if they are invalid."""
    if choice != "custom":
        return DURATIONS.get(choice)
    if not re.fullmatch(r"[0-9]{1,5}", minutes) or not 1 <= int(minutes) <= MAX_MINUTES:
        return None
    count = int(minutes)
    return timedelta(minutes=count), f"{count} {'Minute' if count == 1 else 'Minuten'}"


def check(domain, client=None):
    """Ask AdGuard how it treats the domain."""
    data = api("GET", "filtering/check_host", params=check_params(domain, client)).json()
    reason = data.get("reason", "")
    rules = data.get("rules") or []
    cnames = []
    log_failed = False
    if not reason.startswith("Filtered") and reason != "NotFilteredWhiteList":
        try:
            entry = logged_block(domain)
        except AdGuardError as exc:  # optional lookup, must not break the page
            app.logger.warning("Query Log: %s", exc.log_text())
            entry, log_failed = None, True
        if entry:
            data, reason = entry, entry["reason"]
            rules = entry.get("rules") or []
            cnames = [a["value"].rstrip(".") for a in entry.get("original_answer") or []
                      if a.get("type") == "CNAME"]
    names = {0: "Eigene Filterregeln"}
    user_rules = set()
    timed = {}
    if rules:
        status = api("GET", "filtering/status").json()
        user_rules = {r.strip() for r in status.get("user_rules") or []}
        timed = timed_rules(status.get("user_rules") or [])
        for flt in status.get("filters") or []:
            names[flt["id"]] = flt["name"]
    matches = [{"text": r.get("text", ""),
                "list": names.get(r.get("filter_list_id"), "Unbekannte Liste"),
                "timer": timer_info(*timed[r["text"]]) if r.get("text") in timed else None}
               for r in rules]
    # Only exceptions from the custom rules can be deleted, not those from allowlist subscriptions.
    removable = [m["text"] for m in matches
                 if reason == "NotFilteredWhiteList"
                 and m["text"].startswith("@@") and m["text"] in user_rules]
    own = [r for r in removable if is_own_form(r, domain)]
    return {
        "removable": removable,
        "timer": next((m["timer"] for m in matches if m["timer"]), None),
        "client_rule": any("client=" in r for r in removable),
        # Rules that may also match other addresses
        "broad": [r for r in removable if r not in own],
        # Temporary rules made by this app, replaced when the user chooses again
        "timed": [r for r in own if r in timed],
        # Preselected, so changing the duration does not silently widen the rule
        "device_only": any(CLIENT_RE.search(r) for r in removable),
        # Temporary or device-only exceptions can be changed
        "changeable": any(r in timed or CLIENT_RE.search(r) for r in removable),
        "blocked": reason.startswith("Filtered"),
        "allowed": reason == "NotFilteredWhiteList",
        "reason": reason,
        "service": data.get("service_name"),
        "matches": matches,
        "cnames": cnames,
        "log_failed": log_failed,
    }


def wait_until(domain, loaded, client=None, timeout=20):
    """set_rules returns before AdGuard has rebuilt its filters, so poll."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if loaded(api("GET", "filtering/check_host", params=check_params(domain, client)).json()):
            return
        time.sleep(0.5)


def is_allowed(data):
    return data.get("reason") == "NotFilteredWhiteList"


def remove_user_rule(domain, rule):
    """Delete one custom rule and wait until AdGuard no longer applies it."""
    with rules_lock:
        rules = read_user_rules()
        remaining = without_rules(rules, {rule})
        if remaining != rules:
            write_user_rules(remaining)
    # Another exception may still match, so wait for this rule only.
    client = CLIENT_RE.search(rule)
    wait_until(domain, lambda data: all(r.get("text") != rule for r in data.get("rules") or []),
               client.group(1) if client else None)


def send_ntfy(message):
    headers = {"Title": "AdGuard Unblock", "Tags": "unlock"}
    if NTFY_TOKEN:
        headers["Authorization"] = f"Bearer {NTFY_TOKEN}"
    try:
        requests.post(NTFY_URL, data=message.encode("utf-8"), headers=headers,
                      timeout=TIMEOUT).raise_for_status()
    except requests.RequestException as exc:
        # Only the error type: the message could contain the topic URL.
        app.logger.warning("ntfy: Meldung nicht gesendet (%s)", type(exc).__name__)


def notify(message):
    """Send in the background: a slow or broken ntfy must not delay the unblock."""
    if NTFY_URL:
        threading.Thread(target=send_ntfy, args=(message,), daemon=True).start()


def read_user_rules():
    data = api("GET", "filtering/status").json()
    # set_rules replaces the whole list: never write if reading looks wrong.
    if "user_rules" not in data:
        raise AdGuardError("Antwort ohne 'user_rules', es wurde nichts geändert.")
    return list(data["user_rules"] or [])


def write_user_rules(rules):
    api("POST", "filtering/set_rules", json={"rules": rules})


def allow_rule(domain, important, client=None):
    modifiers = ["important"] if important else []
    if client:
        modifiers.append(f"client={client}")
    return f"@@||{domain}^" + ("$" + ",".join(modifiers) if modifiers else "")


def is_own_form(rule, domain):
    """Is this a rule exactly as the app writes it for this domain?"""
    client = CLIENT_RE.search(rule or "")
    client = client.group(1) if client else None
    return rule in (allow_rule(domain, False, client), allow_rule(domain, True, client))


def expire_rules():
    """Delete temporary exceptions whose time is up. Returns the deleted rules."""
    now = utcnow()
    with rules_lock:
        rules = read_user_rules()
        keep, expired = [], []
        index = 0
        while index < len(rules):
            timer = parse_timer(rules[index])
            if timer and timer[0] <= now:
                # Delete the rule only if it still sits below its timer line.
                if index + 1 < len(rules) and rules[index + 1].strip() == timer[1]:
                    expired.append(timer[1])
                    index += 1
            else:
                keep.append(rules[index])
            index += 1
        if keep != rules:
            write_user_rules(keep)
    return expired


def expiry_loop():
    while True:
        try:
            for rule in expire_rules():
                app.logger.warning("Freigabe abgelaufen: %s", rule)
        except Exception as exc:  # the thread must survive, the next round retries
            text = exc.log_text() if isinstance(exc, AdGuardError) else exc
            app.logger.error("Abgelaufene Freigaben nicht entfernt: %s", text)
        time.sleep(EXPIRY_INTERVAL)


def host_name(value):
    """Host header without port, lower case."""
    try:
        return (urlsplit(f"//{value}").hostname or "").rstrip(".")
    except ValueError:
        return ""


@app.before_request
def require_allowed_host():
    """Reject requests under a foreign name (DNS rebinding)."""
    if ALLOWED_HOSTS and request.path != "/healthz" and host_name(request.host) not in ALLOWED_HOSTS:
        abort(400)


def require_same_origin():
    """Other websites must not be able to trigger changes."""
    origin = request.headers.get("Origin", "")
    if urlsplit(origin).netloc != request.host:
        abort(403)


def render(url=None, domain=None, **kwargs):
    return render_template("index.html", url=url, domain=domain, **kwargs)


def show(url, domain, **kwargs):
    client = client_ip()
    return render(url, domain, info=check(domain, client), client=client,
                  max_minutes=MAX_MINUTES, **kwargs)


@app.route("/", methods=["GET"])
@app.route("/share", methods=["GET", "POST"])
def index():
    src = request.values
    url, domain = parse_shared(src.get("url"), src.get("text"), src.get("title"))
    if domain:
        return show(url, domain)
    error = "Keine gültige Adresse erkannt." if any(src.values()) else None
    return render(error=error)


@app.post("/unblock")
def unblock():
    require_same_origin()
    url, domain = parse_shared(request.form.get("url"))
    scope = request.form.get("scope", "all")
    duration = parse_duration(request.form.get("duration", ""), request.form.get("minutes", "").strip())
    client = client_ip()
    if not domain or scope not in ("all", "device") or duration is None:
        abort(400)
    if scope == "device" and not client:
        abort(400)
    only = client if scope == "device" else None
    lifetime, label = duration
    with rules_lock:
        info = check(domain, client)
        important = any("$important" in m["text"] for m in info["matches"])
        rule = allow_rule(domain, important, only)
        rules = read_user_rules()
        timed = timed_rules(rules)
        # A permanent rule (maybe the user's own) is never turned into a temporary one.
        permanent = rule in rules and rule not in timed
        until = None
        replaced = set() if permanent else {r for r in {rule, *info["timed"]} if r in timed}
        changed = not permanent
        if changed:
            now = utcnow()
            until = now + lifetime if lifetime else None
            timer = [timer_line(now, until, rule)] if lifetime else []
            write_user_rules(without_rules(rules, replaced) + timer + [rule])
    if changed:
        lines = [f"{domain} freigegeben", f"Regel: {rule}"]
        if only:
            lines.append(f"Nur für: {only}")
        if label:
            lines.append(f"Dauer: {label}")
        if info["blocked"]:
            lists = ", ".join(sorted({m["list"] for m in info["matches"]}))
            if lists:
                lines.append(f"Blockiert durch: {lists}")
        notify("\n".join(lines))
    wait_until(domain, is_allowed, only)
    result = {"only": only, "label": label if changed else None, "until": until,
              "existed": bool(permanent and label)}
    # Undo only what is new: after a change it could not restore the previous state.
    added = changed and not replaced
    return show(url, domain, done=True, result=result, added_rule=rule if added else None)


@app.post("/undo")
def undo():
    require_same_origin()
    url, domain = parse_shared(request.form.get("url"))
    rule = request.form.get("rule")
    if not domain or not is_own_form(rule, domain):
        abort(400)
    remove_user_rule(domain, rule)
    return show(url, domain, undone=True)


@app.post("/remove")
def remove():
    """Delete an existing exception that applies to the domain."""
    require_same_origin()
    url, domain = parse_shared(request.form.get("url"))
    if not domain:
        abort(400)
    rule = request.form.get("rule")
    # Never trust the form: AdGuard must currently apply this very exception.
    removed = rule in check(domain, client_ip())["removable"]
    if removed:
        remove_user_rule(domain, rule)
    return show(url, domain, undone=removed)


@app.errorhandler(AdGuardError)
def adguard_error(exc):
    app.logger.error("%s", exc.log_text())
    return render(error=str(exc)), 502


@app.get("/healthz")
def healthz():
    return {"status": "ok", "version": VERSION}


@app.context_processor
def template_globals():
    return {"version": VERSION}


@app.get("/sw.js")
def service_worker():
    return send_from_directory("static", "sw.js", mimetype="application/javascript")


@app.get("/manifest.webmanifest")
def manifest():
    return send_from_directory("static", "manifest.webmanifest",
                               mimetype="application/manifest+json")


# Styles stay inline (one small page, values are escaped), scripts only from /static.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self'; font-src 'self'; manifest-src 'self'; connect-src 'self'; "
       "form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")


@app.after_request
def headers(resp):
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    if request.path in ("/", "/share", "/unblock", "/undo", "/remove"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


if __name__ == "__main__":
    from waitress import serve

    if not ALLOWED_HOSTS:
        app.logger.warning("ALLOWED_HOSTS ist nicht gesetzt: Schutz gegen DNS-Rebinding ist aus.")
    threading.Thread(target=expiry_loop, daemon=True).start()
    # waitress drops X-Forwarded-For by default. A faked address only changes which
    # device a rule names, never who may unblock; client_ip() checks its format.
    serve(app, host="0.0.0.0", port=5000, threads=8, trusted_proxy=TRUSTED_PROXY,
          trusted_proxy_headers={"x-forwarded-for"}, clear_untrusted_proxy_headers=True)
