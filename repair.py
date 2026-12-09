"""Проверяет меши 3MF и восстанавливает их с помощью встроенного в Windows средства 3D-печати.

Средство восстановления Windows (Windows.Graphics.Printing3D — то же, что
используют 3D Builder и слайсеры в режиме «исправить модель») вызывается через
winrepair.ps1 в Windows PowerShell 5.1, который есть в каждой Windows 10/11.
Используется только стандартная библиотека.
"""

from __future__ import annotations

import collections
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

NS = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"


def here() -> str:
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def read_3mf(path: str) -> list[tuple[list, list]]:
    """[(vertices, triangles)] для каждого объекта-меша в файле 3MF."""
    meshes = []
    with zipfile.ZipFile(path) as z:
        models = [n for n in z.namelist() if n.lower().endswith(".model")]
        for name in models:
            root = ET.fromstring(z.read(name))
            for mesh in root.iter(NS + "mesh"):
                vs = [(float(v.get("x")), float(v.get("y")), float(v.get("z")))
                      for v in mesh.iter(NS + "vertex")]
                ts = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3")))
                      for t in mesh.iter(NS + "triangle")]
                meshes.append((vs, ts))
    return meshes


def check_mesh(vertices, triangles, tol=1e-5) -> dict:
    """Подсчитывает то, на что жалуются слайсеры: вырожденные треугольники, открытые рёбра
    (дыры), рёбра, разделяемые более чем двумя треугольниками, и треугольники, обращённые
    в неправильную сторону по сравнению с соседями."""
    key = lambda p: tuple(round(c / tol) for c in p)
    ids, remap = {}, []
    for p in vertices:
        remap.append(ids.setdefault(key(p), len(ids)))
    faces = [(remap[a], remap[b], remap[c]) for a, b, c in triangles]
    degenerate = sum(1 for a, b, c in faces if a == b or b == c or a == c)
    directed = collections.Counter()
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            if u != v:
                directed[(u, v)] += 1
    undirected = collections.Counter()
    for (u, v), n in directed.items():
        undirected[(min(u, v), max(u, v))] += n
    open_edges = sum(1 for n in undirected.values() if n == 1)
    non_manifold = sum(1 for n in undirected.values() if n > 2)
    flipped = sum(1 for (u, v), n in directed.items() if n > 1 and undirected[(min(u, v), max(u, v))] == 2)
    return {"triangles": len(faces), "degenerate": degenerate, "open_edges": open_edges,
            "non_manifold_edges": non_manifold, "flipped_edges": flipped}


def check_3mf(path: str) -> dict:
    total = collections.Counter()
    meshes = read_3mf(path)
    for vs, ts in meshes:
        total.update(check_mesh(vs, ts))
    out = dict(total)
    out["meshes"] = len(meshes)
    out["problems"] = sum(out.get(k, 0) for k in
                          ("degenerate", "open_edges", "non_manifold_edges", "flipped_edges"))
    return out


def windows_repair(src: str, dst: str, timeout: float = 600) -> dict:
    """Восстанавливает `src` (3MF) в `dst` (3MF) средством восстановления Windows."""
    if sys.platform != "win32":
        raise RuntimeError("Восстановление моделей Windows доступно только в Windows.")
    script = os.path.join(here(), "winrepair.ps1")
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                      r"System32\WindowsPowerShell\v1.0\powershell.exe")
    res = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                          "-File", script, "-In", src, "-Out", dst],
                         capture_output=True, text=True, timeout=timeout,
                         creationflags=0x08000000)  # без окна консоли
    line = next((l for l in reversed(res.stdout.splitlines()) if l.startswith("{")), None)
    if res.returncode != 0 or not line or not os.path.isfile(dst):
        err = (res.stderr or res.stdout).strip().splitlines()
        raise RuntimeError("Восстановление Windows не удалось: " + (err[0] if err else "нет вывода"))
    return json.loads(line)


def repair_file(src: str, dst: str) -> dict:
    """Восстанавливает 3MF и сообщает о проблемах, найденных до и после."""
    before = check_3mf(src)
    info = windows_repair(src, dst)
    after = check_3mf(dst)
    return {"before": before, "after": after, "windows": info, "path": dst}
