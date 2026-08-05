from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

import database as db
from formats import amount_input, date_input, format_date, money, parse_amount, parse_entry_date, percent


def make_scrollable(parent: tk.Widget) -> tuple[tk.Canvas, ttk.Frame]:
    canvas = tk.Canvas(parent, highlightthickness=0)
    scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
    inner = ttk.Frame(canvas)
    inner.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    def _on_mousewheel(event: tk.Event) -> None:
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    canvas.bind("<Enter>", lambda _event: canvas.bind_all("<MouseWheel>", _on_mousewheel))
    canvas.bind("<Leave>", lambda _event: canvas.unbind_all("<MouseWheel>"))
    return canvas, inner


class ItemCrudFrame(ttk.Frame):
    def __init__(self, parent: tk.Widget, title: str, table: str) -> None:
        super().__init__(parent, padding=10)
        self.table = table
        self.selected_id: int | None = None

        form = ttk.LabelFrame(self, text=title, padding=10)
        form.pack(fill="x")

        ttk.Label(form, text="Naam").grid(row=0, column=0, sticky="w")
        ttk.Label(form, text="Categorie").grid(row=0, column=1, sticky="w")
        self.name_var = tk.StringVar()
        self.category_var = tk.StringVar()
        self.active_var = tk.BooleanVar(value=True)
        ttk.Entry(form, textvariable=self.name_var, width=34).grid(row=1, column=0, padx=(0, 8), sticky="ew")
        ttk.Entry(form, textvariable=self.category_var, width=24).grid(row=1, column=1, padx=(0, 8), sticky="ew")
        ttk.Checkbutton(form, text="Actief", variable=self.active_var).grid(row=1, column=2, padx=(0, 8))
        ttk.Button(form, text="Opslaan", command=self.save).grid(row=1, column=3, padx=(0, 6))
        ttk.Button(form, text="Nieuw", command=self.clear_form).grid(row=1, column=4, padx=(0, 6))
        ttk.Button(form, text="Verwijderen", command=self.delete).grid(row=1, column=5)
        form.columnconfigure(0, weight=1)
        form.columnconfigure(1, weight=1)

        self.tree = ttk.Treeview(self, columns=("name", "category", "active"), show="headings", height=14)
        self.tree.heading("name", text="Naam")
        self.tree.heading("category", text="Categorie")
        self.tree.heading("active", text="Actief")
        self.tree.column("name", width=260)
        self.tree.column("category", width=160)
        self.tree.column("active", width=70, anchor="center")
        self.tree.pack(fill="both", expand=True, pady=(10, 0))
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.refresh()

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for item in db.list_items(self.table):
            self.tree.insert("", "end", iid=str(item.id), values=(item.name, item.category, "Ja" if item.active else "Nee"))

    def on_select(self, _event: tk.Event) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        self.selected_id = int(selection[0])
        values = self.tree.item(selection[0], "values")
        self.name_var.set(values[0])
        self.category_var.set(values[1])
        self.active_var.set(values[2] == "Ja")

    def clear_form(self) -> None:
        self.selected_id = None
        self.tree.selection_remove(self.tree.selection())
        self.name_var.set("")
        self.category_var.set("")
        self.active_var.set(True)

    def save(self) -> None:
        try:
            db.upsert_item(self.table, self.selected_id, self.name_var.get(), self.category_var.get(), self.active_var.get())
            self.refresh()
            self.clear_form()
        except Exception as exc:
            messagebox.showerror("Opslaan mislukt", str(exc))

    def delete(self) -> None:
        if not self.selected_id:
            return
        if not messagebox.askyesno("Verwijderen", "Weet je zeker dat je deze rij wilt verwijderen?"):
            return
        try:
            db.delete_item(self.table, self.selected_id)
            self.refresh()
            self.clear_form()
        except Exception as exc:
            messagebox.showerror("Verwijderen mislukt", str(exc))


