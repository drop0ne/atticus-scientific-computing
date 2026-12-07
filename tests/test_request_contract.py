"""Public-contract regression tests; no scientific package imports."""
import copy
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError, MAX_REQUEST_BYTES, decode_request, preview_request

def sample():
    return {"schema_version":"0.1","request_id":"test-001","capability_id":"example.exact_add",
            "capability_revision":"1","arguments":{"a":{"type":"integer","value":"2"},
            "b":{"type":"rational","numerator":"-3","denominator":"7"}},
            "precision":{"mode":"exact"},"assumptions":["exact arithmetic"],
            "limits":{"wall_time_ms":1000,"memory_bytes":67108864}}

def encode(data):
    return json.dumps(data).encode("utf-8")

class RequestTests(unittest.TestCase):
    def reject(self, change):
        request = sample()
        change(request)
        with self.assertRaises(ContractError):
            decode_request(encode(request))

    def test_roundtrip(self):
        self.assertEqual(decode_request(encode(sample())), sample())

    def test_preview_is_not_execution(self):
        result = preview_request(encode(sample()))
        self.assertEqual(result["execution_status"], "UNAVAILABLE")
        self.assertIsNone(result["output"])
        self.assertEqual(set(result["checks"].values()), {"NOT_RUN"})
        self.assertEqual(result["evidence"], [])
        self.assertEqual(result["request_id"], "test-001")

    def test_duplicate_top_level(self):
        data = encode(sample()).replace(b'"schema_version": "0.1"', b'"schema_version": "0.1", "schema_version": "0.1"')
        with self.assertRaises(ContractError):
            decode_request(data)

    def test_duplicate_nested(self):
        data = encode(sample()).replace(b'"value": "2"', b'"value": "2", "value": "3"')
        with self.assertRaises(ContractError):
            decode_request(data)

    def test_invalid_json(self):
        for payload in (b"{", b"\xff", b"[]", b"{}", b"", b" " * (MAX_REQUEST_BYTES + 1)):
            with self.subTest(payload=payload[:20]), self.assertRaises(ContractError):
                decode_request(payload)

    def test_unknown_schema(self):
        self.reject(lambda r:r.update(schema_version="0.2"))

    def test_unexpected_field(self):
        self.reject(lambda r:r.update(backend_path="unapproved"))

    def test_invalid_ids(self):
        for key, value in (("request_id","../test"),("capability_id","example/command"),("capability_revision","0")):
            self.reject(lambda r:r.update({key:value}))

    def test_exact_integer_encodings(self):
        for value in ("-0","00","+1","1e2","1.0","１２","9"*129,2,True):
            self.reject(lambda r:r["arguments"]["a"].update(value=value))

    def test_rational_domain(self):
        for numerator, denominator in (("1","0"),("1","-2"),("2","4"),("0","2")):
            self.reject(lambda r:r["arguments"]["b"].update(numerator=numerator, denominator=denominator))

    def test_unsupported_type_and_fields(self):
        self.reject(lambda r:r["arguments"]["a"].update(type="expression"))
        self.reject(lambda r:r["arguments"]["a"].update(units="m"))

    def test_no_approximate_precision(self):
        self.reject(lambda r:r["precision"].update(mode="decimal"))

    def test_resource_bounds_and_bool(self):
        for value in (True,0,-1,30001,1.25,float("inf")):
            self.reject(lambda r:r["limits"].update(wall_time_ms=value))

    def test_assumptions_data_only(self):
        self.reject(lambda r:r.update(assumptions=["\u0000"]))
        self.reject(lambda r:r.update(assumptions=["a"*257]))
        self.reject(lambda r:r.update(assumptions=["a"]*17))

    def test_unbounded_json_integer(self):
        self.reject(lambda r:r["limits"].update(memory_bytes=10**20))

    def test_deep_input_fails(self):
        with self.assertRaises(ContractError):
            decode_request(b"["*2000+b"0"+b"]"*2000)
