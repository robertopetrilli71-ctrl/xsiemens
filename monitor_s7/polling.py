"""Independent, sequential S7 polling per endpoint. No PLC I/O runs on the GUI thread."""

import struct
import time
from dataclasses import dataclass, field
from datetime import datetime
from threading import Condition

from PySide6.QtCore import QObject, QThread, Signal, Slot
from s7 import Area, Client, WordLen
from s7.error import S7ConnectionError, S7Error, S7TimeoutError
from s7.type import Parameter

from .project import Binding, Endpoint, Project
from .types import decode


@dataclass
class ReadSpan:
    db: int
    start: int
    end: int
    rows: list[Binding]


def read_plan(rows: tuple[Binding, ...]) -> list[ReadSpan]:
    spans: list[ReadSpan] = []
    for row in sorted((r for r in rows if r.var.readable), key=lambda r: (r.db, r.var.offset)):
        start = row.var.offset
        end = start + row.var.size
        if spans and row.db == spans[-1].db and start <= spans[-1].end:
            spans[-1].end = max(spans[-1].end, end)
            spans[-1].rows.append(row)
        else:
            spans.append(ReadSpan(row.db, start, end, [row]))
    return spans


@dataclass(frozen=True)
class Write:
    text: str
    payload: bytes


@dataclass
class Cycle:
    phase: str
    detail: str = ""
    timestamp: datetime | None = None
    values: dict[Binding, str] = field(default_factory=dict)
    read_errors: dict[Binding, str] = field(default_factory=dict)
    written: dict[Binding, str] = field(default_factory=dict)
    write_errors: dict[Binding, str] = field(default_factory=dict)


LINK_ERRORS = (S7ConnectionError, S7TimeoutError, OSError)


def write_value(client: Client, row: Binding, change: Write) -> None:
    if row.var.kind == "BOOL":
        # The bit transport addresses exactly one bit, even when the PLC changes adjacent bits.
        address = row.var.offset * 8 + row.var.bit
        client.write_area(Area.DB, row.db, address, bytearray([change.text == "TRUE"]), WordLen.Bit)
    else:
        client.db_write(row.db, row.var.offset, bytearray(change.payload))


