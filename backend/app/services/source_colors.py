"""Палитра цветов источников (как у Turnitin: свой цвет на каждый source)."""

# (highlight_bg, badge_fill) — hex без '#'
SOURCE_PALETTE: list[tuple[str, str]] = [
    ("BBF7D0", "16A34A"),  # green
    ("BFDBFE", "2563EB"),  # blue
    ("E9D5FF", "9333EA"),  # purple
    ("FED7AA", "EA580C"),  # orange
    ("FBCFE8", "DB2777"),  # pink
    ("A5F3FC", "0891B2"),  # cyan
    ("FDE68A", "CA8A04"),  # amber
    ("C7D2FE", "4F46E5"),  # indigo
    ("D9F99D", "65A30D"),  # lime
    ("FECACA", "DC2626"),  # red
]


def source_highlight(num: int) -> str:
    return SOURCE_PALETTE[(max(1, num) - 1) % len(SOURCE_PALETTE)][0]


def source_badge(num: int) -> str:
    return SOURCE_PALETTE[(max(1, num) - 1) % len(SOURCE_PALETTE)][1]
