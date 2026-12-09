"""Window for the SolidCraft thread generator."""

from __future__ import annotations

import os
import re
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import repair
import sc_live
import theme
import threadgen as tg
from theme import PAL

# bundled files live next to the script, or in PyInstaller's unpack folder
HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(tg.documents_dir(), "SolidCraft Threads")
CUSTOM = "Custom"

HELP = {
    "clearance": "Зазор, добавляемый к каждой поверхности детали, в мм.\n"
                 "Болты становятся тоньше, гайки — шире. У напечатанной пары болт + гайка\n"
                 "итоговый зазор удваивается. FDM: 0.1–0.2, фотополимер: 0.05–0.1.",
    "pitch": "Расстояние между соседними гребнями резьбы (мм).\n"
             "Больший шаг даёт более глубокие и крупные витки, которые лучше\n"
             "печатаются и закручиваются за меньшее число оборотов. Заполняется при выборе размера.",
    "starts": "Число заходов резьбы. 2–4 захода закручиваются быстрее\n"
              "(за один оборот деталь проходит число заходов × шаг). Болт и гайка должны совпадать.",
    "depth": "Радиальная глубина профиля зубьев, мм. Пусто = стандартная глубина для\n"
             "выбранного профиля. Менее глубокие витки проще печатать, но они слабее держат.",
    "chamfer": "Заходная фаска на концах резьбы, мм, чтобы детали легко совмещались\n"
               "и начинали закручиваться. Пусто = автоматически.",
    "standard": "Семейство размеров в выпадающем списке.\n"
                "3D-printed metric: профиль ISO 60° с шагом 1–5 мм, оптимизированным для 3D-печати.\n"
                "ISO metric coarse / fine и UNC: стандартные размеры под металлический крепёж.\n"
                "Trapezoidal (Tr): прочная трапецеидальная резьба для ходовых винтов и зажимов.\n"
                "Large / jar: крупная резьба для банок, крышек и колпачков.\n"
                "Custom: ручной ввод любого диаметра и шага.",
    "size": "Размер резьбы из выбранного стандарта, например M10 или Tr8x2.\n"
            "При выборе автоматически заполняются Диаметр, Шаг и Профиль.",
    "diameter": "Номинальный (наружный) диаметр резьбы, мм.\n"
                "Болт строится по этому диаметру за вычетом зазора; гайка —\n"
                "по этому диаметру с прибавлением зазора.",
    "profile": "Форма профиля витков.\n"
               "60° V: обычная метрическая/дюймовая резьба (ISO, UNC).\n"
               "30° trapezoidal и 29° ACME: прочный трапецеидальный профиль для ходовых винтов.\n"
               "Square: прямоугольный профиль (минимальное трение, но сложнее печатать).\n"
               "Buttress: упорная резьба для нагрузки в одном направлении (тиски, крышки).",
    "left": "Левая резьба закручивается против часовой стрелки.\n"
            "И болт, и гайка должны быть левыми.",
    "quality": "Плотность разбивки поверхностей на треугольники (сетка).\n"
               "Draft (черновое): быстро и малый размер, заметны грани. Normal: оптимально\n"
               "для 3D-печати. Fine: максимально гладкие кривые, большой файл, дольше расчёт.",
    "length": "Длина стержня болта под головкой (или общая длина шпильки /\n"
              "метчика), мм. Включает в себя гладкую часть (шейку).",
    "shank": "Гладкая часть стержня без резьбы сразу под головкой болта, мм.\n"
             "Входит в общую длину. 0 — резьба по всей длине стержня.",
    "shape": "Шестигранник (hex) — под гаечный ключ. Круглая (round) — под рукоятку для закручивания рукой.\n"
             "Квадратная (square) — легко фиксируется в печатном пазу.",
    "head_flats": "Размер головки под ключ (для шестигранника и квадрата) или её\n"
                  "диаметр (для круглой), мм. Пусто = по стандарту ISO (для M8: 13 мм).",
    "head_height": "Высота головки, мм. Пусто = примерно 0.64 × диаметр.",
    "nut_flats": "Размер гайки под ключ (для шестигранника и квадрата) или её\n"
                 "диаметр (для круглой), мм. Пусто = по стандарту ISO (для M8: 13 мм).",
    "nut_height": "Высота гайки, мм. Пусто = примерно 0.8 × диаметр.\n"
                  "Более высокая гайка имеет больше рабочих витков и выдерживает большую нагрузку.",
    "out": "Папка, куда сохраняются файлы при нажатии «Сохранить STL» и «Открыть в SolidCraft».\n"
           "Экспорт исправленного 3MF со вкладки резьбы также сохраняется сюда.",
}

PART_HELP = {
    "bolt": "Болт: головка сверху на резьбовом стержне. Печатается головкой вниз.",
    "rod": "Резьбовая шпилька без головки с фасками на обоих концах.",
    "nut": "Гайка с внутренней резьбой.",
    "pair": "Болт и подходящая к нему гайка рядом в одном файле.\n"
            "Зазор применяется к каждой детали, поэтому общий люфт в паре удваивается.",
    "cutter": "Твердотельный вычитатель (негатив) внутренней резьбы. В слайсере\n"
              "добавьте его как отрицательную часть (или вычтите в CAD) в том месте,\n"
              "где нужно нарезать резьбу в отверстии.",
}


class Tip:
    def __init__(self, widget, text):
        self.widget, self.text, self.win = widget, text, None
        # added to the widget's own hover bindings (the face tab's drawing highlight), not in place of them
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, _):
        self.hide(None)  # a second <Enter> without <Leave> would leave the first tip stuck
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.win = tk.Toplevel(self.widget)
        self.win.wm_overrideredirect(True)
        self.win.wm_geometry(f"+{x}+{y}")
        tk.Label(self.win, text=self.text, justify="left", background=PAL["tip_bg"], foreground=PAL["tip_fg"],
                 relief="solid", borderwidth=1, padx=6, pady=4,
                 highlightbackground=PAL["border"]).pack()

    def hide(self, _):
        if self.win:
            self.win.destroy()
            self.win = None


