"""
app.py - Graphical user interface and main execution flow.

GasFinder: find the cheapest gas station in any Korean district
using the Korea National Oil Corporation 'Opinet' open API.
"""
import logging
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import customtkinter as ctk
import tkintermapview

import collector
import config
import processor as proc

logging.basicConfig(filename=str(config.LOG_PATH), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

# ---------------------------------------------------------------- palette
C = {
    "bg": ("#F3F5F9", "#0F1218"),
    "panel": ("#FFFFFF", "#171B24"),
    "card": ("#F7F8FB", "#1E2430"),
    "border": ("#E3E7EE", "#2A3140"),
    "text": ("#141821", "#E8ECF3"),
    "muted": ("#6B7280", "#8B93A3"),
    "green": "#22C55E",
    "red": "#EF4444",
    "accent": config.ACCENT,
}


def font(size=13, weight="normal"):
    return ctk.CTkFont(family=config.FONT_FAMILY, size=size, weight=weight)


def mode_color(pair):
    """Pick the light/dark variant of a colour tuple for plain tk widgets."""
    if isinstance(pair, str):
        return pair
    return pair[1] if ctk.get_appearance_mode() == "Dark" else pair[0]


# ========================================================================
# Small reusable widgets
# ========================================================================
class StatCard(ctk.CTkFrame):
    def __init__(self, master, title, icon=""):
        super().__init__(master, fg_color=C["card"], corner_radius=14,
                         border_width=1, border_color=C["border"])
        ctk.CTkLabel(self, text=f"{icon}  {title}".strip(), font=font(12),
                     text_color=C["muted"]).pack(anchor="w", padx=16, pady=(14, 0))
        self.value = ctk.CTkLabel(self, text="-", font=font(24, "bold"), text_color=C["text"])
        self.value.pack(anchor="w", padx=16)
        self.sub = ctk.CTkLabel(self, text="", font=font(11), text_color=C["muted"],
                                wraplength=220, justify="left")
        self.sub.pack(anchor="w", padx=16, pady=(0, 14))

    def set(self, value, sub="", color=None):
        self.value.configure(text=value, text_color=color or C["text"])
        self.sub.configure(text=sub)


class AvgChip(ctk.CTkFrame):
    """Nationwide average price chip shown in the header."""

    def __init__(self, master, label):
        super().__init__(master, fg_color=C["card"], corner_radius=12,
                         border_width=1, border_color=C["border"])
        ctk.CTkLabel(self, text=label, font=font(11), text_color=C["muted"]).pack(side="left", padx=(12, 6), pady=8)
        self.price = ctk.CTkLabel(self, text="-", font=font(14, "bold"), text_color=C["text"])
        self.price.pack(side="left")
        self.diff = ctk.CTkLabel(self, text="", font=font(11, "bold"))
        self.diff.pack(side="left", padx=(6, 12))

    def set(self, price, diff):
        self.price.configure(text=proc.format_price(price))
        if diff is None:
            self.diff.configure(text="")
        elif diff > 0:
            self.diff.configure(text=f"▲{diff:.2f}", text_color=C["red"])
        elif diff < 0:
            self.diff.configure(text=f"▼{abs(diff):.2f}", text_color=C["green"])
        else:
            self.diff.configure(text="—", text_color=C["muted"])


# ========================================================================
# Main application
# ========================================================================
class GasFinderApp(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode(config.APPEARANCE_MODE)
        ctk.set_default_color_theme("blue")
        super().__init__()
        self.title(config.APP_TITLE)
        self.geometry(config.WINDOW_SIZE)
        self.minsize(1150, 720)
        self.configure(fg_color=C["bg"])

        self.db = proc.Database()
        self.rows = []              # current data (before filter/sort)
        self.view_rows = []         # rows shown in the list
        self.markers = []
        self.selected_id = None
        self.current_area = None    # (area_code, label)
        self.search_ids = None      # ids when the list shows a name-search result
        self.sido_map = {v: k for k, v in config.SIDO.items()}
        self.district_map = {}

        self._build_header()
        self._build_statusbar()
        self._build_sidebar()
        self._build_main()
        self._style_treeview()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._startup)

    # ------------------------------------------------------------ layout
    def _build_header(self):
        bar = ctk.CTkFrame(self, fg_color=C["panel"], corner_radius=0, height=70)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        logo = ctk.CTkFrame(bar, fg_color="transparent")
        logo.pack(side="left", padx=20)
        ctk.CTkLabel(logo, text="⛽", font=font(30)).pack(side="left", padx=(0, 10))
        titles = ctk.CTkFrame(logo, fg_color="transparent")
        titles.pack(side="left")
        ctk.CTkLabel(titles, text="GasFinder", font=font(22, "bold"), text_color=C["accent"]).pack(anchor="w")
        ctk.CTkLabel(titles, text="Cheapest gas stations in Korea · powered by Opinet",
                     font=font(11), text_color=C["muted"]).pack(anchor="w")

        chips = ctk.CTkFrame(bar, fg_color="transparent")
        chips.pack(side="right", padx=20)
        ctk.CTkLabel(chips, text="National avg today", font=font(11),
                     text_color=C["muted"]).pack(side="left", padx=(0, 8))
        self.chips = {}
        for code, label in (("B027", "Gasoline"), ("D047", "Diesel"), ("K015", "LPG")):
            chip = AvgChip(chips, label)
            chip.pack(side="left", padx=4)
            self.chips[code] = chip

    def _section(self, parent, text):
        ctk.CTkLabel(parent, text=text.upper(), font=font(11, "bold"),
                     text_color=C["muted"]).pack(anchor="w", padx=18, pady=(16, 6))

    def _build_sidebar(self):
        side = ctk.CTkScrollableFrame(self, width=290, fg_color=C["panel"], corner_radius=0)
        side.pack(side="left", fill="y")
        pad = {"padx": 18, "pady": 4, "fill": "x"}

        # Region
        self._section(side, "📍 Region")
        self.sido_var = ctk.StringVar(value=config.SIDO["01"])
        self.sido_box = ctk.CTkOptionMenu(side, values=list(config.SIDO.values()), variable=self.sido_var,
                                          command=self._on_sido_change, font=font(13),
                                          dropdown_font=font(13), fg_color=C["card"],
                                          button_color=C["accent"], button_hover_color=config.ACCENT_HOVER,
                                          text_color=C["text"])
        self.sido_box.pack(**pad)
        self.district_var = ctk.StringVar(value="Loading districts…")
        self.district_box = ctk.CTkOptionMenu(side, values=["Loading districts…"], variable=self.district_var,
                                              font=font(13), dropdown_font=font(13), fg_color=C["card"],
                                              button_color=C["accent"], button_hover_color=config.ACCENT_HOVER,
                                              text_color=C["text"], dynamic_resizing=False)
        self.district_box.pack(**pad)

        # Fuel
        self._section(side, "🛢 Fuel type")
        self.fuel_var = ctk.StringVar(value="Gasoline")
        ctk.CTkOptionMenu(side, values=list(config.FUEL_TYPES.keys()), variable=self.fuel_var,
                          command=lambda _: self._on_fuel_change(), font=font(13), dropdown_font=font(13),
                          fg_color=C["card"], button_color=C["accent"], button_hover_color=config.ACCENT_HOVER,
                          text_color=C["text"]).pack(**pad)

        self.fetch_btn = ctk.CTkButton(side, text="🔍  Find cheapest stations", height=44, corner_radius=12,
                                       font=font(14, "bold"), fg_color=C["accent"],
                                       hover_color=config.ACCENT_HOVER, command=self.fetch_area)
        self.fetch_btn.pack(padx=18, pady=(12, 4), fill="x")

        # Search by name
        self._section(side, "🏷 Search by station name")
        row = ctk.CTkFrame(side, fg_color="transparent")
        row.pack(**pad)
        self.name_entry = ctk.CTkEntry(row, placeholder_text="e.g. 강남, SK, 알뜰", font=font(13), height=34)
        self.name_entry.pack(side="left", fill="x", expand=True)
        self.name_entry.bind("<Return>", lambda e: self.search_name())
        ctk.CTkButton(row, text="Go", width=48, height=34, font=font(13, "bold"),
                      fg_color=C["card"], text_color=C["text"], hover_color=C["border"],
                      border_width=1, border_color=C["border"], command=self.search_name).pack(side="left", padx=(6, 0))

        # Filter & sort
        self._section(side, "🏘 Filter (neighborhood / dong)")
        self.filter_var = ctk.StringVar()
        self.filter_var.trace_add("write", lambda *_: self.refresh_view())
        ctk.CTkEntry(side, textvariable=self.filter_var, placeholder_text="e.g. 역삼동, 대치, GS",
                     font=font(13), height=34).pack(**pad)

        self._section(side, "↕ Sort by")
        self.sort_var = ctk.StringVar(value=config.SORT_OPTIONS[0])
        seg = ctk.CTkSegmentedButton(side, values=["Price ↑", "Price ↓", "Name", "Brand"],
                                     command=self._on_sort, font=font(12),
                                     selected_color=C["accent"], selected_hover_color=config.ACCENT_HOVER)
        seg.set("Price ↑")
        seg.pack(**pad)
        self._sort_labels = dict(zip(["Price ↑", "Price ↓", "Name", "Brand"], config.SORT_OPTIONS))

        # Settings
        self._section(side, "⚙ Settings")
        self.tile_var = ctk.StringVar(value="OpenStreetMap")
        ctk.CTkOptionMenu(side, values=list(config.MAP_TILE_SERVERS.keys()), variable=self.tile_var,
                          command=self._on_tile_change, font=font(12), fg_color=C["card"],
                          button_color=C["border"], text_color=C["text"]).pack(**pad)
        self.mode_switch = ctk.CTkSwitch(side, text="Dark mode", font=font(12),
                                         command=self._toggle_mode, progress_color=C["accent"])
        self.mode_switch.pack(padx=18, pady=8, anchor="w")
        if config.APPEARANCE_MODE == "dark":
            self.mode_switch.select()

        # Storage info
        self._section(side, "💾 Local storage (SQLite)")
        self.db_label = ctk.CTkLabel(side, text="", font=font(11), text_color=C["muted"], justify="left")
        self.db_label.pack(anchor="w", padx=18)
        ctk.CTkButton(side, text="Clear saved data", height=30, font=font(12), fg_color="transparent",
                      border_width=1, border_color=C["border"], text_color=C["muted"],
                      hover_color=C["card"], command=self._clear_cache).pack(padx=18, pady=(8, 20), fill="x")

    def _build_main(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(side="left", fill="both", expand=True, padx=16, pady=(12, 0))

        # Title row
        top = ctk.CTkFrame(main, fg_color="transparent")
        top.pack(fill="x")
        self.list_title = ctk.CTkLabel(top, text="Select a region and press ‘Find’", font=font(20, "bold"),
                                       text_color=C["text"])
        self.list_title.pack(side="left")
        self.updated_label = ctk.CTkLabel(top, text="", font=font(12), text_color=C["muted"])
        self.updated_label.pack(side="right")

        # Summary cards
        cards = ctk.CTkFrame(main, fg_color="transparent")
        cards.pack(fill="x", pady=(10, 10))
        self.card_min = StatCard(cards, "Cheapest", "🏆")
        self.card_avg = StatCard(cards, "Average", "📊")
        self.card_max = StatCard(cards, "Most expensive", "💸")
        self.card_save = StatCard(cards, "Save on a 50L fill-up", "💰")
        for i, c in enumerate((self.card_min, self.card_avg, self.card_max, self.card_save)):
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            cards.grid_columnconfigure(i, weight=1, uniform="cards")

        # Tabs
        self.tabs = ctk.CTkTabview(main, fg_color=C["panel"], corner_radius=14,
                                   segmented_button_selected_color=C["accent"],
                                   segmented_button_selected_hover_color=config.ACCENT_HOVER)
        self.tabs.pack(fill="both", expand=True)
        t_list = self.tabs.add("📋  Stations")
        t_map = self.tabs.add("🗺  Map")
        t_stats = self.tabs.add("📈  Analysis")
        self._build_list_tab(t_list)
        self._build_map_tab(t_map)
        self._build_stats_tab(t_stats)

    def _build_list_tab(self, tab):
        tab.grid_columnconfigure(0, weight=3)
        tab.grid_columnconfigure(1, weight=2, minsize=340)
        tab.grid_rowconfigure(0, weight=1)

        holder = ctk.CTkFrame(tab, fg_color=C["card"], corner_radius=12)
        holder.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=4)
        cols = ("rank", "brand", "name", "price", "address")
        self.tree = ttk.Treeview(holder, columns=cols, show="headings", style="Gas.Treeview",
                                 selectmode="browse")
        heads = {"rank": ("#", 44), "brand": ("Brand", 150), "name": ("Station", 200),
                 "price": ("Price (₩/L)", 110), "address": ("Address", 320)}
        for c in cols:
            title, width = heads[c]
            self.tree.heading(c, text=title, command=lambda c=c: self._sort_by_heading(c))
            self.tree.column(c, width=width, anchor="center" if c in ("rank", "price") else "w",
                             stretch=(c == "address"))
        scroll = ctk.CTkScrollbar(holder, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scroll.pack(side="right", fill="y", pady=8)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", lambda e: self.show_on_map())

        # Detail panel
        self.detail = ctk.CTkScrollableFrame(tab, fg_color=C["card"], corner_radius=12)
        self.detail.grid(row=0, column=1, sticky="nsew", pady=4)
        self._render_detail_placeholder()

    def _build_map_tab(self, tab):
        self.map = tkintermapview.TkinterMapView(tab, corner_radius=12)
        self.map.pack(fill="both", expand=True)
        self.map.set_tile_server(config.MAP_TILE_SERVERS["OpenStreetMap"])
        self.map.set_position(*config.MAP_DEFAULT_CENTER)
        self.map.set_zoom(config.MAP_DEFAULT_ZOOM)
        legend = ctk.CTkFrame(tab, fg_color=C["panel"], corner_radius=10, border_width=1,
                              border_color=C["border"])
        legend.place(relx=0.012, rely=0.985, anchor="sw")
        ctk.CTkLabel(legend, text="🟢 cheapest   🟠 others   🔵 selected   (click a pin for details)",
                     font=font(11), text_color=C["text"]).pack(padx=10, pady=6)

    def _build_stats_tab(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="s")
        tab.grid_rowconfigure(1, weight=1)
        self.stats_text = ctk.CTkLabel(tab, text="Load a region to see the analysis.", font=font(13),
                                       text_color=C["muted"], justify="left", anchor="w")
        self.stats_text.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 8))

        left = ctk.CTkFrame(tab, fg_color=C["card"], corner_radius=12)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        ctk.CTkLabel(left, text="Average price by brand", font=font(14, "bold"),
                     text_color=C["text"]).pack(anchor="w", padx=14, pady=(12, 0))
        self.brand_canvas = tk.Canvas(left, highlightthickness=0, bd=0)
        self.brand_canvas.pack(fill="both", expand=True, padx=10, pady=10)

        right = ctk.CTkFrame(tab, fg_color=C["card"], corner_radius=12)
        right.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        ctk.CTkLabel(right, text="Price ranking", font=font(14, "bold"),
                     text_color=C["text"]).pack(anchor="w", padx=14, pady=(12, 0))
        self.rank_canvas = tk.Canvas(right, highlightthickness=0, bd=0)
        self.rank_canvas.pack(fill="both", expand=True, padx=10, pady=10)

        self.brand_canvas.bind("<Configure>", lambda e: self._draw_charts())
        self.rank_canvas.bind("<Configure>", lambda e: self._draw_charts())

    def _build_statusbar(self):
        bar = ctk.CTkFrame(self, fg_color="transparent", height=34)
        bar.pack(side="bottom", fill="x")
        self.status = ctk.CTkLabel(bar, text="Ready", font=font(11), text_color=C["muted"])
        self.status.pack(side="left", padx=16)
        self.progress = ctk.CTkProgressBar(bar, mode="indeterminate", width=160, height=6,
                                           progress_color=C["accent"])
        ctk.CTkLabel(bar, text=f"v{config.APP_VERSION} · Data: Opinet (KNOC)", font=font(11),
                     text_color=C["muted"]).pack(side="right", padx=16)

    def _style_treeview(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        bg = mode_color(C["card"])
        fg = mode_color(C["text"])
        head = mode_color(C["panel"])
        style.configure("Gas.Treeview", background=bg, fieldbackground=bg, foreground=fg,
                        rowheight=34, borderwidth=0, font=(config.FONT_FAMILY, 11))
        style.configure("Gas.Treeview.Heading", background=head, foreground=mode_color(C["muted"]),
                        relief="flat", font=(config.FONT_FAMILY, 11, "bold"), padding=8)
        style.map("Gas.Treeview", background=[("selected", config.ACCENT)],
                  foreground=[("selected", "#FFFFFF")])
        style.map("Gas.Treeview.Heading", background=[("active", bg)])
        style.layout("Gas.Treeview", [("Gas.Treeview.treearea", {"sticky": "nswe"})])
        alt = "#1A202B" if ctk.get_appearance_mode() == "Dark" else "#EEF1F6"
        self.tree.tag_configure("odd", background=alt)
        self.tree.tag_configure("even", background=bg)
        self.tree.tag_configure("best", foreground=C["green"])
        for canvas in (getattr(self, "brand_canvas", None), getattr(self, "rank_canvas", None)):
            if canvas:
                canvas.configure(bg=bg)

    # ------------------------------------------------------- background
    def run_bg(self, work, done=None, msg="Loading…"):
        """Run `work` in a thread; call `done(result)` on the UI thread."""
        self._busy(True, msg)

        def target():
            try:
                result, err = work(), None
            except Exception as exc:          # noqa: BLE001 - show any error to the user
                log.exception("background task failed")
                result, err = None, exc
            self.after(0, lambda: self._bg_finished(result, err, done))

        threading.Thread(target=target, daemon=True).start()

    def _bg_finished(self, result, err, done):
        self._busy(False)
        if err:
            self.set_status(f"⚠ {err}", error=True)
            return
        if done:
            done(result)

    def _busy(self, on, msg=""):
        if on:
            self.progress.pack(side="left", padx=8)
            self.progress.start()
            self.fetch_btn.configure(state="disabled")
            self.set_status(msg)
        else:
            self.progress.stop()
            self.progress.pack_forget()
            self.fetch_btn.configure(state="normal")

    def set_status(self, text, error=False):
        self.status.configure(text=text, text_color=C["red"] if error else C["muted"])

    # --------------------------------------------------------- startup
    def _startup(self):
        # 1) Restore last session from SQLite (works offline)
        last_sido = self.db.get_setting("sido", "01")
        self.sido_var.set(config.SIDO.get(last_sido, config.SIDO["01"]))
        self.fuel_var.set(self.db.get_setting("fuel", "Gasoline"))
        self._load_national_from_db()
        self._load_districts(last_sido, restore=self.db.get_setting("district"))
        self._update_db_label()

        # 2) Refresh nationwide averages from the API
        def work():
            data = collector.fetch_national_average()
            self.db.save_national_average(data)
            return data
        self.run_bg(work, lambda _: (self._load_national_from_db(), self.set_status("Connected to Opinet ✓")),
                    "Connecting to Opinet…")

    def _load_national_from_db(self):
        avg = self.db.get_national_average()
        for code, chip in self.chips.items():
            if code in avg:
                chip.set(avg[code]["price"], avg[code]["diff"])

    # ------------------------------------------------------- districts
    def _on_sido_change(self, _value=None):
        self._load_districts(self.sido_map[self.sido_var.get()])

    def _load_districts(self, sido_code, restore=None):
        cached = self.db.get_areas(sido_code)
        if cached:
            self._fill_districts(cached, sido_code, restore)
            return

        def work():
            data = collector.fetch_districts(sido_code)
            self.db.save_areas(sido_code, data)
            return self.db.get_areas(sido_code)
        self.run_bg(work, lambda rows: self._fill_districts(rows, sido_code, restore), "Loading districts…")

    def _fill_districts(self, rows, sido_code, restore=None):
        all_label = f"All of {config.SIDO[sido_code].split(' (')[0]}"
        self.district_map = {all_label: sido_code}
        self.district_map.update({r["name"]: r["code"] for r in rows})
        names = list(self.district_map.keys())
        self.district_box.configure(values=names)
        choice = next((n for n, c in self.district_map.items() if c == restore), None)
        self.district_var.set(choice or (names[1] if len(names) > 1 else names[0]))
        if restore:     # show cached stations of the last session right away
            self._show_area_from_db()

    # --------------------------------------------------------- fetching
    def _area(self):
        name = self.district_var.get()
        code = self.district_map.get(name)
        return code, name

    def _prodcd(self):
        return config.FUEL_TYPES[self.fuel_var.get()]

    def fetch_area(self):
        code, name = self._area()
        if not code:
            messagebox.showinfo(config.APP_NAME, "Please choose a district first.")
            return
        prodcd = self._prodcd()
        self.db.set_setting("sido", self.sido_map[self.sido_var.get()])
        self.db.set_setting("district", code)
        self.db.set_setting("fuel", self.fuel_var.get())

        def work():
            data = collector.fetch_cheapest_in_area(code, prodcd)
            self.db.save_area_stations(code, prodcd, data)
            return len(data)

        def done(n):
            self._show_area_from_db()
            self.set_status(f"Fetched {n} stations for {name} ({self.fuel_var.get()}) and saved to SQLite ✓")

        self.run_bg(work, done, f"Fetching {self.fuel_var.get()} prices for {name}…")

    def _show_area_from_db(self):
        code, name = self._area()
        if not code:
            return
        prodcd = self._prodcd()
        self.search_ids = None
        self.current_area = (code, name)
        self.rows = self.db.get_area_stations(code, prodcd)
        last = self.db.get_last_fetch_time(code, prodcd)
        self.list_title.configure(text=f"{name} · {self.fuel_var.get()}")
        self.updated_label.configure(text=f"Last updated: {last}" if last else "Not fetched yet — press Find")
        self.refresh_view(fit_map=True)

    def _on_fuel_change(self):
        if self.search_ids is not None:
            self.rows = self.db.get_stations_by_ids(self.search_ids, self._prodcd())
            self.refresh_view(fit_map=True)
        else:
            self._show_area_from_db()
            if not self.rows:
                self.fetch_area()

    def search_name(self):
        text = self.name_entry.get().strip()
        if len(text) < 1:
            return
        sido = self.sido_map[self.sido_var.get()]
        prodcd = self._prodcd()

        def work():
            found = collector.search_by_name(text, sido)[:config.MAX_STATIONS_PER_AREA]
            ids = self.db.save_search_results(found)
            for uid in ids:                       # get prices for each result
                try:
                    self.db.save_station_detail(collector.fetch_station_detail(uid))
                except collector.CollectorError:
                    pass
            return ids

        def done(ids):
            self.search_ids = ids
            self.rows = self.db.get_stations_by_ids(ids, prodcd)
            self.list_title.configure(text=f"Search: “{text}” · {self.fuel_var.get()}")
            self.updated_label.configure(text=f"{len(ids)} result(s)")
            self.refresh_view(fit_map=True)
            self.set_status(f"Found {len(ids)} station(s) named “{text}” ✓")

        self.run_bg(work, done, f"Searching for “{text}”…")

    # ------------------------------------------------------ list & view
    def _on_sort(self, label):
        self.sort_var.set(self._sort_labels[label])
        self.refresh_view()

    def _sort_by_heading(self, col):
        mapping = {"price": "Price (low → high)", "name": "Name (A → Z)", "brand": "Brand"}
        if col == "price" and self.sort_var.get() == "Price (low → high)":
            self.sort_var.set("Price (high → low)")
        elif col in mapping:
            self.sort_var.set(mapping[col])
        self.refresh_view()

    def refresh_view(self, fit_map=False):
        rows = proc.filter_stations(self.rows, self.filter_var.get())
        self.view_rows = proc.sort_stations(rows, self.sort_var.get())
        cheapest = min((r["price"] for r in self.view_rows if r.get("price")), default=None)

        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.view_rows, 1):
            tags = ["odd" if i % 2 else "even"]
            if cheapest and r.get("price") == cheapest:
                tags.append("best")
            self.tree.insert("", "end", iid=r["uni_id"], tags=tags, values=(
                i, proc.brand_name(r.get("brand")),
                ("🏆 " if "best" in tags else "") + (r.get("name") or ""),
                proc.format_price(r.get("price")), r.get("new_address") or r.get("address") or ""))
        if self.selected_id and self.tree.exists(self.selected_id):
            self.tree.selection_set(self.selected_id)
        self._update_stats()
        self._update_markers(fit_map)
        self._update_db_label()
        if not self.view_rows:
            self._render_detail_placeholder()

    # ------------------------------------------------------- statistics
    def _update_stats(self):
        nat = self.db.get_national_average().get(self._prodcd())
        stats = proc.analyze(self.view_rows, nat["price"] if nat else None)
        self.stats = stats
        if not stats:
            for c in (self.card_min, self.card_avg, self.card_max, self.card_save):
                c.set("-", "")
            self.stats_text.configure(text="No price data yet. Press ‘Find cheapest stations’.")
            self._draw_charts()
            return
        self.card_min.set(proc.format_price(stats["min"]), stats["cheapest"]["name"], C["green"])
        vs = stats["vs_national"]
        vs_txt = "" if vs is None else (f"{abs(vs):,.0f}₩ {'below' if vs < 0 else 'above'} national avg")
        self.card_avg.set(proc.format_price(stats["avg"]), vs_txt)
        self.card_max.set(proc.format_price(stats["max"]), stats["priciest"]["name"], C["red"])
        self.card_save.set(proc.format_price(stats["saving_50l"]),
                           f"Difference {stats['spread']:,.0f}₩/L between cheapest and priciest", C["accent"])
        self.stats_text.configure(
            text=(f"{stats['count']} stations analysed  ·  median {proc.format_price(stats['median'])}  ·  "
                  f"std. deviation {stats['stdev']:,.1f}₩  ·  cheapest brand on average: "
                  f"{stats['brand_avg'][0][0]} ({proc.format_price(stats['brand_avg'][0][1])})"))
        self._draw_charts()

    def _draw_charts(self):
        for cv in (self.brand_canvas, self.rank_canvas):
            cv.delete("all")
        stats = getattr(self, "stats", None)
        if not stats:
            return
        fg = mode_color(C["text"])
        muted = mode_color(C["muted"])
        track = mode_color(C["border"])

        def bars(cv, items, color_fn):
            w, h = cv.winfo_width(), cv.winfo_height()
            if w < 50 or not items:
                return
            lo = min(v for _, v in items) * 0.995
            hi = max(v for _, v in items)
            label_w, val_w = 150, 80
            bar_h = max(14, min(28, (h - 10) / len(items) - 8))
            for i, (label, v) in enumerate(items):
                y = 8 + i * (bar_h + 8)
                if y + bar_h > h:
                    break
                full = w - label_w - val_w
                frac = (v - lo) / (hi - lo) if hi > lo else 1
                length = max(6, full * (0.15 + 0.85 * frac))
                cv.create_text(label_w - 8, y + bar_h / 2, text=label[:18], anchor="e",
                               fill=fg, font=(config.FONT_FAMILY, 10))
                cv.create_rectangle(label_w, y, label_w + full, y + bar_h, fill=track, outline="")
                cv.create_rectangle(label_w, y, label_w + length, y + bar_h, fill=color_fn(i, label), outline="")
                cv.create_text(label_w + full + 8, y + bar_h / 2, text=f"₩{v:,.0f}", anchor="w",
                               fill=muted, font=(config.FONT_FAMILY, 10, "bold"))

        code_by_name = {v: k for k, v in config.BRANDS.items()}
        bars(self.brand_canvas, [(b, a) for b, a, _ in stats["brand_avg"]],
             lambda i, b: config.BRAND_COLORS.get(code_by_name.get(b, ""), "#8A8F98"))
        ranked = sorted((r for r in self.view_rows if r.get("price")), key=lambda r: r["price"])
        bars(self.rank_canvas, [(r["name"] or "-", r["price"]) for r in ranked],
             lambda i, _: C["green"] if i == 0 else config.ACCENT)

    # ------------------------------------------------------------- map
    def _update_markers(self, fit=False):
        for m in self.markers:
            m.delete()
        self.markers = []
        pts = [r for r in self.view_rows if r.get("lat") and r.get("lon")]
        if not pts:
            return
        cheapest = min((r["price"] for r in pts if r.get("price")), default=None)
        for r in pts:
            best = cheapest and r.get("price") == cheapest
            selected = r["uni_id"] == self.selected_id
            color = "#3B82F6" if selected else (C["green"] if best else config.ACCENT)
            label = proc.format_price(r.get("price")) if not selected else \
                f"{r.get('name') or ''}  {proc.format_price(r.get('price'))}"
            m = self.map.set_marker(r["lat"], r["lon"], text=label, font=(config.FONT_FAMILY, 10, "bold"),
                                    text_color="#111111", marker_color_circle="white",
                                    marker_color_outside=color,
                                    command=lambda marker, uid=r["uni_id"]: self.select_station(uid))
            self.markers.append(m)
        if fit:
            lats = [r["lat"] for r in pts]
            lons = [r["lon"] for r in pts]
            if len(pts) == 1:
                self.map.set_position(lats[0], lons[0])
                self.map.set_zoom(15)
            else:
                pad = 0.005
                self.map.fit_bounding_box((max(lats) + pad, min(lons) - pad), (min(lats) - pad, max(lons) + pad))

    def _on_tile_change(self, name):
        self.map.set_tile_server(config.MAP_TILE_SERVERS[name])

    def show_on_map(self):
        st = self.db.get_station(self.selected_id) if self.selected_id else None
        if st and st.get("lat"):
            self.tabs.set("🗺  Map")
            self.map.set_position(st["lat"], st["lon"])
            self.map.set_zoom(16)
        elif st:
            messagebox.showinfo(config.APP_NAME, "This station has no map coordinates.")

    # --------------------------------------------------------- details
    def _on_select(self, _event=None):
        sel = self.tree.selection()
        if sel and sel[0] != self.selected_id:
            self.select_station(sel[0], from_tree=True)

    def select_station(self, uni_id, from_tree=False):
        self.selected_id = uni_id
        if not from_tree and self.tree.exists(uni_id):
            self.tree.selection_set(uni_id)
            self.tree.see(uni_id)
        self._update_markers()
        st = self.db.get_station(uni_id)
        if st and st.get("detail_at"):
            self._render_detail(uni_id)          # cached details
        else:
            self._render_detail(uni_id, loading=True)
        self._fetch_detail(uni_id)

    def _fetch_detail(self, uni_id):
        def work():
            self.db.save_station_detail(collector.fetch_station_detail(uni_id))
            return uni_id

        def done(uid):
            if uid == self.selected_id:
                self._render_detail(uid)
                self.set_status("Station details updated ✓")

        self.run_bg(work, done, "Loading station details…")

    def _clear_detail(self):
        for w in self.detail.winfo_children():
            w.destroy()

    def _render_detail_placeholder(self):
        self._clear_detail()
        ctk.CTkLabel(self.detail, text="⛽", font=font(48)).pack(pady=(60, 6))
        ctk.CTkLabel(self.detail, text="Select a station to see details", font=font(14, "bold"),
                     text_color=C["text"]).pack()
        ctk.CTkLabel(self.detail, text="Address, phone, facilities and\nprices for every fuel type",
                     font=font(12), text_color=C["muted"]).pack(pady=4)

    def _render_detail(self, uni_id, loading=False):
        self._clear_detail()
        st = self.db.get_station(uni_id)
        if not st:
            return
        d = self.detail
        brand = st.get("brand") or ""
        badge = ctk.CTkLabel(d, text=f"  {proc.brand_name(brand)}  ", font=font(11, "bold"),
                             fg_color=config.BRAND_COLORS.get(brand, "#8A8F98"), text_color="white",
                             corner_radius=8)
        badge.pack(anchor="w", padx=16, pady=(16, 6))
        ctk.CTkLabel(d, text=st.get("name") or "-", font=font(20, "bold"), text_color=C["text"],
                     wraplength=300, justify="left").pack(anchor="w", padx=16)

        prices = {p["prodcd"]: p for p in self.db.get_station_prices(uni_id)}
        cur = prices.get(self._prodcd())
        ctk.CTkLabel(d, text=f"{proc.format_price(cur['price']) if cur else '-'} / L",
                     font=font(30, "bold"), text_color=C["accent"]).pack(anchor="w", padx=16, pady=(4, 0))
        ctk.CTkLabel(d, text=self.fuel_var.get(), font=font(12), text_color=C["muted"]).pack(anchor="w", padx=16)

        if loading:
            ctk.CTkLabel(d, text="Loading details from Opinet…", font=font(12),
                         text_color=C["muted"]).pack(anchor="w", padx=16, pady=12)

        def info(icon, title, value):
            row = ctk.CTkFrame(d, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=3)
            ctk.CTkLabel(row, text=icon, font=font(14), width=24).pack(side="left", anchor="n")
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.pack(side="left", fill="x", expand=True, padx=(6, 0))
            ctk.CTkLabel(box, text=title, font=font(11), text_color=C["muted"]).pack(anchor="w")
            ctk.CTkLabel(box, text=value or "-", font=font(13), text_color=C["text"],
                         wraplength=260, justify="left").pack(anchor="w")

        self._divider(d, "Information")
        info("📍", "Road address", st.get("new_address"))
        info("🏠", "Lot address", st.get("address"))
        info("📞", "Phone", st.get("tel"))
        info("🕒", "Operating hours", "Not provided by the Opinet API — please call the station"
             if st.get("detail_at") else "-")

        self._divider(d, "Facilities")
        fac = ctk.CTkFrame(d, fg_color="transparent")
        fac.pack(fill="x", padx=16)
        for i, (label, key) in enumerate((("Car wash", "car_wash"), ("Repair shop", "maint"),
                                          ("Convenience store", "cvs"), ("LPG", "lpg"),
                                          ("Quality certified", "kpetro"))):
            ok = str(st.get(key)).upper() == "Y"
            ctk.CTkLabel(fac, text=f"{'✔' if ok else '✖'} {label}", font=font(12),
                         fg_color=C["panel"], corner_radius=8,
                         text_color=C["green"] if ok else C["muted"]).grid(row=i // 2, column=i % 2, sticky="w",
                                                                         padx=(0, 6), pady=3, ipadx=6, ipady=2)

        self._divider(d, "All fuel prices")
        for code, p in prices.items():
            row = ctk.CTkFrame(d, fg_color=C["panel"], corner_radius=8)
            row.pack(fill="x", padx=16, pady=2)
            ctk.CTkLabel(row, text=config.FUEL_NAMES.get(code, code), font=font(12),
                         text_color=C["text"]).pack(side="left", padx=10, pady=6)
            ctk.CTkLabel(row, text=proc.format_price(p["price"]), font=font(13, "bold"),
                         text_color=C["accent"] if code == self._prodcd() else C["text"]).pack(side="right", padx=10)

        hist = self.db.get_price_history(uni_id, self._prodcd())
        if len(hist) >= 2:
            self._divider(d, "Price history (saved fetches)")
            self._sparkline(d, [h["price"] for h in hist])

        btns = ctk.CTkFrame(d, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(14, 16))
        ctk.CTkButton(btns, text="🗺 Show on map", font=font(12, "bold"), fg_color=C["accent"],
                      hover_color=config.ACCENT_HOVER, command=self.show_on_map).pack(side="left", expand=True,
                                                                                    fill="x", padx=(0, 4))
        ctk.CTkButton(btns, text="🧭 Directions", font=font(12, "bold"), fg_color=C["panel"],
                      text_color=C["text"], hover_color=C["border"], border_width=1, border_color=C["border"],
                      command=lambda: self._open_directions(st)).pack(side="left", expand=True, fill="x", padx=(4, 0))

    def _divider(self, parent, text):
        ctk.CTkLabel(parent, text=text.upper(), font=font(11, "bold"),
                     text_color=C["muted"]).pack(anchor="w", padx=16, pady=(14, 4))

    def _sparkline(self, parent, values):
        cv = tk.Canvas(parent, height=60, highlightthickness=0, bd=0, bg=mode_color(C["card"]))
        cv.pack(fill="x", padx=16)
        cv.update_idletasks()
        w = max(cv.winfo_width(), 280)
        lo, hi = min(values), max(values)
        span = (hi - lo) or 1
        pts = []
        for i, v in enumerate(values):
            pts += [6 + i * (w - 12) / (len(values) - 1), 52 - (v - lo) / span * 42]
        cv.create_line(*pts, fill=config.ACCENT, width=2, smooth=True)
        cv.create_text(w - 6, 6, text=f"₩{values[-1]:,.0f}", anchor="ne",
                       fill=mode_color(C["muted"]), font=(config.FONT_FAMILY, 9))

    def _open_directions(self, st):
        if st.get("lat"):
            webbrowser.open(f"https://map.kakao.com/link/to/{st.get('name')},{st['lat']},{st['lon']}")

    # ------------------------------------------------------------ misc
    def _toggle_mode(self):
        ctk.set_appearance_mode("dark" if self.mode_switch.get() else "light")
        self.after(50, lambda: (self._style_treeview(), self.refresh_view(),
                                self.selected_id and self._render_detail(self.selected_id)))

    def _update_db_label(self):
        s = self.db.db_summary()
        self.db_label.configure(text=f"{s['stations']} stations · {s['prices']} prices\n"
                                     f"{s['history']} history records · {s['areas']} districts")

    def _clear_cache(self):
        if messagebox.askyesno(config.APP_NAME, "Delete all saved data from the local database?"):
            self.db.clear_all()
            self.rows, self.selected_id = [], None
            self.refresh_view()
            self._render_detail_placeholder()
            self._load_districts(self.sido_map[self.sido_var.get()])
            self.set_status("Local database cleared")

    def _on_close(self):
        try:
            self.db.close()
        finally:
            self.destroy()


def main():
    log.info("Starting %s %s (db: %s)", config.APP_NAME, config.APP_VERSION, config.DB_PATH)
    app = GasFinderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
