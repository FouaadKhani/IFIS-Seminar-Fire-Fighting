"""
trello_gantt.py
---------------
Converts a Trello JSON export into a weekly Gantt chart grouped by month.

Usage:
    python trello_gantt.py <path_to_trello.json> [output.png]

If no output path is given, it saves as trello_gantt.png next to the script.
"""

import json
import sys
from datetime import date, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch


# ── colour palette ────────────────────────────────────────────────────────────
COLORS = {
    "Done":                "#5DCAA5",   # teal
    "In Progress":         "#85B7EB",   # blue
    "Todos":               "#FAC775",   # amber
    "Waitinglist":         "#F0997B",   # coral
    "Information":         "#B4B2A9",   # grey
    "Timeline 2 Semester": "#AFA9EC",   # purple
}
DEFAULT_COLOR = "#D3D1C7"
TODAY_COLOR   = "#E24B4A"
GRID_COLOR    = "#EBEBEB"
MONTH_BG      = ["#FAFAFA", "#F4F4F4"]  # alternating month band colours
TEXT_DARK     = "#1A1A1A"
TEXT_MID      = "#555555"

# Preferred display order for list sections; extras are appended alphabetically
LIST_ORDER = [
    "Done", "In Progress", "Todos",
    "Waitinglist", "Information", "Timeline 2 Semester",
]

# Chart layout constants (all in inches)
COL_W  = 0.55   # width of one week column
ROW_H  = 0.38   # height of one card/header row
LEFT_W = 3.8    # width of the task-label column on the left
TOP_H  = 1.1    # height reserved for the month + week header rows
BOT_H  = 0.7    # height reserved for the legend at the bottom
PAD    = 0.3    # outer padding on all sides


# ── date helpers ──────────────────────────────────────────────────────────────
def parse_date(s: str) -> date:
    """Return a date from the first 10 characters of an ISO-8601 string."""
    return date.fromisoformat(s[:10])


def week_monday(d: date) -> date:
    """Return the Monday of the week that contains d."""
    return d - timedelta(days=d.weekday())


def weeks_apart(a: date, b: date) -> int:
    """Number of full weeks between the Monday of a and the Monday of b."""
    return (week_monday(b) - week_monday(a)).days // 7