class App(ttk.Frame):
    def __init__(self, root: tk.Tk, parent=None):
        super().__init__(parent or root, padding=10)
        self.root = root
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        self.v = {}
        self.preview_img = None
        self.busy = False

        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 10))
        self._build_controls(left)

        right = ttk.LabelFrame(self, text="Предпросмотр", padding=6)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        self.canvas = tk.Label(right, text="Нажмите «Предпросмотр», чтобы отрисовать деталь\nв SolidCraft",
                               anchor="center", background=PAL["preview_bg"], foreground=PAL["dim"])
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.info = ttk.Label(right, text="", justify="left")
        self.info.grid(row=1, column=0, sticky="w", pady=(6, 0))

        bar = ttk.Frame(self)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        bar.columnconfigure(0, weight=1)
        self.status = ttk.Label(bar, text=self._sc_status())
        self.status.grid(row=0, column=0, sticky="w")
        self.b_locate = ttk.Button(bar, text="Указать SolidCraft…", command=self.locate)
        self.b_locate.grid(row=0, column=1, padx=4)
        self.b_prev = ttk.Button(bar, text="Предпросмотр", command=self.preview)
        self.b_prev.grid(row=0, column=2, padx=4)
        self.b_save = ttk.Button(bar, text="Сохранить STL", command=self.save)
        self.b_save.grid(row=0, column=3, padx=4)
        self.b_open = ttk.Button(bar, text="Открыть в SolidCraft", command=self.open_sc)
        self.b_open.grid(row=0, column=4, padx=4)
        Tip(self.b_locate, "Укажите папку с solidcraft-cli.exe, если SolidCraft не найден\n"
                           "автоматически. Нужен для «Предпросмотра» и «Открыть в SolidCraft».")
        Tip(self.b_prev, "Строит деталь и показывает её изображение здесь без сохранения\n"
                         "в папку вывода. Для рендера используется SolidCraft.")
        Tip(self.b_save, "Сохраняет деталь в формате STL в папку вывода и открывает\n"
                         "эту папку. Работает без SolidCraft.")
        Tip(self.b_open, "Сохраняет деталь в папку вывода и открывает её как проект\n"
                         "в SolidCraft для дальнейшего редактирования или сборки.")
        self._refresh_sc()

        self._on_standard()
        self._on_part()

    # -- layout ---------------------------------------------------------------
    def _var(self, key, value="", kind=tk.StringVar):
        var = kind(value=value)
        self.v[key] = var
        return var

    def _row(self, parent, r, label, widget, help_key=None, unit=""):
        lab = ttk.Label(parent, text=label)
        lab.grid(row=r, column=0, sticky="w", pady=2)
        widget.grid(row=r, column=1, sticky="ew", pady=2)
        if unit:
            ttk.Label(parent, text=unit, foreground=PAL["dim"]).grid(row=r, column=2, sticky="w", padx=(4, 0))
        if help_key:
            Tip(lab, HELP[help_key])
            Tip(widget, HELP[help_key])
        return widget

    def _entry(self, parent, key, value="", width=10):
        return ttk.Entry(parent, textvariable=self._var(key, value), width=width)

    def _build_controls(self, f):
        # part
        g = ttk.LabelFrame(f, text="Деталь", padding=6)
        g.grid(row=0, column=0, sticky="ew")
        self._var("part", "pair")
        for i, p in enumerate(tg.PART_TYPES):
            rb = ttk.Radiobutton(g, text=tg.PART_LABELS[p], value=p, variable=self.v["part"],
                                 command=self._on_part)
            rb.grid(row=i, column=0, sticky="w")
            Tip(rb, PART_HELP[p])

        # thread
        g = ttk.LabelFrame(f, text="Резьба", padding=6)
        g.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        g.columnconfigure(1, weight=1)
        std = ttk.Combobox(g, textvariable=self._var("standard", "ISO metric coarse"),
                           values=list(tg.STANDARDS) + [CUSTOM], state="readonly", width=24)
        std.bind("<<ComboboxSelected>>", lambda e: self._on_standard())
        self._row(g, 0, "Стандарт", std, "standard")
        self.size_cb = ttk.Combobox(g, textvariable=self._var("size", "M10"), state="readonly", width=24)
        self.size_cb.bind("<<ComboboxSelected>>", lambda e: self._on_size())
        self._row(g, 1, "Размер", self.size_cb, "size")
        self.e_d = self._row(g, 2, "Диаметр", self._entry(g, "diameter", "10"), "diameter", "мм")
        self.e_p = self._row(g, 3, "Шаг", self._entry(g, "pitch", "1.5"), "pitch", "мм")
        prof = ttk.Combobox(g, textvariable=self._var("profile", tg.PROFILE_LABELS["iso"]),
                            values=list(tg.PROFILE_LABELS.values()), state="readonly", width=24)
        self._row(g, 4, "Профиль", prof, "profile")
        self._row(g, 5, "Заходы", ttk.Spinbox(g, from_=1, to=8, width=8,
                                               textvariable=self._var("starts", "1")), "starts")
        self._row(g, 6, "Глубина", self._entry(g, "depth", ""), "depth", "мм (пусто = авто)")
        lh = ttk.Checkbutton(g, text="Левая резьба", variable=self._var("left", False, tk.BooleanVar))
        lh.grid(row=7, column=1, sticky="w")
        Tip(lh, HELP["left"])

        # fit
        g = ttk.LabelFrame(f, text="Посадка и печать", padding=6)
        g.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        g.columnconfigure(1, weight=1)
        self._row(g, 0, "Зазор", self._entry(g, "clearance", "0.15"), "clearance", "мм на деталь")
        self._row(g, 1, "Фаска", self._entry(g, "chamfer", ""), "chamfer", "мм (пусто = авто)")
        self._row(g, 2, "Качество", ttk.Combobox(g, textvariable=self._var("quality", "normal"),
                                                 values=list(tg.QUALITY), state="readonly", width=10), "quality")

        # dimensions
        g = ttk.LabelFrame(f, text="Размеры (пусто = стандарт)", padding=6)
        g.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        g.columnconfigure(1, weight=1)
        self.dim_rows = {}
        shapes = ("hex", "round", "square")
        items = [
            ("length", "Длина", self._entry(g, "length", "20"), "мм"),
            ("shank", "Гладкая шейка", self._entry(g, "shank", "0"), "мм"),
            ("head_shape", "Форма головки", ttk.Combobox(g, textvariable=self._var("head_shape", "hex"),
                                                       values=shapes, state="readonly", width=8), ""),
            ("head_flats", "Ширина головки", self._entry(g, "head_flats"), "мм"),
            ("head_height", "Высота головки", self._entry(g, "head_height"), "мм"),
            ("nut_shape", "Форма гайки", ttk.Combobox(g, textvariable=self._var("nut_shape", "hex"),
                                                     values=shapes, state="readonly", width=8), ""),
            ("nut_flats", "Ширина гайки", self._entry(g, "nut_flats"), "мм"),
            ("nut_height", "Высота гайки", self._entry(g, "nut_height"), "мм"),
        ]
        for r, (key, label, w, unit) in enumerate(items):
            lab = ttk.Label(g, text=label)
            un = ttk.Label(g, text=unit, foreground=PAL["dim"])
            tip = HELP["shape" if key.endswith("_shape") else key]
            Tip(lab, tip)
            Tip(w, tip)
            self.dim_rows[key] = (lab, w, un, r)

        # output
        g = ttk.LabelFrame(f, text="Папка сохранения", padding=6)
        g.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        g.columnconfigure(0, weight=1)
        out = ttk.Entry(g, textvariable=self._var("out", tg.load_settings().get("out_dir") or DEFAULT_OUT), width=32)
        out.grid(row=0, column=0, sticky="ew")
        Tip(out, HELP["out"])
        pick = ttk.Button(g, text="…", width=3, command=self._browse)
        pick.grid(row=0, column=1, padx=(4, 0))
        Tip(pick, "Выбрать папку сохранения.")

    # -- events -------------------------------------------------------------
    def _sc_status(self):
        sc = tg.find_solidcraft()
        return "SolidCraft найден" if sc["cli"] else "SolidCraft не найден: «Сохранить STL» работает и без него"

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.v["out"].get() or DEFAULT_OUT)
        if d:
            self.v["out"].set(d)
            tg.save_settings(out_dir=d)

    def _refresh_sc(self):
        found = bool(tg.find_solidcraft()["cli"])
        self.status.configure(text=self._sc_status())
        for b in (self.b_prev, self.b_open):
            b.state(["!disabled"] if found else ["disabled"])
        if found:
            self.b_locate.grid_remove()
        else:
            self.b_locate.grid()

    def locate(self):
        d = filedialog.askdirectory(title="Папка, содержащая solidcraft-cli.exe")
        if not d:
            return
        if not os.path.isfile(os.path.join(d, "solidcraft-cli.exe")):
            messagebox.showerror("Генератор резьбы", "В выбранной папке нет файла solidcraft-cli.exe.")
            return
        tg.save_settings(solidcraft_home=d)
        self._refresh_sc()

    def _on_standard(self):
        std = self.v["standard"].get()
        if std == CUSTOM:
            self.size_cb.configure(values=[], state="disabled")
            self.v["size"].set("")
            return
        table, kind = tg.STANDARDS[std]
        self.size_cb.configure(values=list(table), state="readonly")
        if self.v["size"].get() not in table:
            self.v["size"].set("M10" if "M10" in table else next(iter(table)))
        self.v["profile"].set(tg.PROFILE_LABELS[kind])
        self._on_size()

    def _on_size(self):
        std = self.v["standard"].get()
        if std == CUSTOM:
            return
        table, _ = tg.STANDARDS[std]
        d, p = table[self.v["size"].get()]
        self.v["diameter"].set(f"{d:g}")
        self.v["pitch"].set(f"{p:.4g}")

    def _on_part(self):
        part = self.v["part"].get()
        show = {
            "bolt": ("length", "shank", "head_shape", "head_flats", "head_height"),
            "rod": ("length",),
            "nut": ("nut_shape", "nut_flats", "nut_height"),
            "pair": ("length", "shank", "head_shape", "head_flats", "head_height",
                     "nut_shape", "nut_flats", "nut_height"),
            "cutter": ("length",),
        }[part]
        for key, (lab, w, un, r) in self.dim_rows.items():
            if key in show:
                lab.grid(row=r, column=0, sticky="w", pady=2)
                w.grid(row=r, column=1, sticky="ew", pady=2)
                un.grid(row=r, column=2, sticky="w", padx=(4, 0))
            else:
                lab.grid_remove(); w.grid_remove(); un.grid_remove()

    # -- spec ---------------------------------------------------------------
    def _num(self, key, label, optional=False, integer=False):
        s = self.v[key].get().strip().replace(",", ".")
        if not s:
            if optional:
                return None
            raise ValueError(f"Поле «{label}» обязательно для заполнения")
        try:
            return int(s) if integer else float(s)
        except ValueError:
            raise ValueError(f"Поле «{label}» должно быть числом") from None

    def spec(self) -> tg.ThreadSpec:
        prof_label = self.v["profile"].get()
        profile = next(k for k, v in tg.PROFILE_LABELS.items() if v == prof_label)
        std = self.v["standard"].get()
        size = self.v["size"].get() if std != CUSTOM else ""
        d = self._num("diameter", "Диаметр")
        p = self._num("pitch", "Шаг")
        if size:
            d0, p0 = tg.STANDARDS[std][0][size]
            if abs(d - d0) > 1e-6 or abs(p - p0) > 1e-4:
                size = ""  # edited away from the standard size
        part = self.v["part"].get()
        # a nut has no length: its field is hidden, so a blank one mustn't stop it
        length = self._num("length", "Длина резьбы", optional=part == "nut")
        return tg.ThreadSpec(
            part=part, diameter=d, pitch=p, profile=profile,
            starts=self._num("starts", "Заходы", integer=True),
            left_hand=self.v["left"].get(),
            depth=self._num("depth", "Глубина", optional=True),
            clearance=self._num("clearance", "Зазор"),
            length=length if length is not None else tg.ThreadSpec.length,
            shank=self._num("shank", "Гладкая шейка", optional=True) or 0.0,
            head_shape=self.v["head_shape"].get(),
            head_flats=self._num("head_flats", "Ширина головки", optional=True),
            head_height=self._num("head_height", "Высота головки", optional=True),
            nut_shape=self.v["nut_shape"].get(),
            nut_flats=self._num("nut_flats", "Ширина гайки", optional=True),
            nut_height=self._num("nut_height", "Высота гайки", optional=True),
            chamfer=self._num("chamfer", "Фаска", optional=True),
            quality=self.v["quality"].get(), size=size)

    # -- actions ------------------------------------------------------------
    def _work(self, label, fn, done):
        if self.busy:
            return
        try:
            spec = self.spec()
            spec.resolved()
        except (ValueError, StopIteration) as e:
            messagebox.showerror("Генератор резьбы", str(e))
            return
        self.busy = True
        for b in (self.b_prev, self.b_save, self.b_open):
            b.state(["disabled"])
        self.status.configure(text=label)
        self.root.configure(cursor="watch")

        box = []

        def run():
            try:
                box.append((fn(spec), None))
            except Exception as e:  # report anything to the user
                box.append((None, e))

        def poll():
            if box:
                finish(*box[0])
            else:
                self.root.after(50, poll)

        def finish(res, err):
            self.busy = False
            self.b_save.state(["!disabled"])
            self._refresh_sc()
            self.root.configure(cursor="")
            if err:
                self.status.configure(text="Ошибка")
                messagebox.showerror("Генератор резьбы", str(err))
            else:
                done(res)

        threading.Thread(target=run, daemon=True).start()
        self.root.after(50, poll)

    def _describe(self, res):
        lines = []
        for p in res["parts"]:
            sx, sy, sz = p["size_mm"]
            ok = "ОК" if p["closed"] else "ВНИМАНИЕ: " + p["check"]
            lines.append(f"{os.path.basename(p['file'])}:  {sx:g} × {sy:g} × {sz:g} мм,  "
                         f"{p['volume_mm3'] / 1000:.2f} см³,  {p['triangles']:,} треуг.,  {ok}")
        s = res["spec"]
        lines.append(f"Ø{s['diameter']:g} мм, шаг {s['pitch']:g} мм, глубина {s['depth']:.3g} мм, "
                     f"зазор {s['clearance']:g} мм" + (", левая" if s["left_hand"] else ""))
        return "\n".join(lines)

    def preview(self):
        tmp = os.path.join(tempfile.gettempdir(), "solidcraft_threadgen_preview")

        w = max(320, self.canvas.winfo_width() - 4)
        h = max(260, self.canvas.winfo_height() - 4)

        def fn(spec):
            res = tg.generate(spec, tmp, design=True)
            res["png"] = tg.snapshot(res["design"], os.path.join(tmp, "preview.png"), w, h)
            return res

        def done(res):
            self.preview_img = tk.PhotoImage(file=res["png"])
            self.canvas.configure(image=self.preview_img, text="")
            self.info.configure(text=self._describe(res))
            self.status.configure(text="Предпросмотр готов")

        self._work("Построение предпросмотра…", fn, done)

    def _out_dir(self):
        """The output folder, remembered so the face tab's 3MF export uses it too."""
        out = self.v["out"].get().strip() or DEFAULT_OUT
        if out != tg.load_settings().get("out_dir"):
            try:
                tg.save_settings(out_dir=out)
            except OSError:
                pass  # remembering it is a convenience
        return out

    def save(self):
        out = self._out_dir()

        def done(res):
            self.info.configure(text=self._describe(res))
            self.status.configure(text=f"Сохранено в {out}")
            if sys.platform == "win32":
                try:
                    os.startfile(out)
                except OSError:
                    pass  # saved; showing the folder is a convenience

        self._work("Сохранение…", lambda spec: tg.generate(spec, out), done)

    def open_sc(self):
        out = self._out_dir()

        def fn(spec):
            res = tg.generate(spec, out, design=True)
            tg.open_in_solidcraft(res["design"])
            return res

        def done(res):
            self.info.configure(text=self._describe(res))
            self.status.configure(text=f"Открыто {os.path.basename(res['design'])} в SolidCraft")

        self._work("Открытие в SolidCraft…", fn, done)


