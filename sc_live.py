"""Общается с запущенным SolidCraft через его локальный канал управления.

SolidCraft (0.22+) слушает на 127.0.0.1 и записывает порт и токен в
%LOCALAPPDATA%\\SolidCraft\\control (docs/control-protocol.md). Запросы — по одной
JSON-строке: {"id", "method", "params", "token"?}; ответы — одной строкой.
"""

from __future__ import annotations

import json
import os
import socket
import sys


def control_dir() -> str | None:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return os.path.join(base, "SolidCraft", "control") if base else None
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/SolidCraft/control")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "solidcraft", "control")


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return None


def candidate_ports() -> list[int]:
    """Порты окон SolidCraft, у которых есть файл токена, текущий первым."""
    d = control_dir()
    if not d or not os.path.isdir(d):
        return []
    ports = []
    current = _read(os.path.join(d, "current.port"))
    if current and current.isdigit():
        ports.append(int(current))
    tokens = [f for f in os.listdir(d) if f.endswith(".token") and f[:-6].isdigit()]
    tokens.sort(key=lambda f: os.path.getmtime(os.path.join(d, f)), reverse=True)
    for f in tokens:
        p = int(f[:-6])
        if p not in ports:
            ports.append(p)
    return ports


class NotRunning(RuntimeError):
    pass


class Client:
    # Моделирование резьбы или экспорт 3MF большой модели может занять минуты; таймаут — это
    # сколько может занять один ответ, а не вся сессия.
    def __init__(self, port: int | None = None, token: str | None = None, timeout: float = 600):
        self.sock = None
        self.file = None
        errors = []
        ports = [port] if port else candidate_ports()
        for p in ports:
            tok = token or os.environ.get("SOLIDCRAFT_CONTROL_TOKEN") or \
                _read(os.path.join(control_dir() or "", f"{p}.token"))
            if not tok:
                continue
            try:
                self.sock = socket.create_connection(("127.0.0.1", p), timeout=3)
            except OSError as e:
                errors.append(f"{p}: {e}")
                continue
            self.sock.settimeout(timeout)
            self.file = self.sock.makefile("r", encoding="utf-8")
            self.port, self.token, self.n, self.authed = p, tok, 0, False
            try:
                self.call("ui.inspect")
                break
            except RuntimeError as e:
                errors.append(f"{p}: {e}")
                self.close()
        if not self.sock:
            raise NotRunning("SolidCraft is not running (or its control channel is closed). "
                             "Open SolidCraft and try again.")

    def call(self, method: str, params: dict | None = None):
        self.n += 1
        req = {"id": self.n, "method": method, "params": params or {}}
        if not self.authed:
            req["token"] = self.token
        self.sock.sendall((json.dumps(req) + "\n").encode("utf-8"))
        line = self.file.readline()
        if not line:
            raise RuntimeError("SolidCraft closed the connection")
        rep = json.loads(line)
        if not rep.get("ok"):
            raise RuntimeError(rep.get("error") or "request failed")
        self.authed = True
        return rep.get("result")

    def execute(self, command: str, params: dict | None = None):
        return self.call("engine.execute", {"command": command, "params": params or {}})

    def close(self):
        try:
            if self.file:
                self.file.close()
            if self.sock:
                self.sock.close()
        finally:
            self.file = None
            self.sock = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# --------------------------------------------------------------------------
# Резьба на выбранной грани
# --------------------------------------------------------------------------

def selected_face(c: Client) -> dict:
    """Грань, выбранная в SolidCraft: {body, index, point}."""
    sel = c.call("ui.selection") or {}
    faces = [s for s in sel.get("selection") or [] if s.get("type") == "face"]
    if not faces:
        raise RuntimeError("Select a cylindrical face (a shaft or the inside of a hole) "
                           "in SolidCraft first.")
    f = faces[0]
    return {"body": f.get("body"), "index": f.get("index"), "point": f["point"]}


def probe_face(c: Client, face: dict) -> dict:
    """Спрашивает SolidCraft, какая резьба подходит к грани, не трогая проект.

    Добавляет косметическую резьбу внутри контрольной точки и возвращается к ней,
    включая историю отмены. Возвращает информацию о резьбе от SolidCraft: internal,
    designation, major_diameter, pitch, start, end, body."""
    cp = c.execute("edit.checkpoint")["checkpoint"]
    try:
        res = c.execute("solid.thread", {"face": face["point"]})
    except RuntimeError as e:
        raise RuntimeError(f"That face can't take a thread: {e}") from None
    finally:
        c.execute("edit.restore_checkpoint", {"checkpoint": cp})
        # возврат сбрасывает выбор: снова выбираем грань
        if face.get("body") is not None and face.get("index") is not None:
            try:
                c.execute("select.set", {"items": [{"type": "face", "body": face["body"],
                                                    "index": face["index"], "point": face["point"]}]})
            except RuntimeError:
                pass
    info = (res or {}).get("thread")
    if not info:
        raise RuntimeError("SolidCraft found no thread size for that face.")
    info["face_diameter"] = face_diameter(c, face)
    return info


def face_diameter(c: Client, face: dict) -> float | None:
    """Диаметр выбранной цилиндрической грани или None, если его нельзя прочитать."""
    if face.get("body") is None or face.get("index") is None:
        return None
    try:
        faces = c.execute("model.faces", {"body": face["body"]})["faces"]
    except (RuntimeError, KeyError, TypeError):
        return None
    for f in faces:
        if f.get("index") == face["index"] and f.get("cylinder"):
            return 2 * f["cylinder"]["radius"]
    return None


def designation(diameter: float, pitch: float) -> str:
    return f"M{round(diameter, 3):g}x{round(pitch, 4):g}"


def tolerance_class(offset: float) -> str:
    """Имя класса допуска в CustomThreads: 0.2 -> "O.2", 0.15 -> "O.15"."""
    s = f"{round(offset, 3):g}"
    if s == "0":
        return "O.0"
    return "O." + s[2:] if s.startswith("0.") else f"O+{s}"


# Высота базового профиля ISO (5H/8, радиальная) как доля шага. SolidCraft
# прорезает впадину наружной резьбы на эту глубину ниже её наружного диаметра;
# зубья внутренней резьбы проникают так глубоко, насколько позволяет отверстие.
ISO_HEIGHT = 0.54127


def thread_geometry(diameter: float, pitch: float, offset: float, internal: bool,
                    height: float = 1.0) -> dict:
    """Диаметры, на которых нарезается резьба.

    `designation`: что режет SolidCraft (номинальный диаметр, на `offset` свободнее).
    `surface`: диаметр, к которому сначала приводится вал или отверстие, или None,
    чтобы оставить грань как есть. Вал всегда приводится к (более свободному)
    диаметру резьбы за вычетом срезанных верхушек: SolidCraft отказывается
    моделировать резьбу на валу толще резьбы. Отверстие расширяется только для
    низких зубьев (`height` ниже 1). Низкая резьба срезает только верхушки
    зубьев, на обеих деталях, поэтому фланки остаются там же, где у полной
    резьбы, и болт и гайка одной высоты по-прежнему подходят; они входят в
    зацепление
