"""Siemens scalar types and their wire representation in a data block."""

import math
import re
import struct
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from s7 import util

SIZES = {
    "BOOL": 1, "INT": 2, "DINT": 4, "REAL": 4, "STRING": 0,
    "BYTE": 1, "WORD": 2, "DWORD": 4, "LWORD": 8,
    "SINT": 1, "USINT": 1, "UINT": 2, "UDINT": 4, "LINT": 8, "ULINT": 8,
    "LREAL": 8, "CHAR": 1, "WCHAR": 2, "WSTRING": 0, "FSTRING": 0,
    "DATE": 2, "TIME": 4, "S5TIME": 2, "TOD": 4, "DT": 8, "DTL": 12,
    "LTIME": 8, "LTOD": 8, "LDT": 8,
}
# S7 addresses are specified as 24-bit bit offsets.
DB_BYTE_LIMIT = 1 << 21
LENGTH_LIMITS = {"STRING": 254, "WSTRING": 16382, "FSTRING": DB_BYTE_LIMIT}
ACCESS = {"lettura": "Lettura", "scrittura": "Scrittura", "lettura_scrittura": "Lettura / scrittura"}
ACCESS_SHORT = {"lettura": "L", "scrittura": "S", "lettura_scrittura": "L/S"}
HINTS = {
    "BOOL": "TRUE o FALSE", "STRING": "Testo Latin-1", "FSTRING": "Testo Latin-1 a lunghezza fissa",
    "WSTRING": "Testo Unicode (BMP)", "CHAR": "Un carattere Latin-1", "WCHAR": "Un carattere Unicode (BMP)",
    "DATE": "AAAA-MM-GG", "TIME": "Durata in millisecondi", "LTIME": "Durata in nanosecondi",
    "TOD": "Millisecondi dalla mezzanotte", "LTOD": "Nanosecondi dalla mezzanotte",
    "S5TIME": "H:MM:SS.fff", "DT": "AAAA-MM-GG HH:MM:SS.fff",
    "DTL": "AAAA-MM-GG HH:MM:SS.fffffffff", "LDT": "AAAA-MM-GG HH:MM:SS.fffffffff (UTC)",
    "REAL": "Numero decimale", "LREAL": "Numero decimale",
}
# Use the corresponding integer representation for durations, without losing nanoseconds.
NUMERIC_WIRE = {"TIME": "dint", "LTIME": "lint", "TOD": "udint", "LTOD": "ulint"}
EPOCH = datetime(1970, 1, 1)


@dataclass(frozen=True)
class Variable:
    name: str
    kind: str
    offset: int
    access: str = "lettura"
    bit: int | None = None
    length: int | None = None

    @property
    def size(self) -> int:
        if self.kind == "WSTRING":
            return 4 + 2 * self.length
        if self.kind == "STRING":
            return 2 + self.length
        if self.kind == "FSTRING":
            return self.length
        return SIZES[self.kind]

    @property
    def type_label(self) -> str:
        return self.kind if self.length is None else f"{self.kind}[{self.length}]"

    @property
    def offset_label(self) -> str:
        return str(self.offset) if self.bit is None else f"{self.offset}.{self.bit}"

    @property
    def readable(self) -> bool:
        return self.access != "scrittura"

    @property
    def writable(self) -> bool:
        return self.access != "lettura"

    @property
    def hint(self) -> str:
        return HINTS.get(self.kind, "Numero intero, anche in esadecimale con 0x")


def _stamp(seconds: datetime, ns: int) -> str:
    fraction = f"{ns:09d}".rstrip("0")
    return seconds.strftime("%Y-%m-%d %H:%M:%S") + ("." + fraction if fraction else "")


