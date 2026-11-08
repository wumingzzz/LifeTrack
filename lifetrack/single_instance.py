"""单实例保护：避免托盘常驻程序被重复启动。

第二个进程只负责把「唤醒」消息发给第一个进程，然后立刻退出；
它不会打开数据库，因此不会产生重复提醒或并发写入。
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

from PyQt5.QtCore import QCoreApplication
from PyQt5.QtNetwork import QLocalServer, QLocalSocket

ACTIVATE_MESSAGE = b"ACTIVATE"


def instance_name(db_path: str | Path) -> str:
    """按数据库绝对路径派生实例名：不同数据目录互不干扰（便于测试与多份数据）。"""
    resolved = str(Path(db_path).resolve()).lower()
    digest = hashlib.sha1(resolved.encode("utf-8")).hexdigest()[:12]
    return f"LifeTrack-{digest}"


class SingleInstance:
    def __init__(self, name: str) -> None:
        self.name = name
        self.server: QLocalServer | None = None
        self._activated = []

    @property
    def activated(self):
        return self._activated

    def try_acquire(self) -> bool:
        """返回 True 表示当前进程是唯一实例；False 表示已有实例（已发送唤醒）。"""
        if self._notify_existing():
            return False
        # 上一次异常退出可能留下套接字文件；先清理再监听
        QLocalServer.removeServer(self.name)
        server = QLocalServer()
        if not server.listen(self.name):
            # 监听失败但连接也失败：视为已有实例占用了名字
            return not self._notify_existing()
        self.server = server
        return True

    def _notify_existing(self) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(250):
            return False
        socket.write(ACTIVATE_MESSAGE)
        socket.flush()
        socket.waitForBytesWritten(250)
        # 等对端读完并主动断开，避免客户端先退出导致消息丢失。
        # 独立进程时通常几毫秒完成；同进程测试时 processEvents 也能推进。
        deadline = time.monotonic() + 0.4
        while socket.state() != QLocalSocket.UnconnectedState and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            time.sleep(0.005)
        socket.disconnectFromServer()
        return True

    def start_listening(self, callback) -> None:
        """在窗口创建后接入回调；之前的连接事件会立即补发一次。"""
        if self.server is None:
            return
        self._activated.append(callback)

        def _on_new_connection() -> None:
            while self.server is not None and self.server.hasPendingConnections():
                connection = self.server.nextPendingConnection()
                if connection is None:
                    continue
                if connection.bytesAvailable() > 0:
                    self._handle(connection)
                else:
                    connection.readyRead.connect(
                        lambda conn=connection: self._handle(conn)
                    )
                connection.disconnected.connect(connection.deleteLater)

        self.server.newConnection.connect(_on_new_connection)

    def _handle(self, connection: QLocalSocket) -> None:
        try:
            connection.readyRead.disconnect()
        except TypeError:
            pass
        connection.readAll()
        for callback in list(self._activated):
            callback()
        connection.disconnectFromServer()

    def close(self) -> None:
        if self.server is not None:
            self.server.close()
            QLocalServer.removeServer(self.name)
            self.server = None
