from __future__ import annotations

import hmac
import sys
import os
from datetime import date
from pathlib import Path

from flask import Flask, Response, flash, redirect, render_template, request, url_for
from markupsafe import Markup, escape


ROOT = Path(__file__).resolve().parent.parent
APP_CORE = ROOT / "net_worth_app"
if str(APP_CORE) not in sys.path:
    sys.path.insert(0, str(APP_CORE))

import database as db  # noqa: E402
from formats import (  # noqa: E402
    amount_input,
    date_input,
    format_date,
    money,
    parse_amount,
    parse_entry_date,
    percent,
    period_label,
)


def load_version_info(root: Path = ROOT) -> dict[str, str]:
    """Versie uit VERSION en, indien aanwezig, commit/builddatum uit BUILD_INFO.

    BUILD_INFO wordt bij deploy door deploy/copy-to-nuc.ps1 geschreven. Zonder
    dat bestand (lokaal ontwikkelen) is de commit 'dev'.
    """
    info = {"version": "onbekend", "commit": "dev", "built": ""}
    version_file = root / "VERSION"
    if version_file.is_file():
        info["version"] = version_file.read_text(encoding="utf-8").strip() or info["version"]
    build_file = root / "BUILD_INFO"
    if build_file.is_file():
        for line in build_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in info and value.strip():
                info[key.strip()] = value.strip()
    # Nederlandse weergave van de builddatum ('2026-12-06 14:30' -> '06-12-2026').
    info["built_date"] = ""
    info["built_label"] = info["built"]
    if info["built"]:
        try:
            info["built_date"] = format_date(info["built"][:10])
            info["built_label"] = (info["built_date"] + info["built"][10:]).strip()
        except ValueError:
            pass
    return info


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "change-me-for-production")
    db.init_db()
    version_info = load_version_info()

    @app.before_request
    def require_basic_auth():
        if request.path in ("/healthz", "/version"):
            return None
        username = os.environ.get("NET_WORTH_AUTH_USERNAME")
        password = os.environ.get("NET_WORTH_AUTH_PASSWORD")
        if not username or not password:
            return None
        auth = request.authorization
        if (
            auth
            and hmac.compare_digest(auth.username or "", username)
            and hmac.compare_digest(auth.password or "", password)
        ):
            return None
        return Response(
            "Authenticatie vereist.",
            401,
            {"WWW-Authenticate": 'Basic realm="Net Worth Check"'},
        )

    @app.get("/healthz")
    def healthcheck():
        return Response("ok", 200, {"Content-Type": "text/plain; charset=utf-8"})

    @app.get("/version")
    def version():
        text = f"{version_info['version']} ({version_info['commit']})"
        if version_info["built"]:
            text += f", gebouwd {version_info['built']}"
        return Response(text + "\n", 200, {"Content-Type": "text/plain; charset=utf-8"})

    app.jinja_env.globals.update(
        version_info=version_info,
        amount_input=amount_input,
        date_input=date_input,
        format_date=format_date,
        money=money,
        aligned_money=aligned_money,
        aligned_percent=aligned_percent,
        aligned_change=aligned_change,
        percent=percent,
        period_label=period_label,
    )

    @app.get("/")
    def dashboard():
        rows = list(db.dashboard_rows())
        selected_id = request.args.get("week", type=int)
        selected_index = len(rows) - 1 if rows else None
        if selected_id is not None:
            selected_index = next((index for index, row in enumerate(rows) if int(row["id"]) == selected_id), selected_index)
        selected = rows[selected_index] if selected_index is not None and selected_index >= 0 else None
        previous = rows[selected_index - 1] if selected_index is not None and selected_index > 0 else None
        delta = (float(selected["net_worth"]) - float(previous["net_worth"])) if selected and previous else 0.0
        previous_breakdown = list(db.asset_breakdown(int(previous["id"]))) if previous else []
        previous_amounts = {int(row["id"]): float(row["amount"]) for row in previous_breakdown}
        breakdown = _asset_breakdown_with_change(
            list(db.asset_breakdown(int(selected["id"]))) if selected else [],
            previous_amounts if previous else None,
        )
        grouped: dict[str, float] = {}
        for row in breakdown:
            grouped[row["category"]] = grouped.get(row["category"], 0.0) + float(row["amount"])
        total_grouped = sum(grouped.values()) or 1.0
        selected_date = date.fromisoformat(selected["entry_date"]) if selected else date.today()
        passive_summary = db.passive_income_summary(selected_date)
        period = request.args.get("periode", "week")
        if period not in db.PERIODS:
            period = "week"
        # Maand/jaar-mutaties volgen de gekozen peildatum: alleen weken t/m de geselecteerde week.
        rows_until_selected = rows[: selected_index + 1] if selected_index is not None else []
        month_rows = db.period_rows("maand", rows_until_selected)
        year_rows = db.period_rows("jaar", rows_until_selected)
        return render_template(
            "dashboard.html",
            rows=rows,
            latest=selected,
            selected=selected,
            delta=delta,
            period=period,
            period_rows=db.period_rows(period, rows),
            selected_month=month_rows[-1] if month_rows else None,
            selected_year=year_rows[-1] if year_rows else None,
            grouped=sorted(grouped.items()),
            total_grouped=total_grouped,
            breakdown=breakdown,
            open_bills_total=db.open_bills_total_for_week(int(selected["id"])) if selected else 0,
            passive_summary=passive_summary,
        )

    @app.get("/weekly")
    def weekly():
        selected_id = request.args.get("id", type=int)
        edit = request.args.get("edit") == "1"
        entries = db.list_weekly_entries()
        if selected_id is None and entries:
            selected_id = entries[0].id
        selected = _entry_by_id(selected_id) if selected_id else None
        asset_values, liability_values = ({}, {})
        if selected:
            asset_values, liability_values = db.get_weekly_values(selected.id)
        form = _weekly_form(selected, asset_values, liability_values)
        can_edit = selected is None or edit or (selected is not None and not selected.locked)
        if can_edit:
            _apply_open_bills_total(form)
        return render_template(
            "weekly.html",
            entries=entries,
            selected=selected,
            form=form,
            can_edit=can_edit,
            assets=db.list_items("assets", active_only=True),
            liabilities=db.list_items("liabilities", active_only=True),
            totals_by_id={row["id"]: row for row in db.dashboard_rows()},
        )

    @app.get("/weekly/new")
    def new_week():
        latest = db.list_weekly_entries()
        selected = None
        asset_values, liability_values = ({}, {})
        passive_income = 0.0
        if latest:
            asset_values, liability_values = db.get_weekly_values(latest[0].id)
        form = {
            "id": "",
            "entry_date": date_input(),
            "notes": "",
            "asset_values": {item_id: amount_input(value) for item_id, value in asset_values.items()},
            "liability_values": {item_id: amount_input(value) for item_id, value in liability_values.items()},
        }
        _apply_open_bills_total(form)
        return render_template(
            "weekly.html",
            entries=db.list_weekly_entries(),
            selected=selected,
            form=form,
            can_edit=True,
            assets=db.list_items("assets", active_only=True),
            liabilities=db.list_items("liabilities", active_only=True),
            totals_by_id={row["id"]: row for row in db.dashboard_rows()},
        )

    @app.get("/open-bills")
    def open_bills():
        return render_template(
            "open_bills.html",
            open_bills=_open_bill_rows(),
            open_bills_total=db.current_open_bills_total(),
        )

    @app.get("/passive-income")
    def passive_income():
        today = date.today()
        selected_year = request.args.get("year", type=int) or today.year
        selected_month = request.args.get("month", type=int)
        if selected_month is None:
            selected_month = today.month
        years = db.passive_income_years()
        if selected_year not in years:
            years.insert(0, selected_year)
        entries = db.list_passive_income_entries(selected_year, selected_month or None)
        return render_template(
            "passive_income.html",
            entries=entries,
            filtered_total=sum(entry.amount for entry in entries),
            sources=db.list_passive_income_sources(active_only=True),
            funds=db.list_passive_income_funds(active_only=True),
            categories=["Rente", "Dividend", "Rendement"],
            months=[
                (0, "Alle maanden"),
                (1, "Januari"),
                (2, "Februari"),
                (3, "Maart"),
                (4, "April"),
                (5, "Mei"),
                (6, "Juni"),
                (7, "Juli"),
                (8, "Augustus"),
                (9, "September"),
                (10, "Oktober"),
                (11, "November"),
                (12, "December"),
            ],
            years=years,
            selected_month=selected_month,
            selected_year=selected_year,
            summary=db.passive_income_summary(),
        )

    @app.get("/passive-income/sources")
    def passive_income_sources():
        selected_id = request.args.get("id", type=int)
        sources = db.list_passive_income_sources()
        selected = next((source for source in sources if source.id == selected_id), None)
        return render_template(
            "passive_income_sources.html",
            sources=sources,
            selected=selected,
        )

    @app.get("/passive-income/funds")
    def passive_income_funds():
        selected_id = request.args.get("id", type=int)
        funds = db.list_passive_income_funds()
        selected = next((fund for fund in funds if fund.id == selected_id), None)
        return render_template(
            "passive_income_funds.html",
            funds=funds,
            selected=selected,
        )

    @app.post("/passive-income/funds/save")
    def save_passive_income_fund():
        try:
            db.upsert_passive_income_fund(
                request.form.get("fund_id", type=int),
                request.form.get("name", ""),
                request.form.get("isin", ""),
                request.form.get("symbol", ""),
                request.form.get("currency", ""),
                request.form.get("active") == "on",
            )
            flash("Fonds opgeslagen.", "success")
        except Exception as exc:
            flash(str(exc), "error")
        return redirect(url_for("passive_income_funds"))

    @app.post("/passive-income/funds/<int:fund_id>/delete")
    def delete_passive_income_fund(fund_id: int):
        try:
            db.delete_passive_income_fund(fund_id)
            flash("Fonds verwijderd.", "success")
        except Exception as exc:
            flash(str(exc), "error")
        return redirect(url_for("passive_income_funds"))

    @app.post("/weekly/save")
    def save_week():
        try:
            weekly_id = request.form.get("weekly_id", type=int)
            entry_date = parse_entry_date(request.form["entry_date"])
            asset_values = _amounts_from_form("asset_")
            liability_values = _amounts_from_form("liability_")
            saved_id = db.save_weekly_entry(
                weekly_id,
                entry_date,
                0,
                request.form.get("notes", ""),
                asset_values,
                liability_values,
            )
            flash("Week opgeslagen en vergrendeld.", "success")
            return redirect(url_for("weekly", id=saved_id))
        except Exception as exc:
            flash(str(exc), "error")
            return redirect(url_for("weekly"))

    @app.post("/weekly/<int:weekly_id>/unlock")
    def unlock_week(weekly_id: int):
        db.set_week_locked(weekly_id, False)
        flash("Week ontgrendeld.", "success")
        return redirect(url_for("weekly", id=weekly_id, edit=1))

    @app.post("/weekly/<int:weekly_id>/delete")
    def delete_week(weekly_id: int):
        entry = _entry_by_id(weekly_id)
        if entry and entry.locked:
            flash("Ontgrendel de week eerst voordat je deze verwijdert.", "error")
            return redirect(url_for("weekly", id=weekly_id))
        db.delete_weekly_entry(weekly_id)
        flash("Week verwijderd.", "success")
        return redirect(url_for("weekly"))

    @app.get("/items/<table>")
    def items(table: str):
        _validate_table(table)
        selected_id = request.args.get("id", type=int)
        selected = next((item for item in db.list_items(table) if item.id == selected_id), None)
        return render_template(
            "items.html",
            table=table,
            title="Assets" if table == "assets" else "Liabilities",
            items=db.list_items(table),
            selected=selected,
        )

    @app.post("/items/<table>/save")
    def save_item(table: str):
        _validate_table(table)
        try:
            db.upsert_item(
                table,
                request.form.get("item_id", type=int),
                request.form.get("name", ""),
                request.form.get("category", ""),
                request.form.get("active") == "on",
            )
            flash("Post opgeslagen.", "success")
        except Exception as exc:
            flash(str(exc), "error")
        return redirect(url_for("items", table=table))

    @app.post("/passive-income/save")
    def save_passive_income():
        try:
            income_date = parse_entry_date(request.form.get("income_date", ""))
            db.upsert_passive_income_entry(
                request.form.get("entry_id", type=int),
                income_date,
                request.form.get("source", ""),
                request.form.get("category", ""),
                parse_amount(request.form.get("amount", "")),
                request.form.get("notes", ""),
                request.form.get("fund_id", type=int),
            )
            flash("Passief inkomen opgeslagen.", "success")
            return redirect(url_for("passive_income", year=int(income_date[:4]), month=int(income_date[5:7])))
        except Exception as exc:
            flash(str(exc), "error")
            return redirect(url_for("passive_income"))

    @app.post("/passive-income/<int:entry_id>/delete")
    def delete_passive_income(entry_id: int):
        db.delete_passive_income_entry(entry_id)
        flash("Passief inkomen verwijderd.", "success")
        return redirect(url_for("passive_income"))

    @app.post("/passive-income/sources/save")
    def save_passive_income_source():
        try:
            db.upsert_passive_income_source(
                request.form.get("source_id", type=int),
                request.form.get("name", ""),
                request.form.get("active") == "on",
            )
            flash("Broker/Bank opgeslagen.", "success")
        except Exception as exc:
            flash(str(exc), "error")
        return redirect(url_for("passive_income_sources"))

    @app.post("/passive-income/sources/<int:source_id>/delete")
    def delete_passive_income_source(source_id: int):
        try:
            db.delete_passive_income_source(source_id)
            flash("Broker/Bank verwijderd.", "success")
        except Exception as exc:
            flash(str(exc), "error")
        return redirect(url_for("passive_income_sources"))

    @app.post("/items/<table>/<int:item_id>/delete")
    def delete_item(table: str, item_id: int):
        _validate_table(table)
        try:
            db.delete_item(table, item_id)
            flash("Post verwijderd.", "success")
        except Exception as exc:
            flash(str(exc), "error")
        return redirect(url_for("items", table=table))

    @app.post("/open-bills/save")
    def save_open_bill():
        try:
            bill_id = request.form.get("bill_id", type=int)
            description = request.form.get("description", "")
            amount = parse_amount(request.form.get("amount", ""))
            if bill_id:
                db.update_open_bill(bill_id, description, amount)
            else:
                db.add_open_bill(description, amount)
            flash("Openstaande rekening opgeslagen.", "success")
        except Exception as exc:
            flash(str(exc), "error")
        return redirect(url_for("open_bills"))

    @app.post("/open-bills/<int:bill_id>/delete")
    def delete_open_bill(bill_id: int):
        db.delete_open_bill(bill_id)
        flash("Openstaande rekening verwijderd.", "success")
        return redirect(url_for("open_bills"))

    return app