def decode(var: Variable, data: bytes | bytearray) -> str:
    """Return one editable display value, preserving significant spaces and wire precision."""
    if len(data) != var.size:
        raise ValueError(f"Attesi {var.size} byte, ricevuti {len(data)}.")
    kind = var.kind
    if kind == "BOOL":
        return "TRUE" if util.get_bool(data, 0, var.bit) else "FALSE"
    if kind == "FSTRING":
        return util.get_fstring(data, 0, var.length)
    if kind in ("STRING", "WSTRING"):
        header = 1 if kind == "STRING" else 2
        capacity = int.from_bytes(data[:header], "big")
        if capacity != var.length:
            raise ValueError(f"Lunghezza dichiarata nel PLC {capacity}, configurata {var.length}.")
    if kind == "LDT":
        seconds, ns = divmod(util.get_ulint(data, 0), 1_000_000_000)
        return _stamp(EPOCH + timedelta(seconds=seconds), ns)
    if kind == "DTL":
        # Decode the date separately so the full nine-digit fraction survives a round trip.
        ns = util.get_udint(data, 8)
        if ns >= 1_000_000_000:
            raise ValueError("Frazione di secondo DTL non valida.")
        return _stamp(util.get_dtl(bytearray(data[:8]) + bytearray(4), 0), ns)
    value = getattr(util, "get_" + NUMERIC_WIRE.get(kind, kind.lower()))(data, 0)
    if kind == "TOD" and value >= 86_400_000 or kind == "LTOD" and value >= 86_400_000_000_000:
        raise ValueError("Orario PLC fuori dall’intervallo di 24 ore.")
    if kind == "REAL" and math.isfinite(value):
        compact = format(value, ".7g")
        return compact if struct.pack(">f", float(compact)) == data else format(value, ".9g")
    if kind == "DT":
        return value.replace("T", " ")
    return str(value)


def _datetime_parts(text: str) -> tuple[datetime, int]:
    match = re.fullmatch(r"(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?", text.strip())
    if not match:
        raise ValueError("Usare la data e l’ora nel formato indicato.")
    return datetime.fromisoformat(match[1]), int((match[2] or "").ljust(9, "0"))


def encode(var: Variable, text: str) -> bytearray:
    """Validate an operator entry and encode exactly the mapped field."""
    kind = var.kind
    data = bytearray(var.size)
    try:
        if kind == "BOOL":
            if text not in ("TRUE", "FALSE"):
                raise ValueError("Scegliere TRUE o FALSE.")
            util.set_bool(data, 0, var.bit, text == "TRUE")
        elif kind in LENGTH_LIMITS:
            getattr(util, "set_" + kind.lower())(data, 0, text, var.length)
        elif kind in ("DTL", "LDT", "DT"):
            stamp, ns = _datetime_parts(text)
            if kind == "DTL":
                util.set_dtl(data, 0, stamp)
                util.set_udint(data, 8, ns)
            elif kind == "LDT":
                delta = stamp - EPOCH
                util.set_ulint(data, 0, (delta.days * 86400 + delta.seconds) * 1_000_000_000 + ns)
            else:
                if ns % 1_000_000:
                    raise ValueError("DT supporta i millisecondi.")
                util.set_dt(data, 0, stamp.replace(microsecond=ns // 1000))
        else:
            if kind == "DATE":
                value = date.fromisoformat(text.strip())
            elif kind in ("REAL", "LREAL"):
                value = float(text.strip().replace(",", "."))
                if not math.isfinite(value):
                    raise ValueError("Inserire un numero finito.")
            elif kind in ("CHAR", "WCHAR", "S5TIME"):
                value = text
            else:
                number = text.strip()
                value = int(number, 16 if number.lstrip("+-").lower().startswith("0x") else 10)
                if kind in ("TOD", "LTOD"):
                    day = 86_400_000 if kind == "TOD" else 86_400_000_000_000
                    if not 0 <= value < day:
                        raise ValueError("L’orario deve rientrare nelle 24 ore.")
            getattr(util, "set_" + NUMERIC_WIRE.get(kind, kind.lower()))(data, 0, value)
    except (ValueError, TypeError, struct.error, OverflowError) as exc:
        raise ValueError(f"Valore {var.type_label} non valido. {var.hint}. {exc}") from exc
    return data

