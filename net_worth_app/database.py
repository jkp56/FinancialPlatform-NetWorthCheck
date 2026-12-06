from __future__ import annotations

import sqlite3
from dataclasses import dataclass
import os
from datetime import date
from pathlib import Path

from formats import format_date, parse_entry_date


DB_PATH = Path(os.environ.get("NET_WORTH_DB_PATH", Path(__file__).with_name("net_worth.sqlite3")))


DEFAULT_ASSETS = [
    ("Marktwaarde huis", "Vastgoed"),
    ("Contantgeld", "Contant"),
    ("Ayvens Spaar", "Spaar"),
    ("ING Spaar", "Spaar"),
    ("Belegging GR", "Beleggingen"),
    ("Belegging TRJ", "Beleggingen"),
    ("Belegging TRM", "Beleggingen"),
    ("Belegging Bux", "Beleggingen"),
    ("Reservering (NN)", "Spaar"),
    ("Saldo ING JKP", "Saldi rekeningen"),
    ("Saldo MP", "Saldi rekeningen"),
    ("Saldo Openbank", "Saldi rekeningen"),
    ("Saldo Wise", "Saldi rekeningen"),
    ("Saldo TRJ", "Saldi rekeningen"),
    ("Saldo TRM", "Saldi rekeningen"),
    ("Saldo Bux", "Saldi rekeningen"),
]

DEFAULT_LIABILITIES = [
    ("Hypotheek", "Schuld"),
    ("Belastingschuld1", "Belasting"),
    ("Belastingschuld2", "Belasting"),
    ("Openstaande rekeningen", "Kortlopend"),
]

DEFAULT_PASSIVE_INCOME_SOURCES = [
    "Trade Republic Jan",
    "Trade Republic Monika",
    "BUX",
    "Gold Republic",
    "ING Sparen",
    "Ayvens Sparen",
    "Reservering (NN)",
]


@dataclass(frozen=True)
class Item:
    id: int
    name: str
    category: str
    active: bool


@dataclass(frozen=True)
class WeeklyEntry:
    id: int
    entry_date: str
    passive_income: float
    notes: str
    locked: bool


@dataclass(frozen=True)
class PassiveIncomeEntry:
    id: int
    income_date: str
    source: str
    category: str
    amount: float
    notes: str
    fund_id: int | None
    fund_name: str
    fund_isin: str


@dataclass(frozen=True)
class PassiveIncomeSource:
    id: int
    name: str
    active: bool


