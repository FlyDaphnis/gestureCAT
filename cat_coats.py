"""Coats for the articulated cat. Face patterns use the original 22 × 26 outline."""

COATS = {"black": "原版黑猫", "tuxedo": "黑白奶牛猫"}
DEFAULT_COAT = "tuxedo"

# Soft black with cool reflected light, warm white in the light and lilac in shade.
INK = (23, 22, 36)
BLACK = (39, 39, 49)
LOW = (31, 30, 43)
SHEEN = (53, 53, 64)
GLINT = (76, 75, 87)
IVORY = (255, 250, 241)
PEARL = (236, 229, 227)
SHADOW = (183, 176, 193)
GOLD = (237, 213, 111)
PINK = (246, 142, 153)

FACE = {
    "#": INK,
    "f": BLACK,
    "w": SHEEN,
    "h": GLINT,
    "d": LOW,
    "p": (223, 136, 143),
    "P": (252, 176, 168),
    "s": (121, 77, 89),
    "S": (170, 98, 110),
    "i": IVORY,
    "l": PEARL,
    "v": SHADOW,
    "g": GOLD,
    "y": (255, 235, 151),
    "n": PINK,
    "r": (176, 87, 102),
    "m": (139, 112, 114),
}

# The white blaze starts slightly off centre and broadens into the muzzle.
# One (left, right) span relative to the nose, starting nine rows below the ear tips.
BLAZE = (
    (-1, -1),
    (-1, 0),
    (-1, 0),
    (-1, 1),
    (-1, 1),
    (-1, 1),
    (-1, 0),
    (-1, 0),
    (-2, 1),
    (-2, 1),
    (-2, 1),
    (-3, 2),
    (-7, 6),
    (-8, 6),
    (-8, 5),
    (-7, 4),
)


def tuxedo_face(outline, gaze):
    """Offset the blaze and muzzle with the shared eye positions while hanging."""
    blank = str.maketrans("Wbn", "fff")
    grid = [list(row.translate(blank)) for row in outline]
    lowered = int(gaze is not None)
    cx = 13 if gaze is None else 11 + gaze

    def put(x, y, key):
        if 0 <= x < 22 and 0 <= y < 26 and grid[y][x] not in ".#":
            grid[y][x] = key

    for y, (left, right) in enumerate(BLAZE, 9):
        # Taper the forehead stripe toward the centre between the ears.
        centre = cx - round((cx - 11) * max(0, 14 - y) / 10)
        for x in range(left, right + 1):
            key = "i"
            if (y == 23 and abs(x) > 2) or (x == left and y >= 19):
                key = "l"
            if y == 24:
                key = "v"
            put(centre + x, y + lowered, key)
    # Two short curves below the pink nose.
    for dx, dy, key in (
        (-1, 0, "n"),
        (0, 0, "n"),
        (1, 0, "n"),
        (0, 1, "r"),
        (-1, 2, "m"),
        (1, 2, "m"),
        (-2, 1, "l"),
        (2, 1, "l"),
    ):
        put(cx + dx, 20 + lowered + dy, key)
    for x in range(8, 15):
        grid[25][x] = "v" if x in (8, 14) else "l"
    return grid
