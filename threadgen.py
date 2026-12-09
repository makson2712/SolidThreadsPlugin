"""Генератор резьбы для 3D-печати для SolidCraft.

Создаёт болты, резьбовые шпильки, гайки и метчики в виде герметичных
треугольных мешей (двоичный STL) и может передать их в SolidCraft. Используется
только стандартная библиотека.

Модель геометрии: резьба — это «базовый профиль» r_b(z) на один шаг: линия
между материалом болта и материалом гайки при нулевом зазоре. Наружная резьба —
это та область, эродированная зазором (истинное нормальное смещение, поэтому
зазор одинаков на фланках, на гребне и во впадине); внутренняя резьба — это
область, дилатированная им. Поэтому у напечатанных болта и гайки между собой
зазор вдвое больше зазора, и каждый из них по-прежнему подходит к номинальной
металлической детали.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, asdict

__version__ = "2.0.6"

# --------------------------------------------------------------------------
# Стандартные размеры
# --------------------------------------------------------------------------

# имя -> (номинальный диаметр мм, шаг мм)
ISO_COARSE = {
    "M1": (1.0, 0.25), "M1.2": (1.2, 0.25), "M1.4": (1.4, 0.3), "M1.6": (1.6, 0.35),
    "M2": (2.0, 0.4), "M2.5": (2.5, 0.45), "M3": (3.0, 0.5), "M4": (4.0, 0.7),
    "M5": (5.0, 0.8), "M6": (6.0, 1.0), "M8": (8.0, 1.25), "M10": (10.0, 1.5),
    "M12": (12.0, 1.75), "M14": (14.0, 2.0), "M16": (16.0, 2.0),
    "M20": (20.0, 2.5), "M24": (24.0, 3.0), "M30": (30.0, 3.5),
    "M36": (36.0, 4.0), "M42": (42.0, 4.5), "M48": (48.0, 5.0),
}
ISO_FINE = {
    "M8x1": (8.0, 1.0), "M10x1": (10.0, 1.0), "M10x1.25": (10.0, 1.25),
    "M12x1.25": (12.0, 1.25), "M12x1.5": (12.0, 1.5), "M14x1.5": (14.0, 1.5),
    "M16x1.5": (16.0, 1.5), "M20x1.5": (20.0, 1.5), "M24x2": (24.0, 2.0),
    "M30x2": (30.0, 2.0), "M36x3": (36.0, 3.0),
}
UNC = {  # диаметр в мм, шаг = 25.4 / TPI
    "#4-40": (2.845, 25.4 / 40), "#6-32": (3.505, 25.4 / 32),
    "#8-32": (4.166, 25.4 / 32), "#10-24": (4.826, 25.4 / 24),
    "1/4-20": (6.35, 25.4 / 20), "5/16-18": (7.938, 25.4 / 18),
    "3/8-16": (9.525, 25.4 / 16), "1/2-13": (12.7, 25.4 / 13),
    "5/8-11": (15.875, 25.4 / 11), "3/4-10": (19.05, 25.4 / 10),
    "1-8": (25.4, 25.4 / 8),
}
TRAPEZOIDAL = {
    "Tr8x1.5": (8.0, 1.5), "Tr8x2": (8.0, 2.0), "Tr10x2": (10.0, 2.0),
    "Tr12x3": (12.0, 3.0), "Tr16x4": (16.0, 4.0), "Tr20x4": (20.0, 4.0),
    "Tr24x5": (24.0, 5.0), "Tr30x6": (30.0, 6.0), "Tr40x7": (40.0, 7.0),
}
# Крупные резьбы, подходящие для напечатанных банок, крышек и контейнеров.
PRINT_FRIENDLY = {
    "Jar 40x4": (40.0, 4.0), "Jar 50x4": (50.0, 4.0), "Jar 60x5": (60.0, 5.0),
    "Jar 80x5": (80.0, 5.0), "Jar 100x6": (100.0, 6.0),
}

# Крупные метрические резьбы 60° для FDM-печати, по мотивам CustomThreads
# (github.com/BalzGuenat/CustomThreads, MIT): профиль ISO, шаг 3,5 или 5 мм при
# любом диаметре, чтобы резьба была достаточно глубокой и выдержала слои 0,2–0,3 мм.
# Шаг 2,5 мм добавлен для мелких деталей (начиная с M6), где 3,5 слишком крупный,
# экспериментальный шаг 2 мм — начиная с M4 (на M4–M5 сердечник тонкий: около
# половины диаметра), и мелкий шаг 1 мм на каждом размере от M4 для принтеров,
# хорошо держащих мелкие детали. 1,25, 1,5 и 1,75 мм заполняют промежуток между
# мелким и крупным, тоже от M4.
PRINTED_PITCHES = (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.5, 5.0)
_PRINTED_FROM = {1.0: 4, 1.25: 4, 1.5: 4, 1.75: 4, 2.0: 4, 2.5: 6, 3.5: 8, 5.0: 8}  # минимальный диаметр для шага
PRINTED_METRIC = {f"M{d}x{p:g}": (float(d), p) for d in range(4, 51)
                  for p in PRINTED_PITCHES if d >= _PRINTED_FROM[p]}
PRINTED = "3D-printed metric (1-5 mm pitch)"

STANDARDS = {
    PRINTED: (PRINTED_METRIC, "iso"),
    "ISO metric coarse": (ISO_COARSE, "iso"),
    "ISO metric fine": (ISO_FINE, "iso"),
    "UNC (inch)": (UNC, "iso"),
    "Trapezoidal (Tr)": (TRAPEZOIDAL, "trapezoidal"),
    "Large / jar (printable)": (PRINT_FRIENDLY, "trapezoidal"),
}

# профиль -> (половинный угол нижнего фланка, половинный угол верхнего фланка, глубина
# как доля шага, доля гребня от плоских участков)
PROFILES = {
    "iso": (30.0, 30.0, 0.54127, 1 / 3),          # 60° V, базовый ISO 68-1
    "trapezoidal": (15.0, 15.0, 0.5, 0.5),        # 30°, ISO 2904
    "acme": (14.5, 14.5, 0.5, 0.5),               # 29°
    "square": (2.0, 2.0, 0.5, 0.5),               # почти квадратная, чисто печатается
    "buttress": (45.0, 7.0, 0.6, 0.35),           # нагрузка на фланке 7°
}
PROFILE_LABELS = {
    "iso": "60° V (ISO / UNC)",
    "trapezoidal": "30° trapezoidal",
    "acme": "29° ACME",
    "square": "Square",
    "buttress": "Buttress 45°/7°",
}

QUALITY = {  # (целевая длина ребра по окружности мм, строк на шаг)
    "draft": (0.6, 12),
    "normal": (0.3, 24),
    "fine": (0.15, 40),
}


def iso_hex_across_flats(d: float) -> float:
    """Приблизительный размер под ключ по ISO 4032 / 4014 для диаметра d."""
    table = {2: 4, 2.5: 5, 3: 5.5, 4: 7, 5: 8, 6: 10, 8: 13, 10: 16, 12: 18,
             14: 21, 16: 24, 20: 30, 24: 36, 30: 46, 36: 55, 42: 65, 48: 75}
    if d in table:
        return float(table[d])
    return round(1.5 * d + 1.0, 1)


# --------------------------------------------------------------------------
# Параметры
# --------------------------------------------------------------------------

PART_TYPES = ("bolt", "rod", "nut", "pair", "cutter")
SHAPES = ("hex", "round", "square")  # контуры головки и гайки
PART_LABELS = {
    "bolt": "Bolt (hex head)",
    "rod": "Threaded rod",
    "nut": "Nut",
    "pair": "Bolt + matching nut",
    "cutter": "Thread cutter (negative part in slicer)",
}


@dataclass
class ThreadSpec:
    part: str = "bolt"
    diameter: float = 10.0          # номинальный наружный диаметр, мм
    pitch: float = 1.5              # осевое расстояние между гребнями резьбы, мм
    profile: str = "iso"
    starts: int = 1                 # многозаходные резьбы продвигаются на starts*pitch за оборот
    left_hand: bool = False
    depth: float | None = None      # глубина резьбы мм; None = стандартная для профиля
    clearance: float = 0.15         # на деталь, мм, по нормали к поверхности
    length: float = 20.0            # длина резьбы (болт/шпилька/метчик), мм
    shank: float = 0.0              # нерезьбовая длина под головкой болта, мм
    head_height: float | None = None
    head_flats: float | None = None
    head_shape: str = "hex"         # hex | round | square
    nut_height: float | None = None
    nut_flats: float | None = None
    nut_shape: str = "hex"          # hex | round | square
    chamfer: float | None = None    # входная фаска, мм (радиальная)
    quality: str = "normal"
    name: str = ""
    size: str = ""                  # имя стандартного размера, используется в именах файлов

    # производные -----------------------------------------------------------
    def resolved(self) -> "ThreadSpec":
        s = ThreadSpec(**asdict(self))
        if s.part not in PART_TYPES:
            raise ValueError(f"unknown part {s.part!r}")
        if s.profile not in PROFILES:
            raise ValueError(f"unknown profile {s.profile!r}")
        for shape, what in ((s.head_shape, "head"), (s.nut_shape, "nut")):
            if shape not in SHAPES:
                raise ValueError(f"{what} shape must be one of {', '.join(SHAPES)}")
        # "nan" и "inf" разбираются как float: отказываем до того, как они попадут в меш
        for key in ("diameter", "pitch", "depth", "clearance", "length", "shank", "head_height",
                    "head_flats", "nut_height", "nut_flats", "chamfer"):
            x = getattr(s, key)
            if x is not None and not math.isfinite(x):
                raise ValueError(f"{key.replace('_', ' ')} must be a finite number")
        if s.diameter <= 0 or s.pitch <= 0:
            raise ValueError("diameter and pitch must be positive")
        if s.starts < 1:
            raise ValueError("starts must be at least 1")
        if s.depth is None:
            s.depth = PROFILES[s.profile][2] * s.pitch
        if s.depth <= 0 or s.depth >= s.diameter / 2:
            raise ValueError("thread depth must be between 0 and the radius")
        if s.clearance < 0 or s.clearance > s.pitch / 3:
            raise ValueError(f"clearance must be between 0 and {s.pitch / 3:.2f} mm (a third of the pitch)")
        if s.chamfer is None:
            s.chamfer = min(s.depth, s.diameter * 0.08 + 0.2)
        if s.head_flats is None:
            s.head_flats = iso_hex_across_flats(s.diameter)
        if s.head_height is None:
            s.head_height = round(0.64 * s.diameter + 0.3, 2)
        if s.nut_flats is None:
            s.nut_flats = iso_hex_across_flats(s.diameter)
        if s.nut_height is None:
            s.nut_height = round(0.8 * s.diameter + 0.5, 2)
        if s.head_flats <= s.diameter or s.nut_flats <= s.diameter:
            raise ValueError("head and nut must be wider than the thread")
        if s.head_height <= 0 or s.nut_height <= 0:
            raise ValueError("head and nut height must be positive")
        if s.length <= 0:
            raise ValueError("length must be positive")
        if s.shank < 0:
            raise ValueError("plain shank can't be negative")
        if s.chamfer < 0:
            raise ValueError("chamfer can't be negative")
        if s.quality not in QUALITY:
            raise ValueError(f"quality must be one of {', '.join(QUALITY)}")
        return s

    def label(self) -> str:
        if self.name:
            return self.name
        d = f"{self.diameter:g}"
        p = f"{self.pitch:g}"
        hand = "LH" if self.left_hand else ""
        st = f"_{self.starts}start" if self.starts > 1 else ""
        base = {"bolt": "bolt", "rod": "rod", "nut": "nut", "pair": "pair",
                "cutter": "cutter"}[self.part]
        if self.size:
            size = self.size.replace("/", "-").replace("#", "No").replace(" ", "")
        else:
            size = f"M{d}x{p}" if self.profile == "iso" else f"{self.profile}{d}x{p}"
        extra = f"x{self.length:g}" if self.part in ("bolt", "rod", "cutter", "pair") else ""
        return f"{base}_{size}{extra}{hand}{st}_c{self.clearance:g}"


# --------------------------------------------------------------------------
# Профиль
# --------------------------------------------------------------------------

class Profile:
    """Периодическая таблица радиусов r(u), u в [0, 1) одного шага, для одной стороны."""

    SAMPLES = 1536

    def __init__(self, spec: ThreadSpec, side: str):
        a1, a2, _, crest_share = PROFILES[spec.profile]
        P, h = spec.pitch, spec.depth
        R = spec.diameter / 2
        f1 = h * math.tan(math.radians(a1))
        f2 = h * math.tan(math.radians(a2))
        flats = P - f1 - f2
        if flats <= 0:
            raise ValueError("thread too deep for this pitch and profile")
        crest = flats * crest_share
        root = flats - crest
        # один период, начиная с середины впадины
        zs = [0, root / 2, root / 2 + f1, root / 2 + f1 + crest,
              root / 2 + f1 + crest + f2, P]
        rs = [R - h, R - h, R, R, R - h, R - h]
        self.P, self.R, self.h = P, R, h

        n = self.SAMPLES
        basic = [self._interp(zs, rs, i * P / n) for i in range(n)]
        c = spec.clearance
        if c <= 1e-9:
            table = basic
        else:
            # морфологическая эрозия (наружная) / дилатация (внутренняя) диском
            # радиуса c в плоскости (z, r): истинное нормальное смещение
            k = max(1, int(math.ceil(c / (P / n))))
            offs = []
            for j in range(-k, k + 1):
                dz = j * P / n
                if abs(dz) <= c:
                    offs.append((j, math.sqrt(c * c - dz * dz)))
            table = []
            if side == "external":
                for i in range(n):
                    table.append(min(basic[(i + j) % n] - s for j, s in offs))
            else:
                for i in range(n):
                    table.append(max(basic[(i + j) % n] + s for j, s in offs))
        self.table = table
        self.r_max = max(table)
        self.r_min = min(table)

    @staticmethod
    def _interp(zs, rs, z):
        for i in range(len(zs) - 1):
            if zs[i] <= z <= zs[i + 1]:
                if zs[i + 1] == zs[i]:
                    return rs[i + 1]
                t = (z - zs[i]) / (zs[i + 1] - zs[i])
                return rs[i] + t * (rs[i + 1] - rs[i])
        return rs[-1]

    def at(self, u: float) -> float:
        n = self.SAMPLES
        x = (u % 1.0) * n
        i = int(x)
        t = x - i
        a = self.table[i % n]
        b = self.table[(i + 1) % n]
        return a + t * (b - a)


# --------------------------------------------------------------------------
# Построение меша
# --------------------------------------------------------------------------

class Mesh:
    def __init__(self):
        self.v: list[tuple[float, float, float]] = []
        self.f: list[tuple[int, int, int]] = []

    def add(self, x, y, z) -> int:
        self.v.append((x, y, z))
        return len(self.v) - 1

    def tri(self, a, b, c):
        if a != b and b != c and a != c:
            self.f.append((a, b, c))

    def quad(self, a, b, c, d):
        """a-b-c-d против часовой стрелки, если смотреть снаружи."""
        self.tri(a, b, c)
        self.tri(a, c, d)

    def merge(self, other: "Mesh", dx=0.0, dy=0.0, dz=0.0):
        base = len(self.v)
        self.v.extend((x + dx, y + dy, z + dz) for x, y, z in other.v)
        self.f.extend((a + base, b + base, c + base) for a, b, c in other.f)

    def check_closed(self) -> tuple[bool, str]:
        # Каждое направленное ребро a->b как одно целое. Замкнутый, согласованно ориентированный
        # меш использует каждое направленное ребро ровно один раз и его обратное тоже ровно один раз.
        n = len(self.v) + 1
        f = self.f
        keys = [a * n + b for a, b, _ in f]
        keys += [b * n + c for _, b, c in f]
        keys += [c * n + a for a, _, c in f]
        edges = set(keys)
        if len(edges) == len(keys):  # ни одного направленного ребра дважды: замкнут, если каждое обратное есть
            rev = [b * n + a for a, b, _ in f]
            rev += [c * n + b for _, b, c in f]
            rev += [a * n + c for a, _, c in f]
            if edges.issuperset(rev):
                return True, "watertight"
        counts = collections.Counter(keys)
        bad = sum(1 for k, m in counts.items()
                  if m != 1 or counts.get((k % n) * n + k // n, 0) != 1)
        if bad:
            return False, f"{bad} open or non-manifold edges"
        return True, "watertight"

    def volume(self) -> float:
        vol = 0.0
        v = self.v
        for a, b, c in self.f:
            ax, ay, az = v[a]
            bx, by, bz = v[b]
            cx, cy, cz = v[c]
            vol += (ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx)
                    + az * (bx * cy - by * cx))
        return vol / 6.0

    def bbox(self):
        xs = [p[0] for p in self.v]
        ys = [p[1] for p in self.v]
        zs = [p[2] for p in self.v]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def write_stl(self, path: str, name: str = "thread"):
        v = self.v
        with open(path, "wb") as fh:
            header = f"SolidCraft thread generator: {name}".encode()[:80]
            fh.write(header.ljust(80, b" "))
            fh.write(struct.pack("<I", len(self.f)))
            pack = struct.Struct("<12fH").pack
            for a, b, c in self.f:
                ax, ay, az = v[a]
                bx, by, bz = v[b]
                cx, cy, cz = v[c]
                ux, uy, uz = bx - ax, by - ay, bz - az
                wx, wy, wz = cx - ax, cy - ay, cz - az
                nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
                ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                fh.write(pack(nx / ln, ny / ln, nz / ln, ax, ay, az,
                              bx, by, bz, cx, cy, cz, 0))


def _segments(spec: ThreadSpec, radius: float) -> int:
    edge, _ = QUALITY[spec.quality]
    n = int(math.ceil(2 * math.pi * radius / edge))
    n = max(48, min(n, 720))
    return int(math.ceil(n / 12.0) * 12)  # кратно 12: углы шестиугольника/квадрата попадают на выборки


def _polygon_radius(shape: str, size: float, theta: float) -> float:
    """Расстояние от центра до контура под углом theta.

    size — размер под ключ (шестиугольник, квадрат) или диаметр (круг)."""
    if shape == "round":
        return size / 2
    sides = 6 if shape == "hex" else 4
    seg = 2 * math.pi / sides
    # углы при theta = k*seg, центры граней между ними
    local = (theta % seg) - seg / 2
    return (size / 2) / math.cos(local)


class _ThreadSurface:
    """r(theta, z) резьбового цилиндра с необязательными торцевыми огибающими."""

    def __init__(self, spec: ThreadSpec, prof: Profile):
        self.spec = spec
        self.prof = prof
        self.lead = spec.pitch * spec.starts
        self.sign = -1.0 if spec.left_hand else 1.0

    def r(self, theta: float, z: float) -> float:
        # u — положение внутри одного шага, измеренное вдоль винтовой линии
        u = (z - self.sign * self.lead * theta / (2 * math.pi)) / self.spec.pitch
        return self.prof.at(u)


def _z_rows(z0: float, z1: float, pitch: float, rows_per_pitch: int, extra=()):
    n = max(2, int(math.ceil((z1 - z0) / pitch * rows_per_pitch)))
    zs = {round(z0 + (z1 - z0) * i / n, 9) for i in range(n + 1)}
    for z in extra:
        if z0 < z < z1:
            zs.add(round(z, 9))
    return sorted(zs)


def _ring(mesh: Mesh, thetas, z, radii):
    return [mesh.add(r * math.cos(t), r * math.sin(t), z) for t, r in zip(thetas, radii)]


def _strip(mesh: Mesh, lower, upper, outward: bool):
    """Соединяет два замкнутых кольца равной длины; lower — ниже upper."""
    n = len(lower)
    for j in range(n):
        a, b = lower[j], lower[(j + 1) % n]
        c, d = upper[(j + 1) % n], upper[j]
        if outward:
            mesh.quad(a, b, c, d)
        else:
            mesh.quad(a, d, c, b)


def _fan(mesh: Mesh, ring, z, up: bool):
    centre = mesh.add(0.0, 0.0, z)
    n = len(ring)
    for j in range(n):
        if up:
            mesh.tri(centre, ring[j], ring[(j + 1) % n])
        else:
            mesh.tri(centre, ring[(j + 1) % n], ring[j])


def _annulus(mesh: Mesh, inner, outer, up: bool):
    n = len(inner)
    for j in range(n):
        i0, i1 = inner[j], inner[(j + 1) % n]
        o0, o1 = outer[j], outer[(j + 1) % n
