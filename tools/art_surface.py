"""The land above the castle and the works: grass, trees, water, mill, cistern, smelters."""
from sprite_kit import darken, grab, grid

CARAVAN = grid([
    "................",
    "...kkkkkkkkkk...",
    "..kwwwwwwwwffk..",
    ".kwwwfwwwwffnfk.",
    ".kwwffwwwwffnfk.",
    ".kwwffwwwwffnfk.",
    ".kffffffffffffk.",
    "kknnnnnnnnnnnnkk",
    "knnyyynnnnyyynnk",
    "knnnnnnnnnnnnnnk",
    "kknnkknnnnkknnkk",
    "..kdkk....kdkk..",
    "..kskk....kskk..",
    "..kkkk....kkkk..",
    "................",
    "................",
])

SLUICE_V = grid([
    "..ktkbuucubkdk..",
    "..kskbuucubkdk..",
    "..ktkbuuuubkdk..",
    "..kskbbuuubkdk..",
    "..ktkbuucubkdk..",
    "..kskbuucubkdk..",
    "..ktkbuuuubkdk..",
    "..kskbuucubkdk..",
    "..ktkbuucubkdk..",
    "..kskbbuuubkdk..",
    "..ktkbuuuubkdk..",
    "..kskbuucubkdk..",
    "..ktkbuucubkdk..",
    "..kskbuuuubkdk..",
    "..ktkbbuuubkdk..",
    "..kskbuucubkdk..",
])

SLUICE_IN = grid([
    "kkktkbuucubkdkkk",
    "ssstkbuuuubkdkdd",
    "ssstkbuucubkdkdd",
    "ttttkbuucubkdkdd",
    "kkkkkbuuuubkkkkk",
    "ssddkbuucubkdddd",
    "ddddkbuucubkdddd",
    "kkkkkbuuuubkkkkk",
    "ssddkbuucubkdddd",
    "ddddkbuucubkdddd",
    "kkkkkbuucubkkkkk",
    "kkkkkbuccubkkkkk",
    "....kbuccubk....",
    "....kbuccubk....",
    "....kbuwwubk....",
    "....kcuwwuck....",
])

CISTERN_FLOOR = grid([
    "kkkkkkkkkkkkkkkk",
    "kdddkdddkdddkddk",
    "kdddkdddkdddkddk",
    "kdddkdddkdddkddk",
    "kkkkkkkkkkkkkkkk",
    "kdkdddkdddkdddkk",
    "kdkdddkdddkdddkk",
    "kdkdddkdddkdddkk",
    "kkkkkkkkkkkkkkkk",
    "kdddkdddkdddkddk",
    "kdddkdddkdddkddk",
    "kdddkdddkdddkddk",
    "kkkkkkkkkkkkkkkk",
    "kdkdddkdddkdddkk",
    "kdkdddkdddkdddkk",
    "kkkkkkkkkkkkkkkk",
])

SMELTER_FLOOR = grid([
    "kkkkkkkkkkkkkkkk",
    "kppkkppkkppkkppk",
    "kpdkkpdkkpdkkpdk",
    "kppkkppkkppkkppk",
    "kkkkkkkkkkkkkkkk",
    "kdkppkkppkkppkkp",
    "kpkppkkppkkppkkp",
    "kdkppkkppkkppkkp",
    "kkkkkkkkkkkkkkkk",
    "kppkkppkkppkkppk",
    "kpdkkpdkkpdkkpdk",
    "kppkkppkkppkkppk",
    "kkkkkkkkkkkkkkkk",
    "kdkppkkppkkppkkp",
    "kpkppkkppkkppkkp",
    "kkkkkkkkkkkkkkkk",
])

SMELTER_SHUTTER = grid([
    "kkkkkkkkkkkkkkkk",
    "kttttttttttttddk",
    "ktkkkkkkkkkkkkdk",
    "ktkddsddddsddkdk",
    "ktkddddddddddkdk",
    "ktkddddkdddddkdk",
    "ktkddddkdddddkdk",
    "ktkddsskssdddkdk",
    "ktkddddkdddddkdk",
    "ktkddddkdddddkdk",
    "ktkddddddddddkdk",
    "ktkddsddddsddkdk",
    "ktkppppppppppkdk",
    "ktkkkkkkkkkkkkdk",
    "kddddddddddddddk",
    "kkkkkkkkkkkkkkkk",
])

SMELTER_PIER = grid([
    "kkttttttttttttkk",
    "kktssssssssssdkk",
    "kktsdddddddddkkk",
    "kktsddttttdddkkk",
    "kktsdddddddddkkk",
    "kktsddttttdddkkk",
    "kktsdddddddddkkk",
    "kktsddttttdddkkk",
    "kktsdddddddddkkk",
    "kktsddttttdddkkk",
    "kktsdddddddddkkk",
    "kktsddttttdddkkk",
    "kktsdddddddddkkk",
    "kktsddttttdddkkk",
    "kktsdddddddddkkk",
    "kkddddddddddddkk",
])


