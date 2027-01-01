"""The rooms that all projects share: Great Hall, corridor, dormitory, infirmary and the builders' room. Pieces larger than one tile, in the DB16 colours."""
import random

from art_furniture import flame
from pixels import Pic
from sprite_kit import DB16, darken, grab


def fireplace(step):
    p = Pic(64, 34)
    p.solid(4, 5, 56, 29, "t", "s", "d")
    for row, y in enumerate(range(9, 33, 5)):
        p.box(5, y + 3, 54, 1, "d")
        for x in range(8 + (row % 2) * 4, 60, 9):
            p.box(x, y, 1, 3, "d")
    p.solid(1, 3, 62, 5, "n", "o", "p").box(0, 2, 64, 2, "k").box(1, 2, 62, 1, "o")
    p.box(15, 13, 34, 20, "k").box(17, 11, 30, 2, "k").box(20, 10, 24, 1, "k").box(17, 13, 30, 18, "p").box(20, 12, 24, 1, "p")
    p.box(14, 12, 1, 21, "s").box(49, 12, 1, 21, "s").box(15, 10, 5, 1, "s").box(44, 10, 5, 1, "s").box(20, 9, 24, 1, "w")
    # logs and fire
    p.box(20, 27, 24, 4, "k").box(21, 27, 22, 2, "n").box(21, 27, 22, 1, "o").box(24, 25, 16, 2, "n").box(17, 30, 30, 1, "r").box(22, 30, 20, 1, "o")
    flame(p, 18, 17, 10, 12, step + 1)
    flame(p, 36, 17, 10, 12, step + 3)
    flame(p, 24, 13, 16, 16, step)
    p.box(14, 31, 36, 3, "k").box(15, 31, 34, 1, "s").box(15, 32, 34, 1, "t")
    # on the shelf: a shield between two candles
    p.art(27, 0, ["kkkkkkkkkk", "kyrrrrrryk", "kyrryyrryk", "kyrryyrryk", "kyrrrrrryk", ".kyrrrryk.", "..kyrryk..", "...kyyk...", "....kk...."])
    return p


def armchair():
    return Pic(16, 18).art(0, 0, [
        "..kkkkkkkkkk....", ".krrrrrrrrrpk...", ".kroooooooopk...", ".krrrrrrrrrpk...", ".krrrrrrrrrpk...", ".krrrrrrrrrpk...", "kkkrrrrrrrpkkk..", "krokrrrrrpkrpk..",
        "krrkpppppkkrpk..", "krrkrrrrrrkrpk..", "krrkrrrrrrkrpk..", "krpkppppppkrpk..", "krppppppppprpk..", "kpkkkkkkkkkkpk..", ".kok......kok...", ".kk........kk..."] + ["." * 16] * 2)


def rug(w, h, c, edge, dark, spot):
    """A woven rug with a border, a pattern of lozenges and fringes at its short sides."""
    p = Pic(w, h)
    p.box(2, 0, w - 4, h, dark).box(3, 1, w - 6, h - 2, edge).box(5, 3, w - 10, h - 6, dark).box(6, 4, w - 12, h - 8, c)
    for y in range(1, h, 2):
        p.dot(1, y, "f").dot(0, y, "t").dot(w - 2, y, "f").dot(w - 1, y, "t")
    cy = h // 2
    for cx in range(14, w - 8, 12):
        for d in range(-4, 5):
            half = 4 - abs(d)
            if 5 < cy + d < h - 5:
                p.box(cx - half, cy + d, 2 * half + 1, 1, edge if half in (0, 4) or abs(d) == 4 else spot)
        p.dot(cx, cy, "w")
    return p


