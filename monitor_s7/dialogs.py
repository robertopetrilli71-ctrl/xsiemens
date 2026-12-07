from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .project import Block, Endpoint, Server, validate_endpoint, validate_variable
from .style import LIME, brand_logo, button, label
from .types import ACCESS, DB_BYTE_LIMIT, LENGTH_LIMITS, SIZES, Variable

HICKS_PORTAL = "https://www.xhicks.com/"


class InfoDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Informazioni su Hicks")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(365)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        accent = QFrame()
        accent.setFixedHeight(4)
        accent.setStyleSheet(f"background: {LIME};")
        layout.addWidget(accent)

        body = QVBoxLayout()
        body.setContentsMargins(25, 23, 25, 22)
        body.setSpacing(7)
        body.addWidget(brand_logo(QSize(184, 48), self), alignment=Qt.AlignmentFlag.AlignLeft)
        body.addSpacing(8)
        body.addWidget(label("Monitor Siemens S7", "dialogTitle"))
        body.addSpacing(4)
        body.addWidget(label("Portale Hicks", "fieldLabel"))
        portal = QLabel(f'<a href="{HICKS_PORTAL}">{HICKS_PORTAL}</a>')
        portal.setAccessibleName("Apri il portale Hicks nel browser")
        portal.setTextFormat(Qt.TextFormat.RichText)
        portal.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        portal.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        portal.linkActivated.connect(self.open_portal)
        body.addWidget(portal, alignment=Qt.AlignmentFlag.AlignLeft)
        self.error = label("Apertura del browser non riuscita. Copia l’indirizzo del portale.", "validation")
        self.error.setWordWrap(True)
        self.error.hide()
        body.addWidget(self.error)
        layout.addLayout(body)

        footer = QFrame(objectName="dialogFooter")
        actions = QHBoxLayout(footer)
        actions.setContentsMargins(20, 10, 20, 10)
        actions.addStretch()
        close_button = button("Chiudi", name="primary")
        close_button.setDefault(True)
        close_button.clicked.connect(self.accept)
        actions.addWidget(close_button)
        layout.addWidget(footer)

    def open_portal(self, address):
        self.error.setVisible(not QDesktopServices.openUrl(QUrl(address)))


def spin(low, high, value):
    widget = QSpinBox()
    widget.setRange(low, high)
    widget.setValue(value)
    widget.setKeyboardTracking(False)
    return widget


class MappingDialog(QDialog):
    def __init__(self, title, context, edit, parent):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(440)
        self.resize(490, 200)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        accent = QFrame()
        accent.setFixedHeight(4)
        accent.setStyleSheet(f"background: {LIME};")
        layout.addWidget(accent)
        body = QVBoxLayout()
        body.setContentsMargins(24, 21, 24, 18)
        body.setSpacing(10)
        body.addWidget(label(context, "sectionCaption"))
        body.addWidget(label(title, "dialogTitle"))
        body.addSpacing(6)
        self.form = QGridLayout()
        self.form.setSpacing(14)
        self.form.setColumnStretch(0, 1)
        self.form.setColumnStretch(1, 1)
        body.addLayout(self.form)
        self.error = label("", "validation")
        self.error.setWordWrap(True)
        self.error.hide()
        body.addWidget(self.error)
        layout.addLayout(body, 1)
        footer = QFrame(objectName="dialogFooter")
        actions = QHBoxLayout(footer)
        actions.setContentsMargins(18, 12, 24, 12)
        actions.addStretch()
        cancel = button("Annulla")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.ok = button("Salva modifiche" if edit else "Aggiungi", name="primary")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self.accept)
        actions.addWidget(self.ok)
        layout.addWidget(footer)

    def field(self, title, editor, row, column=0, span=2):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        caption = label(title, "fieldLabel")
        caption.setBuddy(editor)
        editor.setAccessibleName(title)
        layout.addWidget(caption)
        layout.addWidget(editor)
        self.form.addWidget(container, row, column, 1, span)
        return container

    def accept(self):
        try:
            self.result_value = self.value()
        except ValueError as exc:
            self.error.setText(str(exc))
            self.error.show()
            self.adjustSize()
            return
        super().accept()


class ServerDialog(MappingDialog):
    def __init__(self, filename, others, current=None, parent=None):
        super().__init__("Modifica server" if current else "Nuovo server", filename, current is not None, parent)
        self.others = set(others)
        ep = current.endpoint if current else Endpoint("")
        self.name_input = QLineEdit(current.name if current else "")
        self.name_input.setPlaceholderText("Es. Confezionamento")
        self.ip = QLineEdit(ep.ip)
        self.ip.setPlaceholderText("192.168.1.10")
        self.port = spin(1, 65535, ep.port)
        self.rack = spin(0, 7, ep.rack)
        self.slot = spin(0, 31, ep.slot)
        self.field("Nome server", self.name_input, 0)
        self.field("Indirizzo IPv4", self.ip, 1, 0, 1)
        self.field("Porta TCP", self.port, 1, 1, 1)
        self.field("Rack", self.rack, 2, 0, 1)
        self.field("Slot", self.slot, 2, 1, 1)
        self.name_input.setFocus()

    def value(self):
        ep = Endpoint(self.ip.text().strip(), self.port.value(), self.rack.value(), self.slot.value())
        validate_endpoint(ep)
        if ep in self.others:
            raise ValueError("Il progetto contiene già questo server con lo stesso rack e slot.")
        return Server(ep, self.name_input.text().strip())