class PlcWorker(QThread):
    update = Signal(object, object)

    def __init__(self, endpoint: Endpoint, rows: tuple[Binding, ...], interval_ms: int):
        super().__init__()
        self.endpoint = endpoint
        self.setObjectName(f"S7 {endpoint.details}")
        self._condition = Condition()
        self._rows = rows
        self._allowed = frozenset(rows)
        self._plan = read_plan(rows)
        self._interval = interval_ms / 1000
        self._pending: dict[Binding, Write] = {}
        self._connected = False
        self._stopping = False

    def configure(self, rows, interval_ms):
        with self._condition:
            if rows != self._rows:
                self._rows = rows
                self._allowed = frozenset(rows)
                self._plan = read_plan(rows)
                self._pending = {r: v for r, v in self._pending.items() if r in self._allowed}
            self._interval = interval_ms / 1000
            self._condition.notify_all()

    def submit(self, row, change):
        with self._condition:
            if self._stopping or not self._connected or row not in self._allowed or not row.var.writable:
                return False
            self._pending[row] = change
            return True

    def stop(self):
        with self._condition:
            self._stopping = True
            self._pending.clear()
            self._condition.notify_all()

    def _active(self, row=None):
        with self._condition:
            return not self._stopping and (row is None or row in self._allowed)

    def _read_span(self, client, span, cycle):
        try:
            data = client.db_read(span.db, span.start, span.end - span.start)
        except LINK_ERRORS:
            raise
        except (S7Error, RuntimeError, ValueError) as exc:
            # One field just beyond the end of a DB must not hide valid adjacent fields.
            if len(span.rows) == 1:
                cycle.read_errors[span.rows[0]] = str(exc)
            else:
                for r in span.rows:
                    if not self._active(r):
                        continue
                    self._read_span(client, ReadSpan(r.db, r.var.offset, r.var.offset + r.var.size, [r]), cycle)
            return
        for row in span.rows:
            offset = row.var.offset - span.start
            try:
                cycle.values[row] = decode(row.var, data[offset:offset + row.var.size])
            except (ValueError, TypeError, ArithmeticError, IndexError, struct.error) as exc:
                cycle.read_errors[row] = str(exc)

    def run(self):
        client = Client(auto_reconnect=False)
        client.set_param(Parameter.RecvTimeout, 2000)
        try:
            while self._active():
                started = time.monotonic()
                cycle = Cycle("online")
                with self._condition:
                    plan = self._plan
                    pending, self._pending = self._pending, {}
                try:
                    if not self._connected:
                        ep = self.endpoint
                        client.connect(ep.ip, ep.rack, ep.slot, ep.port)
                        with self._condition:
                            self._connected = True
                        self.update.emit(self, Cycle("online"))
                    elif not client.get_connected():
                        raise ConnectionError("Connessione TCP interrotta.")
                    # Claims are removed from the queue before any I/O. A lost acknowledgement
                    # must not cause an automatic replay after a reconnect.
                    for row, change in pending.items():
                        if not self._active(row):
                            continue
                        try:
                            write_value(client, row, change)
                            cycle.written[row] = change.text
                        except LINK_ERRORS as exc:
                            cycle.write_errors[row] = f"Esito della scrittura incerto. {exc}"
                            raise
                        except (S7Error, RuntimeError, ValueError) as exc:
                            cycle.write_errors[row] = str(exc)
                    for span in plan:
                        if not self._active():
                            break
                        self._read_span(client, span, cycle)
                    cycle.timestamp = datetime.now()
                except Exception as exc:  # noqa: BLE001 -- retain outstanding write outcomes at the driver boundary.
                    cycle.phase, cycle.detail = "offline", str(exc)
                    with self._condition:
                        self._connected = False
                        unclaimed, self._pending = self._pending, {}
                    for row in (*pending, *unclaimed):
                        if row not in cycle.written and row not in cycle.write_errors:
                            cycle.write_errors[row] = "Scrittura non inviata. Connessione interrotta."
                    client.disconnect()
                self.update.emit(self, cycle)
                with self._condition:
                    while not self._stopping and self._plan is plan:
                        interval = self._interval if self._connected else max(2.0, self._interval)
                        delay = started + interval - time.monotonic()
                        if delay <= 0:
                            break
                        self._condition.wait(delay)
        finally:
            client.disconnect()


class PollingEngine(QObject):
    cycle = Signal(object, object)
    activity_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.running = False
        self._desired: dict[Endpoint, tuple[Binding, ...]] = {}
        self._interval = 500
        self._workers: dict[Endpoint, PlcWorker] = {}
        self._retiring: set[PlcWorker] = set()

    @property
    def draining(self):
        return bool(self._retiring)

    def configure(self, project: Project):
        by_endpoint = {s.endpoint: [] for s in project.servers}
        for row in project.bindings():
            by_endpoint[row.endpoint].append(row)
        self._desired = {ep: tuple(rows) for ep, rows in by_endpoint.items()}
        self._interval = project.interval
        self._reconcile()

    def start(self, project):
        self.running = True
        self.configure(project)

    def stop(self):
        self.running = False
        self._reconcile()

    def _reconcile(self):
        wanted = self._desired if self.running else {}
        for ep in self._workers.keys() - wanted.keys():
            worker = self._workers.pop(ep)
            self._retiring.add(worker)
            worker.stop()
        retiring = {worker.endpoint for worker in self._retiring}
        for ep, rows in wanted.items():
            if ep in self._workers:
                self._workers[ep].configure(rows, self._interval)
            elif ep not in retiring:
                worker = PlcWorker(ep, rows, self._interval)
                self._workers[ep] = worker
                worker.update.connect(self._receive)
                worker.finished.connect(self._finished)
                worker.start()
        self.activity_changed.emit()

    def submit(self, row, change):
        worker = self._workers.get(row.endpoint)
        return bool(worker and worker.submit(row, change))

    @Slot(object, object)
    def _receive(self, worker, cycle):
        if self._workers.get(worker.endpoint) is worker:
            self.cycle.emit(worker.endpoint, cycle)

    @Slot()
    def _finished(self):
        worker = self.sender()
        self._retiring.discard(worker)
        if self._workers.get(worker.endpoint) is worker:
            del self._workers[worker.endpoint]
        worker.deleteLater()
        self._reconcile()