def carpet(w, part):
    """The carpet of the main axis, in a red that leaves the light to the lamps: 'mid' joins with itself, 'top' and 'end' close it."""
    p = Pic(w, 16)
    p.box(1, 0, w - 2, 16, "k").box(2, 0, w - 4, 16, "p").box(3, 0, 2, 16, "o").box(w - 5, 0, 2, 16, "n").box(5, 0, 1, 16, "p").box(w - 6, 0, 1, 16, "p").box(6, 0, w - 12, 16, "R")
    for x in range(14, w - 8, 12) if w > 40 else (w // 2 - 1,):
        p.art(x - 3, 4, ["...p...", "..pnp..", ".pnonp.", "pnoyonp", ".pnonp.", "..pnp..", "...p..."])
    if part != "mid":
        y = 0 if part == "top" else 13
        p.box(0, y, w, 3, ".").im.paste((0, 0, 0, 0), (0, y, w, y + 3))
        p.box(2, y + (2 if part == "top" else 0), w - 4, 1, "o")
        for x in range(3, w - 3, 2):
            p.dot(x, y + 1, "o")
    return p


KEG = [
    "....kkkkkkkk....", "..kknooooonnkk..", ".knosssssssdnpk.", ".kosXXXXXXXdsnk.", "knsXXHHXXXXXDdnk", "kosXHHXXXXXXDDpk", "kosXHXXXXXXXDDpk", "kosXXXXkkXXXDDpk",
    "kosXXXXkyXXXDDpk", "knsXXXXXyXXXDDpk", "knsXXXXXXXXDDdpk", ".kdsXXXXXXDDDpk.", ".kndsDDDDDDDdpk.", "..kkndddddddkk..", "....kkkkkkkk....", "................",
]


def keg(face, light, dark):
    """A barrel that lies in the rack: the colour of its lid says how much is left of the limit."""
    return Pic(16, 16).art(0, 0, [r.replace("X", face).replace("H", light).replace("D", dark) for r in KEG])


def keg_empty():
    return Pic(16, 16).art(0, 0, [
        "....kkkkkkkk....", "..kkpddddddpkk..", ".kpdkkkkkkkkdpk.", ".kdkkkkkkkkkkdk.", "kpkkkkkkkkkkkkpk", "kdkkkpkkkkkkkkpk", "kdkkpkkkkkkkkkpk", "kdkkpkkkkkkkkkpk",
        "kdkkkkkkkkkkkkpk", "kdkkkkkkkkkkpkpk", "kpkkkkkkkkkpkkpk", ".kdkkkkkkppkkpk.", ".kpdkkkkkkkkppk.", "..kkpdddddppkk..", "....kkkkkkkk....", "................"])


def keg_early():
    """An open barrel of red wood with a last third of red wine: it was used ahead of pace."""
    return Pic(16, 16).art(0, 0, [
        "....kkkkkkkk....", "..kkrffffrrkk..", ".krfrrrrrrrrrpk.", ".kfrpkkkkkkprrk.", "krrpkkkkkkkkprpk", "kfrkkkpkkkkkkrpk", "kfrkkpkkkkkkkrpk", "kfrkkkkkkkkkkrpk",
        "kfrkprrrrrrpkrpk", "krrkrfffrrrrkrpk", "krrprrrrrrrrprpk", ".krrprrrrrrprpk.", ".kprrpppppprrpk.", "..kkprrrrrppkk..", "....kkkkkkkk....", "................"])


def keg_rack():
    """The wooden frame for ten barrels, five above five."""
    p = Pic(80, 36)
    p.box(0, 0, 80, 35, "k").box(1, 1, 78, 33, "p")
    for y in (15, 31):
        p.box(1, y, 78, 1, "o").box(1, y + 1, 78, 2, "n").box(1, y + 2, 78, 1, "p")
    for x in (0, 77):
        p.box(x, 0, 3, 36, "k").box(x + 1, 0, 1, 35, "o")
    p.box(0, 0, 80, 1, "k")
    return p


def larder():
    """Shelves with bottles and food, where no rack stands."""
    p = Pic(80, 36)
    for i, (col, row) in enumerate(((1, 4), (3, 4), (2, 4), (4, 4), (1, 4), (3, 4), (4, 4), (1, 4), (3, 4), (2, 4))):
        p.put(darken(grab("Objects/Decor0.png", col, row), 0.8), (i % 5) * 16, 2 + (i // 5) * 16)
    p.box(0, 0, 80, 3, "k").box(1, 1, 78, 1, "o").box(0, 34, 80, 2, "k")
    return p


def table():
    """A long table with food, seven tiles."""
    p, rng = Pic(112, 26), random.Random(5)
    p.box(1, 3, 110, 14, "k").box(2, 4, 108, 9, "n").box(2, 4, 108, 1, "o").box(2, 8, 108, 1, "p").box(2, 13, 108, 3, "p").box(2, 13, 108, 1, "o")
    for x in range(12, 108, 19):
        p.box(x, 5, 1, 3, "p").box(x + 7, 9, 1, 3, "p")
    for x in (6, 34, 74, 102):
        p.box(x, 16, 5, 9, "k").box(x + 1, 16, 3, 8, "n").box(x + 1, 16, 1, 8, "o")
    p.box(10, 19, 24, 2, "k").box(79, 19, 24, 2, "k")
    plate = [".kkkkk.", "kwwwwsk", "kwXXwsk", ".kkkkk."]
    mug = [".kkk.", "kwwwk", "kyookk", "kyookk", ".kkk."]
    for i, x in enumerate((4, 18, 36, 68, 84, 98)):
        food = "rnolfr"[i]
        p.art(x, 4 + (i % 2), [r.replace("X", food) for r in plate])
        p.art(x + 8 - (i % 3), 6 - (i % 2), mug)
    # bread, a roast and a bowl of fruit in the middle
    p.art(27, 5, [".kkkkkk.", "kofoofnk", "koooonnk", ".kkkkkk."])
    p.art(61, 6, ["..krlk.", ".krylrk", "kkkkkkk", "kssssdk", ".kkkkk."])
    p.art(76, 5, [".kkkkk..", "knoonnkk", "knnnnpwk", ".kkkkkk."])
    del rng
    return p


def stool():
    return Pic(16, 16).art(0, 0, ["." * 16] * 4 + ["..kkkkkkkkkkkk..", ".knooooooooonpk.", ".knonnnnnnnnnpk.", ".kpppppppppppk..", "..kkkkkkkkkkkk..", "..kok......kok..", "..knk......knk..", "..kpk......kpk..", "...k........k..."] + ["." * 16] * 3)


def chair():
    """A chair behind the table: only its back is seen over the one who sits."""
    return Pic(16, 16).art(0, 0, [".kkk........kkk.", ".kyk........kyk.", ".kokkkkkkkkkkok.", ".konoooooooonok.", ".knrrrrrrrrrpnk.", ".knrrrrrrrrrpnk.", ".knpppppppppnnk.", ".konoooooooonnk.",
                                   ".knkkkkkkkkkknk.", ".knk........knk.", ".knk........knk."] + ["." * 16] * 5)


def banner(c, dark, sign):
    p = Pic(16, 30)
    p.box(1, 0, 14, 3, "k").box(2, 1, 12, 1, "y").dot(1, 1, "o").dot(14, 1, "o")
    p.box(2, 3, 12, 22, "k").box(3, 3, 10, 21, c).box(3, 3, 1, 21, "y").box(12, 3, 1, 21, "o").box(11, 4, 1, 20, dark)
    for i in range(5):
        p.box(2, 24 + i, 6 - i, 1, "k").box(8 + i, 24 + i, 6 - i, 1, "k")
        if i < 4:
            p.box(3, 24 + i, 4 - i, 1, "y" if i == 3 else c).box(9 + i, 24 + i, 4 - i, 1, "y" if i == 3 else dark)
    p.art(5, 8, sign)
    return p


HAMMERS = ["yy.yy.", "yyyyy.", "..y...", ".yyy..", "y.y.y.", "..y...", "..y..."]


def statue():
    p = Pic(16, 34)
    p.solid(1, 24, 14, 9, "t", "s", "d").box(0, 31, 16, 3, "k").box(1, 32, 14, 1, "s").solid(2, 21, 12, 4, "s", "w", "t").box(5, 27, 6, 3, "d").box(5, 27, 6, 1, "y")
    # a dwarf of stone with his hammer
    p.art(1, 2, ["....kkkkkk....", "...ksswsssk...", "..kswwsssstk..", "..kkkkkkkkkk..", "..kskskksktk..", "..kswsskssdk..", "..kwwwwsssdk..", ".kkswwwssdkkk.", "kskkswwsdkkttk", "kwsskssdksstdk",
                  "kswssssssssddk", ".kksssttssdkk.", "...kyyyyyok...", "..ksssttssdk..", "..ksstkktsdk..", "..kstdkktddk..", "..kttdkkttdk..", ".ktttdkktttdk.", ".kkkkkkkkkkkk."])
    return p


def armour():
    p = Pic(16, 32)
    p.solid(3, 27, 10, 4, "n", "o", "p").box(7, 23, 2, 5, "k")
    p.art(1, 2, ["......r.......", ".....rrr......", "....krrpk.....", "...kswssdk....", "...kwsssdk....", "...kkkkkkk....", "...kskkskk....", "...ksskddk....", "....kkkkk.....", "..kkswssdkk...",
                  ".kswkwssdksdk.", ".kssksssdksdk.", ".kdkkyyyokkdk.", "..k.kssddk.k..", "....kwssdk....", "....kssddk....", "....kskkdk....", "....kskkdk....", "....kskkdk....", "...kkk..kkk..."])
    return p


def plant(flower):
    """A plant in a pot of clay."""
    p, rng = Pic(16, 32), random.Random(ord(flower))
    p.art(3, 21, ["kkkkkkkkkk", "kofooooonk", "kkkkkkkkkk", ".konoonpk.", ".konoonpk.", ".kooonnpk.", "..konnpk..", "..kkkkkk.."])
    for x, y, r in ((8, 14, 6.4), (4.6, 11, 4.2), (11.4, 11, 4.2), (8, 7, 4.6)):
        p.oval(x, y, r, r, "k")
    for x, y, r in ((8, 14, 5.4), (4.6, 11, 3.2), (11.4, 11, 3.2), (8, 7, 3.6)):
        p.oval(x, y, r, r, "g")
    for x, y, r in ((6.6, 12.6, 3), (3.8, 10, 1.9), (10.6, 10, 1.9), (7, 6, 2.4)):
        p.oval(x, y, r, r, "l")
    for _ in range(9):
        x, y = rng.randint(3, 12), rng.randint(4, 18)
        if p.px[x, y] in (DB16["g"], DB16["l"]):
            p.dot(x, y, flower).dot(x + 1, y, "g" if flower == "l" else flower)
    return p


def bunk(blanket, dark, light):
    """A bed of the dormitory: one tile."""
    p = Pic(16, 18)
    p.box(0, 0, 16, 18, "k").box(1, 1, 14, 2, "n").box(1, 1, 14, 1, "o").box(1, 3, 14, 5, "w").box(13, 3, 2, 5, "s").box(3, 4, 9, 3, "f").box(3, 4, 9, 1, "w")
    p.box(1, 8, 14, 7, blanket).box(1, 8, 14, 1, light).box(13, 9, 2, 6, dark).box(1, 12, 12, 1, dark).box(1, 15, 14, 2, "n").box(1, 16, 14, 1, "p")
    return p


def cot():
    """A bed of the infirmary."""
    p = Pic(16, 26)
    p.box(0, 0, 16, 26, "k").box(1, 1, 14, 3, "s").box(1, 1, 14, 1, "w").box(1, 4, 14, 6, "w").box(3, 5, 9, 4, "f").box(3, 5, 9, 1, "w").box(13, 4, 2, 6, "s")
    p.box(1, 10, 14, 12, "w").box(1, 10, 14, 1, "f").box(13, 11, 2, 11, "s").box(1, 21, 14, 1, "s").box(6, 12, 3, 8, "g").box(3, 14, 9, 3, "g").box(6, 12, 3, 1, "l").box(3, 14, 3, 1, "l").box(9, 14, 3, 1, "l")
    p.box(1, 22, 14, 3, "s").box(1, 24, 14, 1, "d")
    return p


def cross_rug():
    """The sign of the infirmary: a green cross."""
    p = Pic(48, 48)
    p.oval(24, 24, 23.6, 23.6, "k").oval(24, 24, 22.6, 22.6, "s").oval(24, 24, 20.6, 20.6, "d").oval(24, 24, 19.8, 19.8, "w").oval(24.6, 24.6, 19, 19, "f").oval(23.6, 23.6, 18.4, 18.4, "w")
    p.box(18, 9, 12, 30, "k").box(9, 18, 30, 12, "k").box(19, 10, 10, 28, "g").box(10, 19, 28, 10, "g").box(19, 10, 10, 1, "l").box(10, 19, 9, 1, "l").box(29, 19, 9, 1, "l").box(19, 10, 1, 9, "l").box(10, 19, 1, 9, "l")
    return p


def medicine():
    """A cabinet with jars."""
    p = Pic(32, 34)
    p.solid(0, 1, 32, 32, "s", "w", "t").box(0, 0, 32, 2, "k").box(1, 1, 30, 1, "w")
    for y in (4, 14, 24):
        p.box(2, y, 28, 8, "k").box(3, y, 26, 7, "b").box(2, y + 7, 28, 1, "w").box(2, y + 8, 28, 1, "t")
    jars = [("r", "p"), ("c", "u"), ("l", "g"), ("y", "o"), ("w", "s"), ("o", "n")]
    for i in range(12):
        c, d = jars[(i * 5) % 6]
        x, y = 4 + (i % 4) * 7, 4 + (i // 4) * 10
        p.box(x + 1, y, 2, 1, "f").box(x, y + 2, 4, 5, c).box(x + 3, y + 2, 1, 5, d).dot(x, y + 3, "w").box(x + 1, y + 1, 2, 1, "s")
    return p


def healer():
    """The healer's table: bandages, a bowl, a bottle."""
    p = Pic(48, 26)
    p.box(0, 6, 48, 13, "k").box(1, 7, 46, 8, "w").box(1, 14, 46, 1, "s").box(1, 15, 46, 3, "s").box(1, 17, 46, 1, "t").box(46, 7, 1, 11, "s")
    for x in (3, 41):
        p.box(x, 18, 4, 8, "k").box(x + 1, 18, 2, 7, "s")
    p.art(5, 4, [".kkkk.", "kwfwfk", "kfwfwk", "kwfwfk", ".kkkk."]).art(13, 6, [".kkkk.", "kwfwfk", "kfwfwk", ".kkkk."])
    p.art(23, 3, [".kkkkkkk.", "kucuuuubk", "kssssssdk", ".ksssddk.", "..kkkkk.."])
    p.art(37, 0, [".kk.", ".ff.", "kwwk", "krrk", "krpk", "krpk", "krpk", "kkkk"])
    return p


HARD_HAT = ["...kkkk...", "..kXLXXk..", ".kXLXXXDk.", ".kXLXXXDk.", "kLLLLLLLLk", "kkkkkkkkkk"]


def workbench():
    """Where the builders plan a hall: their hats and tools on the wall, a plan and a mallet on the bench."""
    p = Pic(48, 34)
    p.solid(0, 0, 48, 16, "n", "o", "p").box(2, 7, 44, 1, "p")
    for x, c, d in ((3, "y", "o"), (35, "o", "n")):
        p.art(x, 4, [r.replace("X", c).replace("D", d).replace("L", "w" if c == "y" else "y") for r in HARD_HAT])
    # a saw and a square
    p.art(15, 3, ["kkkk........", "kookkkkkkkkk", "kokosssssswk", "kookssssswk.", "kkkkkkkkkk.."])
    p.art(28, 3, ["kkk...", "ksk...", "ksk...", "kskkkk", "kssssk", "kkkkkk"])
    # the bench
    p.box(0, 15, 48, 11, "k").box(1, 16, 46, 7, "o").box(1, 16, 46, 1, "f").box(1, 23, 46, 2, "n").box(8, 19, 9, 1, "n").box(38, 20, 7, 1, "n")
    for x in (2, 40):
        p.box(x, 25, 6, 9, "k").box(x + 1, 25, 4, 8, "n").box(x + 1, 25, 1, 8, "o")
    p.box(8, 28, 32, 3, "k").box(8, 29, 32, 1, "n")
    # the plan of a hall: white lines on blue
    p.art(16, 15, ["kkkkkkkkkkkkkkk", "kuuuuuuuuuuuuuk", "kuwwwwwuwwwwwuk", "kuwuuuwuwuuuwuk", "kuwuuuuuuuuuwuk", "kuwwwwwwwwwwwuk", "kuuuuuuuuuuuuuk", "kkkkkkkkkkkkkkk"])
    p.art(3, 16, ["kkkkk....", "kttsk....", "kttskkkkk", "kttskffok", "kkkkkkkkk"])
    p.art(35, 17, ["..kk....", ".kook...", "kssssskk", "kooooook", "kkkkkkkk"])
    return p


def timber_stack():
    """Beams and dressed stone for the next hall."""
    p = Pic(48, 34)
    for i, (x, w) in enumerate(((1, 30), (0, 31), (2, 29), (1, 29))):
        y = 27 - i * 6
        p.box(x, y, w, 7, "k").box(x + 1, y + 1, w - 2, 5, "n").box(x + 1, y + 1, w - 2, 1, "o").box(x + 1, y + 5, w - 2, 1, "p")
        p.box(x + 6 + i * 3, y + 3, 7, 1, "p").box(x + 20 - i * 2, y + 3, 4, 1, "o")
        p.box(x + w - 6, y + 1, 5, 5, "f").box(x + w - 5, y + 2, 3, 3, "o").dot(x + w - 4, y + 3, "n").box(x + w - 7, y + 1, 1, 5, "k")
    p.box(7, 9, 2, 25, "k").box(8, 9, 1, 24, "y").box(20, 9, 2, 25, "k").box(21, 9, 1, 24, "y")
    for x, y in ((32, 25), (34, 17), (33, 9)):
        p.solid(x, y, 14, 9, "s", "w", "t").box(x + 4, y + 4, 3, 1, "t").dot(x + 9, y + 3, "t")
    # a bucket of mortar with its trowel on top of the beams
    p.art(9, 0, ["......kk..", "..k..knk..", ".ksk.ksk..", "kkkkkkkkk.", "kwwsswwsk.", "ksttttttk.", "ksttttttk.", ".ksttttk..", ".ksssstk.."])
    return p


def crew_table():
    """The table of the builders: two mugs, bread, a candle and a game of dice."""
    p = Pic(48, 26)
    p.box(0, 3, 48, 14, "k").box(1, 4, 46, 9, "n").box(1, 4, 46, 1, "o").box(1, 8, 46, 1, "p").box(1, 13, 46, 3, "p").box(1, 13, 46, 1, "o")
    for x in (3, 40):
        p.box(x, 16, 5, 9, "k").box(x + 1, 16, 3, 8, "n").box(x + 1, 16, 1, 8, "o")
    p.box(8, 19, 32, 2, "k")
    mug = [".kkkk..", "kwwwwk.", "kyyookk", "kyyokok", "kyyookk", ".kkkk.."]
    p.art(4, 4, mug).art(37, 3, mug)
    p.art(13, 6, [".kkkkkkk.", "kofoofonk", "kooooonnk", ".kkkkkkk."])
    p.art(27, 5, ["kkkk.....", "kwkwk....", "kwwwkkkkk", "kwkwkwwkw", "kkkkkwwwk", "....kkkkk"])
    p.art(23, 0, [".y.", "yw.", "kwk", "kwk", "kfk", "kfk", "oyo"])
    return p


def commons(add):
    add("workbench", workbench())
    add("timber_stack", timber_stack())
    add("crew_table", crew_table())
    add("fireplace", fireplace(0), fireplace(1))
    add("armchair", armchair())
    add("rug_green", rug(64, 34, "g", "y", "k", "l"))
    add("rug_blue", rug(224, 34, "b", "u", "k", "u"))
    add("keg_green", keg("l", "y", "g"))
    add("keg_yellow", keg("y", "w", "o"))
    add("keg_red", keg("r", "f", "p"))
    add("keg_empty", keg_empty())
    add("keg_early", keg_early())
    add("keg_rack", keg_rack())
    add("larder", larder())
    add("table_feast", table())
    add("stool", stool())
    add("chair_high", chair())
    add("banner_red", banner("r", "p", HAMMERS))
    add("banner_blue", banner("b", "k", HAMMERS))
    add("statue", statue())
    add("armour", armour())
    add("plant_red", plant("r"))
    add("plant_yellow", plant("y"))
    add("bunk0", bunk("b", "k", "u"))
    add("bunk1", bunk("g", "k", "l"))
    add("bunk2", bunk("p", "k", "r"))
    add("cot", cot())
    add("cross_rug", cross_rug())
    add("medicine", medicine())
    add("healer", healer())
    for w, name in ((64, "wide"), (32, "slim")):
        for part in ("mid", "top", "end"):
            add(f"carpet_{name}_{part}", carpet(w, part))
