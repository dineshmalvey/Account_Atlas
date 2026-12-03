"""Keep the desktop request boundary local even if a page requests a remote resource."""

from PySide6.QtCore import QUrl

from desktop.main import OfflineInterceptor


class Request:
    def __init__(self, url: str):
        self.url = QUrl(url)
        self.blocked = False

    def requestUrl(self):
        return self.url

    def block(self, blocked: bool):
        self.blocked = blocked


def test_interceptor_blocks_remote_requests_and_keeps_local_assets():
    interceptor = OfflineInterceptor()
    for url in (
        "https://example.com/collect",
        "http://example.com/data",
        "wss://example.com/socket",
        "ftp://example.com/file",
        "mailto:someone@example.com",
    ):
        request = Request(url)
        interceptor.interceptRequest(request)
        assert request.blocked, url

    for url in (
        "file:///C:/Account_Atlas/frontend/dist/index.html",
        "qrc:///qtwebchannel/qwebchannel.js",
        "data:text/plain,local",
        "blob:null/7d93dc05-503f-4736-b533-9c81c4aeec1e",
    ):
        request = Request(url)
        interceptor.interceptRequest(request)
        assert not request.blocked, url