# Tiles that share joints across their edges use the same courses of stone.
ASHLAR = grid([
    "sssssstdsssssssd",
    "sssssstdsssssstd",
    "tssssttdsssssstd",
    "tttttttdtttttttd",
    "dddddddddddddddd",
    "sssdsssssssssssd",
    "sstdsssssssssstd",
    "sttdtssssssssttd",
    "tttdtttttttttttd",
    "dddddddddddddddd",
    "ssssssssssdsssss",
    "ssssssssstdsssss",
    "ssssssssstdsssss",
    "tsssssssttdtssst",
    "ttttttttttdttttt",
    "dddddddddddddddd",
])

COPING = grid([
    "kkkkkkkkkkkkkkkk",
    "wwwwwwwwwwwwwwwd",
    "sssssssssssssssd",
    "sssssssssssssssd",
    "tttttttttttttttd",
    "dddddddddddddddd",
    "kkkkkkkkkkkkkkkk",
    "dddddddddddddddd",
    "tsssssdsssstdddd",
    "tsssstdsssstdddd",
    "ttttttdtttttdddd",
    "dddddddddddddddd",
    "sssssssssdssssss",
    "sssssssstdssssss",
    "tttttttttdtttttt",
    "dddddddddddddddd",
])

MERLON = grid([
    "...kkkkkkkkkk...",
    "..kwwwwwwwwwsk..",
    "..kssssssssstk..",
    "..kssssssssstk..",
    "..ktttttttttdk..",
    "...ksssssssdk...",
    "...ksssssstdk...",
    "...ktttttttdk...",
    "kkkkddddddddkkkk",
    "sssssssssssssssd",
    "sssssssssssssssd",
    "tttttttttttttttd",
    "dddddddddddddddd",
    "kkddttddddttddkk",
    "ddkdssddddssdkdd",
    "dddkttddddttkddd",
])

BANNER = grid([
    ".kkkkkkkkkkkkkk.",
    "kyooyooooooyooyk",
    ".kkorrrrrrrokkk.",
    "...kyrrrrryk....",
    "...kyrrorryk....",
    "...kyrroyryk....",
    "...kyroyoryk....",
    "...kyrroyryk....",
    "...kyrrorryk....",
    "...kyrrrrryk....",
    "...kyrrrrryk....",
    "...kyrrrrryk....",
    "...koyrrryok....",
    "....koyyyok.....",
    ".....kkokk......",
    ".......k........",
])

SLIT = grid([
    "................",
    ".....dddddd.....",
    "....dssssstd....",
    "....dttttttd....",
    ".....dkkks......",
    ".....dkkks......",
    "...dddkkkddd....",
    "...dkkkkkkks....",
    "...dsskkksss....",
    ".....dkkks......",
    ".....dkkks......",
    ".....dkkks......",
    ".....dkkks......",
    ".....dsssw......",
    "................",
    "................",
])

SCONCE = [
    "................",
    ".......o........",
    "......or..o.....",
    ".....ory.oo.....",
    ".....oyyoyo.....",
    "....roywyyo.....",
    "....roywwyr.....",
    ".....royyr......",
    "....kkkkkkk.....",
    "....ksssstk.....",
    ".....kdddk......",
    ".....kknkk......",
    ".....ksndk......",
    ".....kkdkk......",
    "......kkk.......",
    "................",
]

PENNANT = grid([
    "..kyk...........",
    "..kokkkkkk......",
    "..knkyrrrykkk...",
    "..knkyroryrrrkkk",
    "..knkyrooryrrrk.",
    "..knkyroryrrrk..",
    "..knkyrrryrrrrk.",
    "..knkkkkkyrrrkkk",
    "..knk....kkkk...",
    "..knk...........",
    "..knk...........",
    "..knk...........",
    "..knk...........",
    "..knk...........",
    "..knk...........",
    "..kkk...........",
])

ROOF = grid([
    "kkkkkkkkkkkkkkkk",
    "foooooopfoooooop",
    "orrrrroporrrrrop",
    "rrrorrnprrrrrrnp",
    "nnnnnnnpnnnnnnnp",
    "pppppppppppppppp",
    "ooopooooooopoooo",
    "rroporrrrroporrr",
    "rrnprrorrnnprrrr",
    "nnnpnnnnnnnpnnnn",
    "pppppppppppppppp",
    "ooooooopooooooop",
    "orrrrroporrrrrop",
    "rrrrrrnprrrrornp",
    "nnnnnnnpnnnnnnnp",
    "pppppppppppppppp",
])

