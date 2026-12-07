from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .project import Binding
from .style import INK, LIME, MUTED, button, icon, label

USER = Qt.ItemDataRole.UserRole
KIND, TITLE, SUBTITLE = USER + 1, USER + 2, USER + 3


class NavigationDelegate(QStyledItemDelegate):
    def sizeHint(self, opt, idx):
        return QSize(60, 53 if idx.data(KIND) == "server" else 34)

    def paint(self, p, opt, idx):
        p.save()
        rect = opt.rect
        if opt.state & QStyle.StateFlag.State_Selected:
            p.fillRect(rect.adjusted(0, 1, -2, -1), QColor("#eef2cd"))
            p.fillRect(QRect(rect.left(), rect.top() + 1, 3, rect.height() - 2), QColor(LIME))
        kind, first, second = idx.data(KIND), idx.data(TITLE), idx.data(SUBTITLE)
        left = rect.left() + 8
        if kind in ("server", "db"):
            height = 18 if kind == "server" else 16
            icon(kind, MUTED).paint(p, QRect(left, rect.center().y() - height // 2, height, height))
            left += height + 9
        if kind == "server":
            p.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
            p.setPen(QColor(INK))
            y = rect.top() + (5 if second else 15)
            p.drawText(QRect(left, y, rect.right() - left, 20), Qt.AlignmentFlag.AlignVCenter, first)
            if second:
                p.setPen(QColor(MUTED))
                p.setFont(QFont("Segoe UI", 9))
                w = max(0, rect.right() - left - 4)
                p.drawText(QRect(left, y + 20, w, 19), Qt.AlignmentFlag.AlignVCenter,
                           p.fontMetrics().elidedText(second, Qt.TextElideMode.ElideRight, w))
        else:
            p.setFont(QFont("Consolas", 10 if kind == "db" else 9, QFont.Weight.Bold))
            p.setPen(QColor(INK if kind == "db" else MUTED))
            first_width = max(54, p.fontMetrics().horizontalAdvance(first) + 10)
            p.drawText(QRect(left, rect.top(), first_width, rect.height()), Qt.AlignmentFlag.AlignVCenter, first)
            left += first_width
            width = max(0, rect.right() - left - 3)
            p.setFont(QFont("Segoe UI", 10))
            p.setPen(QColor(MUTED if kind == "db" else INK))
            p.drawText(QRect(left, rect.top(), width, rect.height()), Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(second, Qt.TextElideMode.ElideRight, width))
        p.restore()


class Sidebar(QWidget):
    server_requested = Signal()
    block_requested = Signal()
    variable_requested = Signal()
    edit_requested = Signal(str)
    remove_requested = Signal(str)
    variable_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent, objectName="sidebar")
        self.setMinimumWidth(217)
        self.project = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(3)
        outer.addWidget(splitter)
        top = QFrame(objectName="sidePart")
        layout = QVBoxLayout(top)
        layout.setContentsMargins(0, 14, 0, 8)
        layout.setSpacing(9)
        title = label("Esplora progetto", "sideTitle")
        title.setContentsMargins(17, 0, 0, 0)
        layout.addWidget(title)
        actions = QHBoxLayout()
        actions.setContentsMargins(17, 0, 10, 4)
        self.add_server = button("Server", "plus")
        self.add_server.setToolTip("Aggiungi un server Siemens")
        self.add_server.clicked.connect(self.server_requested)
        self.add_db = button("DB", "plus")
        self.add_db.setToolTip("Aggiungi un blocco dati al server selezionato")
        self.add_db.clicked.connect(self.block_requested)
        actions.addWidget(self.add_server)
        actions.addWidget(self.add_db)
        actions.addStretch()
        layout.addLayout(actions)
        caption = label("SERVER E BLOCCHI DATI", "sectionCaption")
        caption.setContentsMargins(17, 4, 0, 0)
        layout.addWidget(caption)
        self.tree = QTreeWidget(objectName="tree")
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(1)
        self.tree.setIndentation(15)
        self.tree.setItemDelegate(NavigationDelegate(self.tree))
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tree.currentItemChanged.connect(self._selection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        layout.addWidget(self.tree, 1)
        splitter.addWidget(top)

        bottom = QFrame(objectName="sidePart")
        layout = QVBoxLayout(bottom)
        layout.setContentsMargins(0, 13, 0, 14)
        layout.setSpacing(7)
        title = label("Variabili del DB", "sideTitle")
        title.setContentsMargins(17, 0, 0, 0)
        self.path_label = label("", "dbPath")
        self.path_label.setContentsMargins(17, 0, 4, 0)
        layout.addWidget(title)
        layout.addWidget(self.path_label)
        self.variables = QListWidget(objectName="localList")
        self.variables.setItemDelegate(NavigationDelegate(self.variables))
        self.variables.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.variables.currentRowChanged.connect(self._select_variable)
        self.variables.itemDoubleClicked.connect(lambda *_: self.edit_requested.emit("variable"))
        self.variables.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.variables.customContextMenuRequested.connect(self._variable_menu)
        layout.addWidget(self.variables, 1)
        self.add_var = button("Variabile", "plus")
        self.add_var.clicked.connect(self.variable_requested)
        controls = QHBoxLayout()
        controls.setContentsMargins(17, 0, 0, 0)
        controls.addWidget(self.add_var)
        controls.addStretch()
        layout.addLayout(controls)
        splitter.addWidget(bottom)
        splitter.setSizes([370, 275])

    def indices(self):
        item = self.tree.currentItem()
        return tuple(item.data(0, USER)) if item else (-1, -1)

    def selected(self):
        si, bi = self.indices()
        server = self.project.servers[si] if si >= 0 else None
        db = server.blocks[bi] if server and bi >= 0 else None
        vi = self.variables.currentRow()
        return server, db, db.variables[vi] if db and 0 <= vi < len(db.variables) else None

    def rebuild(self, project, selection=None):
        si, bi = self.indices() if selection is None else selection
        self.project = project
        self.tree.blockSignals(True)
        self.tree.clear()
        for i, server in enumerate(project.servers):
            root = QTreeWidgetItem(self.tree)
            root.setData(0, USER, (i, -1))
            self._tree_data(root, "server", server.endpoint.label, server.name, server.endpoint.details)
            for j, db in enumerate(server.blocks):
                child = QTreeWidgetItem(root)
                child.setData(0, USER, (i, j))
                self._tree_data(child, "db", f"DB {db.number}", db.name, f"DB {db.number}  ·  {db.name}")
            root.setExpanded(True)
        if project.servers:
            root = self.tree.topLevelItem(min(max(0, si), len(project.servers) - 1))
            target = root.child(min(bi, root.childCount() - 1)) if bi >= 0 and root.childCount() else root
            self.tree.setCurrentItem(target)
        self.tree.blockSignals(False)
        self._selection()

    @staticmethod
    def _tree_data(item, kind, first, second, tooltip):
        item.setText(0, first)
        item.setData(0, KIND, kind)
        item.setData(0, TITLE, first)
        item.setData(0, SUBTITLE, second)
        item.setToolTip(0, tooltip)

    def _selection(self, *_):
        if self.project is None:
            return
        self.variables.clear()
        server, db, _ = self.selected()
        self.add_db.setEnabled(server is not None)
        self.add_var.setEnabled(db is not None)
        self.path_label.setText(f"DB {db.number}  ·  {server.endpoint.label}" if db else "Seleziona un blocco dati")
        if db:
            for var in db.variables:
                item = QListWidgetItem(var.name)
                item.setData(KIND, "variable")
                item.setData(TITLE, var.type_label)
                item.setData(SUBTITLE, var.name)
                item.setToolTip(f"{var.name}  ·  {var.type_label}  ·  offset {var.offset_label}")
                self.variables.addItem(item)

    def _select_variable(self, index):
        if index >= 0:
            s, db, var = self.selected()
            if var:
                self.variable_selected.emit(Binding(s.endpoint, db.number, var))

    def _tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        menu = QMenu(self)
        menu.addAction("Nuovo server…", self.server_requested.emit)
        if item:
            self.tree.setCurrentItem(item)
            node = item.data(0, KIND)
            menu.addAction("Nuovo blocco dati…", self.block_requested.emit)
            if node == "db":
                menu.addAction("Nuova variabile…", self.variable_requested.emit)
            menu.addSeparator()
            menu.addAction("Modifica…", lambda: self.edit_requested.emit(node))
            menu.addAction("Rimuovi…", lambda: self.remove_requested.emit(node))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _variable_menu(self, pos):
        item = self.variables.itemAt(pos)
        if not item:
            return
        self.variables.setCurrentItem(item)
        menu = QMenu(self)
        menu.addAction("Modifica mappatura…", lambda: self.edit_requested.emit("variable"))
        menu.addAction("Rimuovi variabile…", lambda: self.remove_requested.emit("variable"))
        menu.exec(self.variables.viewport().mapToGlobal(pos))

