"""Dwarves, guards, the icons of the instruments, consoles and signs."""
from sprite_kit import DB16, ROOT, add_cap_band, darken, grab, grid, make_apprentice, make_tucked, recolor_dwarf

INST_HAMMER = grid([
    "................",
    ".....kkkkkk.....",
    "....ksswwwsk....",
    "...ksswwwwssk...",
    "...kssddddsskk..",
    "....kkkddssddk..",
    "......knnkddk...",
    ".....knnokkk....",
    "....knnok.......",
    "...knnok........",
    "..knnok.........",
    ".knnok..........",
    ".kpok...........",
    "..kk............",
    "................",
    "................",
])

INST_CONSOLE = grid([
    "................",
    ".kkkkkkkkkkkkkk.",
    "ksssssssssssssdk",
    "ksggggggggggggdk",
    "ksgllgggggggggdk",
    "ksggllggwwwwggdk",
    "ksgllgggggggggdk",
    "ksggggggllllggdk",
    "ksggggggggggggdk",
    "ksdddddddddddddk",
    ".kkkkkkkkkkkkkk.",
    ".....kddddk.....",
    "...kkssddddkk...",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
])

INST_LETTER = grid([
    "................",
    "................",
    ".kkkkkkkkkkkkkk.",
    "kwwwwwwwwwwwwffk",
    "kwkwwwwwwwwwwkfk",
    "kwwkwwwwwwwwkffk",
    "kwwwkwwwwwwkfffk",
    "kwwwwkkrrkkffffk",
    "kwwwkwwrrwwkfffk",
    "kwwkwwwkkwwwkffk",
    "kwkwwwwwwwwwwkfk",
    "kffffffffffffffk",
    ".kkkkkkkkkkkkkk.",
    "................",
    "................",
    "................",
])

INST_CLOCK = grid([
    "................",
    "..kkkkkkkkkkkk..",
    ".kyyyyyyyyyyook.",
    "..kkssssssddkk..",
    "...kscwwssdk....",
    "...kscyyysdk....",
    "....kcyyydk.....",
    ".....kcykk......",
    ".....kcykk......",
    "....kscysdk.....",
    "...kscyyysdk....",
    "...kssyyysdk....",
    "..kkssssssddkk..",
    ".kyyyyyyyyyyook.",
    "..kkkkkkkkkkkk..",
    "................",
])

INST_QUILL = grid([
    "................",
    "..........kkkk..",
    "........kkwwwk..",
    ".......kwwwwfk..",
    "......kwwwffwk..",
    ".....kwwwfwwk...",
    "....kwwwfwwk....",
    "...kwwfwwwk.....",
    "...kwfwwkk......",
    "..kwnwwk........",
    "..kknkk.........",
    ".knsk...........",
    ".kdk............",
    "kkk.............",
    "................",
    "................",
])

INST_LEVERS = grid([
    ".........kkk....",
    "........kyyyk...",
    "........kyook...",
    ".........kdk....",
    "...kkk..kdk.....",
    "..kssskkdk......",
    ".ksswssdk.......",
    ".ksk.ksdk.......",
    ".kssddsdk.......",
    "..kddddsk.......",
    "..kttttttttttk..",
    ".kttddddddddttk.",
    ".kttttttttttttk.",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
])

PADLOCK = grid([
    "................",
    "....kkkkkkkk....",
    "...kswsssssdk...",
    "...kswkkkksdk...",
    "...kswk..ksdk...",
    "...kswk..ksdk...",
    "..kkswkkkksdkk..",
    ".kyyswyyyysdyok.",
    ".kywwyyyyyyyyok.",
    ".kywyyykkyyyyok.",
    ".kyyyyykkyyyyok.",
    ".kyyyyykkyyyyok.",
    ".kyyyyykkyyyyok.",
    ".kyoooooooooook.",
    "..kkkkkkkkkkkk..",
    "................",
])

REFUSED_X = grid([
    "................",
    ".kkk........kkk.",
    "krrrk......krrrk",
    "krwrrk....krrwrk",
    ".krrwrk..krwrrk.",
    "..krrwrkkrwrrk..",
    "...krrwrrwrrk...",
    "....krrrrrrk....",
    "....krrrrrrk....",
    "...krrprrprrk...",
    "..krrpkkprrk....",
    ".krrpk..kprrk...",
    "krppk....kpprk..",
    "kppk......kppk..",
    ".kk........kk...",
    "................",
])

# Over an agent whose run failed: the red screen of a terminal in small
FAIL_MARK = grid([
    "................",
    "..kkkkkkkkkkkk..",
    ".kfffffffffffpk.",
    ".kfrrrrrrrrrrpk.",
    ".kfrwwrrrrwwrpk.",
    ".kfrwwwrrwwwrpk.",
    ".kfrrwwwwwwrrpk.",
    ".kfrrrwwwwrrrpk.",
    ".kfrrrwwwwrrrpk.",
    ".kfrrwwwwwwrrpk.",
    ".kfrwwwrrwwwrpk.",
    ".kfrwwrrrrwwrpk.",
    ".kppppppppppppk.",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
])

SLEEP_Z = grid([
    "................",
    "................",
    "................",
    "................",
    "................",
    ".....kkkkkkk....",
    "....kcwwwwwck...",
    "....kkkkucck....",
    ".......kcck.....",
    "......kcck......",
    ".....kccukkkk...",
    "....kcuuuuuck...",
    ".....kkkkkkk....",
    "................",
    "................",
    "................",
])