@dataclass(frozen=True)
class PassiveIncomeFund:
    id: int
    name: str
    isin: str
    symbol: str
    currency: str
    active: bool


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS liabilities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS weekly_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_date TEXT NOT NULL UNIQUE,
                passive_income REAL NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                locked INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS weekly_asset_values (
                weekly_id INTEGER NOT NULL,
                asset_id INTEGER NOT NULL,
                amount REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (weekly_id, asset_id),
                FOREIGN KEY (weekly_id) REFERENCES weekly_data(id) ON DELETE CASCADE,
                FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS weekly_liability_values (
                weekly_id INTEGER NOT NULL,
                liability_id INTEGER NOT NULL,
                amount REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (weekly_id, liability_id),
                FOREIGN KEY (weekly_id) REFERENCES weekly_data(id) ON DELETE CASCADE,
                FOREIGN KEY (liability_id) REFERENCES liabilities(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS weekly_open_bills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                weekly_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                amount REAL NOT NULL DEFAULT 0,
                FOREIGN KEY (weekly_id) REFERENCES weekly_data(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS open_bills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                description TEXT NOT NULL,
                amount REAL NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS passive_income_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS passive_income_funds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                isin TEXT NOT NULL DEFAULT '',
                symbol TEXT NOT NULL DEFAULT '',
                currency TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1,
                UNIQUE(name, isin)
            );

            CREATE TABLE IF NOT EXISTS passive_income_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                income_date TEXT NOT NULL,
                source TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '',
                amount REAL NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                fund_id INTEGER NULL,
                FOREIGN KEY (fund_id) REFERENCES passive_income_funds(id) ON DELETE SET NULL
            );
            """
        )
        passive_entry_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(passive_income_entries)").fetchall()
        }
        if "fund_id" not in passive_entry_columns:
            conn.execute("ALTER TABLE passive_income_entries ADD COLUMN fund_id INTEGER NULL REFERENCES passive_income_funds(id) ON DELETE SET NULL")
        weekly_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(weekly_data)").fetchall()
        }
        if "locked" not in weekly_columns:
            conn.execute("ALTER TABLE weekly_data ADD COLUMN locked INTEGER NOT NULL DEFAULT 1")
        existing_open_bills = conn.execute("SELECT COUNT(*) AS count FROM open_bills").fetchone()
        if existing_open_bills and int(existing_open_bills["count"]) == 0:
            conn.execute(
                """
                INSERT INTO open_bills (description, amount)
                SELECT description, amount
                FROM weekly_open_bills
                WHERE weekly_id = (
                    SELECT weekly_id
                    FROM weekly_open_bills
                    ORDER BY weekly_id DESC
                    LIMIT 1
                )
                """
            )
        for name, category in DEFAULT_ASSETS:
            conn.execute(
                "INSERT OR IGNORE INTO assets (name, category, active) VALUES (?, ?, 1)",
                (name, category),
            )
        for name, category in DEFAULT_LIABILITIES:
            conn.execute(
                "INSERT OR IGNORE INTO liabilities (name, category, active) VALUES (?, ?, 1)",
                (name, category),
            )
        for name in DEFAULT_PASSIVE_INCOME_SOURCES:
            conn.execute(
                "INSERT OR IGNORE INTO passive_income_sources (name, active) VALUES (?, 1)",
                (name,),
            )


def list_items(table: str, active_only: bool = False) -> list[Item]:
    where = "WHERE active = 1" if active_only else ""
    with connect() as conn:
        rows = conn.execute(
            f"SELECT id, name, category, active FROM {table} {where} ORDER BY active DESC, category, name"
        ).fetchall()
    return [Item(row["id"], row["name"], row["category"], bool(row["active"])) for row in rows]


def upsert_item(table: str, item_id: int | None, name: str, category: str, active: bool) -> None:
    if not name.strip():
        raise ValueError("Naam is verplicht.")
    with connect() as conn:
        if item_id:
            conn.execute(
                f"UPDATE {table} SET name = ?, category = ?, active = ? WHERE id = ?",
                (name.strip(), category.strip(), int(active), item_id),
            )
        else:
            conn.execute(
                f"INSERT INTO {table} (name, category, active) VALUES (?, ?, ?)",
                (name.strip(), category.strip(), int(active)),
            )


def delete_item(table: str, item_id: int) -> None:
    with connect() as conn:
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))


def list_weekly_entries() -> list[WeeklyEntry]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, entry_date, passive_income, notes, locked
            FROM weekly_data
            ORDER BY entry_date DESC
            """
        ).fetchall()
    return [
        WeeklyEntry(row["id"], row["entry_date"], row["passive_income"], row["notes"], bool(row["locked"]))
        for row in rows
    ]


def get_weekly_values(weekly_id: int) -> tuple[dict[int, float], dict[int, float]]:
    with connect() as conn:
        asset_rows = conn.execute(
            "SELECT asset_id, amount FROM weekly_asset_values WHERE weekly_id = ?",
            (weekly_id,),
        ).fetchall()
        liability_rows = conn.execute(
            "SELECT liability_id, amount FROM weekly_liability_values WHERE weekly_id = ?",
            (weekly_id,),
        ).fetchall()
    return (
        {row["asset_id"]: float(row["amount"]) for row in asset_rows},
        {row["liability_id"]: float(row["amount"]) for row in liability_rows},
    )


def get_weekly_open_bills(weekly_id: int) -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT id, description, amount
            FROM weekly_open_bills
            WHERE weekly_id = ?
            ORDER BY id
            """,
            (weekly_id,),
        ).fetchall()


def ensure_open_bills_placeholder(weekly_id: int) -> None:
    with connect() as conn:
        existing = conn.execute(
            "SELECT COUNT(*) AS count FROM weekly_open_bills WHERE weekly_id = ?",
            (weekly_id,),
        ).fetchone()
        if existing and int(existing["count"]) > 0:
            return

        row = conn.execute(
            """
            SELECT COALESCE(v.amount, 0) AS amount
            FROM liabilities l
            LEFT JOIN weekly_liability_values v
                ON v.liability_id = l.id
                AND v.weekly_id = ?
            WHERE lower(l.name) = lower(?)
            """,
            (weekly_id, "Openstaande rekeningen"),
        ).fetchone()
        amount = float(row["amount"] if row else 0)
        if amount:
            conn.execute(
                """
                INSERT INTO weekly_open_bills (weekly_id, description, amount)
                VALUES (?, ?, ?)
                """,
                (weekly_id, "Openstaande rekeningen totaal", amount),
            )


def list_open_bills() -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT id, description, amount
            FROM open_bills
            ORDER BY id
            """
        ).fetchall()


