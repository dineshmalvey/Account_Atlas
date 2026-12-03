"""Start the bundled, offline Account Atlas Training desktop window."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings, QWebEngineUrlRequestInterceptor, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from backend.persistence import LocalStore
from desktop.bridge import DesktopBridge


ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "frontend" / "dist" / "index.html"


class OfflineInterceptor(QWebEngineUrlRequestInterceptor):
    """Reject requests that do not use local schemes."""

    LOCAL_SCHEMES = {b"file", b"qrc", b"data", b"blob"}

    def interceptRequest(self, info) -> None:  # Qt callback
        if info.requestUrl().scheme().lower().encode("ascii") not in self.LOCAL_SCHEMES:
            info.block(True)


class OfflinePage(QWebEnginePage):
    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        return url.scheme().lower() in {"file", "qrc", "data", "blob"}


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Account Atlas Training")
    app.setOrganizationName("Account Atlas Training")
    icon_path = ROOT / "assets" / "account-atlas-icon.png"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    if not INDEX.is_file():
        QMessageBox.critical(None, "Account Atlas Training", "The React build is missing. Run build_training.bat first.")
        return 1

    store_path = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "AccountAtlasTraining" / "training.db"
    store = LocalStore(store_path)
    data_root = ROOT / "training_data" / "generated"
    bridge = DesktopBridge(store, data_root / "training.db", data_root / "Salesforce_Objects_Training.xlsx",
                           store_path.parent / "indexes")
    window = QMainWindow()
    window.setWindowTitle("TRAINING — Account Atlas")
    view = QWebEngineView(window)
    profile = view.page().profile()
    interceptor = OfflineInterceptor(profile)
    profile.setUrlRequestInterceptor(interceptor)
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
    profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)

    page = OfflinePage(profile, view)
    channel = QWebChannel(page)
    channel.registerObject("atlas", bridge)
    page.setWebChannel(channel)
    page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
    view.setPage(page)
    view.load(QUrl.fromLocalFile(str(INDEX)))
    window.setCentralWidget(view)
    window.resize(1440, 900)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