class ThreadDiagram(tk.Canvas):
    """A to-scale section through a bolt and nut with the current settings.

    Two pitches of the ISO basic profile along the axis: the nut on top, the bolt
    below, the gap between them coloured. Each setting has its own mark (pitch,
    height, grip, tolerance gap, nominal diameter); the one being hovered or
    edited is drawn in the accent colour."""

    def __init__(self, parent):
        self.s = float(parent.tk.call("tk", "scaling")) / (96 / 72)  # 1 at 96 dpi
        self.W, self.H = int(430 * self.s), int(222 * self.s)
        super().__init__(parent, width=self.W, height=self.H, highlightthickness=0,
                         background=PAL["bg"])

    def _font(self, on, size=8):
        return ("Segoe UI", size, "bold" if on else "normal")

    def draw(self, d, p, o, height, key=None):
        s, P = self.s, p
        self.delete("all")
        geo_b = sc_live.thread_geometry(d, p, o, False, height)
        geo_n = sc_live.thread_geometry(d, p, o, True, height)
        R = d / 2
        h0 = sc_live.ISO_HEIGHT * p
        trim = (1 - height) * h0
        b_crest = R - o / 2 - trim            # shaft surface
        n_crest = R + o / 2 - h0 + trim       # hole surface

        def basic(z):  # ISO basic profile: crest flat P/8 at R, root flat P/4 at R - h0
            u = z % P
            u = min(u, P - u)
            if u <= P / 16:
                return R
            if u <= 0.375 * P:
                return R - (u - P / 16) * h0 / (0.3125 * P)
            return R - h0

        x0, x1 = 46 * s, self.W - 158 * s           # plot area
        y0, y1 = 10 * s, self.H - 58 * s
        z0, z1 = -0.7 * P, 1.7 * P
        r_lo, r_hi = R - o / 2 - h0 - 0.45 * h0, R + o / 2 + 0.45 * h0
        X = lambda z: x0 + (z - z0) / (z1 - z0) * (x1 - x0)
        Y = lambda r: y0 + (r_hi - r) / (r_hi - r_lo) * (y1 - y0)
        on = lambda k: key == k or (key == "size" and k in ("diameter", "pitch"))
        col = lambda k: PAL["accent"] if on(k) else PAL["dim"]

        # the gap is what shows between the two parts
        self.create_rectangle(x0, y0, x1, y1, fill=PAL["gap"] if on("tolerance") else PAL["gap_dim"],
                              outline="")
        n = 240
        zs = [z0 + (z1 - z0) * i / n for i in range(n + 1)]
        nut = [(X(z), Y(max(basic(z) + o / 2, n_crest))) for z in zs]
        bolt = [(X(z), Y(min(basic(z) - o / 2, b_crest))) for z in zs]
        self.create_polygon([(x0, y0)] + nut + [(x1, y0)], fill=PAL["nut"], outline=PAL["line"])
        self.create_polygon([(x0, y1)] + bolt + [(x1, y1)], fill=PAL["bolt"], outline=PAL["line"])
        self.create_text(x0 + 5 * s, y0 + 4 * s, text="гайка / отверстие", anchor="nw",
                         fill=PAL["nut_text"], font=self._font(False))
        self.create_text(x0 + 5 * s, y1 - 4 * s, text="болт / вал", anchor="sw",
                         fill=PAL["bolt_text"], font=self._font(False))

        # nominal diameter
        yR = Y(R)
        self.create_line(x0 - 6 * s, yR, x1, yR, fill=col("diameter"), dash=(3, 3),
                         width=2 if on("diameter") else 1)
        self.create_text(x0 - 8 * s, yR, text=f"Ø{d:g}", anchor="e", fill=col("diameter"),
                         font=self._font(on("diameter")))

        # pitch: crest to crest, under the drawing
        yp = y1 + 14 * s
        for z in (0, P):
            self.create_line(X(z), Y(b_crest), X(z), yp + 4 * s, fill=col("pitch"), dash=(2, 3))
        self.create_line(X(0), yp, X(P), yp, fill=col("pitch"), arrow="both",
                         width=2 if on("pitch") else 1)
        self.create_text((X(0) + X(P)) / 2, yp + 3 * s, text=f"шаг {p:g} мм", anchor="n",
                         fill=col("pitch"), font=self._font(on("pitch")))

        # height of the bolt's teeth, and the grip between the parts, on the right
        xa, xb, xt = x1 + 12 * s, x1 + 24 * s, x1 + 34 * s
        b_root = R - o / 2 - h0
        for r in (b_root, b_crest):
            self.create_line(X(P * 1.5), Y(r), xa + 4 * s, Y(r), fill=col("height"), dash=(2, 3))
        self.create_line(xa, Y(b_root), xa, Y(b_crest), fill=col("height"), arrow="both",
                         width=2 if on("height") else 1)
        self.create_text(xt, Y(b_root), text=f"высота {height * h0:.2f} мм ({height:.0%})",
                         anchor="sw", fill=col("height"), font=self._font(on("height")))
        grip = b_crest - n_crest
        gcol = PAL["err"] if grip < 0.3 * h0 else col("height")
        if grip > 0:
            self.create_line(X(P * 1.1), Y(n_crest), xb + 4 * s, Y(n_crest), fill=gcol, dash=(2, 3))
            self.create_line(xb, Y(n_crest), xb, Y(b_crest), fill=gcol, width=3)
            self.create_text(xt, (Y(n_crest) + Y(b_crest)) / 2, text=f"зацепл. {grip:.2f} мм",
                             anchor="w", fill=gcol, font=self._font(on("height")))
        else:
            self.create_text(xt, (y0 + y1) / 2, text="нет зацепления!", anchor="w", fill=PAL["err"],
                             font=self._font(True))

        # tolerance: the gap on a flank
        zf = 0.22 * P
        yf = (Y(basic(zf) + o / 2) + Y(basic(zf) - o / 2)) / 2
        self.create_line(X(zf), yf, x1 + 8 * s, y0 + 8 * s, fill=col("tolerance"))
        tol = sc_live.tolerance_class(o)
        self.create_text(x1 + 10 * s, y0 + 8 * s, text=f"зазор {tol}", anchor="w",
                         fill=col("tolerance"), font=self._font(on("tolerance")))

        # what the thread is cut as
        cut = (f"болт {geo_b['designation']}"
               + (f" на Ø{geo_b['surface']:.3g}" if geo_b["surface"] else "")
               + f"   ·   отверстие {geo_n['designation']}"
               + (f" в Ø{geo_n['surface']:.3g}" if geo_n["surface"] else f" в Ø{d - p:g}"))
        self.create_text(4 * s, self.H - 2 * s, text=cut, anchor="sw", fill=PAL["dim"],
                         font=self._font(False, 7))
        if on("length"):
            self.create_text(x1, y1 + 14 * s, text="длина вдоль оси →", anchor="ne",
                             fill=PAL["accent"], font=self._font(True))


