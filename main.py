import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication

from monitor_s7.style import install_style
from monitor_s7.window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Monitor Siemens S7")
    app.setOrganizationName("xHicks")
    locale = QLocale(QLocale.Language.Italian, QLocale.Country.Italy)
    QLocale.setDefault(locale)
    translator = QTranslator(app)
    if translator.load(locale, "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    install_style(app)
    args = app.arguments()[1:]
    window = MainWindow(Path(args[0]) if args else None)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