def add_open_bill(description: str, amount: float) -> int:
    if not description.strip():
        raise ValueError("Omschrijving is verplicht.")
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO open_bills (description, amount) VALUES (?, ?)",
            (description.strip(), amount),
        )
        return int(cur.lastrowid)


def update_open_bill(bill_id: int, description: str, amount: float) -> None:
    if not description.strip():
        raise ValueError("Omschrijving is verplicht.")
    with connect() as conn:
        conn.execute(
            "UPDATE open_bills SET description = ?, amount = ? WHERE id = ?",
            (description.strip(), amount, bill_id),
        )


def delete_open_bill(bill_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM open_bills WHERE id = ?", (bill_id,))


def current_open_bills_total() -> float:
    with connect() as conn:
        row = conn.execute("SELECT COALESCE(SUM(amount), 0) AS total FROM open_bills").fetchone()
    return float(row["total"] if row else 0)


def save_weekly_entry(
    weekly_id: int | None,
    entry_date: str,
    passive_income: float,
    notes: str,
    asset_values: dict[int, float],
    liability_values: dict[int, float],
) -> int:
    entry_date = parse_entry_date(entry_date)
    with connect() as conn:
        if weekly_id:
            try:
                conn.execute(
                    "UPDATE weekly_data SET entry_date = ?, passive_income = ?, notes = ?, locked = 1 WHERE id = ?",
                    (entry_date, passive_income, notes.strip(), weekly_id),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"Er bestaat al een weekmeting op {format_date(entry_date)}.") from exc
        else:
            try:
                cur = conn.execute(
                    "INSERT INTO weekly_data (entry_date, passive_income, notes, locked) VALUES (?, ?, ?, 1)",
                    (entry_date, passive_income, notes.strip()),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"Er bestaat al een weekmeting op {format_date(entry_date)}.") from exc
            weekly_id = int(cur.lastrowid)

        conn.execute("DELETE FROM weekly_asset_values WHERE weekly_id = ?", (weekly_id,))
        conn.execute("DELETE FROM weekly_liability_values WHERE weekly_id = ?", (weekly_id,))
        bill_liability = conn.execute(
            "SELECT id FROM liabilities WHERE lower(name) = lower(?)",
            ("Openstaande rekeningen",),
        ).fetchone()
        if bill_liability:
            open_bills_total = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS total FROM open_bills"
            ).fetchone()
            liability_values[int(bill_liability["id"])] = float(open_bills_total["total"] if open_bills_total else 0)

        conn.executemany(
            "INSERT INTO weekly_asset_values (weekly_id, asset_id, amount) VALUES (?, ?, ?)",
            [(weekly_id, item_id, amount) for item_id, amount in asset_values.items()],
        )
        conn.executemany(
            "INSERT INTO weekly_liability_values (weekly_id, liability_id, amount) VALUES (?, ?, ?)",
            [(weekly_id, item_id, amount) for item_id, amount in liability_values.items()],
        )
    return weekly_id


def set_week_locked(weekly_id: int, locked: bool) -> None:
    with connect() as conn:
        conn.execute("UPDATE weekly_data SET locked = ? WHERE id = ?", (int(locked), weekly_id))