class FaceTab(ttk.Frame):
    """Cuts a thread with print clearance into the face selected in SolidCraft."""

    # SolidCraft's Thread cuts 60° threads from an "M<diameter>x<pitch>" designation,
    # so ISO metric and UNC sizes work; trapezoidal ones don't.
    STANDARDS = (tg.PRINTED, "ISO metric coarse", "ISO metric fine", "UNC (inch)")
    # CustomThreads' tolerance classes: O.2 = 0.2 mm off each diameter of this part
    TOLERANCES = ("O.0  туго", "O.1", "O.15", "O.2", "O.25", "O.3", "O.35", "O.4", "O.8  свободно")
    HEIGHTS = ("100%  полный", "95%", "90%", "85%", "80%", "75%", "70%  низкий")

    def __init__(self, root: tk.Tk, parent):
        super().__init__(parent, padding=12)
        self.root = root
        self.v = {}
        self.busy = False
        self.face = None  # the face "Use selected face" read
        self._labels = {}  # setting -> its label, for tooltips
        self.columnconfigure(2, weight=1)
        var = lambda k, val="", kind=tk.StringVar: self.v.setdefault(k, kind(value=val))

        ttk.Label(self, text="1.  В SolidCraft выберите цилиндрическую грань вала или стенку отверстия.",
                  wraplength=360, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
        self.b_use = ttk.Button(self, text="Использовать выбранную грань", command=self.use_face)
        self.b_use.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 2))
        Tip(self.b_use, "Считывает выбранную в SolidCraft грань (вал или внутреннюю\n"
                        "поверхность отверстия): её диаметр, длину и подходящий размер резьбы.\n"
                        "Для стандарта 3D-печати сохраняется выбранный вами шаг.\n"
                        "Сама модель при этом не изменяется.")
        self.face_lbl = ttk.Label(self, text="Грань ещё не выбрана.", foreground=PAL["dim"],
                                  wraplength=360, justify="left")
        self.face_lbl.grid(row=2, column=0, columnspan=3, sticky="w", pady=(0, 10))

        ttk.Label(self, text="2.  Выберите параметры резьбы.").grid(row=3, column=0, columnspan=3, sticky="w")
        r = 4
        std = ttk.Combobox(self, textvariable=var("standard", tg.PRINTED),
                           values=self.STANDARDS, state="readonly", width=36)
        std.bind("<<ComboboxSelected>>", lambda e: self._on_standard())
        self._row(r, "Стандарт", std); r += 1
        std.grid_configure(columnspan=2)  # wide: keep the unit column close to the fields
        self._tip(std, "3D-printed metric: профиль ISO 60° с шагом 1, 1.25, 1.5, 1.75, 2, 2.5,\n"
                       "3.5 или 5 мм для любого диаметра (по CustomThreads). Крупный шаг\n"
                       "хорошо печатается даже слоем 0.2–0.3 мм; шаг 1 мм требует высокой\n"
                       "точности принтера, а 1.25–1.75 мм — промежуточные варианты.\n"
                       "Стандартные размеры ISO подходят под металлические винты.")
        self.size_cb = ttk.Combobox(self, textvariable=var("size", "M8x1.5"), width=20)
        self._row(r, "Размер", self.size_cb, "диаметр × шаг, мм", key="size"); r += 1
        self._tip(self.size_cb, "M8x1: диаметр 8 мм, шаг между витками 1 мм.\n"
                          "Больший шаг даёт более глубокие и крупные витки.\n"
                          "Выберите из списка или введите свой, например M9x1.5.\n"
                          "При выборе новой грани выбранный шаг сохраняется.")
        cl = ttk.Combobox(self, textvariable=var("tolerance", "O.2"), values=self.TOLERANCES, width=12)
        self._row(r, "Допуск", cl, "O.2 = 0.2 мм по диаметру", key="tolerance"); r += 1
        self._tip(cl, "Насколько деталь свободнее номинала по диаметру\n"
                "(классы CustomThreads): болт уменьшается на это значение,\n"
                "а отверстие увеличивается. Для печатного болта и гайки задайте обоим.\n"
                "Начните с O.2 для обеих деталей; O.25–O.35, если туговато, O.4 — если\n"
                "закручивается с трудом, O.15 или O.1 — если слишком свободно.\n"
                "Можно ввести и любое число в мм, например 0.3.")
        ht = ttk.Combobox(self, textvariable=var("height", "85%"), values=self.HEIGHTS, width=12)
        self._row(r, "Высота профиля", ht, "насколько выступают витки", key="height"); r += 1
        self._tip(ht, "Усечённые витки с плоской вершиной: вал предварительно делается тоньше,\n"
                "а отверстие шире перед нарезкой резьбы, поэтому зубья выступают меньше.\n"
                "Боковые стенки витков остаются на месте, так что болт и гайка с одинаковой\n"
                "высотой профиля подходят друг к другу, но глубина зацепления меньше.\n"
                "Используйте одинаковое значение для обеих деталей. 80% — хороший вариант\n"
                "низкого профиля; при 70% глубина зацепления примерно вчетверо меньше, чем при 100%.")
        ln = ttk.Entry(self, textvariable=var("length", ""), width=12)
        self._row(r, "Длина", ln, "мм (пусто = вся грань)", key="length"); r += 1
        self._tip(ln, "Длина нарезаемого участка вдоль оси в мм.\n"
                      "Если оставить пустым, резьба нарежется по всей длине грани.\n"
                      "Укороченная резьба начинается от свободного края грани, оставляя\n"
                      "остальную часть гладкой (как шейка под головкой болта).")

        self.diagram = ThreadDiagram(self)
        self.diagram.grid(row=r, column=0, columnspan=3, sticky="w", pady=(10, 0)); r += 1
        for k in ("size", "tolerance", "height"):
            self.v[k].trace_add("write", lambda *a: self._redraw())

        self.b_add = ttk.Button(self, text="Нарезать резьбу", command=self.add, style="Accent.TButton")
        self.b_add.grid(row=r, column=0, columnspan=3, sticky="w", pady=(12, 4)); r += 1
        Tip(self.b_add, "Нарезает смоделированную резьбу на выбранной грани в SolidCraft\n"
                        "(операция в дереве построения, например «External M8x1 O.2 85%»).\n"
                        "Если диаметр вала или отверстия нужно предварительно изменить, добавляется\n"
                        "второй шаг в общей папке. Отменяется через Ctrl+Z в SolidCraft.")
        self.status = ttk.Label(self, text="", wraplength=420, justify="left")
        self.status.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1

        ttk.Separator(self).grid(row=r, column=0, columnspan=3, sticky="ew", pady=(12, 8)); r += 1
        ttk.Label(self, text="3.  Экспорт для печати с исправлением сетки средствами Windows.").grid(
            row=r, column=0, columnspan=3, sticky="w"); r += 1
        exp = ttk.Frame(self)
        exp.grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0)); r += 1
        self.b_export = ttk.Button(exp, text="Экспорт исправленного 3MF", command=self.export)
        self.b_export.grid(row=0, column=0, sticky="w")
        Tip(self.b_export, "Сохраняет выбранное тело (или все тела, если ничего не выбрано)\n"
                           "в формат 3MF и запускает встроенное восстановление моделей Windows\n"
                           "(как в 3D Builder и функции «Исправить модель» в слайсерах):\n"
                           "закрывает дыры, чинит вывернутые и пересекающиеся треугольники.\n"
                           "Проект в SolidCraft не меняется. Сохраняется в папку со вкладки STL.")
        sl = ttk.Checkbutton(exp, text="Открыть в слайсере", variable=var("open_slicer", True, tk.BooleanVar))
        sl.grid(row=0, column=1, sticky="w", padx=(12, 0))
        Tip(sl, "После экспорта сразу открывает файл 3MF в программе, назначенной\n"
                "в Windows для файлов .3mf (обычно это ваш слайсер).")
        top = ttk.Checkbutton(self, text="Поверх всех окон", variable=var("ontop", True, tk.BooleanVar),
                              command=lambda: root.attributes("-topmost", self.v["ontop"].get()))
        top.grid(row=r, column=0, columnspan=3, sticky="w", pady=(12, 0))
        Tip(top, "Удерживает это окно поверх SolidCraft, чтобы вы могли\n"
                 "выбирать грани и нарезать резьбу, не переключаясь между окнами.")
        root.attributes("-topmost", True)
        self._focus_key = None
        self._on_standard()
        self._redraw()

    def _tip(self, widget, text):
        """A tooltip on a setting and on its label."""
        Tip(widget, text)
        if widget in self._labels:
            Tip(self._labels[widget], text)

    def _row(self, r, label, widget, unit="", key=None):
        lab = ttk.Label(self, text=label)
        self._labels[widget] = lab
        lab.grid(row=r, column=0, sticky="w", pady=2, padx=(0, 8))
        widget.grid(row=r, column=1, sticky="w", pady=2)
        parts = [lab, widget]
        if unit:
            un = ttk.Label(self, text=unit, foreground=PAL["dim"])
            un.grid(row=r, column=2, sticky="w", padx=(4, 0))
            parts.append(un)
        if key:  # point at this setting in the drawing while hovered or edited
            for w in parts:
                w.bind("<Enter>", lambda e, k=key: self._redraw(k), add="+")
                w.bind("<Leave>", lambda e: self._redraw(self._focus_key), add="+")
            widget.bind("<FocusIn>", lambda e, k=key: (setattr(self, "_focus_key", k),
                                                       self._redraw(k)), add="+")
            widget.bind("<FocusOut>", lambda e: (setattr(self, "_focus_key", None),
                                                 self._redraw()), add="+")

    def _height(self):
        """"80%" (or "80%  low") -> 0.8."""
        s = (self.v["height"].get().split() or [""])[0].rstrip("%").replace(",", ".")
        try:
            x = float(s)
        except ValueError:
            raise ValueError("Высота профиля должна быть указана в процентах, например 80%") from None
        if not 50 <= x <= 100:
            raise ValueError("Высота профиля должна быть от 50% до 100%")
        return x / 100

    SIZE_RE = re.compile(r"^\s*M?\s*(\d+(?:[.,]\d+)?)\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*$", re.IGNORECASE)

    def _size(self):
        """(diameter, pitch) of the Size field: a size from a list, or typed as M9x1.5."""
        name = self.v["size"].get().strip()
        for std in (self.v["standard"].get(),) + self.STANDARDS:
            table = tg.STANDARDS[std][0]
            if name in table:
                return table[name]
        m = self.SIZE_RE.match(name)
        if not m:
            raise ValueError("Выберите размер из списка или введите в формате M9x1.5")
        d, p = (float(g.replace(",", ".")) for g in m.groups())
        if d <= 0 or p <= 0 or p >= d:
            raise ValueError("Диаметр должен быть больше шага, например M9x1.5")
        return d, p

    def _redraw(self, key=None):
        try:
            d, p = self._size()
            o = self._tolerance()
            h = self._height()
        except (ValueError, KeyError):
            return  # half-typed value: keep the last drawing
        self.diagram.draw(d, p, o, h, key)

    def _on_standard(self):
        table, _ = tg.STANDARDS[self.v["standard"].get()]
        self.size_cb.configure(values=list(table))
        if self.v["size"].get() in table:
            return
        try:  # the size in this standard nearest to the current diameter
            d = self._size()[0]
        except ValueError:
            d = 8.0
        self.v["size"].set(min(table, key=lambda n: abs(table[n][0] - d)))

    def _pick_size(self, d, p, face_d=None, internal=False):
        """Select the size for the face SolidCraft measured."""
        if self.v["standard"].get() == tg.PRINTED and face_d:
            try:
                pitch = self._size()[1]
            except ValueError:
                pitch = 1.5
            if pitch not in tg.PRINTED_PITCHES:
                pitch = 1.5
            names = [f"M{round(face_d)}x{pitch:g}"]
            if internal:
                tap = f"M{round(face_d + pitch)}x{pitch:g}"
                names = names + [tap] if abs(face_d - round(face_d)) < 0.05 else [tap]
            for name in names:
                if name in tg.PRINTED_METRIC:
                    self.v["size"].set(name)
                    return
        for std in self.STANDARDS[1:]:
            for name, (d0, p0) in tg.STANDARDS[std][0].items():
                if abs(d0 - d) < 0.01 and abs(p0 - p) < 0.001:
                    self.v["standard"].set(std)
                    self._on_standard()
                    self.v["size"].set(name)
                    return
        self.v["size"].set(f"M{d:g}x{p:g}")

    def _num(self, key, label, optional=False):
        s = self.v[key].get().strip().replace(",", ".")
        if not s and optional:
            return None
        try:
            x = float(s)
        except ValueError:
            raise ValueError(f"Поле «{label}» должно быть числом") from None
        if x <= 0:
            raise ValueError(f"Поле «{label}» должно быть больше 0")
        return x

    def _tolerance(self):
        """The diameter offset: "O.2" (or "O.2  tight") -> 0.2; a plain number is mm."""
        s = (self.v["tolerance"].get().split() or [""])[0].replace(",", ".")
        if s[:1] in ("O", "o"):
            s = "0" + s[1:]
        try:
            x = float(s)
        except ValueError:
            raise ValueError("Допуск должен быть классом вроде O.2 или числом в мм") from None
        if x < 0:
            raise ValueError("Допуск не может быть отрицательным")
        return x

    def _bg(self, label, fn, done):
        if self.busy:
            return
        self.busy = True
        for b in (self.b_use, self.b_add, self.b_export):
            b.state(["disabled"])
        self.status.configure(text=label, foreground="")
        box = []

        def run():
            try:
                with sc_live.Client() as c:
                    box.append((fn(c), None))
            except Exception as e:  # shown to the user
                box.append((None, e))

        def poll():
            if not box:
                self.root.after(80, poll)
                return
            self.busy = False
            for b in (self.b_use, self.b_add, self.b_export):
                b.state(["!disabled"])
            res, err = box[0]
            if err:
                self.status.configure(text=str(err), foreground=PAL["err"])
            else:
                done(res)

        threading.Thread(target=run, daemon=True).start()
        self.root.after(80, poll)

    @staticmethod
    def _describe(info):
        kind = "Отверстие" if info["internal"] else "Вал"
        length = abs(info["end"] - info["start"])  # start and end run along the axis, either way
        size = f"Ø{info['face_diameter']:.4g} мм, " if info.get("face_diameter") else ""
        return (f"{kind} на {info['body']}: {size}длина {length:g} мм "
                f"(по ISO это {info['designation']}).")

    def _hint(self, info):
        """For a hole: the drill the chosen thread wants (diameter - pitch)."""
        if not info.get("internal") or not info.get("face_diameter"):
            return ""
        try:
            d, p = self._size()
        except ValueError:
            return ""
        want = d - p
        have = info["face_diameter"]
        # near the tap drill, or at the nominal size, which SolidCraft narrows itself
        if abs(have - want) < 0.3 or abs(have - d) < 0.3:
            return ""
        return (f" Подсказка: для резьбы {self.v['size'].get() or 'этого размера'} отверстие должно быть "
                f"около Ø{want:g} мм; сейчас оно Ø{have:.4g} мм"
                + (", поэтому профиль витков будет неполным." if have > want else "."))

    def use_face(self):
        def fn(c):
            face = sc_live.selected_face(c)
            info = sc_live.probe_face(c, face)
            info["face"] = face
            return info

        def done(info):
            self.face = info["face"]
            self._pick_size(info["major_diameter"], info["pitch"],
                            info.get("face_diameter"), info["internal"])
            self.face_lbl.configure(text=self._describe(info) + self._hint(info), foreground="")
            self.status.configure(text="")

        self._bg("Чтение выбранной грани…", fn, done)

    def add(self):
        try:
            d, p = self._size()
            offset = self._tolerance()
            height = self._height()
            length = self._num("length", "Длина", optional=True)
        except ValueError as e:
            self.status.configure(text=str(e), foreground=PAL["err"])
            return
        if offset > p / 2:
            self.status.configure(text=f"Допуск для этого шага не может превышать {p / 2:g} мм.",
                                  foreground=PAL["err"])
            return

        remembered = self.face

        def fn(c):
            # the face selected now, else the one from "Use selected face"
            try:
                face = sc_live.selected_face(c)
            except RuntimeError:
                if not remembered:
                    raise
                face = remembered
            info = sc_live.probe_face(c, face)
            res = sc_live.add_thread(c, face, d, p, offset, info["internal"], length,
                                     height=height, info=info)
            res["info"] = info
            return res

        def done(res):
            self.face = None  # the thread replaced that face
            self.face_lbl.configure(text=self._describe(res["info"]), foreground="")
            how = f"нарезана как {res['designation']}"
            if res.get("surface"):
                kind = "отверстие" if res["info"]["internal"] else "вал"
                how += f", диаметр ({kind}) предварительно изменён на Ø{res['surface']:.3g} мм"
            undo = "дважды Ctrl+Z" if res.get("steps", 1) > 1 else "Ctrl+Z"
            self.status.configure(
                text=f"Добавлено «{res['name']}» ({how}). Для отмены нажмите {undo} в SolidCraft. "
                     "Выберите другую грань, чтобы продолжить.",
                foreground=PAL["ok"])

        self._bg("Нарезка резьбы… (несколько секунд)", fn, done)

    def export(self):
        out_dir = tg.load_settings().get("out_dir") or DEFAULT_OUT
        open_slicer = self.v["open_slicer"].get()

        def fn(c):
            sel = (c.call("ui.selection") or {}).get("selection") or []
            bodies = sorted({s["body"] for s in sel if s.get("body")})
            doc = c.call("document.inspect", {"timeline": False, "bodies": False}) or {}  # the name only
            name = str(doc.get("name") or doc.get("title") or "design")
            stem = "".join(ch if ch.isalnum() or ch in "-_ ." else "_" for ch in
                           (name + ("_" + "_".join(bodies) if bodies else ""))).strip() or "design"
            os.makedirs(out_dir, exist_ok=True)
            raw = os.path.join(tempfile.gettempdir(), "threadgen_export_raw.3mf")
            params = {"path": raw, "format": "3mf"}
            if bodies:
                params["bodies"] = bodies
            c.execute("file.save_mesh", params)
            dst = os.path.join(out_dir, f"{stem}_repaired.3mf")
            k = 2
            while os.path.exists(dst):
                dst = os.path.join(out_dir, f"{stem}_repaired ({k}).3mf")
                k += 1
            res = repair.repair_file(raw, dst)
            res["bodies"] = bodies
            return res

        def done(res):
            b, a = res["before"], res["after"]
            what = ", ".join(res["bodies"]) if res["bodies"] else "все тела"
            if b["problems"]:
                fixed = (f"найдено проблем: {b['problems']} "
                         f"(открытых рёбер: {b['open_edges']}, вывернутых: {b['flipped_edges']}, "
                         f"неманифолдных: {b['non_manifold_edges']}), осталось: {a['problems']}")
            else:
                fixed = "дыр и вывернутых полигонов не найдено"
            cleaned = res["windows"]["triangles_before"] - res["windows"]["triangles_after"]
            if cleaned:
                fixed += f"; Windows очистила треугольников: {cleaned:,}"
            self.status.configure(
                text=f"Экспортировано ({what}) в {os.path.basename(res['path'])}: {fixed}.",
                foreground=PAL["err"] if a["problems"] else PAL["ok"])
            if open_slicer and sys.platform == "win32":
                try:
                    os.startfile(res["path"])  # the app 3MF files open with, usually the slicer
                except OSError as e:
                    self.status.configure(text=self.status.cget("text") + f" (не удалось открыть файл: {e})")

        self._bg("Экспорт и восстановление… (может занять некоторое время)", fn, done)


