from dataclasses import dataclass

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QModelIndex,
    QRect,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTableView,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .polling import Cycle, PollingEngine, Write
from .project import Binding, Project
from .style import GREEN, INK, LINE, MUTED, icon, label, tool_button
from .types import ACCESS, ACCESS_SHORT, decode, encode

HEADERS = ("Variabile", "Server", "DB", "Tipo", "Offset", "Accesso", "Valore", "Stato")
VALUE, STATUS = 6, 7
DISPLAY = Qt.ItemDataRole.DisplayRole
ROOT_INDEX = QModelIndex()
SEARCH = Qt.ItemDataRole.UserRole + 1
OFFLINE_BACKGROUND = QColor("#fbe8d5")
OFFLINE_SELECTED = QColor("#f5d4b0")
OFFLINE_ACCENT = QColor("#b96929")
STATUS_COLORS = {
    "Letta": ("#e6f1e9", GREEN), "Scritta": ("#e6f1e9", GREEN),
    "In modifica": ("#eef2c8", "#586200"), "In coda": ("#fbefd8", "#835313"),
    "Offline": ("#f4cda6", "#784015"), "Errore lettura": ("#fae9e5", "#9d3e2d"),
    "Errore scrittura": ("#fae9e5", "#9d3e2d"),
}


@dataclass
class CellState:
    value: str | None = None
    pending: str | None = None
    read_error: str = ""
    write_error: str = ""


class VariableModel(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.rows: list[Binding] = []
        self.positions = {}
        self.states: dict[Binding, CellState] = {}
        self.links = {}
        self.endpoint_ranges = {}
        self.search_texts = []
        self.editing = None
        self.running = False
        self.last_cycle = None

    def rebuild(self, project: Project, reset=False):
        self.beginResetModel()
        if reset:
            self.last_cycle = None
            self.links.clear()
        self.rows = project.bindings()
        self.positions = {r: i for i, r in enumerate(self.rows)}
        self.links = {s.endpoint: self.links.get(s.endpoint, ("waiting", "")) for s in project.servers}
        old = {} if reset else self.states
        self.states = {r: old[r] if r in old else CellState() for r in self.rows}
        self.endpoint_ranges.clear()
        self.search_texts.clear()
        for i, row in enumerate(self.rows):
            start = self.endpoint_ranges.get(row.endpoint, (i, i))[0]
            self.endpoint_ranges[row.endpoint] = start, i
            self.search_texts.append(f"{row.var.name} {row.endpoint.label} DB{row.db} DB {row.db} {row.var.type_label}")
        self.endResetModel()

    def set_running(self, running):
        if running == self.running:
            return
        self.running = running
        if running:
            self.last_cycle = None
        self.links = dict.fromkeys(self.links, ("waiting", ""))
        for state in self.states.values():
            state.pending = None
            if running:
                state.value = None
                state.read_error = state.write_error = ""
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, STATUS))

    def apply_cycle(self, ep, cycle: Cycle):
        phase_changed = self.links[ep][0] != cycle.phase
        self.links[ep] = cycle.phase, cycle.detail
        if cycle.timestamp:
            self.last_cycle = max(self.last_cycle or cycle.timestamp, cycle.timestamp)
        for row, text in cycle.written.items():
            if row in self.states:
                s = self.states[row]
                s.value, s.pending, s.write_error = text, None, ""
        for row, error in cycle.write_errors.items():
            if row in self.states:
                s = self.states[row]
                s.write_error, s.pending = error, None
        for row, text in cycle.values.items():
            if row in self.states:
                self.states[row].value, self.states[row].read_error = text, ""
        for row, error in cycle.read_errors.items():
            if row in self.states:
                self.states[row].read_error = error
        if ep in self.endpoint_ranges:
            first, last = self.endpoint_ranges[ep]
            first_column = 0 if phase_changed else VALUE
            self.dataChanged.emit(self.index(first, first_column), self.index(last, STATUS))
        return phase_changed

    def touch(self, row):
        if row in self.positions:
            i = self.positions[row]
            self.dataChanged.emit(self.index(i, VALUE), self.index(i, STATUS))

    def rowCount(self, parent=ROOT_INDEX):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=ROOT_INDEX):
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section, orientation, role=DISPLAY):
        if orientation == Qt.Orientation.Horizontal and role == DISPLAY:
            return HEADERS[section]
        return super().headerData(section, orientation, role)

    def status(self, row, state):
        phase = self.links[row.endpoint][0]
        if self.running and phase == "offline":
            return "Offline"
        if self.editing == row:
            return "In modifica"
        if not self.running:
            return "Ultimo valore" if state.value is not None else "In attesa"
        if state.write_error:
            return "Errore scrittura"
        if state.pending is not None:
            return "In coda"
        if phase != "online":
            return "Connessione"
        if state.read_error:
            return "Errore lettura"
        if state.value is None:
            return "Pronta" if not row.var.readable else "In attesa"
        return "Letta" if row.var.readable else "Scritta"

    def data(self, idx, role=DISPLAY):
        if not idx.isValid():
            return None
        row = self.rows[idx.row()]
        state = self.states[row]
        col, var = idx.column(), row.var
        if role == DISPLAY:
            if col == STATUS:
                return self.status(row, state)
            if col == VALUE:
                if state.pending is not None:
                    return state.pending
                return "—" if state.value is None else state.value
            return (var.name, row.endpoint.label, str(row.db), var.type_label, var.offset_label,
                    ACCESS_SHORT[var.access])[col]
        if role == SEARCH and col == 0:
            return self.search_texts[idx.row()]
        if role == Qt.ItemDataRole.BackgroundRole:
            if self.running and self.links[row.endpoint][0] == "offline":
                return OFFLINE_BACKGROUND
            return None
        if role == Qt.ItemDataRole.ToolTipRole:
            if col == 1:
                return row.endpoint.details
            if col == 5:
                return ACCESS[var.access]
            if col in (VALUE, STATUS):
                details = [state.write_error, state.read_error, self.links[row.endpoint][1]]
                if col == VALUE:
                    if state.value is not None:
                        caption = "Ultima lettura" if var.readable else "Ultima scrittura"
                        details.append(f"{caption}   {state.value}")
                    if state.pending is not None:
                        details.append(f"In coda   {state.pending}")
                if var.writable:
                    details.append("Modifica il valore con il polling attivo. Invio conferma, Esc annulla.")
                    details.append(var.hint)
                return "\n".join(filter(None, details)) or "Variabile di sola lettura."
            return f"{var.name}  ·  DB {row.db}  ·  {var.type_label}  ·  offset {var.offset_label}"
        return None