def _entry_by_id(weekly_id: int | None) -> db.WeeklyEntry | None:
    if weekly_id is None:
        return None
    return next((entry for entry in db.list_weekly_entries() if entry.id == weekly_id), None)


def _weekly_form(
    selected: db.WeeklyEntry | None,
    asset_values: dict[int, float],
    liability_values: dict[int, float],
) -> dict:
    return {
        "id": selected.id if selected else "",
        "entry_date": date_input(selected.entry_date) if selected else date_input(),
        "notes": selected.notes if selected else "",
        "asset_values": {item_id: amount_input(value) for item_id, value in asset_values.items()},
        "liability_values": {item_id: amount_input(value) for item_id, value in liability_values.items()},
    }


def _apply_open_bills_total(form: dict) -> None:
    for item in db.list_items("liabilities", active_only=True):
        if item.name.lower() == "openstaande rekeningen":
            form["liability_values"][item.id] = amount_input(db.current_open_bills_total())


def _amounts_from_form(prefix: str) -> dict[int, float]:
    values: dict[int, float] = {}
    for key, value in request.form.items():
        if key.startswith(prefix):
            values[int(key.removeprefix(prefix))] = parse_amount(value)
    return values


def _open_bill_rows() -> list[dict]:
    return [
        {"id": int(row["id"]), "description": row["description"], "amount": float(row["amount"])}
        for row in db.list_open_bills()
    ]