def run_gui():
    if sys.platform == "win32":
        try:  # crisp text on high-DPI screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    theme.apply(root)  # dark or light, as SolidCraft (or Windows) is
    root.title(f"Генератор резьбы SolidCraft {tg.__version__}")
    icon = os.path.join(HERE, "icon.ico")
    if os.path.isfile(icon):
        try:
            root.iconbitmap(icon)
        except tk.TclError:
            pass
    root.columnconfigure(0, weight=1)
    root.rowconfigure(0, weight=1)
    tabs = ttk.Notebook(root)
    tabs.grid(sticky="nsew")
    face = FaceTab(root, tabs)
    parts = App(root, tabs)
    tabs.add(face, text="Нарезать резьбу в SolidCraft")
    tabs.add(parts, text="Создать детали (STL)")
    # window size per tab: the face panel opens small, beside SolidCraft
    root.update_idletasks()
    sizes = {0: f"{face.winfo_reqwidth() + 40}x{face.winfo_reqheight() + 70}"}
    root.geometry(sizes[0])

    def on_tab(_):
        cur = tabs.index("current")
        root.attributes("-topmost", cur == 0 and face.v["ontop"].get())
        root.minsize(*((300, 300) if cur == 0 else (900, 560)))
        if sizes.get(cur):
            root.geometry(sizes[cur])
        elif cur == 1:
            root.geometry("")  # natural size of the parts tab

    ready = []  # sizes seen while the window first appears are not the user's

    def remember(_):
        if ready and root.state() == "normal":
            sizes[tabs.index("current")] = f"{root.winfo_width()}x{root.winfo_height()}"

    tabs.bind("<<NotebookTabChanged>>", on_tab)
    root.bind("<Configure>", lambda e: e.widget is root and remember(e))

    def settle():
        root.geometry(sizes[0])
        root.after(300, lambda: ready.append(True))

    root.after(200, settle)
    root.mainloop()


if __name__ == "__main__":
    run_gui()
