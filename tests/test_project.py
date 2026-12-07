import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from s7 import Area, WordLen

from monitor_s7.polling import Write, read_plan, write_value
from monitor_s7.project import (
    Binding,
    Endpoint,
    load_project,
    save_project,
    validate_variable,
)
from monitor_s7.style import EXAMPLE
from monitor_s7.types import LENGTH_LIMITS, SIZES, Variable, decode, encode


class ProjectTests(unittest.TestCase):
    def test_roundtrip_and_failed_replace(self):
        project = load_project(EXAMPLE)
        self.assertEqual(len(project.bindings()), 11)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Prova.yaml"
            save_project(project, path)
            self.assertEqual(load_project(path), project)
            original = path.read_bytes()
            project.interval = 250
            with patch("monitor_s7.project.os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
                save_project(project, path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_invalid_project(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prova.yaml"
            for contents in ("versione: 3", "versione: 1\nversione: 1", "versione: 1\nserver: abc",
                             "versione: 1\nserver: [{ip: esempio}]",
                             "versione: 1\nserver: [{ip: 127.0.0.1}, {ip: 127.0.0.1}]"):
                with self.subTest(contents=contents):
                    path.write_text(contents, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_project(path)
            with self.assertRaises(ValueError):
                save_project(load_project(EXAMPLE), path.with_suffix(".json"))
        with self.assertRaises(ValueError):
            validate_variable(Variable("Bit", "BOOL", 20, bit=8))
        with self.assertRaises(ValueError):
            validate_variable(Variable("Testo", "STRING", 4, length=255))

    def test_scalar_edit_roundtrips(self):
        inputs = {
            "BOOL": "TRUE", "CHAR": "è", "WCHAR": "Ω", "STRING": "caffè ", "WSTRING": "αβγ",
            "FSTRING": "AB", "S5TIME": "0:00:12.300", "TOD": "86399999", "TIME": "-2147483648",
            "ULINT": "18446744073709551615", "LTIME": "-123456789012345", "LTOD": "86399999999999",
            "DATE": "2026-03-27", "DT": "2026-03-27 12:45:13.123", "DTL": "2026-03-27 12:45:13.123456789",
            "LDT": "2026-03-27 12:45:13.000000001", "REAL": "18,6", "LREAL": "0.1234567890123456",
        }
        for kind in SIZES:
            with self.subTest(tipo=kind):
                var = Variable("Test", kind, 0, "lettura_scrittura", 4 if kind == "BOOL" else None,
                               18 if kind in LENGTH_LIMITS else None)
                raw = encode(var, inputs.get(kind, "1"))
                self.assertEqual(len(raw), var.size)
                self.assertEqual(encode(var, decode(var, raw)), raw)
        for var, bad in [(Variable("abc", "STRING", 0, length=2), "abc"),
                         (Variable("x", "INT", 0), "32768"), (Variable("y", "TOD", 0), "86400000")]:
            with self.assertRaises(ValueError):
                encode(var, bad)

    def test_exact_bit_write_and_read_plan(self):
        ep = Endpoint("127.0.0.1")
        flag = Binding(ep, 999, Variable("Consenso", "BOOL", 3, "scrittura", bit=6))
        client = Mock()
        write_value(client, flag, Write("TRUE", bytes([64])))
        client.write_area.assert_called_once_with(Area.DB, 999, 30, bytearray([1]), WordLen.Bit)
        client.db_write.assert_not_called()
        client.db_read.assert_not_called()
        a = Binding(ep, 999, Variable("a", "INT", 4))
        b = Binding(ep, 999, Variable("b", "DINT", 6))
        c = Binding(ep, 100, Variable("c", "INT", 6))
        plan = read_plan((flag, a, b, c))
        self.assertEqual([(s.db, s.start, s.end) for s in plan], [(100, 6, 8), (999, 4, 10)])