# ── data loading ──────────────────────────────────────────────────────────────
def load_cards(path: str) -> list[dict]:
    """Load open cards from a Trello JSON export.

    Skips closed cards and cards belonging to closed lists.
    Each returned dict contains:
        name    – card title
        list    – name of the Trello list the card belongs to
        due     – due date (date) or None
        created – date of last activity (used as a proxy for creation) or None
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    list_names = {
        lst["id"]: lst["name"]
        for lst in data.get("lists", [])
        if not lst.get("closed", False)
    }

    cards = []
    for card in data.get("cards", []):
        if card.get("closed", False):
            continue

        due_str      = card.get("due")
        activity_str = card.get("dateLastActivity")

        # Use due date when available, fall back to last-activity date
        task_date = (parse_date(due_str)      if due_str
                     else parse_date(activity_str) if activity_str
                     else None)

        cards.append({
            "name":    card["name"],
            "list":    list_names.get(card["idList"], "Unknown"),
            "due":     task_date,
            "created": parse_date(activity_str) if activity_str else None,
        })

    return cards


# ── timeline calculation ──────────────────────────────────────────────────────
def build_timeline(cards: list[dict], extra_weeks: int = 8):
    """Calculate the chart's date range and build header metadata.

    The range starts one week before the earliest date and ends
    `extra_weeks` weeks after the latest date. Today is always included.

    Returns:
        start        – Monday of the first visible week
        num_weeks    – total number of week columns
        week_labels  – list of (column_index, "W<n>") tuples
        month_groups – list of (col_start, col_end, "Mon YYYY") tuples
    """
    today     = date.today()
    all_dates = [c["due"]     for c in cards if c["due"]] + \
                [c["created"] for c in cards if c["created"]]

    earliest = min(all_dates, default=today)
    latest   = max(all_dates, default=today)

    # Pad the range so the chart always shows context around the data
    start = week_monday(min(earliest, today)) - timedelta(weeks=1)
    end   = week_monday(max(latest,   today)) + timedelta(weeks=extra_weeks)
    num_weeks = weeks_apart(start, end) + 1

    week_labels  = []
    month_groups = []
    current_year  = None
    current_month = None
    month_col_start = 0

    for col in range(num_weeks):
        week_date = start + timedelta(weeks=col)

        # "W1", "W2", … resets each month (not ISO week numbers)
        week_num_in_month = (week_date.day - 1) // 7 + 1
        week_labels.append((col, f"W{week_num_in_month}"))

        # Detect a month boundary and close the previous group
        if (week_date.year, week_date.month) != (current_year, current_month):
            if current_month is not None:
                label = date(current_year, current_month, 1).strftime("%b %Y")
                month_groups.append((month_col_start, col - 1, label))
            current_year  = week_date.year
            current_month = week_date.month
            month_col_start = col

    # Close the last month group
    month_groups.append((month_col_start, num_weeks - 1,
                         date(current_year, current_month, 1).strftime("%b %Y")))

    return start, num_weeks, week_labels, month_groups


# ── row ordering ───────────────────────────────────────────────────────────────
def build_rows(cards: list[dict]) -> list[tuple]:
    """Return chart rows in display order.

    Each row is a tuple: (type, label, list_name, card_or_None)
        type = "header" for section dividers, "card" for individual tasks.
    """
    card_lists     = {c["list"] for c in cards}
    ordered_lists  = [lst for lst in LIST_ORDER if lst in card_lists]
    extra_lists    = sorted(card_lists - set(LIST_ORDER))

    rows = []
    for lst in ordered_lists + extra_lists:
        rows.append(("header", lst, lst, None))
        for card in (c for c in cards if c["list"] == lst):
            rows.append(("card", card["name"], lst, card))

    return rows


# ── drawing sub-routines ───────────────────────────────────────────────────────
def draw_month_headers(ax, month_groups, col_x, fig_h):
    """Draw alternating coloured month bands with centred month labels."""
    for i, (cs, ce, label) in enumerate(month_groups):
        x0, x1 = col_x(cs), col_x(ce + 1)
        ax.add_patch(plt.Rectangle((x0, 0), x1 - x0, fig_h,
                                   color=MONTH_BG[i % 2], zorder=0))
        ax.text((x0 + x1) / 2, fig_h - PAD - 0.22, label,
                ha="center", va="center",
                fontsize=8.5, fontweight="bold", color=TEXT_DARK, zorder=3)
        ax.plot([x0, x0], [0, fig_h], color="#CCCCCC", lw=0.8, zorder=2)


def draw_week_headers(ax, week_labels, col_x, fig_h):
    """Draw week labels and vertical grid lines for each week column."""
    header_y = fig_h - PAD - 0.55
    for col, label in week_labels:
        x = col_x(col) + COL_W / 2
        ax.text(x, header_y, label,
                ha="center", va="center", fontsize=6.5, color=TEXT_MID, zorder=3)
        ax.plot([col_x(col), col_x(col)], [0, fig_h - TOP_H - PAD + 0.05],
                color=GRID_COLOR, lw=0.5, zorder=1)


def draw_today_line(ax, today_col, col_x, fig_h):
    """Draw a dashed red vertical line marking today's column."""
    tx = col_x(today_col) + COL_W / 2
    ax.plot([tx, tx], [BOT_H, fig_h - TOP_H - PAD],
            color=TODAY_COLOR, lw=1.5, linestyle="--", zorder=5)
    ax.text(tx, fig_h - TOP_H - PAD + 0.05, "Today",
            ha="center", va="bottom", fontsize=6.5,
            color=TODAY_COLOR, fontweight="bold", zorder=6)


def draw_card_bar(ax, col, lst, label, y_mid, col_x):
    """Draw a filled rounded rectangle for a card that has a date."""
    color = COLORS.get(lst, DEFAULT_COLOR)
    bar_w = COL_W * 0.85
    bar_h = ROW_H * 0.55
    bx    = col_x(col) + COL_W * 0.075
    by    = y_mid - bar_h / 2

    ax.add_patch(FancyBboxPatch((bx, by), bar_w, bar_h,
                                boxstyle="round,pad=0.01",
                                facecolor=color, edgecolor="none", zorder=4))

    # Show a short label inside the bar if there is enough room
    if bar_w > 0.3:
        short = label.split()[0][:8]
        ax.text(bx + bar_w / 2, y_mid, short,
                ha="center", va="center",
                fontsize=5.5, color=TEXT_DARK, zorder=5, alpha=0.85)


def draw_no_date_marker(ax, lst, y_mid, col_x):
    """Draw a hollow rounded rectangle in column 0 for cards with no date."""
    bx = col_x(0) + COL_W * 0.075
    by = y_mid - ROW_H * 0.2
    ax.add_patch(FancyBboxPatch((bx, by), COL_W * 0.85, ROW_H * 0.4,
                                boxstyle="round,pad=0.01",
                                facecolor="none",
                                edgecolor=COLORS.get(lst, DEFAULT_COLOR),
                                linewidth=0.8, zorder=4))


def draw_legend(ax, fig_w):
    """Draw a colour-coded legend at the bottom of the chart."""
    legend_y = BOT_H / 2
    items    = list(COLORS.items()) + [("Today", TODAY_COLOR)]
    spacing  = fig_w / (len(items) + 1)

    for i, (label, color) in enumerate(items):
        lx = spacing * (i + 1)
        if label == "Today":
            ax.plot([lx, lx], [legend_y - 0.12, legend_y + 0.12],
                    color=color, lw=2, linestyle="--", zorder=5)
        else:
            ax.add_patch(FancyBboxPatch((lx - 0.15, legend_y - 0.1), 0.3, 0.2,
                                        boxstyle="round,pad=0.01",
                                        facecolor=color, edgecolor="none", zorder=5))
        ax.text(lx, legend_y - 0.22, label,
                ha="center", va="top", fontsize=6.5, color=TEXT_MID, zorder=5)