class GridDelegate(QStyledItemDelegate):
    def paint(self, p, opt, idx):
        p.save()
        rect, col = opt.rect, idx.column()
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        row_background = idx.data(Qt.ItemDataRole.BackgroundRole)
        if row_background is not None:
            p.fillRect(rect, OFFLINE_SELECTED if selected else row_background)
        else:
            p.fillRect(rect, QColor("#f6f8e6" if selected else "#ffffff"))
        if selected and col == 0:
            accent = OFFLINE_ACCENT if row_background is not None else QColor("#bccc02")
            p.fillRect(QRect(rect.left(), rect.top(), 3, rect.height()), accent)
        p.setPen(QColor(LINE))
        p.drawLine(rect.bottomLeft(), rect.bottomRight())
        value = idx.data() or ""
        inner = rect.adjusted(9, 0, -6, -1)
        if col == STATUS:
            bg, fg = STATUS_COLORS.get(value, ("#edf0ec", MUTED))
            font = QFont("Segoe UI", 9)
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            w = min(inner.width(), p.fontMetrics().horizontalAdvance(value) + 32)
            chip = QRect(inner.x(), inner.center().y() - 12, w, 24)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(bg))
            p.drawRoundedRect(chip, 4, 4)
            p.setBrush(QColor(fg))
            p.drawEllipse(chip.x() + 8, chip.center().y() - 3, 6, 6)
            p.setPen(QColor(fg))
            p.drawText(chip.adjusted(20, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, value)
        else:
            font = QFont("Segoe UI" if col == 0 else "Consolas", 11)
            if col in (0, VALUE):
                font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            p.setPen(QPen(QColor(MUTED if col in (1, 5) or value == "—" else INK)))
            if col == VALUE and idx.siblingAtColumn(5).data() != "L":
                pen_rect = QRect(inner.right() - 15, inner.center().y() - 7, 14, 14)
                icon("pen", "#8d958d").paint(p, pen_rect)
                inner.setRight(pen_rect.left() - 5)
            p.drawText(inner, Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, inner.width()))
        p.restore()