def _validate_table(table: str) -> None:
    if table not in {"assets", "liabilities"}:
        raise ValueError("Onbekende tabel.")


def _asset_breakdown_with_change(rows: list, previous_amounts: dict[int, float] | None) -> list[dict]:
    enriched = []
    for row in rows:
        amount = float(row["amount"])
        previous_amount = previous_amounts.get(int(row["id"])) if previous_amounts is not None else None
        change_amount = amount - previous_amount if previous_amount is not None else None
        change_percent = (
            change_amount / previous_amount
            if change_amount is not None and previous_amount not in (None, 0)
            else None
        )
        enriched.append(
            {
                "category": row["category"],
                "name": row["name"],
                "amount": amount,
                "change_amount": change_amount,
                "change_percent": change_percent,
            }
        )
    return enriched


def aligned_money(value: float) -> Markup:
    amount = float(value or 0)
    sign = "-" if amount < 0 else ""
    integer, fraction = amount_input(abs(amount)).split(",", 1)
    return Markup(
        '<span class="decimal-align money-decimal">'
        '<span class="currency">€</span>'
        f'<span class="whole">{escape(sign)}{escape(integer)}</span>'
        '<span class="separator">,</span>'
        f'<span class="fraction">{escape(fraction)}</span>'
        "</span>"
    )


def aligned_change(value: float | None, value_percent: float | None) -> Markup:
    if value is None:
        return Markup('<span class="muted-value">-</span>')
    amount = float(value)
    class_name = "positive" if amount > 0 else "negative" if amount < 0 else ""
    percent_markup = aligned_percent(value_percent) if value_percent is not None else Markup('<span class="muted-value">n.v.t.</span>')
    return Markup(
        f'<span class="change-display {class_name}">'
        f'<span class="change-amount">{aligned_money(amount)}</span>'
        '<span class="change-percent">(</span>'
        f'<span class="change-percent">{percent_markup}</span>'
        '<span class="change-percent">)</span>'
        "</span>"
    )


def aligned_percent(value: float) -> Markup:
    text = percent(value or 0)
    number = text[:-1]
    sign = "-" if number.startswith("-") else ""
    if sign:
        number = number[1:]
    whole, fraction = number.split(",", 1)
    return Markup(
        '<span class="decimal-align percent-decimal">'
        f'<span class="whole">{escape(sign)}{escape(whole)}</span>'
        '<span class="separator">,</span>'
        f'<span class="fraction">{escape(fraction)}</span>'
        '<span class="suffix">%</span>'
        "</span>"
    )


app = create_app()
