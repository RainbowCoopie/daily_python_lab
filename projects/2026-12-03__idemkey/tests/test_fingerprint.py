from idemkey import canonical_json, fingerprint


def test_canonical_json_sorts_keys() -> None:
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'


def test_canonical_json_is_compact() -> None:
    assert canonical_json({"a": [1, 2]}) == '{"a":[1,2]}'


def test_fingerprint_ignores_key_order() -> None:
    assert fingerprint({"a": 1, "b": 2}) == fingerprint({"b": 2, "a": 1})


def test_fingerprint_ignores_nested_key_order() -> None:
    assert fingerprint({"x": {"a": 1, "b": 2}}) == fingerprint({"x": {"b": 2, "a": 1}})


def test_fingerprint_differs_on_value_change() -> None:
    assert fingerprint({"amount": 100}) != fingerprint({"amount": 101})


def test_fingerprint_differs_on_type_change() -> None:
    assert fingerprint({"amount": 100}) != fingerprint({"amount": "100"})


def test_fingerprint_is_stable() -> None:
    payload = {"order": 42, "items": ["a", "b"]}
    assert fingerprint(payload) == fingerprint(payload)


def test_fingerprint_handles_cjk() -> None:
    assert fingerprint({"备注": "对账"}) == fingerprint({"备注": "对账"})
