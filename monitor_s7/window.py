from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QFontMetrics, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .dialogs import BlockDialog, InfoDialog, ServerDialog, VariableDialog, spin
from .grid import MonitorGrid
from .polling import PollingEngine
from .project import Project, load_project, save_project
from .sidebar import Sidebar
from .style import ASSETS, EXAMPLE, GREEN, LIME, MUTED, brand_logo, button, icon, label

YAML_FILTER = "Progetti YAML (*.yaml *.yml)"


class FileTitle(QLabel):
    def __init__(self):
        super().__init__(objectName="fileTitle")
        self.full_name = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_name(self, name):
        self.full_name = name
        self.setText(QFontMetrics(self.font()).elidedText(name, Qt.TextElideMode.ElideMiddle, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.set_name(self.full_name)


class MainWindow(QMainWindow):
    def __init__(self, initial_path=None, settings=None):
        super().__init__()
        self.settings = settings if settings is not None else QSettings()
        self.project = Project()
        self.path = None
        self.dirty = False
        self._closing = False
        self.engine = PollingEngine(self)
        self.setWindowIcon(QIcon(str(ASSETS / "xhicks.ico")))
        surface = QWidget(objectName="surface")
        self.setCentralWidget(surface)
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._file_bar())
        layout.addWidget(self._project_bar())
        self.sidebar = Sidebar()
        self.grid = MonitorGrid(self.engine)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(3)
        split.setChildrenCollapsible(False)
        split.addWidget(self.sidebar)
        split.addWidget(self.grid)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        self._build_status()
        self.engine.cycle.connect(self._cycle)
        self.engine.activity_changed.connect(self._activity)
        self.grid.pending_changed.connect(self._status)
        self.grid.notice.connect(lambda text: self.statusBar().showMessage(text, 6500))
        self.sidebar.server_requested.connect(lambda: self.mapping_dialog("server"))
        self.sidebar.block_requested.connect(lambda: self.mapping_dialog("db"))
        self.sidebar.variable_requested.connect(lambda: self.mapping_dialog("variable"))
        self.sidebar.edit_requested.connect(lambda kind: self.mapping_dialog(kind, edit=True))
        self.sidebar.remove_requested.connect(self.remove_mapping)
        self.sidebar.variable_selected.connect(self.grid.select_binding)
        self.grid.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.table.customContextMenuRequested.connect(self._grid_menu)

        screen = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(845, 510)
        self.resize(min(1480, screen.width() - 24), min(870, screen.height() - 58))
        split.setSizes([280, max(550, self.width() - 283)])
        if initial_path is None:
            self._replace(self.project, None)
            return
        path = Path(initial_path)
        try:
            self._replace(load_project(path), path)
        except (OSError, ValueError) as exc:
            self._replace(Project(), None)
            QTimer.singleShot(0, lambda msg=str(exc): self.file_error(msg))

    @property
    def filename(self):
        return self.path.name if self.path is not None else "Senza nome.yaml"

    def _file_bar(self):
        bar = QFrame(objectName="topBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 3, 18, 3)
        row.setSpacing(12)
        row.addWidget(brand_logo(QSize(101, 28), bar))
        line = QFrame()
        line.setFixedSize(1, 24)
        line.setStyleSheet("background: #dfe2dc;")
        row.addWidget(line)
        file_button = QToolButton(objectName="fileMenu")
        file_button.setText("File")
        file_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(file_button)
        self.file_actions = {}
        for title, shortcut, callback in (
            ("Nuovo progetto", "Ctrl+N", self.new_project),
            ("Apri…", "Ctrl+O", self.open_dialog),
            ("Salva", "Ctrl+S", self.save),
            ("Salva con nome…", "Ctrl+Shift+S", self.save_as),
        ):
            if title == "Salva":
                menu.addSeparator()
            action = QAction(title, self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
            menu.addAction(action)
            self.addAction(action)
            self.file_actions[title] = action
        file_button.setMenu(menu)
        row.addWidget(file_button)
        info_button = QToolButton(objectName="infoMenu")
        info_button.setText("Info")
        info_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        info_menu = QMenu(info_button)
        info_menu.addAction("Informazioni su Hicks…", self.show_info)
        info_button.setMenu(info_menu)
        row.addWidget(info_button)
        row.addStretch()
        row.addWidget(label("Monitor Siemens S7", "muted"))
        return bar

    def show_info(self):
        dialog = InfoDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()

    def _project_bar(self):
        header = QFrame(objectName="projectBar")
        layout = QVBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        accent = QFrame()
        accent.setFixedSize(116, 4)
        accent.setStyleSheet(f"background: {LIME};")
        layout.addWidget(accent)
        row = QHBoxLayout()
        row.setContentsMargins(18, 12, 22, 16)
        row.setSpacing(12)
        tile = QFrame(objectName="networkTile")
        tile.setFixedSize(42, 42)
        tile_layout = QVBoxLayout(tile)
        tile_layout.setContentsMargins(0, 0, 0, 0)
        glyph = QLabel()
        glyph.setPixmap(icon("network", LIME).pixmap(22, 22))
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tile_layout.addWidget(glyph)
        row.addWidget(tile)
        name = QVBoxLayout()
        name.setSpacing(0)
        name.addWidget(label("FILE DI PROGETTO", "projectCaption"))
        self.file_title = FileTitle()
        name.addWidget(self.file_title)
        row.addLayout(name, 1)
        self.run_state = label("", "runLabel")
        row.addWidget(self.run_state)
        row.addSpacing(6)
        row.addWidget(label("Intervallo", "intervalLabel"))
        self.interval = spin(1, 2_147_483_647, 500)
        self.interval.setObjectName("interval")
        self.interval.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.interval.setSuffix(" ms")
        self.interval.setAccessibleName("Intervallo di polling")
        self.interval.setToolTip("Intervallo tra due cicli dello stesso PLC, in millisecondi")
        self.interval.valueChanged.connect(self._interval_changed)
        field = QFrame(objectName="intervalField")
        controls = QHBoxLayout(field)
        controls.setContentsMargins(2, 0, 3, 0)
        controls.setSpacing(0)
        controls.addWidget(self.interval, 1)
        presets = QToolButton(objectName="intervalPresets")
        presets.setIcon(icon("down", "#d5dad6"))
        presets.setIconSize(QSize(14, 14))
        presets.setToolTip("Intervalli di polling preimpostati")
        presets.setAccessibleName("Scegli intervallo di polling")
        presets.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        presets_menu = QMenu(presets)
        for ms in (100, 250, 500, 1000, 2000, 5000):
            presets_menu.addAction(f"{ms} ms", lambda checked=False, value=ms: self.interval.setValue(value))
        presets.setMenu(presets_menu)
        controls.addWidget(presets)
        field.setFixedWidth(116)
        row.addWidget(field)
        row.addSpacing(6)
        self.sync = button("Avvia sincronizzazione", "play", "sync")
        self.sync.clicked.connect(self.toggle_sync)
        row.addWidget(self.sync)
        layout.addLayout(row)
        return header

    def _build_status(self):
        bar = QStatusBar()
        bar.setSizeGripEnabled(False)
        self.setStatusBar(bar)
        self.connection_status = label("")
        self.cycle_label = label("", "footerMono")
        self.queue_label = label("", "footerMono")
        bar.addWidget(self.connection_status, 1)
        bar.addWidget(self.cycle_label, 1)
        bar.addWidget(self.queue_label, 1)
        driver = label("Siemens S7  /  python-snap7", "footerMono")
        driver.setToolTip("Driver di comunicazione Siemens S7")
        bar.addPermanentWidget(driver)

    def _title(self):
        title = self.filename + (" *" if self.dirty else "")
        self.file_title.set_name(title)
        self.file_title.setToolTip(str(self.path) if self.path else "Nuovo progetto YAML")
        self.setWindowTitle(f"{title} — Monitor Siemens S7")

    def _replace(self, project, path):
        self.grid.cancel_edit()
        self.engine.stop()
        self.project = project
        self.path = path.resolve() if path else None
        self.dirty = False
        self.interval.blockSignals(True)
        self.interval.setValue(project.interval)
        self.interval.blockSignals(False)
        self.grid.search.clear()
        self.grid.sync_project(project, reset=True)
        self.sidebar.rebuild(project, (0, 0))
        self.engine.configure(project)
        self._title()

    def _mapping_changed(self, selection, variable_index=None):
        self.dirty = True
        self.grid.sync_project(self.project)
        self.sidebar.rebuild(self.project, selection)
        if variable_index is not None:
            self.sidebar.variables.setCurrentRow(variable_index)
        if not self.project.servers:
            self.engine.stop()
        self.engine.configure(self.project)
        self._title()

    def _interval_changed(self, value):
        self.project.interval = value
        self.dirty = True
        self.engine.configure(self.project)
        self._title()

    def _activity(self):
        self.grid.model.set_running(self.engine.running)
        stopping = self.engine.draining and not self.engine.running
        self.sync.setText("Arresto in corso…" if stopping else
                          ("Ferma sincronizzazione" if self.engine.running else "Avvia sincronizzazione"))
        self.sync.setIcon(icon("stop" if self.engine.running else "play"))
        self.sync.setEnabled(bool(self.project.servers) and not stopping)
        self.run_state.setText("●  Polling attivo" if self.engine.running else "●  Polling fermo")
        self.run_state.setStyleSheet(f"color: {LIME if self.engine.running else '#c2c8c2'};")
        self._status()
        if self._closing and not self.engine.draining:
            QTimer.singleShot(0, self.close)

    def _cycle(self, ep, cycle):
        self.grid.apply_cycle(ep, cycle)
        self._status()

    def _status(self):
        model = self.grid.model
        online = sum(1 for phase, _ in model.links.values() if phase == "online")
        connections = f"{online}/{len(self.project.servers)} server connessi" if self.engine.running else "Server scollegati"
        self.connection_status.setText(f"   ●   {connections}")
        self.connection_status.setStyleSheet(f"color: {GREEN if online else MUTED};")
        details = [f"{ep.details}\n{reason}" for ep, (phase, reason) in model.links.items() if reason]
        self.connection_status.setToolTip("\n\n".join(details) or connections)
        clock = model.last_cycle.strftime("%H:%M:%S.%f")[:-3] if model.last_cycle else "—"
        self.cycle_label.setText(f"Ultimo ciclo   {clock}")
        count = sum(s.pending is not None for s in model.states.values())
        self.queue_label.setText("1 scrittura in coda" if count == 1 else f"{count} scritture in coda")

    def toggle_sync(self):
        if self.engine.running:
            self.grid.cancel_edit()
            self.engine.stop()
        elif self.project.servers:
            self.engine.start(self.project)

    def mapping_dialog(self, kind, edit=False):
        si, bi = self.sidebar.indices()
        server, db, var = self.sidebar.selected()
        vi = self.sidebar.variables.currentRow()
        if kind == "server":
            current = server if edit else None
            dialog = ServerDialog(self.filename, (s.endpoint for s in self.project.servers if s is not current),
                                  current, self)
            if dialog.exec():
                result = dialog.result_value
                if current is None:
                    self.project.servers.append(result)
                    si, bi = len(self.project.servers) - 1, -1
                else:
                    server.endpoint, server.name = result.endpoint, result.name
                self._mapping_changed((si, bi))
        elif kind == "db" and server:
            current = db if edit else None
            dialog = BlockDialog(server.endpoint, (b.number for b in server.blocks if b is not current),
                                 current, self)
            if dialog.exec():
                result = dialog.result_value
                if current is None:
                    server.blocks.append(result)
                    bi = len(server.blocks) - 1
                else:
                    db.number, db.name = result.number, result.name
                self._mapping_changed((si, bi))
        elif kind == "variable" and db:
            current = var if edit else None
            dialog = VariableDialog(server.endpoint, db.number, (v.name for v in db.variables if v is not current),
                                    current, self)
            if dialog.exec():
                if current is None:
                    db.variables.append(dialog.result_value)
                    vi = len(db.variables) - 1
                else:
                    db.variables[vi] = dialog.result_value
                self._mapping_changed((si, bi), vi)

    def remove_mapping(self, kind):
        si, bi = self.sidebar.indices()
        s, db, var = self.sidebar.selected()
        if kind == "server" and s:
            subject, collection, index = f"il server {s.endpoint.label} e i suoi blocchi", self.project.servers, si
        elif kind == "db" and db:
            subject, collection, index = f"DB {db.number} e le sue variabili", s.blocks, bi
        elif kind == "variable" and var:
            subject, collection, index = f"«{var.name}»", db.variables, self.sidebar.variables.currentRow()
        else:
            return
        answer = QMessageBox.question(self, "Rimuovi dal progetto", f"Rimuovere {subject} dal progetto?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            del collection[index]
            self._mapping_changed((si, bi))

    def _grid_menu(self, pos):
        idx = self.grid.table.indexAt(pos)
        row = self.grid.binding_at(idx)
        if not row:
            return
        self.grid.table.selectRow(idx.row())
        menu = QMenu(self)
        edit_value = menu.addAction("Modifica valore…")
        edit_value.setEnabled(row.var.writable and self.engine.running)
        edit_map = menu.addAction("Modifica mappatura…")
        remove = menu.addAction("Rimuovi variabile…")
        action = menu.exec(self.grid.table.viewport().mapToGlobal(pos))
        if action is edit_value:
            self.grid.begin_edit(row)
        elif action in (edit_map, remove):
            si = next(i for i, s in enumerate(self.project.servers) if s.endpoint == row.endpoint)
            s = self.project.servers[si]
            bi = next(i for i, db in enumerate(s.blocks) if db.number == row.db)
            self.sidebar.tree.setCurrentItem(self.sidebar.tree.topLevelItem(si).child(bi))
            self.sidebar.variables.setCurrentRow(s.blocks[bi].variables.index(row.var))
            if action is edit_map:
                self.mapping_dialog("variable", edit=True)
            else:
                self.remove_mapping("variable")

    def confirm_discard(self):
        if not self.dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Progetto modificato")
        box.setText(f"Salvare le modifiche a «{self.filename}»?")
        save = box.addButton("Salva", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Scarta", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() is discard or (box.clickedButton() is save and self.save())

    def new_project(self):
        if self.confirm_discard():
            self._replace(Project(), None)

    def open_dialog(self):
        folder = self.settings.value("file/cartella", str(Path.home() / "Documents"))
        name, _ = QFileDialog.getOpenFileName(self, "Apri progetto YAML", str(folder), YAML_FILTER)
        if name:
            self.open_path(Path(name))

    def open_path(self, path):
        try:
            project = load_project(path)
        except (ValueError, OSError) as exc:
            self.file_error(str(exc))
            return False
        if not self.confirm_discard():
            return False
        self._replace(project, path)
        self.remember_folder()
        return True

    def save(self):
        if self.path is None or self.path == EXAMPLE.resolve():
            return self.save_as()
        return self.save_to(self.path)

    def save_as(self):
        folder = self.path.parent if self.path and self.path != EXAMPLE.resolve() else Path(
            self.settings.value("file/cartella", str(Path.home() / "Documents")))
        dialog = QFileDialog(self, "Salva progetto con nome", str(folder), YAML_FILTER)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("yaml")
        dialog.selectFile(self.filename)
        if dialog.exec():
            return self.save_to(Path(dialog.selectedFiles()[0]))
        return False

    def save_to(self, path):
        try:
            save_project(self.project, path)
        except (ValueError, OSError) as exc:
            self.file_error(str(exc))
            return False
        self.path = path.resolve()
        self.dirty = False
        self.remember_folder()
        self._title()
        self.statusBar().showMessage(f"Progetto salvato in {self.path}", 3500)
        return True

    def remember_folder(self):
        if self.path and self.path != EXAMPLE.resolve():
            self.settings.setValue("file/cartella", str(self.path.parent))

    def file_error(self, message):
        QMessageBox.warning(self, "Progetto YAML", message)

    def closeEvent(self, event):
        if self._closing:
            event.setAccepted(not self.engine.draining)
            return
        if not self.confirm_discard():
            event.ignore()
            return
        self._closing = True
        self.grid.cancel_edit()
        self.engine.stop()
        if self.engine.draining:
            self.setEnabled(False)
            self.statusBar().showMessage("Chiusura delle connessioni…")
            event.ignore()
        else:
            event.accept()

