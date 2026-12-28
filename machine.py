"""How busy the processor, the memory and every graphics card are. It only reads: nothing is set, and no sleeping card is woken."""
import atexit, ctypes, math, os, platform, plistlib, re, shutil, signal, struct, subprocess, threading, time
from pathlib import Path

try:
    import fcntl
except ImportError:   # Windows
    fcntl = None

MAKERS = {"0x1002": "amd", "0x8086": "intel", "0x10de": "nvidia"}
SPELLED = {"amd": "AMD", "intel": "Intel", "nvidia": "NVIDIA", "apple": "Apple", "other": "Other"}
MAC_WORDS = {"apple": "Apple|AGX", "amd": "AMD|ATI|Radeon", "intel": r"Intel|Gen\d", "nvidia": "NV|nv|GeForce|Quadro"}   # how the names of cards and of their drivers begin
PCI = re.compile(r"([0-9a-f]+):([0-9a-f]{2}:[0-9a-f]{2}\.[0-7])", re.I)
NVIDIA_SMI = ("nvidia-smi", "--query-gpu=pci.bus_id,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw", "--format=csv,noheader,nounits")
IOREG = "ioreg", "-a", "-r", "-d", "1", "-c", "IOAccelerator"
SLOTS = "ioreg", "-a", "-r", "-d", "2", "-c", "IOPCIDevice"
UNITS = {"KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3}
RUNNING = set()   # the commands under way


def safe(fn, *a, other=None):
    """What fn says, or nothing: one broken source must not harm the others."""
    try:
        return fn(*a)
    except Exception:
        return other


def text(path):
    return safe(lambda: Path(path).read_bytes().decode(errors="replace").strip("\0 \t\n"))


def num(path):
    return safe(int, text(path))


def scaled(value, by, digits=None):
    return None if value is None else round(value / by, digits)


def number(word):
    value = safe(float, word)
    return value if value is not None and math.isfinite(value) and value >= 0 else None


def add(*values):
    return None if None in values else sum(values)


def size(words):
    """The bytes of "12 MiB"."""
    amount, _, unit = (words or "").partition(" ")
    return int(amount) * UNITS.get(unit, 1) if amount.isdigit() else None


def kill(proc):
    """End a command with all it has started. As long as nobody has waited for it, its number is still its own."""
    if proc.returncode is None:
        safe(lambda: os.killpg(proc.pid, signal.SIGKILL))
        proc.kill()


atexit.register(lambda: [kill(proc) for proc in list(RUNNING)])   # one that hangs must not outlive the game


def gpu(id, maker, name, **more):
    return {"id": id, "maker": maker, "name": name, "load": None, "used": None, "total": None,
            "shared": False, "part": False, "temp": None, "watts": None, "asleep": False, **more}


def silent(g):
    """A chip that only draws a picture tells nothing."""
    return g["maker"] == "other" and not g["asleep"] and g["load"] is g["used"] is g["temp"] is None


def percent(value):
    return None if value is None else max(0, min(100, round(value)))


class Job(threading.Thread):
    """One question to a driver or a command, in a thread of its own: one that hangs must not hold up the others."""

    def __init__(self, since, *ask):
        super().__init__(daemon=True)
        self.since, self.ask, self.out = since, ask, None
        self.start()

    def run(self):
        self.out = safe(*self.ask)


class Machine:
    every, fresh = 2, 10      # seconds between readings; and for how long an answer is true, a command may run, and the reading goes on when nobody asks
    patience, pause = 0.6, 30   # how long a reading waits for all its questions together, and how long a command that failed is left alone
    glance = 0.25             # the processor's load is counted between two looks: how far the first two are apart

    def __init__(self, root="/", path=None, system=None):
        self.root, self.path, self.system = Path(root), path, system or platform.system()
        self.lock, self.guard, self.thread, self.last, self.came, self.asked = threading.Lock(), threading.Lock(), None, None, 0, 0
        self.clock = time.monotonic
        self.jobs, self.got, self.after = {}, {}, {}      # questions under way, the last ones answered, and commands to be left alone until then
        self.once, self.names, self.alone = {}, {}, {}    # alone: the cards only a command knows of, without their values
        self.forget()

    def forget(self):
        """Drop the samples that loads are counted from."""
        self.before, self.prev, self.clients = None, {}, {}

    def p(self, path):
        return self.root / path.lstrip("/")

    def ls(self, path):
        return safe(lambda: sorted(os.listdir(self.p(path))), other=[])

    def answers(self, questions):
        """What is known by now of the questions {key: (fn, *args)}, by key. All are asked at once and waited for together. An answer
        is true for ten seconds, so a slow driver is told of too. One that hangs is not asked again before it has come back."""
        end = time.monotonic() + self.patience
        def take(key):
            if not self.jobs[key].is_alive():
                self.got[key] = self.jobs.pop(key)
        for key in list(self.jobs):
            take(key)
        new = {key: Job(self.clock(), *ask) for key, ask in questions.items() if key not in self.jobs}
        self.jobs.update(new)
        for key, job in new.items():
            job.join(max(0, end - time.monotonic()))
            take(key)
        now = self.clock()
        self.got = {key: job for key, job in self.got.items() if now - job.since <= self.fresh}
        return {key: self.got[key].out for key in questions if key in self.got}

    def run(self, *args, only=()):
        """The output of a command, or None. It belongs into a job: after ten seconds it is killed with all it has started. One that
        waits inside a broken driver outlives even that, and so does its job: there are never two of them."""
        exe = shutil.which(args[0], path=self.path)
        out = None
        if not exe or self.clock() < self.after.get(args, 0):
            return None
        try:
            with subprocess.Popen([exe, *args[1:], *only], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  start_new_session=True, env={**os.environ, "LC_ALL": "C"}) as proc:
                RUNNING.add(proc)
                try:
                    out = proc.communicate(timeout=self.fresh)[0]
                except subprocess.TimeoutExpired:
                    kill(proc)
                finally:
                    RUNNING.discard(proc)
            if out is not None and not proc.returncode:   # a command may end well while something it has started goes on and on
                return out
        except OSError:
            pass
        self.after[args] = self.clock() + self.pause

    def said(self, *args):
        return (self.run(*args) or b"").decode(errors="replace").strip()

    def keep(self, key, fn):
        """What does not change is asked until it answers, then never again."""
        if not self.once.get(key):
            self.once[key] = safe(fn)
        return self.once[key]

    # processor and memory

    def ticks(self):
        """Counters of the processor's time, the idle one last."""
        if self.system == "Linux":
            n = [int(x) for x in text(self.p("/proc/stat")).split("\n")[0].split()[1:9]]
            return [sum(n) - n[3] - n[4], n[3] + n[4]]
        if self.system == "Darwin":
            lib, out, count = ctypes.CDLL(None), (ctypes.c_uint32 * 4)(), ctypes.c_uint32(4)
            if lib.host_statistics(self.keep("host", lib.mach_host_self), 3, out, ctypes.byref(count)):   # each time one asks for it, the system counts one more user
                return None
            user, system, idle, nice = out
            return [user, system, nice, idle]

    def busy(self):
        if self.before is None:
            self.before = safe(self.ticks)
            if self.before:
                time.sleep(self.glance)
        now, before = safe(self.ticks), self.before
        if not now or not before:
            self.before = now
            return None
        grown = [(b - a) % 2 ** 32 if self.system == "Darwin" else max(0, b - a) for a, b in zip(before, now)]
        self.before = now
        return round(100 * (sum(grown) - grown[-1]) / sum(grown)) if sum(grown) else None

    def cpu_name(self):
        if self.system == "Darwin":
            name = self.said("sysctl", "-n", "machdep.cpu.brand_string")
        else:
            found = re.search(r"^model name\s*:\s*(.+)$", text(self.p("/proc/cpuinfo")) or "", re.M)
            name = found[1] if found else text(self.p("/sys/firmware/devicetree/base/model"))
        return " ".join(re.sub(r"\((R|TM)\)|(CPU )?@.*| \d+-Core Processor", "", name or "", flags=re.I).split())

    def cpu_temp(self):
        sensors = {text(self.p(f"/sys/class/hwmon/{d}/name")): f"/sys/class/hwmon/{d}/temp1_input" for d in self.ls("/sys/class/hwmon")}
        zones = {text(self.p(f"/sys/class/thermal/{d}/type")): f"/sys/class/thermal/{d}/temp" for d in self.ls("/sys/class/thermal") if d.startswith("thermal_zone")}
        files = [sensors.get(n) for n in ("k10temp", "zenpower", "coretemp", "cpu_thermal")] + [zones.get(n) for n in ("x86_pkg_temp", "cpu-thermal", "cpu_thermal")]
        return next((round(v / 1000) for f in files if f and (v := num(self.p(f))) is not None), None)

    def memory(self):
        """(ram, swap), each {used, total} in bytes or None."""
        kb = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+)", text(self.p("/proc/meminfo")) or "", re.M)}
        pair = lambda total, free: {"used": kb[total] - kb[free], "total": kb[total]} if kb.get(total) and free in kb else None
        return pair("MemTotal", "MemAvailable"), pair("SwapTotal", "SwapFree")

    def mac_total(self):
        return self.keep("ram", lambda: int(self.said("sysctl", "-n", "hw.memsize")))

    def mac_ram(self):
        out = self.said("vm_stat")
        size = int(re.search(r"page size of (\d+)", out)[1])
        n = {k: int(v) for k, v in re.findall(r'^"?([^:"]+)"?:\s+(\d+)', out, re.M)}
        pages = n["Anonymous pages"] - n["Pages purgeable"] + n["Pages wired down"] + n["Pages occupied by compressor"]
        return {"used": pages * size, "total": self.mac_total()} if self.mac_total() else None

    def mac_swap(self):
        n = {k: round(float(v) * UNITS[u + "iB"]) for k, v, u in re.findall(r"(\w+) = ([\d.]+)([KMG])", self.said("sysctl", "-n", "vm.swapusage"))}
        return {"used": n["used"], "total": n["total"]} if n.get("total") else None

    # graphics cards

    def name_of(self, maker, vendor, device, revision):
        key = (vendor, device, revision)
        if key not in self.names:
            vid, did, rev = ((x or "").lower().removeprefix("0x") for x in key)
            name = None
            if maker == "amd":
                ids = self.keep("amdgpu.ids", lambda: {(d.lower(), r.lower()): n.strip() for d, r, n in
                                                       re.findall(r"^(\w{4}),\s*(\w\w),\s*(.+)$", text(self.p("/usr/share/libdrm/amdgpu.ids")), re.M)})
                name = (ids or {}).get((did, rev))
            if not name and (name := (self.keep("pci.ids", self.pci_ids) or {}).get((vid, did))):
                name = (re.findall(r"\[([^\]]+)\]", name) or [name])[-1]
            fallback = f"{SPELLED[maker]} graphics {did}".strip() if did else "Graphics"
            self.names[key] = (name or fallback).removeprefix({"amd": "AMD ", "nvidia": "NVIDIA "}.get(maker, ""))
        return self.names[key]

    def pci_ids(self):
        body = text(self.p("/usr/share/hwdata/pci.ids")) or text(self.p("/usr/share/misc/pci.ids"))
        out, vendor = {}, None
        for line in body.split("\n"):
            if line.startswith("\t"):
                if vendor and (m := re.match(r"\t([0-9a-f]{4})\s+(.+)", line)):
                    out[vendor, m[1]] = m[2].strip()
            elif line and not line.startswith("#"):
                vendor = m[1] if (m := re.match(r"([0-9a-f]{4})\s", line)) else None
        return out

    def asleep(self, dev):
        return text(dev / "power/runtime_status") in ("suspended", "suspending")

    def cards(self):
        """The cards the kernel knows, by id. Of a sleeping one nothing but what tells who it is may be read."""
        nvidia = "/sys/bus/pci/drivers/nvidia"
        places = [self.p(f"/sys/class/drm/{d}/device") for d in self.ls("/sys/class/drm") if re.fullmatch(r"card\d+", d)]
        places += [self.p(f"{nvidia}/{d}") for d in self.ls(nvidia) if PCI.fullmatch(d)]   # without its display module such a card is not in drm
        out = {}
        for dev in places:
            id = os.path.basename(os.path.realpath(dev))
            if id not in out and safe(dev.exists):
                ids = text(dev / "vendor"), text(dev / "device"), text(dev / "revision")
                maker, driver = MAKERS.get(ids[0], "other"), os.path.basename(safe(os.readlink, dev / "driver", other=""))
                out[id] = {"dir": dev.parent, "dev": dev, "maker": maker, "ids": ids, "driver": driver, "asleep": self.asleep(dev),
                           "name": safe(self.name_of, maker, *ids, other="Graphics"), "key": (id, *ids, driver)}
        return out

    def questions(self, cards, ram):
        """What has to be asked about these cards. The key says who a card is: the answer of one that was swapped is not the new one's."""
        ask, who = {}, {i: c["key"] for i, c in cards.items()}
        ours = [i for i, c in cards.items() if c["driver"] == "nvidia" or (c["maker"] == "nvidia" and not c["driver"])]
        awake = [i for i in ours if not cards[i]["asleep"]]
        driver = "/proc/driver/nvidia/version", "/dev/dxg"   # the second is that of a Windows around this Linux
        if (awake or not ours) and (self.system != "Linux" or any(self.p(f).exists() for f in driver)):
            some = ("-i", ",".join(awake)) if len(awake) < len(ours) else ()
            ask["nvidia-smi"] = self.smi, who, some
        else:   # it would wake the cards when all of them sleep, and on Linux it would load the driver when that is not there
            self.alone = {}
        for id, c in cards.items():
            if id not in ours and not c["asleep"]:
                ask[c["key"]] = {"amdgpu": self.amd, "i915": self.intel, "xe": self.intel}.get(c["driver"], self.other), id, c, ram
                if c["driver"] != "amdgpu":
                    ask["programs"] = self.programs, who
        return ask

    def smi(self, known, only):
        """(who was where when it was asked, the cards nvidia-smi tells of by id)."""
        out, found = self.run(*NVIDIA_SMI, only=only), {}
        for line in (out or b"").decode(errors="replace").split("\n"):
            f = [x.strip() for x in line.split(",")]
            if len(f) == 7 and (bus := PCI.fullmatch(f[0])):
                load, used, total, temp, watts = map(number, f[2:])
                id = f"{int(bus[1], 16):04x}:{bus[2]}".lower()
                found[id] = gpu(id, "nvidia", f[1].removeprefix("NVIDIA "), load=percent(load), used=scaled(used, 1 / UNITS["MiB"]),
                                total=scaled(total, 1 / UNITS["MiB"]), temp=scaled(temp, 1), watts=scaled(watts, 1, 1))
        if out is not None and not found:   # nonsense
            self.after[NVIDIA_SMI] = self.clock() + self.pause
        return known, found

    def value(self, dev, name):
        """A number that only the card itself can tell. It may have fallen asleep since the reading began, and this would wake it."""
        return None if self.asleep(dev) else num(dev / name)

    def hwmon(self, dev, names, by=1000, digits=None):
        """The value of the first of these sensors that the card has."""
        for name in names:
            for f in sorted((dev / "hwmon").glob(f"hwmon*/{name}")):
                if (value := self.value(dev, f)) is not None:
                    return scaled(value, by, digits)

    def grown(self, key, value):
        """(growth, seconds) since the last sample of a counter, or None. After a long pause it would tell nothing about now. The value
        has just been read: the card may have needed long to tell it."""
        now, old = self.clock(), self.prev.pop(key, None)
        if value is None:
            return None
        self.prev[key] = now, value
        return (value - old[1], now - old[0]) if old and value >= old[1] and 0 < now - old[0] <= self.fresh else None

    # Each of these three tells (the card, which of its values the user's programs have to tell).

    def amd(self, id, c, ram):
        dev = c["dev"]
        shared = any((dev / "hwmon").glob("hwmon*/in1_input"))   # the kernel gives this sensor only to graphics inside a processor
        used, total = self.value(dev, "mem_info_vram_used"), self.value(dev, "mem_info_vram_total")
        watts = None
        if shared:
            used, total = add(used, self.value(dev, "mem_info_gtt_used")), add(total, self.value(dev, "mem_info_gtt_total"))
        else:
            watts = self.hwmon(dev, ("power1_average", "power1_input"), 1e6, 1)
        return gpu(id, "amd", c["name"], load=percent(self.value(dev, "gpu_busy_percent")), used=used, total=total, shared=shared,
                   temp=self.hwmon(dev, ("temp1_input", "temp2_input")), watts=watts), ()

    def idle(self, dev, f):
        """The milliseconds a part of the card has rested. The chips of 2011 and 2012 count their two deeper states apart, and while the
        whole card sleeps its own counters stand still."""
        deeper = [d for x in ("rc6p_", "rc6pp_") if (d := f.with_name(f.name.replace("rc6_", x))) != f and d.exists()]
        return add(*(self.value(dev, x) for x in (f, *deeper)), num(dev / "power/runtime_suspended_time"))

    def intel(self, id, c, ram):
        dev, card, xe = c["dev"], c["dir"], c["driver"] == "xe"
        if xe:
            counters = list(dev.glob("tile*/gt*/gtidle/idle_residency_ms")) or list(dev.glob("gt*/gtidle/idle_residency_ms"))
        else:   # small chips of 2013 to 2015 have one for films beside the one for drawing
            counters = list(card.glob("gt/gt*/*rc6_residency_ms")) or list(card.glob("power/*rc6_residency_ms"))
        if num(dev / "power/runtime_suspended_time") is None:
            counters = []
        loads = [percent(100 * (1 - g[0] / 1000 / g[1])) for f in counters if (g := self.grown(f, self.idle(dev, f)))]
        power = next((g for f in ("energy1_input", "energy2_input") if (g := self.grown((id, f), self.hwmon(dev, (f,), 1)))), None)   # the whole card, or only its chip
        out = gpu(id, "intel", c["name"], load=max(loads, default=None), temp=self.hwmon(dev, ("temp2_input" if xe else "temp1_input",)),
                  watts=round(power[0] / 1e6 / power[1], 1) if power else None)
        regions = safe(self.regions, dev, c["driver"]) or []
        own = [r for r in regions if r[0] == 1]
        if own:
            out.update(total=sum(r[1] for r in own), used=sum(r[2] for r in own) or None)   # without a privilege the driver calls all of it free
        elif regions:
            out.update(shared=True, total=ram and ram["total"])
        return out, [k for k, known in (("load", counters), ("used", out["used"])) if not known]

    def other(self, id, c, ram):
        shared = not PCI.fullmatch(id)
        return gpu(id, c["maker"], c["name"], shared=shared, total=ram["total"] if shared and ram else None, temp=self.hwmon(c["dev"], ("temp1_input",))), ("load", "used")

    def regions(self, dev, driver):
        """(class, total, used) of each memory region, asked through the card's render node; class 1 is memory of its own."""
        if self.asleep(dev):
            return None
        node = next(n for n in self.ls("/dev/dri") if n.startswith("renderD") and os.path.realpath(self.p(f"/sys/class/drm/{n}/device")) == os.path.realpath(dev))
        fd = os.open(self.p(f"/dev/dri/{node}"), os.O_RDWR | os.O_CLOEXEC)
        try:
            buf = None
            for size in (0, None):   # first for the size, then for the answer
                if size is None:
                    buf = ctypes.create_string_buffer(length)
                    size = length
                address = ctypes.addressof(buf) if buf else 0
                if driver == "xe":
                    ask = bytearray(struct.pack("=QIIQ16x", 0, 1, size, address))
                    fcntl.ioctl(fd, 0xC0286440, ask)
                    length = struct.unpack_from("=I", ask, 12)[0]
                else:
                    item = ctypes.create_string_buffer(struct.pack("=QiIQ", 4, size, 0, address), 24)
                    fcntl.ioctl(fd, 0xC0106479, bytearray(struct.pack("=IIQ", 1, 0, ctypes.addressof(item))))
                    length = struct.unpack_from("=i", item, 8)[0]
                if not 0 < length <= 1 << 20:
                    return None
        finally:
            os.close(fd)
        raw, head = buf.raw, 8 if driver == "xe" else 16
        out = [struct.unpack_from("=H6xQQ", raw, head + 88 * i) for i in range(struct.unpack_from("=I", raw)[0])]
        return out if driver == "xe" else [(kind, total, max(0, total - free)) for kind, total, free in out]

    def programs(self, who):
        """What this user's programs tell about the cards they use (the kernel's drm-usage-stats): (load, its own memory, any memory) by
        the key of the card."""
        clients, uid = {}, os.getuid()
        for pid in self.ls("/proc"):
            if not pid.isdigit() or safe(lambda: self.p(f"/proc/{pid}").stat().st_uid) != uid:
                continue
            for fd in self.ls(f"/proc/{pid}/fd"):
                target = safe(os.readlink, self.p(f"/proc/{pid}/fd/{fd}"), other="")
                if not target.startswith("/dev/dri/"):
                    continue
                dev = self.p(f"/sys/class/drm/{os.path.basename(target)}/device")
                card = who.get(os.path.basename(os.path.realpath(dev)))
                if not card or self.asleep(dev):
                    continue
                v = dict(re.findall(r"^(drm-[\w-]+):[ \t]*(.*)$", text(self.p(f"/proc/{pid}/fdinfo/{fd}")) or "", re.M))
                if v:   # each with its own time: to look through all programs may take long
                    clients.setdefault(card, {})[v.get("drm-driver"), v.get("drm-client-id", (pid, fd))] = self.clock(), v
        old, self.clients = self.clients, clients
        return {card: safe(self.usage, some, old.get(card, {}), other=(None, None, None)) for card, some in clients.items()}

    def usage(self, clients, old):
        """(load, its own memory, any memory) of one card from what each of its clients says now and said the last time."""
        engines, alone, common = {}, {}, {}
        for key, (now, v) in clients.items():
            then, before = old.get(key, (now, {}))
            seconds = now - then
            if not 0 < seconds <= self.fresh:
                before = {}
            def grown(k):
                return max(0, int(v[k].split()[0]) - int(before[k].split()[0]))
            for k in v:
                if m := re.fullmatch(r"drm-(resident|memory)-(.+)", k):
                    held = size(v[k])
                    if held is not None and (m[1] == "resident" or f"drm-resident-{m[2]}" not in v):   # the older word counts where the newer is missing
                        shared = min(held, size(v.get(f"drm-shared-{m[2]}")) or 0)   # each client counts such a buffer, and none tells with whom he shares it
                        alone[m[2]] = alone.get(m[2], 0) + held - shared
                        common[m[2]] = max(common.get(m[2], 0), shared)
                elif m := re.fullmatch(r"drm-(engine|cycles)-(?!capacity-)(.+)", k):
                    total = f"drm-total-cycles-{m[2]}"
                    if m[1] == "engine":
                        share = safe(lambda: grown(k) / 1e9 / seconds)
                    elif f"drm-engine-{m[2]}" not in v:   # else it is one engine, told in two ways
                        share = safe(lambda: grown(k) / grown(total))
                    else:
                        share = None
                    if share is not None:
                        capacity = safe(int, v.get(f"drm-engine-capacity-{m[2]}", 1)) or 1
                        engines[m[2]] = engines.get(m[2], 0) + share / capacity
        every = {region: alone[region] + common[region] for region in alone}   # the least that the programs hold together
        own = [n for region, n in every.items() if region.startswith(("vram", "local"))]   # i915 has a word of its own for it
        return percent(100 * max(engines.values())) if engines else None, sum(own) if own else None, sum(every.values()) if every else None

    def linux(self, cards, told):
        """All cards by their address, with what they, nvidia-smi and the programs have told."""
        now = {i: c["key"] for i, c in cards.items()}
        known, found = told.get("nvidia-smi") or ({}, {})
        found = {i: g for i, g in found.items() if known.get(i) == now.get(i)}   # without those taken out or swapped since it was asked
        self.names.update({cards[i]["ids"]: g["name"] for i, g in found.items() if i in now})
        if found:
            self.alone = {i: gpu(i, "nvidia", g["name"]) for i, g in found.items() if i not in now}
        out = {**{i: g for i, g in self.alone.items() if i not in now}, **found}
        for id, c in cards.items():
            if c["asleep"]:
                out[id] = gpu(id, c["maker"], c["name"], asleep=True)
            elif answer := told.get(c["key"]):
                out[id], lack = dict(answer[0]), answer[1]
                load, own, every = (told.get("programs") or {}).get(c["key"], (None, None, None))
                if "load" in lack:
                    out[id]["load"] = load
                if "used" in lack:
                    out[id].update(used=every if out[id]["shared"] else own, part=True)
            elif id not in out:
                out[id] = gpu(id, c["maker"], c["name"])
        return [out[i] for i in sorted(out) if not silent(out[i])]

    def mac_cards(self):
        """What the drivers of the cards tell. Beside a processor from Intel only the slot that a card sits in knows its name."""
        cards = plistlib.loads(self.run(*IOREG))
        unnamed = {d.get("IORegistryEntryID") for d in cards if not d.get("model")} - self.names.keys()
        if unnamed and (slots := safe(plistlib.loads, self.run(*SLOTS))) is not None:
            self.names.update(dict.fromkeys(unnamed))
            self.names.update({d.get("IORegistryEntryID"): s["model"] for s in slots if s.get("model") for d in s.get("IORegistryEntryChildren", ())})
        return [{**d, "model": d.get("model") or self.names.get(d.get("IORegistryEntryID")) or ""} for d in cards]

    def mac(self, cards, ram):
        if cards is None:
            return list(self.alone.values())
        gpus = []
        for i, d in enumerate(cards):
            name = (d["model"].decode(errors="replace") if isinstance(d["model"], bytes) else str(d["model"])).strip("\0 ")
            maker = next((m for word in (name, str(d.get("IOClass"))) for m, words in MAC_WORDS.items() if re.match(words, word)), "other")
            card = gpu(f"gpu{i}", maker, name or (f"{SPELLED[maker]} graphics" if maker != "other" else "Graphics"), shared=maker in ("apple", "intel"))
            gpus.append(card)
            if d.get("AGCInfo", {}).get("poweredOffByAGC"):   # a MacBook with two of them switches the stronger one off while nobody needs it
                card["asleep"] = True
                continue
            stats = d.get("PerformanceStatistics", {})
            says = lambda *keys: next((v for k in keys if (v := number(stats.get(k))) is not None and v < 2 ** 63), None)   # above that a counter has slipped below zero
            load = says("Device Utilization %", "GPU Activity(%)")
            card.update(load=percent(scaled(says("GPU Core Utilization"), 1e7) if load is None else load), temp=scaled(says("Temperature(C)"), 1) or None,
                        watts=scaled(says("Total Power(W)"), 1, 1) or None)
            if card["shared"]:
                card.update(used=scaled(says("In use system memory", "gartUsedBytes"), 1), total=ram and ram["total"])
            else:   # only NVIDIA's driver tells what is used and what is free; what that of a Radeon calls free leaves out what it could give back
                card.update(used=scaled(says("vramUsedBytes", "inUseVidMemoryBytes"), 1), total=scaled(add(says("vramUsedBytes"), says("vramFreeBytes")), 1) or None)
        gpus = [g for g in gpus if not silent(g)]
        self.alone = {g["id"]: gpu(g["id"], g["maker"], g["name"], shared=g["shared"]) for g in gpus}
        return gpus

    # all readings together

    def read(self):
        with self.lock:
            load, name = self.busy(), {"cpu": (self.keep, "cpu", self.cpu_name)}
            if self.system == "Darwin":
                told = self.answers({**name, "ram": (self.mac_ram,), "swap": (self.mac_swap,), "ioreg": (self.mac_cards,)})
                ram, swap = told.get("ram"), told.get("swap")
                gpus = safe(self.mac, told.get("ioreg"), ram, other=[])
            else:
                ram, swap = safe(self.memory, other=(None, None))
                cards = safe(self.cards, other={})
                gpus = safe(self.linux, cards, self.answers({**name, **safe(self.questions, cards, ram, other={})}), other=[])
            cpu = {"name": self.once.get("cpu") or "CPU", "threads": os.cpu_count(), "load": load,
                   "temp": safe(self.cpu_temp) if self.system == "Linux" else None}
            return {"t": int(time.time() * 1000), "cpu": cpu, "ram": ram, "swap": swap, "gpus": gpus}

    def shown(self):
        """The newest reading at once, or None when the last ten seconds brought none. Asking keeps a thread reading."""
        with self.guard:
            self.asked = self.clock()
            if not self.thread:
                self.thread = threading.Thread(target=self.watch, daemon=True)
                self.thread.start()
            return self.last if self.clock() - self.came <= self.fresh else None

    def watch(self):
        while True:
            reading = safe(self.read)
            with self.guard:
                if reading:
                    self.last, self.came = reading, self.clock()
            time.sleep(self.every)
            with self.guard:
                if self.clock() - self.asked > self.fresh:
                    self.thread = self.last = None
                    with self.lock:
                        self.forget()
                    return
