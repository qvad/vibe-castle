"""Which berth a ship can take."""

BERTHS = {"A1": 90, "A2": 140, "B1": 220}


def free_berth(length, taken=()):
    """The shortest free berth that holds a ship of this length, or None."""
    fits = [(size, name) for name, size in BERTHS.items() if size > length and name not in taken]
    return min(fits)[1] if fits else None