class BlockDialog(MappingDialog):
    def __init__(self, endpoint, others, current=None, parent=None):
        super().__init__("Modifica blocco dati" if current else "Nuovo blocco dati", endpoint.details,
                         current is not None, parent)
        self.others = set(others)
        self.number = spin(1, 65535, current.number if current else 1)
        self.name_input = QLineEdit(current.name if current else "")
        self.name_input.setPlaceholderText("Es. Produzione")
        self.field("Numero DB", self.number, 0)
        self.field("Nome descrittivo", self.name_input, 1)
        self.number.setFocus()
        self.number.selectAll()

    def value(self):
        if self.number.value() in self.others:
            raise ValueError("Questo numero DB è già presente sul server.")
        return Block(self.number.value(), self.name_input.text().strip())


class VariableDialog(MappingDialog):
    def __init__(self, endpoint, db, others, current=None, parent=None):
        super().__init__("Modifica variabile" if current else "Nuova variabile",
                         f"{endpoint.label}   /   DB {db}", current is not None, parent)
        self.db = db
        self.others = {v.casefold() for v in others}
        v = current or Variable("", "INT", 0)
        self.name_input = QLineEdit(v.name)
        self.name_input.setPlaceholderText("Es. Velocità target")
        self.kind = QComboBox()
        self.kind.addItems(list(SIZES))
        self.kind.setCurrentText(v.kind)
        self.offset = spin(0, DB_BYTE_LIMIT - 1, v.offset)
        self.bit = spin(0, 7, v.bit or 0)
        self.length = spin(1, DB_BYTE_LIMIT, v.length or 18)
        self.field("Nome variabile", self.name_input, 0)
        self.field("Tipo Siemens", self.kind, 1)
        self.field("Offset byte", self.offset, 2, 0, 1)
        self.bit_field = self.field("Bit nel byte", self.bit, 2, 1, 1)
        self.length_field = self.field("Lunghezza massima", self.length, 2, 1, 1)
        self.access = QButtonGroup(self)
        choices = QWidget()
        row = QHBoxLayout(choices)
        row.setContentsMargins(0, 0, 0, 0)
        for key, title in ACCESS.items():
            choice = button(title, name="accessChoice")
            choice.setCheckable(True)
            choice.setProperty("value", key)
            choice.setAutoDefault(False)
            self.access.addButton(choice)
            choice.setChecked(key == v.access)
            row.addWidget(choice)
        self.field("Accesso", choices, 3)
        info = QFrame(objectName="addressStrip")
        inside = QHBoxLayout(info)
        inside.setContentsMargins(12, 10, 12, 10)
        self.address = label("", "dbPath")
        inside.addWidget(self.address)
        self.form.addWidget(info, 4, 0, 1, 2)
        self.kind.currentTextChanged.connect(self.update_type)
        for widget in (self.offset, self.bit, self.length):
            widget.valueChanged.connect(self.update_address)
        self.update_type()
        self.name_input.setFocus()

    def variable(self):
        kind = self.kind.currentText()
        return Variable(self.name_input.text().strip(), kind, self.offset.value(),
                        self.access.checkedButton().property("value"),
                        self.bit.value() if kind == "BOOL" else None,
                        self.length.value() if kind in LENGTH_LIMITS else None)

    def update_type(self):
        kind = self.kind.currentText()
        self.bit_field.setVisible(kind == "BOOL")
        self.length_field.setVisible(kind in LENGTH_LIMITS)
        if kind in LENGTH_LIMITS:
            self.length.setMaximum(LENGTH_LIMITS[kind])
        self.update_address()

    def update_address(self):
        var = self.variable()
        if var.kind == "BOOL":
            location = f"DB{self.db}.DBX{var.offset}.{var.bit}   /   1 bit"
        else:
            end = var.offset + var.size - 1
            byte_range = str(var.offset) if end == var.offset else f"{var.offset}–{end}"
            location = f"DB {self.db}   /   byte {byte_range}   /   {var.size} byte"
        self.address.setText(location)

    def value(self):
        var = self.variable()
        validate_variable(var)
        if var.name.casefold() in self.others:
            raise ValueError("Esiste già una variabile con questo nome nel blocco dati.")
        return var