# ── main drawing function ──────────────────────────────────────────────────────
def draw(cards, t_start, num_weeks, week_labels, month_groups, out_path):
    """Render the full Gantt chart and save it to out_path as a PNG."""
    today     = date.today()
    today_col = weeks_apart(t_start, today)
    rows      = build_rows(cards)

    fig_w = LEFT_W + num_weeks * COL_W + 2 * PAD
    fig_h = TOP_H  + len(rows) * ROW_H  + BOT_H + 2 * PAD

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, fig_w)
    ax.set_ylim(0, fig_h)
    ax.axis("off")

    # Convert column index / row index to canvas coordinates
    def col_x(col): return LEFT_W + PAD + col * COL_W
    def row_top(ri): return fig_h - TOP_H - PAD - ri * ROW_H

    # --- header area ---
    draw_month_headers(ax, month_groups, col_x, fig_h)
    draw_week_headers(ax, week_labels, col_x, fig_h)
    if 0 <= today_col < num_weeks:
        draw_today_line(ax, today_col, col_x, fig_h)

    max_label_chars = int(LEFT_W / 0.065)  # rough char limit before truncating

    # --- rows ---
    for ri, (rtype, label, lst, card) in enumerate(rows):
        y_top = row_top(ri)
        y_mid = y_top - ROW_H / 2

        if rtype == "header":
            # Grey background + colour swatch + bold section name
            ax.add_patch(plt.Rectangle((0, y_top - ROW_H), fig_w, ROW_H,
                                       color="#EFEFEF", zorder=1))
            ax.add_patch(plt.Rectangle((PAD * 0.4, y_top - ROW_H + 0.04),
                                       0.18, ROW_H - 0.08,
                                       color=COLORS.get(lst, DEFAULT_COLOR), zorder=2))
            ax.text(PAD * 0.4 + 0.26, y_mid, label.upper(),
                    ha="left", va="center",
                    fontsize=7.5, fontweight="bold", color=TEXT_DARK, zorder=3)

        else:
            # Alternating row background
            row_bg = "#FFFFFF" if ri % 2 == 0 else "#F9F9F9"
            ax.add_patch(plt.Rectangle((0, y_top - ROW_H), LEFT_W + PAD, ROW_H,
                                       color=row_bg, zorder=1))

            # Task label (truncated if too long)
            display_label = (label if len(label) <= max_label_chars
                             else label[:max_label_chars - 1] + "…")
            ax.text(PAD * 0.5, y_mid, display_label,
                    ha="left", va="center", fontsize=7, color=TEXT_DARK, zorder=3)

            # Bar: filled when date is known, hollow placeholder when not
            if card["due"]:
                task_col = max(0, min(weeks_apart(t_start, card["due"]), num_weeks - 1))
                draw_card_bar(ax, task_col, lst, label, y_mid, col_x)
            else:
                draw_no_date_marker(ax, lst, y_mid, col_x)

            ax.plot([0, fig_w], [y_top - ROW_H] * 2,
                    color=GRID_COLOR, lw=0.4, zorder=2)

    # --- footer ---
    draw_legend(ax, fig_w)
    ax.text(fig_w / 2, fig_h - 0.12,
            "Fallstudie — Firefighters Communication  |  Weekly Gantt",
            ha="center", va="top",
            fontsize=10, fontweight="bold", color=TEXT_DARK, zorder=6)

    plt.tight_layout(pad=0)
    fig.savefig(out_path, dpi=180, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    plt.close(fig)
    print(f"Saved → {out_path}")


# ── entry point ────────────────────────────────────────────────────────────────
def main():
    if len(sys.argv) >= 2:
        json_path = sys.argv[1]
    else:
        import tkinter as tk
        from tkinter import filedialog
        tk.Tk().withdraw()  # hide the empty root window
        json_path = filedialog.askopenfilename(
            title="Select Trello JSON export",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if not json_path:   # user cancelled the dialog
            print("No file selected.")
            sys.exit(1)

    out_path = sys.argv[2] if len(sys.argv) > 2 else "trello_gantt.png"

    print(f"Loading {json_path} …")
    cards = load_cards(json_path)
    print(f"  Found {len(cards)} open cards")

    t_start, num_weeks, week_labels, month_groups = build_timeline(cards)
    print(f"  Timeline: {t_start} → {t_start + timedelta(weeks=num_weeks)} ({num_weeks} weeks)")

    draw(cards, t_start, num_weeks, week_labels, month_groups, out_path)


if __name__ == "__main__":
    main()
