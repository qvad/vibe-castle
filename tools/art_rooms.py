"""Tiles that the rooms below the ground take from DawnLike as they are."""
from sprite_kit import darken, grab


def rooms(add):
    # The floors are darkened, so that dwarves and furniture stand out
    add("floor_hall",     darken(grab("Objects/Floor.png", 1, 13), 0.72))
    add("floor_corridor", darken(grab("Objects/Floor.png", 1, 10), 0.62))
    add("floor_infirm",   darken(grab("Objects/Floor.png", 1, 7),  0.48))

    add("bars_gold",      grab("Objects/Door0.png", 0, 3))
    add("lantern",        grab("Items/Light.png", 3, 0))
    add("crate",          grab("Items/Chest0.png", 0, 0))
    add("crate_iron",     grab("Items/Chest0.png", 1, 0))
    add("barrel",         grab("Items/Chest0.png", 0, 1))