class MonitorTable(QTableView):
    edit_value = Signal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        minimum = [150, 128, 50, 94, 65, 66, 143, 126]
        extra = max(0, self.viewport().width() - sum(minimum))
        for i, weight in enumerate((.27, .16, .08, .11, .07, .06, .20, .05)):
            self.setColumnWidth(i, minimum[i] + int(extra * weight))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_F2, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.edit_value.emit()
            return
        super().keyPressEvent(event)


class InlineEditor(QFrame):
    confirmed = Signal()
    cancelled = Signal()

    def __init__(self, row, initial, parent):
        super().__init__(parent, objectName="inlineEditor")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        if row.var.kind == "BOOL":
            self.input = QComboBox()
            self.input.addItems(["FALSE", "TRUE"])
            self.input.setCurrentIndex(self.input.findText(initial or ""))
            self.input.setPlaceholderText("Valore")
        else:
            self.input = QLineEdit()
            if row.var.length:
                self.input.setMaxLength(max(row.var.length, 32767))
            self.input.setText(initial or "")
            self.input.setPlaceholderText(row.var.hint)
            self.input.selectAll()
        self.input.setAccessibleName(f"Valore di {row.var.name}")
        self.input.setToolTip(row.var.hint)
        layout.addWidget(self.input, 1)
        confirm = tool_button("check", "Conferma e accoda (Invio)", GREEN)
        confirm.setObjectName("confirm")
        cancel = tool_button("close", "Annulla (Esc)", MUTED)
        confirm.clicked.connect(self.confirmed)
        cancel.clicked.connect(self.cancelled)
        for btn in (confirm, cancel):
            btn.setFixedSize(24, 25)
            layout.addWidget(btn)
        self.setFocusProxy(self.input)
        self.input.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self.input and event.type() == QEvent.Type.KeyPress:
            if isinstance(self.input, QComboBox) and self.input.view().isVisible():
                return False
            if event.key() == Qt.Key.Key_Escape:
                self.cancelled.emit()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.confirmed.emit()
                return True
        return super().eventFilter(watched, event)

    def text(self):
        return self.input.currentText() if isinstance(self.input, QComboBox) else self.input.text()

    def set_offline(self, offline):
        self.setStyleSheet(
            f"QFrame#inlineEditor {{ background: {OFFLINE_SELECTED.name()}; border-color: {OFFLINE_ACCENT.name()}; }}"
            "QFrame#inlineEditor QLineEdit, QFrame#inlineEditor QComboBox { background: transparent; }"
            if offline else ""
        )