class WeeklyFrame(ttk.Frame):
    def __init__(self, parent: tk.Widget, refresh_dashboard) -> None:
        super().__init__(parent, padding=10)
        self.refresh_dashboard = refresh_dashboard
        self.selected_id: int | None = None
        self.week_locked = False
        self.week_entries_by_id: dict[int, db.WeeklyEntry] = {}
        self.asset_vars: dict[int, tk.StringVar] = {}
        self.liability_vars: dict[int, tk.StringVar] = {}
        self.liability_names: dict[int, str] = {}
        self.value_entry_widgets: list[ttk.Entry] = []
        self.open_bills: list[tuple[int, str, float]] = []
        self.selected_bill_id: int | None = None

        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Datum (dd-mm-jjjj)").grid(row=0, column=0, sticky="w")
        ttk.Label(top, text="Passief inkomen / maand (1.234,56)").grid(row=0, column=1, sticky="w")
        ttk.Label(top, text="Opmerkingen").grid(row=0, column=2, sticky="w")
        self.date_var = tk.StringVar(value=date_input())
        self.passive_var = tk.StringVar(value="0,00")
        self.notes_var = tk.StringVar()
        self.edit_widgets: list[ttk.Entry] = []
        self.date_entry = ttk.Entry(top, textvariable=self.date_var, width=16)
        self.date_entry.grid(row=1, column=0, padx=(0, 8), sticky="w")
        self.passive_entry = ttk.Entry(top, textvariable=self.passive_var, width=20)
        self.passive_entry.grid(row=1, column=1, padx=(0, 8), sticky="w")
        self.notes_entry = ttk.Entry(top, textvariable=self.notes_var)
        self.notes_entry.grid(row=1, column=2, padx=(0, 8), sticky="ew")
        self.edit_widgets.extend([self.date_entry, self.passive_entry, self.notes_entry])
        self.save_button = ttk.Button(top, text="Opslaan week", command=self.save)
        self.save_button.grid(row=1, column=3, padx=(0, 6))
        ttk.Button(top, text="Nieuwe week", command=self.clear_form).grid(row=1, column=4, padx=(0, 6))
        self.unlock_button = ttk.Button(top, text="Ontgrendel week", command=self.unlock_week)
        self.unlock_button.grid(row=1, column=5, padx=(0, 6))
        self.delete_button = ttk.Button(top, text="Verwijderen", command=self.delete)
        self.delete_button.grid(row=1, column=6, padx=(0, 6))
        ttk.Button(top, text="Ververs posten", command=self.reload_items).grid(row=1, column=7)
        ttk.Label(
            top,
            text="Nieuwe week neemt de laatste waarden over; pas alleen wijzigingen aan.",
            foreground="#5B6773",
        ).grid(row=2, column=0, columnspan=8, sticky="w", pady=(4, 0))
        top.columnconfigure(2, weight=1)

        summary = ttk.Frame(self)
        summary.pack(fill="x", pady=(8, 0))
        self.total_assets_var = tk.StringVar(value=f"Assets: {money(0)}")
        self.total_liabilities_var = tk.StringVar(value=f"Liabilities: {money(0)}")
        self.preview_net_var = tk.StringVar(value=f"Net worth: {money(0)}")
        ttk.Label(summary, textvariable=self.total_assets_var, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 16))
        ttk.Label(summary, textvariable=self.total_liabilities_var, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 16))
        ttk.Label(summary, textvariable=self.preview_net_var, font=("Segoe UI", 10, "bold"), foreground="#147D73").pack(side="left")

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, pady=(10, 0))

        left = ttk.Frame(body)
        body.add(left, weight=2)
        right = ttk.Frame(body)
        body.add(right, weight=3)

        self.week_tree = ttk.Treeview(
            left,
            columns=("date", "status", "assets", "liabilities", "net"),
            show="headings",
            height=18,
        )
        for key, label, width in [
            ("date", "Datum", 100),
            ("status", "Status", 95),
            ("assets", "Assets", 105),
            ("liabilities", "Liabilities", 105),
            ("net", "Net worth", 105),
        ]:
            self.week_tree.heading(key, text=label)
            self.week_tree.column(key, width=width, anchor="e" if key in {"assets", "liabilities", "net"} else "w")
        self.week_tree.pack(fill="both", expand=True)
        self.week_tree.bind("<<TreeviewSelect>>", self.on_week_select)

        values_area = ttk.Frame(right)
        values_area.pack(fill="both", expand=True)
        asset_box = ttk.LabelFrame(values_area, text="Assets", padding=8)
        asset_box.pack(fill="both", expand=True, side="left", padx=(0, 8))
        liability_box = ttk.LabelFrame(values_area, text="Liabilities", padding=8)
        liability_box.pack(fill="both", expand=True, side="left")
        _asset_canvas, self.asset_frame = make_scrollable(asset_box)
        _liability_canvas, self.liability_frame = make_scrollable(liability_box)

        bill_box = ttk.LabelFrame(right, text="Lopende openstaande rekeningen", padding=8)
        bill_box.pack(fill="x", pady=(10, 0))
        self.bill_desc_var = tk.StringVar()
        self.bill_amount_var = tk.StringVar()
        self.open_bills_total_var = tk.StringVar(value=f"Totaal: {money(0)}")
        ttk.Label(bill_box, text="Omschrijving").grid(row=0, column=0, sticky="w")
        ttk.Label(bill_box, text="Bedrag (1.234,56)").grid(row=0, column=1, sticky="w")
        ttk.Entry(bill_box, textvariable=self.bill_desc_var).grid(row=1, column=0, sticky="ew", padx=(0, 8))
        ttk.Entry(bill_box, textvariable=self.bill_amount_var, width=14).grid(row=1, column=1, sticky="w", padx=(0, 8))
        ttk.Button(bill_box, text="Toevoegen", command=self.add_open_bill).grid(row=1, column=2, padx=(0, 6))
        ttk.Button(bill_box, text="Wijzigen", command=self.update_open_bill).grid(row=1, column=3, padx=(0, 6))
        ttk.Button(bill_box, text="Verwijderen", command=self.delete_open_bill).grid(row=1, column=4, padx=(0, 6))
        ttk.Label(bill_box, textvariable=self.open_bills_total_var, font=("Segoe UI", 9, "bold")).grid(row=1, column=5, sticky="e")
        self.bill_tree = ttk.Treeview(bill_box, columns=("description", "amount"), show="headings", height=4)
        self.bill_tree.heading("description", text="Omschrijving")
        self.bill_tree.heading("amount", text="Bedrag")
        self.bill_tree.column("description", width=360)
        self.bill_tree.column("amount", width=110, anchor="e")
        self.bill_tree.grid(row=2, column=0, columnspan=6, sticky="ew", pady=(8, 0))
        self.bill_tree.bind("<<TreeviewSelect>>", self.on_open_bill_select)
        ttk.Label(
            bill_box,
            text="Deze regels blijven bestaan totdat je ze verwijdert. Bij 'Opslaan week' wordt het actuele totaal als week-snapshot verwerkt.",
            foreground="#5B6773",
        ).grid(row=3, column=0, columnspan=6, sticky="w", pady=(6, 0))
        bill_box.columnconfigure(0, weight=1)

        self.rebuild_value_fields()
        self.refresh()

    def rebuild_value_fields(self) -> None:
        for frame in (self.asset_frame, self.liability_frame):
            for child in frame.winfo_children():
                child.destroy()
        self.asset_vars.clear()
        self.liability_vars.clear()
        self.liability_names.clear()
        self.value_entry_widgets.clear()

        for row, item in enumerate(db.list_items("assets", active_only=True)):
            ttk.Label(self.asset_frame, text=item.name).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            var = tk.StringVar(value="0,00")
            var.trace_add("write", lambda *_args: self.update_preview_totals())
            self.asset_vars[item.id] = var
            entry = ttk.Entry(self.asset_frame, textvariable=var, width=14)
            entry.grid(row=row, column=1, sticky="ew", pady=2)
            self.value_entry_widgets.append(entry)

        for row, item in enumerate(db.list_items("liabilities", active_only=True)):
            ttk.Label(self.liability_frame, text=item.name).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            var = tk.StringVar(value="0,00")
            var.trace_add("write", lambda *_args: self.update_preview_totals())
            self.liability_vars[item.id] = var
            self.liability_names[item.id] = item.name
            entry = ttk.Entry(self.liability_frame, textvariable=var, width=14)
            entry.grid(row=row, column=1, sticky="ew", pady=2)
            self.value_entry_widgets.append(entry)

        self.asset_frame.columnconfigure(1, weight=1)
        self.liability_frame.columnconfigure(1, weight=1)
        self.apply_week_lock_state()
        self.update_preview_totals()

    def apply_week_lock_state(self) -> None:
        locked = self.selected_id is not None and self.week_locked
        entry_state = "readonly" if locked else "normal"
        for widget in self.edit_widgets + self.value_entry_widgets:
            widget.configure(state=entry_state)
        self.save_button.configure(state="disabled" if locked else "normal")
        self.delete_button.configure(state="disabled" if locked else "normal")
        self.unlock_button.configure(state="normal" if locked else "disabled")

    def update_preview_totals(self) -> None:
        total_assets = 0.0
        total_liabilities = 0.0
        for var in self.asset_vars.values():
            try:
                total_assets += parse_amount(var.get())
            except ValueError:
                pass
        for var in self.liability_vars.values():
            try:
                total_liabilities += parse_amount(var.get())
            except ValueError:
                pass
        net = total_assets - total_liabilities
        self.total_assets_var.set(f"Assets: {money(total_assets)}")
        self.total_liabilities_var.set(f"Liabilities: {money(total_liabilities)}")
        self.preview_net_var.set(f"Net worth: {money(net)}")

    def refresh(self) -> None:
        previous_selection = self.selected_id
        self.week_tree.delete(*self.week_tree.get_children())
        totals_by_id = {row["id"]: row for row in db.dashboard_rows()}
        entries = db.list_weekly_entries()
        self.week_entries_by_id = {entry.id: entry for entry in entries}
        first_iid: str | None = None
        for entry in entries:
            totals = totals_by_id.get(entry.id)
            iid = str(entry.id)
            if first_iid is None:
                first_iid = iid
            self.week_tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    format_date(entry.entry_date),
                    "Vergrendeld" if entry.locked else "Open",
                    money(totals["total_assets"] if totals else 0),
                    money(totals["total_liabilities"] if totals else 0),
                    money(totals["net_worth"] if totals else 0),
                ),
            )
        target = str(previous_selection) if previous_selection and self.week_tree.exists(str(previous_selection)) else first_iid
        if target:
            self.week_tree.selection_set(target)
            self.week_tree.focus(target)
            self.load_week(int(target))

    def reload_items(self) -> None:
        self.rebuild_value_fields()
        if self.selected_id:
            asset_values, liability_values = db.get_weekly_values(self.selected_id)
            for item_id, var in self.asset_vars.items():
                var.set(amount_input(asset_values.get(item_id, 0)))
            for item_id, var in self.liability_vars.items():
                var.set(amount_input(liability_values.get(item_id, 0)))
            self.refresh_open_bills(apply_to_liability=False)
        self.apply_week_lock_state()

    def on_week_select(self, _event: tk.Event) -> None:
        selection = self.week_tree.selection()
        if not selection:
            return
        self.load_week(int(selection[0]))

    def load_week(self, weekly_id: int) -> None:
        self.selected_id = weekly_id
        if self.selected_id not in self.week_entries_by_id:
            self.week_entries_by_id = {entry.id: entry for entry in db.list_weekly_entries()}
        entry = self.week_entries_by_id[self.selected_id]
        self.week_locked = entry.locked
        self.date_var.set(date_input(entry.entry_date))
        self.passive_var.set(amount_input(entry.passive_income))
        self.notes_var.set(entry.notes)
        asset_values, liability_values = db.get_weekly_values(self.selected_id)
        for item_id, var in self.asset_vars.items():
            var.set(amount_input(asset_values.get(item_id, 0)))
        for item_id, var in self.liability_vars.items():
            var.set(amount_input(liability_values.get(item_id, 0)))
        self.refresh_open_bills(apply_to_liability=False)
        self.apply_week_lock_state()

    def clear_form(self) -> None:
        self.selected_id = None
        self.week_locked = False
        self.week_tree.selection_remove(self.week_tree.selection())
        self.date_var.set(date_input())
        self.notes_var.set("")
        latest_entries = db.list_weekly_entries()
        if latest_entries:
            latest = latest_entries[0]
            self.passive_var.set(amount_input(latest.passive_income))
            asset_values, liability_values = db.get_weekly_values(latest.id)
            for item_id, var in self.asset_vars.items():
                var.set(amount_input(asset_values.get(item_id, 0)))
            for item_id, var in self.liability_vars.items():
                var.set(amount_input(liability_values.get(item_id, 0)))
            self.refresh_open_bills(apply_to_liability=True)
        else:
            self.passive_var.set("0,00")
            for var in list(self.asset_vars.values()) + list(self.liability_vars.values()):
                var.set("0,00")
            self.refresh_open_bills(apply_to_liability=True)
        self.selected_bill_id = None
        self.bill_desc_var.set("")
        self.bill_amount_var.set("")
        self.apply_week_lock_state()

    def add_open_bill(self) -> None:
        try:
            description = self.bill_desc_var.get().strip()
            amount = parse_amount(self.bill_amount_var.get())
            if not description:
                raise ValueError("Omschrijving is verplicht.")
            db.add_open_bill(description, amount)
            self.bill_desc_var.set("")
            self.bill_amount_var.set("")
            self.selected_bill_id = None
            self.refresh_open_bills(apply_to_liability=not self.week_locked)
        except Exception as exc:
            messagebox.showerror("Openstaande rekening toevoegen mislukt", str(exc))

    def on_open_bill_select(self, _event: tk.Event) -> None:
        selection = self.bill_tree.selection()
        if not selection:
            self.selected_bill_id = None
            return
        self.selected_bill_id = int(selection[0])
        for bill_id, description, amount in self.open_bills:
            if bill_id == self.selected_bill_id:
                self.bill_desc_var.set(description)
                self.bill_amount_var.set(amount_input(amount))
                return

    def update_open_bill(self) -> None:
        if self.selected_bill_id is None:
            messagebox.showinfo("Geen regel geselecteerd", "Selecteer eerst een openstaande rekening om te wijzigen.")
            return
        try:
            description = self.bill_desc_var.get().strip()
            amount = parse_amount(self.bill_amount_var.get())
            db.update_open_bill(self.selected_bill_id, description, amount)
            self.bill_desc_var.set("")
            self.bill_amount_var.set("")
            self.selected_bill_id = None
            self.refresh_open_bills(apply_to_liability=not self.week_locked)
        except Exception as exc:
            messagebox.showerror("Openstaande rekening wijzigen mislukt", str(exc))

    def delete_open_bill(self) -> None:
        selection = self.bill_tree.selection()
        if not selection:
            return
        bill_id = int(selection[0])
        db.delete_open_bill(bill_id)
        self.selected_bill_id = None
        self.bill_desc_var.set("")
        self.bill_amount_var.set("")
        self.refresh_open_bills(apply_to_liability=not self.week_locked)

    def refresh_open_bills(self, apply_to_liability: bool) -> None:
        self.open_bills = [(int(row["id"]), row["description"], float(row["amount"])) for row in db.list_open_bills()]
        self.bill_tree.delete(*self.bill_tree.get_children())
        for bill_id, description, amount in self.open_bills:
            self.bill_tree.insert("", "end", iid=str(bill_id), values=(description, money(amount)))
        self.open_bills_total_var.set(f"Totaal: {money(sum(amount for _bill_id, _description, amount in self.open_bills))}")
        if apply_to_liability:
            self.apply_open_bills_total_to_liability()

    def apply_open_bills_total_to_liability(self) -> None:
        total = sum(amount for _bill_id, _description, amount in self.open_bills)
        for item_id, name in self.liability_names.items():
            if name.lower() == "openstaande rekeningen":
                self.liability_vars[item_id].set(amount_input(total))

    def save(self) -> None:
        try:
            entry_date = parse_entry_date(self.date_var.get())
            asset_values = {item_id: parse_amount(var.get()) for item_id, var in self.asset_vars.items()}
            liability_values = {item_id: parse_amount(var.get()) for item_id, var in self.liability_vars.items()}
            self.selected_id = db.save_weekly_entry(
                self.selected_id,
                entry_date,
                parse_amount(self.passive_var.get()),
                self.notes_var.get(),
                asset_values,
                liability_values,
            )
            self.week_locked = True
            self.refresh()
            self.refresh_dashboard()
        except Exception as exc:
            messagebox.showerror("Week opslaan mislukt", str(exc))

    def unlock_week(self) -> None:
        if not self.selected_id:
            return
        if not messagebox.askyesno(
            "Week ontgrendelen",
            "Deze week openzetten voor wijzigingen? Na opslaan wordt de week weer vergrendeld.",
        ):
            return
        db.set_week_locked(self.selected_id, False)
        self.week_locked = False
        self.week_entries_by_id[self.selected_id] = db.WeeklyEntry(
            self.week_entries_by_id[self.selected_id].id,
            self.week_entries_by_id[self.selected_id].entry_date,
            self.week_entries_by_id[self.selected_id].passive_income,
            self.week_entries_by_id[self.selected_id].notes,
            False,
        )
        self.week_tree.set(str(self.selected_id), "status", "Open")
        self.apply_week_lock_state()

    def delete(self) -> None:
        if not self.selected_id:
            return
        if self.week_locked:
            messagebox.showinfo("Week vergrendeld", "Ontgrendel de week eerst voordat je deze verwijdert.")
            return
        if not messagebox.askyesno("Verwijderen", "Deze weekmeting verwijderen?"):
            return
        db.delete_weekly_entry(self.selected_id)
        self.clear_form()
        self.refresh()
        self.refresh_dashboard()


