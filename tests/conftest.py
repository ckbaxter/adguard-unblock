import os

import pytest

os.environ.setdefault("ADGUARD_URL", "http://adguard.invalid")
os.environ.setdefault("ADGUARD_USER", "test")
os.environ.setdefault("ADGUARD_PASSWORD", "test")

import app as unblock  # noqa: E402


class FakeAdGuard:
    """In-memory stand-in for the AdGuard Home API."""

    def __init__(self):
        self.rules = ["! comment", "||other.example.net^"]
        self.blocked = {"shop.example.com": "||shop.example.com^"}
        self.log = []
        self.log_fails = False

    def __call__(self, method, path, **kwargs):
        if path == "filtering/check_host":
            return self._reply(self._check(kwargs["params"]["name"], kwargs["params"].get("client")))
        if path == "filtering/status":
            return self._reply({"user_rules": self.rules, "filters": [{"id": 1, "name": "Test list"}]})
        if path == "filtering/set_rules":
            self.rules = list(kwargs["json"]["rules"])
            return self._reply({})
        if path == "querylog":
            if self.log_fails:
                raise unblock.AdGuardError("timeout")
            return self._reply({"data": self.log})
        raise AssertionError(path)

    def _check(self, name, client=None):
        parts = name.split(".")
        for i in range(len(parts) - 1):
            parent = ".".join(parts[i:])
            rules = [f"@@||{parent}^", f"@@||{parent}^$important"]
            if client:
                rules += [f"@@||{parent}^$client={client}", f"@@||{parent}^$important,client={client}"]
            for rule in rules:
                if rule in self.rules:
                    return {"reason": "NotFilteredWhiteList", "rules": [{"filter_list_id": 0, "text": rule}]}
        if name in self.blocked:
            return {"reason": "FilteredBlackList", "rules": [{"filter_list_id": 1, "text": self.blocked[name]}]}
        return {"reason": "NotFilteredNotFound", "rules": []}

    @staticmethod
    def _reply(data):
        class Reply:
            def json(self):
                return data

        return Reply()


@pytest.fixture
def adguard(monkeypatch):
    fake = FakeAdGuard()
    monkeypatch.setattr(unblock, "api", fake)
    return fake


@pytest.fixture
def client(adguard):
    return unblock.app.test_client()