class MonitorGrid(QWidget):
    notice = Signal(str)
    pending_changed = Signal()

    def __init__(self, engine: PollingEngine, parent=None):
        super().__init__(parent, objectName="surface")
        self.engine = engine
        self.editor = None
        self.initial = None
        self.model = VariableModel(self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(0)
        self.proxy.setFilterRole(SEARCH)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setDynamicSortFilter(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(23, 18, 22, 18)
        layout.setSpacing(5)
        layout.addWidget(label("/ MONITOR", "sectionCaption"))
        top = QHBoxLayout()
        top.addWidget(label("Variabili mappate", "mainHeading"))
        top.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setMinimumWidth(120)
        self.search.setMaximumWidth(260)
        self.search.setPlaceholderText("Cerca variabile…")
        self.search.setAccessibleName("Cerca nelle variabili mappate")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", MUTED), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self.filter)
        top.addWidget(self.search, 1)
        layout.addLayout(top)
        self.counts = label("", "muted")
        layout.addWidget(self.counts)
        layout.addSpacing(9)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.table = MonitorTable()
        self.table.setObjectName("mappedVariables")
        self.table.setModel(self.proxy)
        self.table.setItemDelegate(GridDelegate(self.table))
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.horizontalHeader().setFixedHeight(34)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.clicked.connect(self._clicked)
        self.table.edit_value.connect(self.edit_current)
        self.stack.addWidget(self.table)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.stack.addWidget(self.empty)

    def apply_cycle(self, ep, cycle):
        phase_changed = self.model.apply_cycle(ep, cycle)
        if phase_changed and self.editor and self.model.editing.endpoint == ep:
            self.editor.set_offline(cycle.phase == "offline")

    def sync_project(self, project, reset=False):
        self.cancel_edit()
        self.model.rebuild(project, reset)
        count = len(self.model.rows)
        blocks = sum(len(s.blocks) for s in project.servers)
        db_label = "blocco dati" if blocks == 1 else "blocchi dati"
        var_label = "variabile" if count == 1 else "variabili"
        self.counts.setText(f"{len(project.servers)} server   /   {blocks} {db_label}   /   {count} {var_label}")
        self.filter(self.search.text())

    def filter(self, text):
        self.cancel_edit()
        self.proxy.setFilterFixedString(text.strip())
        available = self.proxy.rowCount() > 0
        self.stack.setCurrentWidget(self.table if available else self.empty)
        if not available:
            self.empty.setText("Nessuna variabile corrisponde alla ricerca." if self.model.rows
                               else "Aggiungi un server, un blocco dati e la prima variabile nell’albero a sinistra.")

    def binding_at(self, idx):
        if idx.isValid():
            return self.model.rows[self.proxy.mapToSource(idx).row()]
        return None

    def select_binding(self, row):
        if row not in self.model.positions:
            return
        src = self.model.index(self.model.positions[row], 0)
        idx = self.proxy.mapFromSource(src)
        if not idx.isValid():
            self.search.clear()
            idx = self.proxy.mapFromSource(src)
        self.table.selectRow(idx.row())
        self.table.scrollTo(idx)

    def _clicked(self, idx):
        row = self.binding_at(idx)
        if self.model.editing and self.model.editing != row:
            self.cancel_edit()
        if idx.column() == VALUE and row.var.writable:
            self.begin_edit(row)

    def edit_current(self):
        row = self.binding_at(self.table.currentIndex())
        if row and row.var.writable:
            self.begin_edit(row)

    def begin_edit(self, row):
        if self.model.editing == row:
            return
        if not self.model.running or self.model.links[row.endpoint][0] != "online":
            self.notice.emit("Avvia la sincronizzazione e attendi la connessione al server per modificare il valore.")
            return
        state = self.model.states[row]
        if state.pending is not None:
            self.notice.emit("Il valore è già in coda per il prossimo ciclo.")
            return
        self.cancel_edit()
        self.initial = state.value
        idx = self.proxy.mapFromSource(self.model.index(self.model.positions[row], VALUE))
        self.model.editing = row
        self.editor = InlineEditor(row, self.initial, self.table)
        self.editor.confirmed.connect(self.confirm_edit)
        self.editor.cancelled.connect(self.cancel_edit)
        self.table.setIndexWidget(idx, self.editor)
        self.editor.input.setFocus()
        self.model.touch(row)

    def cancel_edit(self):
        row = self.model.editing
        if row is None:
            return
        self.model.editing = None
        idx = self.proxy.mapFromSource(self.model.index(self.model.positions[row], VALUE))
        if idx.isValid():
            self.table.setIndexWidget(idx, None)
        self.editor = None
        self.model.touch(row)

    def confirm_edit(self):
        row = self.model.editing
        if row is None:
            return
        state = self.model.states[row]
        try:
            text = self.editor.text()
            untouched_blank = (self.initial is None and not text and
                               (not isinstance(self.editor.input, QLineEdit) or not self.editor.input.isModified()))
            if text == self.initial or untouched_blank:
                self.cancel_edit()
                return
            payload = encode(row.var, text)
            canonical = decode(row.var, payload)
            if canonical == self.initial:
                self.cancel_edit()
                return
            if not self.engine.submit(row, Write(canonical, bytes(payload))):
                raise ValueError("Il server è scollegato. Il valore è ancora in modifica.")
            state.pending = canonical
            state.write_error = ""
        except ValueError as exc:
            self.notice.emit(str(exc))
            QToolTip.showText(self.editor.mapToGlobal(self.editor.rect().bottomLeft()), str(exc), self.editor)
            self.editor.input.setFocus()
            return
        self.cancel_edit()
        self.pending_changed.emit()