class DashboardFrame(ttk.Frame):
    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, padding=10)
        self._trend_rows: list = []
        self.cards = ttk.Frame(self)
        self.cards.pack(fill="x")
        self.card_vars = {
            "net": tk.StringVar(value=money(0)),
            "delta": tk.StringVar(value=money(0)),
            "assets": tk.StringVar(value=money(0)),
            "liabilities": tk.StringVar(value=money(0)),
            "passive": tk.StringVar(value=money(0)),
            "open_bills": tk.StringVar(value=money(0)),
        }
        self.delta_label: ttk.Label | None = None
        for col, (label, key) in enumerate(
            [
                ("Net worth", "net"),
                ("Mutatie vorige week", "delta"),
                ("Assets", "assets"),
                ("Liabilities", "liabilities"),
                ("Passief inkomen", "passive"),
                ("Openstaande rekeningen", "open_bills"),
            ]
        ):
            box = ttk.LabelFrame(self.cards, text=label, padding=10)
            box.grid(row=0, column=col, sticky="ew", padx=4)
            value_label = ttk.Label(box, textvariable=self.card_vars[key], font=("Segoe UI", 13, "bold"))
            value_label.pack()
            if key == "delta":
                self.delta_label = value_label
            self.cards.columnconfigure(col, weight=1)

        mid = ttk.PanedWindow(self, orient="horizontal")
        mid.pack(fill="both", expand=True, pady=(10, 0))

        left = ttk.Frame(mid)
        mid.add(left, weight=3)
        right = ttk.Frame(mid)
        mid.add(right, weight=2)

        self.trend = tk.Canvas(left, height=260, background="white", highlightthickness=1, highlightbackground="#d7dee2")
        self.trend.pack(fill="x")
        self.trend.bind("<Configure>", self._on_trend_resize)

        self.mix_tree = ttk.Treeview(right, columns=("category", "amount", "share"), show="headings", height=8)
        self.mix_tree.heading("category", text="Categorie")
        self.mix_tree.heading("amount", text="Waarde")
        self.mix_tree.heading("share", text="Aandeel")
        self.mix_tree.column("category", width=160)
        self.mix_tree.column("amount", width=110, anchor="e")
        self.mix_tree.column("share", width=80, anchor="e")
        self.mix_tree.pack(fill="both", expand=True)

        self.drill_tree = ttk.Treeview(self, columns=("category", "name", "amount"), show="headings", height=10)
        self.drill_tree.heading("category", text="Groep")
        self.drill_tree.heading("name", text="Post")
        self.drill_tree.heading("amount", text="Waarde")
        self.drill_tree.column("category", width=160)
        self.drill_tree.column("name", width=220)
        self.drill_tree.column("amount", width=120, anchor="e")
        self.drill_tree.pack(fill="both", expand=True, pady=(10, 0))
        self.refresh()

    def refresh(self) -> None:
        rows = db.dashboard_rows()
        self._trend_rows = list(rows)
        if not rows:
            for var in self.card_vars.values():
                var.set(money(0))
            if self.delta_label:
                self.delta_label.configure(foreground="#17212B")
            self.draw_trend([])
            self.mix_tree.delete(*self.mix_tree.get_children())
            self.drill_tree.delete(*self.drill_tree.get_children())
            return

        latest = rows[-1]
        previous = rows[-2] if len(rows) > 1 else None
        delta = latest["net_worth"] - previous["net_worth"] if previous else 0
        self.card_vars["net"].set(money(latest["net_worth"]))
        self.card_vars["delta"].set(money(delta))
        self.card_vars["assets"].set(money(latest["total_assets"]))
        self.card_vars["liabilities"].set(money(latest["total_liabilities"]))
        self.card_vars["passive"].set(money(latest["passive_income"]))
        self.card_vars["open_bills"].set(money(db.latest_open_bills_total()))
        if self.delta_label:
            if delta > 0:
                color = "#147D73"
            elif delta < 0:
                color = "#C0392B"
            else:
                color = "#17212B"
            self.delta_label.configure(foreground=color)
        self.draw_trend(rows)
        self.refresh_breakdown()

    def _on_trend_resize(self, _event: tk.Event) -> None:
        if self._trend_rows:
            self.draw_trend(self._trend_rows)

    def draw_trend(self, rows) -> None:
        self.trend.delete("all")
        width = max(self.trend.winfo_width(), 1)
        height = 260
        pad_left = 88
        pad_right = 24
        pad_top = 28
        pad_bottom = 42
        self.trend.create_text(16, 14, anchor="w", text="Net worth ontwikkeling", font=("Segoe UI", 11, "bold"))
        if not rows:
            self.trend.create_text(width / 2, height / 2, text="Nog geen weekdata")
            return

        values = [float(row["net_worth"]) for row in rows]
        dates = [row["entry_date"] for row in rows]
        min_value = min(values)
        max_value = max(values)
        span = max(max_value - min_value, 1)
        chart_left = pad_left
        chart_right = width - pad_right
        chart_top = pad_top
        chart_bottom = height - pad_bottom
        chart_height = chart_bottom - chart_top

        for step in range(5):
            ratio = step / 4
            y = chart_bottom - ratio * chart_height
            tick_value = min_value + ratio * span
            self.trend.create_line(chart_left, y, chart_right, y, fill="#eef2f4")
            self.trend.create_text(chart_left - 8, y, anchor="e", text=money(tick_value), fill="#5B6773", font=("Segoe UI", 8))

        self.trend.create_line(chart_left, chart_bottom, chart_right, chart_bottom, fill="#d7dee2")

        points: list[float] = []
        for i, value in enumerate(values):
            x = chart_left + i * ((chart_right - chart_left) / max(len(values) - 1, 1))
            y = chart_bottom - ((value - min_value) / span) * chart_height
            points.extend([x, y])

        if len(points) >= 4:
            self.trend.create_line(*points, fill="#147D73", width=3, smooth=True)

        label_indexes = {0, len(dates) - 1}
        if len(dates) > 2:
            label_indexes.add(len(dates) // 2)
        for index in sorted(label_indexes):
            x = chart_left + index * ((chart_right - chart_left) / max(len(values) - 1, 1))
            label = format_date(dates[index])
            self.trend.create_text(x, chart_bottom + 14, anchor="n", text=label, fill="#5B6773", font=("Segoe UI", 8))

        x, y = points[-2], points[-1]
        self.trend.create_oval(x - 4, y - 4, x + 4, y + 4, fill="#147D73", outline="")
        self.trend.create_text(chart_right, pad_top, anchor="e", text=money(values[-1]), fill="#17212B", font=("Segoe UI", 10, "bold"))

    def refresh_breakdown(self) -> None:
        breakdown = db.latest_asset_breakdown()
        grouped: dict[str, float] = {}
        for row in breakdown:
            grouped[row["category"]] = grouped.get(row["category"], 0) + float(row["amount"])
        total = sum(grouped.values()) or 1

        self.mix_tree.delete(*self.mix_tree.get_children())
        for category, amount in sorted(grouped.items()):
            self.mix_tree.insert("", "end", values=(category, money(amount), percent(amount / total)))

        self.drill_tree.delete(*self.drill_tree.get_children())
        for row in breakdown:
            self.drill_tree.insert("", "end", values=(row["category"], row["name"], money(row["amount"])))


class NetWorthApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Net Worth Check")
        self.geometry("1180x760")
        self.minsize(980, 640)

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=26)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)
        self.dashboard = DashboardFrame(notebook)
        self.weekly = WeeklyFrame(notebook, self.dashboard.refresh)
        self.assets = ItemCrudFrame(notebook, "Assets CRUD", "assets")
        self.liabilities = ItemCrudFrame(notebook, "Liabilities CRUD", "liabilities")

        notebook.add(self.dashboard, text="Dashboard")
        notebook.add(self.weekly, text="Weekly Data")
        notebook.add(self.assets, text="Assets")
        notebook.add(self.liabilities, text="Liabilities")


def main() -> None:
    db.init_db()
    app = NetWorthApp()
    app.mainloop()


if __name__ == "__main__":
    main()