# Pictures for the boards, twelve pixels high
SIGN_BED = grid([
    "................",
    "................",
    "..kk............",
    "..knk...........",
    "..knkkkkkkkkkk..",
    "..knkwwkuuuuuk..",
    "..knkwwkuccccuk.",
    "..knkkkkuuuuuuk.",
    "..knnnnnnnnnnnk.",
    "..knooooooooonk.",
    "..knkkkkkkkkknk.",
    "..knk.......knk.",
    "..kkk.......kkk.",
    "................",
    "................",
    "................",
])

SIGN_CROSS = grid([
    "................",
    "................",
    "......kkkk......",
    "......kllk......",
    "......kllk......",
    "..kkkkkllkkkkk..",
    "..kllllllllllk..",
    "..kllllllllllk..",
    "..kggggllggggk..",
    "..kkkkkllkkkkk..",
    "......kllk......",
    "......kggk......",
    "......kkkk......",
    "................",
    "................",
    "................",
])

SIGN_SCROLL = grid([
    "................",
    "................",
    "..kkkkkkkkkkkk..",
    "..knffffffffnk..",
    "..kknnnnnnnnkk..",
    "...kffffffffk...",
    "...kfddddddfk...",
    "...kffffffffk...",
    "...kfddddfffk...",
    "...kffffffffk...",
    "..kknnnnnnnnkk..",
    "..knffffffffnk..",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
    "................",
])


def ui(add):
    # 1. Provider-recoloured bearded dwarves (2 frames) + apprentices + lying poses
    d0 = grab("Characters/Player0.png", 0, 11)
    d1 = grab("Characters/Player1.png", 0, 11)
    prov_pal = {
        "claude":  ((0xd2, 0x7d, 0x2c, 255), (0xda, 0xd4, 0x5e, 255), (0x85, 0x4c, 0x30, 255)),
        "codex":   ((0x6d, 0xaa, 0x2c, 255), (0xde, 0xee, 0xd6, 255), (0x34, 0x65, 0x24, 255)),
        "gemini":  ((0x6d, 0xc2, 0xca, 255), (0xde, 0xee, 0xd6, 255), (0x30, 0x34, 0x6d, 255)),
        "local":   ((0xd8, 0x78, 0xc8, 255), (0xde, 0xee, 0xd6, 255), (0x44, 0x24, 0x34, 255)),
        "other":   ((0x85, 0x95, 0xa1, 255), (0xde, 0xee, 0xd6, 255), (0x4e, 0x4a, 0x4e, 255)),
    }
    for pname, (pri, hi, dk) in prov_pal.items():
        f0 = add_cap_band(recolor_dwarf(d0, pri, hi, dk), pri, hi)
        f1 = add_cap_band(recolor_dwarf(d1, pri, hi, dk), pri, hi)
        add(f"dwarf_{pname}", f0, f1)
        add(f"app_{pname}", make_apprentice(f0), make_apprentice(f1))
        add(f"sleep_{pname}", make_tucked(f0, pri, dk, hi))
        add(f"fail_{pname}", make_tucked(f0, DB16["r"], DB16["p"], DB16["f"]))

    # Tab favicon: Claude orange bearded dwarf
    icon_img = add_cap_band(recolor_dwarf(d0, *prov_pal["claude"]), prov_pal["claude"][0], prov_pal["claude"][1])
    icon_img.save(ROOT / "web" / "icon.png")

    # 2. Guards (knights with sword & shield) + Hidden Platino guest
    add("guard", grab("Characters/Humanoid0.png", 3, 4), grab("Characters/Humanoid1.png", 3, 4))
    add("platino", grab("Characters/Reptile0.png", 3, 12))

    # 3. All 14 instruments (one crisp icon each)
    add("inst_console", INST_CONSOLE)
    add("inst_hammer",  INST_HAMMER)
    add("inst_book",    grab("Items/Book.png", 3, 1))
    add("inst_lens",    grab("Items/Tool.png", 0, 0))
    add("inst_orb",     grab("Items/Tool.png", 1, 0))
    add("inst_portal",  grab("Objects/Door0.png", 1, 5))
    add("inst_memory",  grab("Items/Money.png", 1, 2))
    add("inst_letter",  INST_LETTER)
    add("inst_horn",    grab("Items/Music.png", 0, 5))
    add("inst_clock",   INST_CLOCK)
    add("inst_list",    grab("Items/Scroll.png", 0, 0))
    add("inst_key",     grab("Items/Key.png", 0, 0))
    add("inst_levers",  INST_LEVERS)
    add("inst_quill",   INST_QUILL)

    # 4. Console states & custom UI/world overlays
    add("padlock",      PADLOCK)
    add("refused_x",    REFUSED_X)
    add("quest_mark",   grab("GUI/GUI0.png", 1, 0))
    add("shield",       grab("Items/Shield.png", 2, 0))
    add("bubble_z",     SLEEP_Z)
    add("fail_mark",    FAIL_MARK)
    add("sign_bed",     SIGN_BED)
    add("sign_cross",   SIGN_CROSS)
    add("sign_scroll",  SIGN_SCROLL)