def delete_weekly_entry(weekly_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM weekly_data WHERE id = ?", (weekly_id,))


def list_passive_income_entries(year: int | None = None, month: int | None = None) -> list[PassiveIncomeEntry]:
    where = []
    params: list[str] = []
    if year:
        where.append("substr(income_date, 1, 4) = ?")
        params.append(f"{year:04d}")
    if month:
        where.append("substr(income_date, 6, 2) = ?")
        params.append(f"{month:02d}")
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    with connect() as conn:
        rows = conn.execute(
            f"""
            SELECT
                e.id, e.income_date, e.source, e.category, e.amount, e.notes,
                e.fund_id, COALESCE(f.name, '') AS fund_name, COALESCE(f.isin, '') AS fund_isin
            FROM passive_income_entries e
            LEFT JOIN passive_income_funds f ON f.id = e.fund_id
            {where_sql}
            ORDER BY e.income_date DESC, e.id DESC
            """,
            params,
        ).fetchall()
    return [
        PassiveIncomeEntry(
            int(row["id"]),
            row["income_date"],
            row["source"],
            row["category"],
            float(row["amount"]),
            row["notes"],
            row["fund_id"],
            row["fund_name"],
            row["fund_isin"],
        )
        for row in rows
    ]


def passive_income_years() -> list[int]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT CAST(substr(income_date, 1, 4) AS INTEGER) AS year
            FROM passive_income_entries
            ORDER BY year DESC
            """
        ).fetchall()
    return [int(row["year"]) for row in rows if row["year"]]


def upsert_passive_income_entry(
    entry_id: int | None,
    income_date: str,
    source: str,
    category: str,
    amount: float,
    notes: str,
    fund_id: int | None = None,
) -> None:
    income_date = parse_entry_date(income_date)
    if not source.strip():
        raise ValueError("Bron is verplicht.")
    with connect() as conn:
        if entry_id:
            conn.execute(
                """
                UPDATE passive_income_entries
                SET income_date = ?, source = ?, category = ?, amount = ?, notes = ?, fund_id = ?
                WHERE id = ?
                """,
                (income_date, source.strip(), category.strip(), amount, notes.strip(), fund_id, entry_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO passive_income_entries (income_date, source, category, amount, notes, fund_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (income_date, source.strip(), category.strip(), amount, notes.strip(), fund_id),
            )


def delete_passive_income_entry(entry_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM passive_income_entries WHERE id = ?", (entry_id,))


def list_passive_income_sources(active_only: bool = False) -> list[PassiveIncomeSource]:
    where = "WHERE active = 1" if active_only else ""
    with connect() as conn:
        rows = conn.execute(
            f"""
            SELECT id, name, active
            FROM passive_income_sources
            {where}
            ORDER BY active DESC, name
            """
        ).fetchall()
    return [PassiveIncomeSource(int(row["id"]), row["name"], bool(row["active"])) for row in rows]


def upsert_passive_income_source(source_id: int | None, name: str, active: bool) -> None:
    if not name.strip():
        raise ValueError("Broker/Bank is verplicht.")
    with connect() as conn:
        if source_id:
            conn.execute(
                "UPDATE passive_income_sources SET name = ?, active = ? WHERE id = ?",
                (name.strip(), int(active), source_id),
            )
        else:
            conn.execute(
                "INSERT INTO passive_income_sources (name, active) VALUES (?, ?)",
                (name.strip(), int(active)),
            )


def delete_passive_income_source(source_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM passive_income_sources WHERE id = ?", (source_id,))


def list_passive_income_funds(active_only: bool = False) -> list[PassiveIncomeFund]:
    where = "WHERE active = 1" if active_only else ""
    with connect() as conn:
        rows = conn.execute(
            f"""
            SELECT id, name, isin, symbol, currency, active
            FROM passive_income_funds
            {where}
            ORDER BY active DESC, name, isin
            """
        ).fetchall()
    return [
        PassiveIncomeFund(
            int(row["id"]),
            row["name"],
            row["isin"],
            row["symbol"],
            row["currency"],
            bool(row["active"]),
        )
        for row in rows
    ]


def upsert_passive_income_fund(
    fund_id: int | None,
    name: str,
    isin: str,
    symbol: str,
    currency: str,
    active: bool,
) -> None:
    if not name.strip() and not isin.strip() and not symbol.strip():
        raise ValueError("Vul minimaal naam, ISIN of symbool in.")
    display_name = name.strip() or isin.strip() or symbol.strip()
    with connect() as conn:
        if fund_id:
            conn.execute(
                """
                UPDATE passive_income_funds
                SET name = ?, isin = ?, symbol = ?, currency = ?, active = ?
                WHERE id = ?
                """,
                (display_name, isin.strip(), symbol.strip(), currency.strip(), int(active), fund_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO passive_income_funds (name, isin, symbol, currency, active)
                VALUES (?, ?, ?, ?, ?)
                """,
                (display_name, isin.strip(), symbol.strip(), currency.strip(), int(active)),
            )


def delete_passive_income_fund(fund_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM passive_income_funds WHERE id = ?", (fund_id,))



def passive_income_month_total(year: int, month: int) -> float:
    month_key = f"{year:04d}-{month:02d}"
    with connect() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM passive_income_entries
            WHERE substr(income_date, 1, 7) = ?
            """,
            (month_key,),
        ).fetchone()
    return float(row["total"] if row else 0)


def passive_income_summary(reference_date: date | None = None) -> dict[str, float]:
    today = reference_date or date.today()
    previous_year = today.year if today.month > 1 else today.year - 1
    previous_month = today.month - 1 if today.month > 1 else 12
    start_month_index = today.year * 12 + today.month - 11
    start_year = (start_month_index - 1) // 12
    start_month = ((start_month_index - 1) % 12) + 1
    start_date = f"{start_year:04d}-{start_month:02d}-01"
    with connect() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM passive_income_entries
            WHERE income_date >= ?
            """,
            (start_date,),
        ).fetchone()
    last_12_months = float(row["total"] if row else 0)
    return {
        "current_month": passive_income_month_total(today.year, today.month),
        "previous_month": passive_income_month_total(previous_year, previous_month),
        "last_12_months": last_12_months,
        "monthly_average_12": last_12_months / 12,
    }