TIMBER = grid([
    "kkkkkkkkkkkkkkkk",
    "onnnnnnnnnnnnnnp",
    "nppppppppppppppp",
    "knnppfffffffppnk",
    "konknpfffffpnnkk",
    "konkknpfffpnnkfk",
    "konkfknpfpnnkffk",
    "konkffknpnnkfffk",
    "konkfffknnkffffk",
    "konkffpnnknpfffk",
    "konkfpnnkfknpffk",
    "konkpnnkfffknpfk",
    "knnpnnkfffffknpk",
    "kppppppppppppppk",
    "ooooooooooooooop",
    "nnnnnnnnnnnnnnnp",
])

WINDOW = grid([
    "kkkkkkkkkkkkkkkk",
    "onnnnnnnnnnnnnnp",
    "nppppppppppppppp",
    "konkffkkkkkkffpk",
    "konkfkooyyookfpk",
    "konfkooynyyyokpk",
    "konfkywwnywyokpk",
    "konfkywwnywyokpk",
    "konfknnnnnnnnkpk",
    "konfkywynyyyokpk",
    "konfkyyynyyookpk",
    "konkooooooooookk",
    "konknnnnnnnnnnkk",
    "kppppppppppppppk",
    "ooooooooooooooop",
    "nnnnnnnnnnnnnnnp",
])

DOOR = grid([
    "kkkttttttttttkkk",
    "knktkkkkkkkkttkk",
    "kktkonnonnonktkk",
    "ktkonnonnononkdk",
    "ktkonponpononkdk",
    "ktkssssnpononkdk",
    "ktkppppnpononkdk",
    "ktkonponpononkdk",
    "ktkonponpoyynkdk",
    "ktkonponponpnkdk",
    "ktkssssnpononkdk",
    "ktkppppnpononkdk",
    "ktknnpnnpnnnnkdk",
    "ktkkkkkkkkkkkkdk",
    "kssssssssssssssk",
    "kddddddddddddddk",
])

CHIMNEY = grid([
    "..kkkkkkkkkkkk..",
    "..ktttttttttdk..",
    "..ksssssssstdk..",
    "..kddddddddddk..",
    "...ktnnnpnndk...",
    "...ktnnnpnndk...",
    "...kpppppppdk...",
    "...knnpnnnndk...",
    "...knnpnnnndk...",
    "...kpppppppdk...",
    "...ktnnnpnndk...",
    "...ktnnnpnndk...",
    "...kpppppppdk...",
    "..ksssssssstdk..",
    "..ktttttttttdk..",
    "..kddddddddddk..",
])

SACK = grid([
    "................",
    "......kkkkk.....",
    "......kftk......",
    ".......knk......",
    "......kook......",
    ".....kffftk.....",
    "....kwfffttk....",
    "...kwfffftttk...",
    "...kffffftttk...",
    "..kwffffttttdk..",
    "..kfffffttttdk..",
    "..kffftttttddk..",
    "..ktttttttdddk..",
    "...kkkkkkkkkk...",
    "................",
    "................",
])


def surface(add):
    add("caravan", CARAVAN)
    add("floor_grass0", darken(grid(["g" * 16] * 16), .72))
    add("grass_tuft", grab("Objects/Ground0.png", 0, 0))
    add("flower0", grab("Objects/Ground0.png", 0, 2))
    add("flower1", grab("Objects/Ground0.png", 4, 2))
    add("stones", grid(["." * 16] * 9 + [".....ss.........", "....ttdk..t.....", ".....kk..dk....."] + ["." * 16] * 4))
    for i, row in enumerate([3, 6, 15, 27, 30, 33]):
        add(f"tree{i}", *(grab(f"Objects/Tree{f}.png", 3, row) for f in (0, 1)))
    add("ashlar", ASHLAR)
    add("foundation", darken(ASHLAR, .76))
    add("coping", COPING)
    add("merlon", MERLON)
    add("banner", BANNER)
    add("slit", SLIT)
    add("pennant", PENNANT)
    add("sconce", grid(SCONCE), grid(SCONCE[:1] + [".........o......", "......o.oo......",
        ".....ro.oyr.....", ".....oyyyyr....."] + SCONCE[5:]))
    add("sack", SACK)
    add("roof", ROOF)
    add("eaves", darken(ROOF, .8))
    add("timber", TIMBER)
    add("mill_window", WINDOW)
    base = TIMBER.copy()
    base.paste(ASHLAR.crop((0, 10, 16, 16)), (0, 10))
    add("mill_base", base)
    add("mill_door", DOOR)
    add("sluice_v", SLUICE_V)
    add("sluice_in", SLUICE_IN)
    add("cistern_floor", darken(CISTERN_FLOOR, .55))
    add("chimney", CHIMNEY)
    add("smelter_floor", darken(SMELTER_FLOOR, .60))
    add("smelter_shutter", SMELTER_SHUTTER)
    add("smelter_pier", darken(SMELTER_PIER, .78))
