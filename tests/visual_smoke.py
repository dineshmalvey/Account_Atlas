"""Offscreen viewport and ambient-motion check for the built desktop frontend."""

import os
import sys
import json
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

from desktop.main import INDEX, OfflinePage


def main() -> int:
    assert INDEX.is_file(), "Build frontend first"
    app = QApplication(sys.argv)
    view = QWebEngineView()
    page = OfflinePage(view.page().profile(), view)
    view.setPage(page)
    view.resize(1440, 900)
    view.show()
    results = {}

    def finish() -> None:
        page.runJavaScript("""(() => {
          const video = document.querySelector('.ambient-video');
          const poster = video?.getAttribute('poster');
          const source = video?.querySelector('source')?.getAttribute('src');
          const content = document.querySelector('.content');
          return !!video && poster === './orbital-still.svg' && source === './orbital-loop.webm'
            && getComputedStyle(content).paddingLeft !== '0px';
        })()""", lambda ok: (results.__setitem__("assets", bool(ok)), app.quit()))

    def reduced() -> None:
        page.runJavaScript("""(() => {
          const video = document.querySelector('.ambient-video');
          return video.paused && getComputedStyle(video).display === 'none'
            && document.documentElement.classList.contains('reduce-motion');
        })()""", lambda ok: (results.__setitem__("reduced", bool(ok)), finish()))

    def motion() -> None:
        page.runJavaScript("document.querySelector('.nav-button:last-child')?.click()")
        QTimer.singleShot(300, lambda: page.runJavaScript(
            "!!document.querySelector('.switch input')", lambda ok: results.__setitem__("settings", bool(ok))))
        QTimer.singleShot(400, lambda: page.runJavaScript("document.querySelector('.switch input')?.click()"))
        QTimer.singleShot(800, reduced)

    def size_check(width: int, next_step) -> None:
        view.setFixedSize(max(width, 900), 900)
        view.setZoomFactor(900 / width if width < 900 else 1)
        QTimer.singleShot(250, lambda: page.runJavaScript("""(() => { try { return JSON.stringify({
          viewport: innerWidth, document: document.documentElement.scrollWidth,
          cards: document.querySelector('.cards') ? getComputedStyle(document.querySelector('.cards')).gridTemplateColumns.split(' ').length : -1,
          navigation: document.querySelector('.sidebar nav') ? getComputedStyle(document.querySelector('.sidebar nav')).display : 'missing'
        }); } catch(e) { return String(e); } })()""", lambda raw: (
            results.__setitem__(f"width_{width}", evaluate(raw, width)), next_step())))

    def evaluate(raw, width: int) -> bool:
        if not raw or not raw.startswith('{'):
            return False
        state = json.loads(raw)
        return (state["document"] <= state["viewport"] + 1
                and state["cards"] == (1 if width <= 760 else 2 if width <= 1100 else 3)
                and (width > 760 or state["navigation"] == "flex"))

    def loaded(ok: bool) -> None:
        results["loaded"] = ok
        if not ok:
            app.quit()
            return
        QTimer.singleShot(500, lambda: size_check(1440,
            lambda: size_check(900, motion)))

    view.loadFinished.connect(loaded)
    QTimer.singleShot(15000, app.quit)
    view.load(QUrl.fromLocalFile(str(Path(INDEX))))
    app.exec()
    print(json.dumps(results, ensure_ascii=True))
    return 0 if all(results.get(key) for key in ("loaded", "width_1440", "width_900", "settings", "reduced", "assets")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