def dashboard_rows() -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT
                w.id,
                w.entry_date,
                w.passive_income,
                COALESCE(a.total_assets, 0) AS total_assets,
                COALESCE(l.total_liabilities, 0) AS total_liabilities,
                COALESCE(a.total_assets, 0) - COALESCE(l.total_liabilities, 0) AS net_worth
            FROM weekly_data w
            LEFT JOIN (
                SELECT weekly_id, SUM(amount) AS total_assets
                FROM weekly_asset_values
                GROUP BY weekly_id
            ) a ON a.weekly_id = w.id
            LEFT JOIN (
                SELECT weekly_id, SUM(amount) AS total_liabilities
                FROM weekly_liability_values
                GROUP BY weekly_id
            ) l ON l.weekly_id = w.id
            ORDER BY w.entry_date
            """
        ).fetchall()


PERIODS = ("week", "maand", "jaar")


def period_rows(period: str = "week", rows: list[sqlite3.Row] | None = None) -> list[dict]:
    """Net worth per week, maand of jaar (oud -> nieuw), alleen-lezen.

    Net worth is een standwaarde: per maand/jaar telt de laatste weekmeting
    binnen die periode. Mutatie is het verschil met de vorige periode; voor de
    eerste periode (geen vorige) het verschil met de eerste meting erbinnen.
    """
    if period not in PERIODS:
        raise ValueError(f"Onbekende periode: {period}")
    if rows is None:
        rows = dashboard_rows()

    def key_for(entry_date: str) -> str:
        if period == "maand":
            return entry_date[:7]
        if period == "jaar":
            return entry_date[:4]
        return entry_date

    # dashboard_rows is gesorteerd op datum, dus de laatste per sleutel wint.
    last_per_period: dict[str, sqlite3.Row] = {}
    first_per_period: dict[str, sqlite3.Row] = {}
    counts: dict[str, int] = {}
    for row in rows:
        key = key_for(row["entry_date"])
        first_per_period.setdefault(key, row)
        last_per_period[key] = row
        counts[key] = counts.get(key, 0) + 1

    result: list[dict] = []
    previous_net: float | None = None
    for key in sorted(last_per_period):
        row = last_per_period[key]
        net = float(row["net_worth"])
        base_net = previous_net
        base_date = None
        if base_net is None and counts[key] > 1:
            # Geen vorige periode: groei sinds de eerste meting in deze periode.
            base_net = float(first_per_period[key]["net_worth"])
            base_date = first_per_period[key]["entry_date"]
        delta = net - base_net if base_net is not None else None
        delta_pct = delta / abs(base_net) if delta is not None and base_net else None
        result.append(
            {
                "id": int(row["id"]),
                "period": key,
                "entry_date": row["entry_date"],
                "weeks": counts[key],
                "total_assets": float(row["total_assets"]),
                "total_liabilities": float(row["total_liabilities"]),
                "net_worth": net,
                "delta": delta,
                "delta_pct": delta_pct,
                "base_date": base_date,
            }
        )
        previous_net = net
    return result


def asset_breakdown(weekly_id: int) -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT a.id, a.category, a.name, COALESCE(v.amount, 0) AS amount
            FROM assets a
            LEFT JOIN weekly_asset_values v
                ON v.asset_id = a.id
                AND v.weekly_id = ?
            WHERE a.active = 1
            ORDER BY a.category, a.name
            """,
            (weekly_id,),
        ).fetchall()


def open_bills_total_for_week(weekly_id: int) -> float:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(v.amount, 0) AS amount
            FROM liabilities l
            LEFT JOIN weekly_liability_values v
                ON v.liability_id = l.id
                AND v.weekly_id = ?
            WHERE lower(l.name) = lower(?)
            """,
            (weekly_id, "Openstaande rekeningen"),
        ).fetchone()
    return float(row["amount"] if row else 0)


def latest_asset_breakdown() -> list[sqlite3.Row]:
    rows = dashboard_rows()
    if not rows:
        return []
    return asset_breakdown(int(rows[-1]["id"]))


def latest_open_bills_total() -> float:
    return current_open_bills_total()
