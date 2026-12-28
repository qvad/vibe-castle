"""Run with: python3 -m unittest discover -s tests -p 'test_machine.py'"""
import ctypes, os, plistlib, shutil, signal, struct, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import machine

GiB, MiB = 1024 ** 3, 1024 ** 2
PCI_IDS = """1002  Advanced Micro Devices
\t744c  Navi 31 [Radeon RX 7900 XT/7900 XTX]
\t164e  Raphael
8086  Intel Corporation
\te20b  Battlemage G21 [Arc B580]
\t56a0  DG2 [Arc A770]
C 03  Display controller
\t00  VGA compatible controller
"""
SAID = 'echo "$@" >> "${0%/*}/../ran"\n'   # a script notes how it was started
SMI = "00000000:01:00.0, NVIDIA GeForce RTX 4090, 55, 1000, 24564, 61, 301.27\n00000000:02:00.0, NVIDIA T4, [N/A], [Not Supported], 15360, ERR!, [Unknown Error]\n"


class Tree(unittest.TestCase):
    """A made-up computer: files under a folder of its own and shell scripts as its commands."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root, self.bin = Path(self.dir.name) / "root", Path(self.dir.name) / "bin"
        self.bin.mkdir()
        self.put("proc/stat", "cpu  100 0 100 700 100 0 0 0 0 0\n")
        self.put("proc/meminfo", "MemTotal: 1000 kB\nMemAvailable: 400 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
        self.put("proc/cpuinfo", "model name\t: AMD Ryzen 5 7600 6-Core Processor\n")
        self.put("usr/share/hwdata/pci.ids", PCI_IDS)
        self.put("usr/share/libdrm/amdgpu.ids", "744C,\tC8,\tAMD Radeon RX 7900 XTX\n")
        self.put("proc/driver/nvidia/version", "NVRM version: NVIDIA UNIX x86_64 Kernel Module\n")
        self.procs, self.Popen = [], (real := subprocess.Popen)
        def start(*a, **k):
            self.procs.append(real(*a, **k)); return self.procs[-1]
        spy = mock.patch.object(subprocess, "Popen", start)
        spy.start(); self.addCleanup(spy.stop)
        self.m = machine.Machine(str(self.root), str(self.bin), "Linux")
        self.m.patience, self.m.glance, self.t = 5, 0, 100.0

    def tearDown(self):
        self.done()
        self.gone(*self.procs)
        self.dir.cleanup()

    def done(self, but=None):
        """Every question has come back, except those to the one that is meant to hang."""
        for key, job in list(self.m.jobs.items()):
            if not but or but not in key:
                job.join(5)
                self.assertFalse(job.is_alive(), "a question is still open")

    def gone(self, *procs):
        """These commands have ended and are waited for, and nothing they started is left."""
        for proc in procs:
            self.assertIsNotNone(proc.returncode, "a command is still there")
            end = time.monotonic() + 2
            while machine.safe(lambda: os.killpg(proc.pid, 0) is None):   # its children are for the system to collect
                self.assertLess(time.monotonic(), end, "what the command started is still there")
                time.sleep(0.01)

    def put(self, path, content=""):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(str(content))
        return f

    def link(self, path, target):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.symlink_to(target)

    def script(self, name, body):
        f = self.bin / name
        f.write_text(f"#!/bin/sh\nPATH=/usr/bin:/bin\n{body}\n")
        f.chmod(0o755)

    def says(self, name, out):
        self.script(name, f"cat <<'END'\n{out}\nEND")

    def card(self, n, bus, vendor, files={}, driver=None, device="0x0000", revision="0x00"):
        dev, driver = f"sys/devices/{bus}", driver or {"0x1002": "amdgpu"}.get(vendor)
        (self.root / dev).mkdir(parents=True)
        for k, v in {**({"vendor": vendor, "device": device, "revision": revision} if vendor else {}), **files}.items():   # without a maker's number it is part of a small board
            self.put(f"{dev}/{k}", v)
        if driver:
            (self.root / "sys/drivers" / driver).mkdir(parents=True, exist_ok=True)
            self.link(f"{dev}/driver", self.root / "sys/drivers" / driver)
        self.link(f"sys/class/drm/card{n}/device", self.root / dev)
        self.link(f"sys/class/drm/renderD{128 + n}/device", self.root / dev)
        self.put(f"dev/dri/renderD{128 + n}")
        return self.root / dev

    def client(self, pid, fd, text, node="renderD128"):
        d = self.root / f"proc/{pid}/fd"
        if not (d / str(fd)).is_symlink():
            self.link(f"proc/{pid}/fd/{fd}", f"/dev/dri/{node}")
        self.put(f"proc/{pid}/fdinfo/{fd}", text)

    def slow(self, dev, name):
        """Who reads this file of a card waits until somebody writes into it."""
        (dev / name).unlink(); os.mkfifo(dev / name)
        return dev / name

    def pci(self, bus, how="active"):
        """A card of NVIDIA without its display module: the kernel knows it only as a device of the driver."""
        self.put(f"sys/devices/{bus}/vendor", "0x10de"); self.put(f"sys/devices/{bus}/power/runtime_status", f"{how}\n")
        self.link(f"sys/devices/{bus}/driver", self.root / "sys/bus/pci/drivers/nvidia")
        self.link(f"sys/bus/pci/drivers/nvidia/{bus}", self.root / "sys/devices" / bus)

    def ran(self):
        """How the made-up nvidia-smi has been started, one line each time."""
        return machine.safe(lambda: (Path(self.dir.name) / "ran").read_text().splitlines(), other=[])

    def clocked(self):
        self.m.clock = lambda: self.t

    def read(self):
        return {g["id"]: g for g in self.m.read()["gpus"]}

    def soon(self, within=5):
        """The same, but a reading that hangs is a failure instead of the end of the tests."""
        got = []
        thread = threading.Thread(target=lambda: got.append(self.m.read()), daemon=True)
        thread.start(); thread.join(within)
        self.assertTrue(got, f"no reading within {within} s")
        return got[0], {g["id"]: g for g in got[0]["gpus"]}

    def beside(self, hanging):
        """The same with one that hangs: on a busy computer the others too may need more than the short time a reading has here."""
        self.soon(); self.done(hanging)
        return self.soon()


AMD = {"gpu_busy_percent": 40, "mem_busy_percent": 3, "mem_info_vram_used": GiB, "mem_info_vram_total": 24 * GiB, "mem_info_gtt_used": MiB,
       "mem_info_gtt_total": 8 * GiB, "hwmon/hwmon3/temp1_input": 51400, "hwmon/hwmon3/power1_average": 123456789, "hwmon/hwmon3/fan1_input": 900}
APU = {"gpu_busy_percent": 7, "mem_info_vram_used": MiB, "mem_info_vram_total": 512 * MiB, "mem_info_gtt_used": 2 * MiB,
       "mem_info_gtt_total": GiB, "hwmon/hwmon1/temp1_input": 40000, "hwmon/hwmon1/power1_input": 30000000, "hwmon/hwmon1/in1_input": 798}


class Base(Tree):
    def test_processor_and_memory(self):
        self.put("sys/class/hwmon/hwmon0/name", "nvme"); self.put("sys/class/hwmon/hwmon1/name", "k10temp\n"); self.put("sys/class/hwmon/hwmon1/temp1_input", 55600)
        with mock.patch.object(machine.time, "sleep", lambda s: self.put("proc/stat", "cpu  160 0 140 780 120 0 0 0 0 0\n")):
            r = self.m.read()
        self.assertEqual((r["cpu"]["name"], r["cpu"]["load"], r["cpu"]["temp"]), ("AMD Ryzen 5 7600", 50, 56))
        self.assertEqual((r["ram"], r["swap"], r["gpus"]), ({"used": 600 * 1024, "total": 1000 * 1024}, None, []))   # and there is no drm folder

    def test_nothing_to_read(self):
        r = machine.Machine(str(self.root / "none"), str(self.bin), "Linux").read()
        self.assertEqual((r["cpu"]["name"], r["cpu"]["load"], r["cpu"]["temp"], r["ram"], r["swap"], r["gpus"]), ("CPU", None, None, None, None, []))

    def test_windows_still_asks_nvidia(self):
        self.says("nvidia-smi", SMI)
        self.m = machine.Machine(str(self.root / "none"), str(self.bin), "Windows")
        r = self.m.read()
        self.assertEqual((r["cpu"]["load"], r["ram"], [g["load"] for g in r["gpus"]]), (None, None, [55, None]))
        self.script("nvidia-smi", "exit 9")
        self.assertEqual([(g["name"], g["load"], g["total"]) for g in self.m.read()["gpus"]], [("GeForce RTX 4090", None, None), ("T4", None, None)])


class Nvidia(Tree):
    def test_two_cards_and_missing_fields(self):
        self.says("nvidia-smi", SMI)
        a, b = self.read().values()
        self.assertEqual(a, machine.gpu("0000:01:00.0", "nvidia", "GeForce RTX 4090", load=55, used=1000 * MiB, total=24564 * MiB, temp=61, watts=301.3))
        self.assertEqual(b, machine.gpu("0000:02:00.0", "nvidia", "T4", total=15360 * MiB))

    def test_failure_and_nonsense_pause_it(self):
        self.card(0, "0000:01:00.0", "0x10de", driver="nvidia"); self.card(1, "0000:03:00.0", "0x1002", AMD)   # that at 02 is known to the command only
        self.clocked()
        for body in ("echo oh no; exit 9", "echo 'NVIDIA-SMI has failed'", "true", "printf '\\377\\000,,,,,,\\n'"):
            with self.subTest(body):
                self.t += 60; (Path(self.dir.name) / "ran").unlink(missing_ok=True)
                self.says("nvidia-smi", SMI); self.read()
                self.script("nvidia-smi", f"{SAID}{body}")
                got = self.read()
                self.assertEqual(got["0000:01:00.0"], machine.gpu("0000:01:00.0", "nvidia", "GeForce RTX 4090"))
                self.assertEqual(got["0000:02:00.0"], machine.gpu("0000:02:00.0", "nvidia", "T4"))
                self.assertEqual(got["0000:03:00.0"]["load"], 40)
                self.t += 29; self.read()
                self.assertEqual(len(self.ran()), 1)
                self.t += 2; self.read()
                self.assertEqual(len(self.ran()), 2)

    def test_a_card_taken_out_is_not_kept(self):
        self.clocked(); self.says("nvidia-smi", SMI)
        for n, bus in enumerate(("0000:01:00.0", "0000:02:00.0")):
            self.card(n, bus, "0x10de", driver="nvidia")
        self.assertEqual(len(self.read()), 2)
        shutil.rmtree(self.root / "sys")
        self.card(0, "0000:01:00.0", "0x1002", AMD, "amdgpu")   # another maker's card in its place, and none in the other
        self.script("nvidia-smi", "exit 9")
        self.assertEqual({i: (g["maker"], g["load"]) for i, g in self.read().items()}, {"0000:01:00.0": ("amd", 40)})

    def test_cards_taken_out_while_the_command_runs(self):
        go, fail = Path(self.dir.name) / "go", Path(self.dir.name) / "fail"
        self.script("nvidia-smi", f"while [ ! -e {go} ]; do sleep 0.01; done\n[ -e {fail} ] && exit 9\ncat <<'END'\n{SMI}\nEND"); self.clocked()
        for n, bus in enumerate(("0000:01:00.0", "0000:02:00.0")):
            self.card(n, bus, "0x10de", driver="nvidia")
        self.m.patience = 0.05; self.read(); shutil.rmtree(self.root / "sys")
        self.card(0, "0000:01:00.0", "0x1002", AMD, "amdgpu", "0x744c", "0xc8")
        go.touch(); self.done(); go.unlink()
        for later in (1, 31, 31):   # first there is the answer that tells of the two that are gone, and from then on it fails
            self.t += later
            for got in self.soon()[1], self.beside("nvidia-smi")[1]:
                self.assertEqual([(i, g["maker"], g["name"]) for i, g in got.items()], [("0000:01:00.0", "amd", "Radeon RX 7900 XTX")])
            self.assertEqual(got["0000:01:00.0"]["load"], 40)
            fail.touch(); go.touch(); self.done()

    def test_a_hanging_one_is_killed_and_holds_up_nobody(self):
        self.card(0, "0000:01:00.0", "0x10de", driver="nvidia"); self.card(1, "0000:03:00.0", "0x1002", AMD); self.clocked()
        for body in ("sleep 60", "trap '' TERM\nsleep 60", f"sleep 0.4; cat <<'END'\n{SMI}\nEND"):   # the last one answers, but too late
            with self.subTest(body):
                self.t += 100; self.m.patience, self.m.fresh = 5, 10
                self.says("nvidia-smi", SMI); self.read(); (Path(self.dir.name) / "ran").unlink(missing_ok=True)
                self.script("nvidia-smi", f"{SAID}{body}")
                self.m.patience, self.m.fresh = 0.05, 0.2
                self.assertEqual([g["load"] for g in self.soon()[1].values()], [55, None, 40])   # what it said a moment ago is still true
                proc = self.procs[-1]; self.assertIsNone(proc.returncode)
                self.done(); self.gone(proc); self.assertEqual(proc.returncode, -9)            # nobody had to look again
                self.m.patience, self.m.fresh = 5, 10
                for later in (11, 18):
                    self.t += later; self.m.forget()                                          # also when all pages were closed in between
                    self.assertEqual([g["load"] for g in self.read().values()], [None, None, 40])
                self.assertEqual(len(self.ran()), 1)

    def test_never_two_when_cards_fall_asleep_meanwhile(self):
        self.script("nvidia-smi", f"{SAID}sleep 60")
        cards = [self.card(n, bus, "0x10de", {"power/runtime_status": "active"}, "nvidia") for n, bus in enumerate(("0000:01:00.0", "0000:02:00.0", "0000:03:00.0"))]
        self.m.patience, self.m.fresh = 0.02, 2
        for card in cards:                    # each time another set of cards is awake, at last none
            self.read(); end = time.monotonic() + 1
            while not self.procs and time.monotonic() < end:
                time.sleep(0.01)
            self.assertEqual(len(self.procs), 1)
            (card / "power/runtime_status").write_text("suspended")
        self.assertIsNone(self.procs[0].returncode)
        self.assertEqual([g["asleep"] for g in self.read().values()], [True] * 3)
        self.done(); self.gone(*self.procs)   # nobody asks for it any more, and yet it ends in time
        self.assertEqual(len(self.ran()), 1)

    def test_a_slow_one_is_shown_all_the_time(self):   # many cards without a driver that stays loaded take seconds
        self.card(0, "0000:01:00.0", "0x10de", driver="nvidia"); self.clocked(); self.m.patience = 0.05
        go = Path(self.dir.name) / "go"
        self.script("nvidia-smi", f"while [ ! -e {go} ]; do sleep 0.01; done\necho '00000000:01:00.0, NVIDIA GeForce RTX 4090, 77, 1, 2, 3, 4'")
        said = [self.read()["0000:01:00.0"]["load"]]
        for n in range(6):                    # every second reading has a new answer
            if n % 2 == 0:
                go.touch(); self.done(); go.unlink()
            self.t += 2.6; said.append(self.read()["0000:01:00.0"]["load"])
        go.touch(); self.assertEqual(said, [None] + [77] * 6)

    def test_no_program(self):
        self.card(0, "0000:01:00.0", "0x10de", driver="nvidia")
        self.assertEqual(self.read()["0000:01:00.0"], machine.gpu("0000:01:00.0", "nvidia", "graphics 0000"))

    def test_sleeping_cards_are_not_woken(self):
        self.script("nvidia-smi", SAID)
        for n, (bus, how, driver) in enumerate((("0000:01:00.0", "suspended\n", "nvidia"), ("0000:02:00.0", "suspending\n", "nvidia"), ("0000:03:00.0", "suspended\n", None))):
            self.card(n, bus, "0x10de", {"power/runtime_status": how}, driver)   # the driver of the last one cannot be seen
        self.assertEqual([(g["asleep"], g["load"]) for g in self.read().values()], [(True, None)] * 3)
        self.assertEqual(self.ran(), [])
        shutil.rmtree(self.root / "sys"); self.card(0, "0000:03:00.0", "0x10de", {"power/runtime_status": "suspended"})
        self.assertEqual([g["asleep"] for g in self.read().values()], [True]); self.assertEqual(self.ran(), [])

    def test_without_the_display_module(self):
        self.script("nvidia-smi", SAID); self.pci("0000:01:00.0", "suspended")
        self.assertEqual([(g["id"], g["maker"], g["asleep"]) for g in self.read().values()], [("0000:01:00.0", "nvidia", True)])
        self.assertEqual(self.ran(), [])
        self.pci("0000:02:00.0"); self.script("nvidia-smi", f"{SAID}echo '00000000:02:00.0, NVIDIA T4, 7, 1, 2, 3, 4'")
        self.assertEqual([(g["load"], g["asleep"]) for g in self.read().values()], [(None, True), (7, False)])
        self.assertEqual(self.ran()[0].split()[-2:], ["-i", "0000:02:00.0"])

    def test_without_its_driver_the_program_is_left_alone(self):   # it would load the driver
        self.says("nvidia-smi", SMI); (self.root / "proc/driver/nvidia/version").unlink()
        self.assertEqual(self.read(), {})
        dxg = self.put("dev/dxg")              # a Linux inside Windows: the driver is outside
        self.assertEqual(len(self.read()), 2)
        dxg.unlink(); self.assertEqual(self.read(), {})

    def test_only_those_awake_are_asked(self):
        self.script("nvidia-smi", f"{SAID}cat <<'END'\n{SMI}\nEND")
        for n, bus in enumerate(("0000:01:00.0", "0000:02:00.0")):
            self.card(n, bus, "0x10de", {"power/runtime_status": "active"}, "nvidia", f"0x{n:04}")
        self.read(); self.put("sys/devices/0000:02:00.0/power/runtime_status", "suspended")
        self.script("nvidia-smi", f"{SAID}echo '00000000:01:00.0, NVIDIA GeForce RTX 4090, 77, 1, 2, 3, 4'")
        got = self.read()
        self.assertEqual([(g["name"], g["load"], g["asleep"]) for g in got.values()], [("GeForce RTX 4090", 77, False), ("T4", None, True)])
        first, second = self.ran()
        self.assertNotIn(" -i ", first)
        self.assertTrue(second.endswith(" -i 0000:01:00.0"), second)
        self.put("sys/devices/0000:02:00.0/power/runtime_status", "active")
        self.says("nvidia-smi", SMI)
        self.assertEqual([(g["load"], g["asleep"]) for g in self.read().values()], [(55, False), (None, False)])

    def test_a_stuck_one_does_not_outlive_the_game(self):
        self.script("nvidia-smi", 'echo $$ > "$0.new"; mv "$0.new" "$0.pid"; sleep 60')
        code = "import pathlib, sys, time, machine; m = machine.Machine(*sys.argv[1:3], 'Linux'); m.patience = 0; m.read()\nwhile not pathlib.Path(sys.argv[3]).exists(): time.sleep(.01)"
        pid = self.bin / "nvidia-smi.pid"
        subprocess.run([sys.executable, "-B", "-c", code, self.root, self.bin, pid], cwd=machine.__file__.rpartition("/")[0], check=True, timeout=20)
        self.gone(mock.Mock(pid=int(pid.read_text()), returncode=0))

    def test_one_that_ends_well_and_leaves_something_running_has_failed(self):
        self.m.fresh = 0.3; self.script("nvidia-smi", f"cat <<'END'\n{SMI}END\nsleep 60 &")
        self.assertEqual((self.m.run(*machine.NVIDIA_SMI), list(self.m.after)), (None, [machine.NVIDIA_SMI]))

    def test_there_are_never_two_of_a_stuck_one(self):
        self.script("nvidia-smi", f"{SAID}sleep 60"); self.clocked(); self.m.patience, self.m.fresh = 0.05, 0.1
        with mock.patch.object(os, "killpg", lambda *a: None), mock.patch.object(self.Popen, "kill", lambda proc: None):   # it waits inside a broken driver
            for _ in range(5):
                self.read(); time.sleep(0.05); self.t += 60
            self.assertEqual((len(self.procs), self.procs[0].returncode), (1, None))
        os.killpg(self.procs[0].pid, signal.SIGKILL)
        self.done(); self.gone(*self.procs)   # it is waited for as soon as it is gone, without another reading
        self.says("nvidia-smi", SMI); self.t += 60; self.m.patience, self.m.fresh = 5, 10
        self.assertEqual(len(self.read()), 2)

    def test_nouveau(self):
        self.clocked()
        self.card(0, "0000:01:00.0", "0x10de", {"hwmon/hwmon0/temp1_input": 47000}, "nouveau")
        def step(t, ns):
            self.t = t
            self.client(10, 3, f"drm-pdev:\t0000:01:00.0\ndrm-client-id:\t1\ndrm-engine-gfx:\t{ns} ns\ndrm-resident-vram:\t2 MiB\ndrm-resident-gtt:\t9 MiB\n")
            return self.read()["0000:01:00.0"]
        step(100, 0); g = step(102, 500_000_000)
        self.assertEqual((g["load"], g["used"], g["total"], g["part"], g["temp"]), (25, 2 * MiB, None, True, 47))
        self.assertIsNone(step(130, 900_000_000)["load"])   # after a long pause it tells nothing about now
        self.m.patience, real, go = 0.05, self.m.programs, threading.Event()   # its programs answer too late in every reading, the card too
        def late(*a, fn):
            go.wait(5); return fn(*a)
        with mock.patch.object(self.m, "programs", lambda *a: late(*a, fn=real)), mock.patch.object(self.m, "other", lambda *a, fn=self.m.other: late(*a, fn=fn)):
            said = []
            for n in range(6):
                said.append(step(150 + 2.6 * n, 1_300_000_000 * n)["load"]); go.set(); self.done(); go.clear()
        self.assertEqual(said, [None, None, 50, 50, 50, 50])


class Amd(Tree):
    def test_own_memory_and_apu(self):
        self.card(0, "0000:0c:00.0", "0x1002", APU, device="0x164e")
        self.card(1, "0000:03:00.0", "0x1002", AMD, device="0x744c", revision="0xc8")
        got = self.read()
        self.assertEqual(list(got), ["0000:03:00.0", "0000:0c:00.0"])
        self.assertEqual(got["0000:03:00.0"], machine.gpu("0000:03:00.0", "amd", "Radeon RX 7900 XTX", load=40, used=GiB, total=24 * GiB, temp=51, watts=123.5))
        self.assertEqual(got["0000:0c:00.0"], machine.gpu("0000:0c:00.0", "amd", "Raphael", load=7, used=3 * MiB, total=GiB + 512 * MiB, shared=True, temp=40))

    def test_a_card_without_the_newer_sensors(self):
        old = {k: v for k, v in AMD.items() if k != "mem_busy_percent" and "fan1" not in k}   # the Radeon Instinct MI25: no fan, and its driver has no such file
        self.card(0, "0000:03:00.0", "0x1002", {**old, "hwmon/hwmon3/temp2_input": 60000})
        g = self.read()["0000:03:00.0"]
        self.assertEqual((g["shared"], g["used"], g["total"], g["temp"], g["watts"]), (False, GiB, 24 * GiB, 51, 123.5))

    def test_a_card_of_several_chips_has_only_the_second_sensor(self):
        self.card(0, "0000:03:00.0", "0x1002", {**{k: v for k, v in AMD.items() if "temp1" not in k}, "hwmon/hwmon3/temp2_input": 60000})
        self.assertEqual(self.read()["0000:03:00.0"]["temp"], 60)

    def test_a_driver_that_hangs_holds_up_nobody(self):
        self.clocked(); self.m.patience = 0.1
        dev = self.card(0, "0000:03:00.0", "0x1002", AMD); self.card(1, "0000:04:00.0", "0x1002", AMD)
        busy, before = self.slow(dev, "gpu_busy_percent"), threading.active_count()
        for t in (0, 2, 4, 60):
            self.t = 100 + t
            r, got = self.beside("0000:03:00.0")
            self.assertEqual((r["ram"]["used"], got["0000:04:00.0"]["load"]), (600 * 1024, 40))
            self.assertEqual(got["0000:03:00.0"], machine.gpu("0000:03:00.0", "amd", "graphics 0000"))
        self.assertEqual(threading.active_count(), before + 1)                       # and nobody else runs into the same trouble
        busy.rename(dev / "old"); self.put("sys/devices/0000:03:00.0/gpu_busy_percent", 55)
        (dev / "old").write_text("99"); self.done()                                  # it comes back, with an answer a minute old
        self.assertEqual(self.soon()[1]["0000:03:00.0"]["load"], 55)

    def test_an_old_answer_that_comes_during_the_wait_for_others(self):
        self.clocked(); self.m.patience = 0.05; go = threading.Event()
        self.m.answers({"a": (go.wait, 5)}); self.t += 60; self.m.patience = 5
        def b():
            go.set(); self.m.jobs["a"].join(2); return "new"
        self.assertEqual(self.m.answers({"a": (go.wait, 5), "b": (b,)}), {"b": "new"})
        self.assertEqual(self.m.answers({"a": (lambda: "now",)}), {"a": "now"})

    def test_the_wait_for_others_counts_too(self):
        self.clocked(); hang = threading.Event(); self.m.answers({"a": (lambda: "then",)})
        def b():
            self.t += 0.5; return "new"
        self.t += 9.9; self.m.patience = 0.2
        self.assertEqual(self.m.answers({"a": (hang.wait, 5), "b": (b,)}), {"b": "new"}); hang.set()

    def test_a_late_answer_is_shown(self):
        self.clocked(); self.m.patience = 0.1
        dev = self.card(0, "0000:03:00.0", "0x1002", AMD); busy = self.slow(dev, "gpu_busy_percent")
        self.assertIsNone(self.soon()[1]["0000:03:00.0"]["load"])
        busy.write_text("77"); self.done()
        for later, load in ((2, 77), (7, 77), (2, None)):    # it is asked again at once, and until then the last answer counts for ten seconds
            self.t += later
            self.assertEqual(self.soon()[1]["0000:03:00.0"]["load"], load)
        busy.write_text("78")

    def test_a_card_that_falls_asleep_meanwhile_is_not_asked_on(self):
        self.clocked(); self.m.patience = 0.1
        dev = self.card(0, "0000:03:00.0", "0x1002", {**AMD, "power/runtime_status": "active"}); busy, asked, real = self.slow(dev, "gpu_busy_percent"), [], machine.num
        with mock.patch.object(machine, "num", lambda path: asked.append(path.name) or real(path)):
            self.soon(); (dev / "power/runtime_status").write_text("suspended"); n = len(asked)
            self.assertTrue(self.soon()[1]["0000:03:00.0"]["asleep"])
            busy.write_text("77"); self.done()
        self.assertEqual((asked[n - 1:], self.soon()[1]["0000:03:00.0"]["load"]), (["gpu_busy_percent"], None))

    def test_another_card_in_the_same_place(self):
        self.clocked(); self.m.patience = 0.1
        busy = self.slow(self.card(0, "0000:03:00.0", "0x1002", AMD, "amdgpu", "0x744c"), "gpu_busy_percent"); self.soon()
        (self.root / "sys").rename(self.root / "old")
        late = self.slow(self.card(0, "0000:03:00.0", "0x8086", {"hwmon/hwmon0/temp1_input": 33000, "power/runtime_suspended_time": 0}, "i915", "0x56a0"), "power/runtime_suspended_time")
        self.soon(); Path(str(busy).replace("/sys/", "/old/")).write_text("77")
        while len(self.m.jobs) > 1:            # the answer of the one that is gone comes back while the new one has not answered yet
            self.t += 0.1; self.assertEqual(self.soon()[1]["0000:03:00.0"], machine.gpu("0000:03:00.0", "intel", "Arc A770"))
        self.assertEqual(self.soon()[1]["0000:03:00.0"], machine.gpu("0000:03:00.0", "intel", "Arc A770"))
        late.write_text("0"); self.done(); self.assertEqual(self.soon()[1]["0000:03:00.0"]["temp"], 33)
        late.write_text("0")

    def test_no_name_files(self):
        shutil.rmtree(self.root / "usr")
        self.card(0, "0000:03:00.0", "0x1002", {}, device="0x744c")
        self.assertEqual(self.read()["0000:03:00.0"]["name"], "graphics 744c")

    def test_a_file_that_disappears_or_refuses(self):
        dev = self.card(0, "0000:03:00.0", "0x1002", AMD)
        (dev / "gpu_busy_percent").unlink(); (dev / "gpu_busy_percent").symlink_to("gone")
        (dev / "mem_info_vram_used").unlink(); (dev / "mem_info_vram_used").mkdir()
        g = self.read()["0000:03:00.0"]
        self.assertEqual((g["load"], g["used"], g["total"], g["temp"]), (None, None, 24 * GiB, 51))

    def test_a_sleeping_card_is_left_alone(self):
        self.card(0, "0000:03:00.0", "0x1002", {**AMD, "power/runtime_status": "suspended"})
        self.card(1, "0000:00:02.0", "0x8086", driver="i915")      # this one is awake, and what it does has to be asked of the programs
        self.client(10, 3, "drm-pdev:\t0000:03:00.0\n"); self.client(10, 4, "drm-pdev:\t0000:00:02.0\ndrm-resident-local0:\t5 KiB\n", "renderD129")
        seen, looking = [], [True]
        sys.addaudithook(lambda event, args: event == "open" and looking and seen.append(str(args[0])))   # Python tells every opening of a file; a hook stays for ever
        got = self.read()
        looking.clear()
        g = got["0000:03:00.0"]
        self.assertEqual((g["asleep"], g["load"], g["used"], g["total"], g["temp"], g["watts"]), (True, None, None, None, None, None))
        self.assertEqual(got["0000:00:02.0"]["used"], 5 * 1024)
        mine = {os.path.relpath(p, self.root) for p in seen if "card0" in p or "0000:03" in p or "renderD128" in p or "fdinfo" in p}
        self.assertEqual({os.path.basename(p) for p in mine if p.startswith("sys")}, {"vendor", "device", "revision", "runtime_status"})
        self.assertEqual({p for p in mine if not p.startswith("sys")}, {"proc/10/fdinfo/4"})


def ioctl(regions, seen=None):
    """A driver that answers the two questions byte by byte; regions are (class, total, used)."""
    def fake(fd, request, arg):
        if request == 0xC0286440:
            _, query, size, data = struct.unpack_from("=QIIQ", arg)
            assert query == 1 and len(arg) == 40
            body = struct.pack("=II", len(regions), 0) + b"".join(struct.pack("=HHIQQQQ48x", c, 0, 4096, total, used, 0, 0) for c, total, used in regions)
            if not size:
                struct.pack_into("=I", arg, 12, len(body))
        else:
            assert request == 0xC0106479 and len(arg) == 16
            count, _, item = struct.unpack("=IIQ", arg)
            query, size, _, data = struct.unpack("=QiIQ", ctypes.string_at(item, 24))
            assert count == 1 and query == 4
            body = struct.pack("=I12x", len(regions)) + b"".join(struct.pack("=HHIQQ64x", c, 0, 0, total, total - used) for c, total, used in regions)
            if not size:
                ctypes.memmove(item + 8, struct.pack("=i", len(body)), 4)
        if size:
            assert size == len(body)
            ctypes.memmove(data, body, size)
        return 0
    return mock.patch.object(machine.fcntl, "ioctl", fake)


class Intel(Tree):
    def xe(self, n=0, bus="0000:03:00.0"):
        return self.card(n, bus, "0x8086", {"tile0/gt0/gtidle/idle_residency_ms": 1000, "tile0/gt1/gtidle/idle_residency_ms": 1000, "power/runtime_suspended_time": 0,
                         "hwmon/hwmon0/temp2_input": 45000, "hwmon/hwmon0/energy1_input": 0}, "xe", "0xe20b")

    def test_xe_with_the_privilege(self):
        dev = self.xe(); self.clocked()
        with ioctl([(0, 32 * GiB, GiB), (1, 12 * GiB, 3 * GiB)]):
            self.assertEqual(self.read()["0000:03:00.0"]["load"], None)
            self.t += 2
            self.put(f"{dev}/tile0/gt0/gtidle/idle_residency_ms", 1500); self.put(f"{dev}/tile0/gt1/gtidle/idle_residency_ms", 2900)
            self.put(f"{dev}/hwmon/hwmon0/energy1_input", 90_000_000)
            g = self.read()["0000:03:00.0"]
        self.assertEqual(g, machine.gpu("0000:03:00.0", "intel", "Arc B580", load=75, used=3 * GiB, total=12 * GiB, temp=45, watts=45.0))

    def test_a_sleep_is_not_work(self):
        dev = self.xe(); self.clocked(); asked = f"{dev}/power/runtime_status"
        def step(t, how, idle, slept, energy):
            self.t = t
            self.put(asked, how); self.put(f"{dev}/power/runtime_suspended_time", slept)
            for gt in (0, 1):
                self.put(f"{dev}/tile0/gt{gt}/gtidle/idle_residency_ms", idle)
            self.put(f"{dev}/hwmon/hwmon0/energy1_input", energy)
            g = self.read()["0000:03:00.0"]
            return g["load"], g["watts"]
        self.assertEqual(step(100, "active", 1000, 0, 0), (None, None))
        self.assertEqual(step(102, "suspended", 1000, 100, 0), (None, None))
        self.assertEqual(step(108, "active", 1900, 7000, 80_000_000), (1, 10.0))        # of 8 s it slept 7 and had nothing to do for 0.9
        self.assertEqual(step(110, "active", 2900, 7000, 100_000_000), (50, 10.0))
        self.assertEqual(step(130, "active", 3000, 7000, 900_000_000), (None, None))    # after a long pause it tells nothing about now
        self.assertEqual(step(132, "active", 4500, 7000, 920_000_000), (25, 10.0))
        for n in (0, 1):                                                                # how long it slept is not known: then its load is not either
            self.assertEqual(step(134 + 2 * n, "active", 4600 + 1000 * n, "?", 940_000_000 + 20_000_000 * n), (None, 10.0))

    def test_xe_without_it(self):
        self.xe()
        for pid in (10, 11):   # one client, seen twice
            self.client(pid, 3, "drm-pdev:\t0000:03:00.0\ndrm-client-id:\t42\ndrm-resident-vram0:\t1024 KiB\ndrm-memory-vram0:\t7 MiB\ndrm-resident-system0:\t12 MiB\n")
        with ioctl([(0, 32 * GiB, 0), (1, 12 * GiB, 0)]):
            g = self.read()["0000:03:00.0"]
        self.assertEqual((g["used"], g["total"], g["part"], g["shared"]), (MiB, 12 * GiB, True, False))

    def test_i915_with_and_without_it_and_inside_a_processor(self):
        dev = self.card(0, "0000:03:00.0", "0x8086", {"hwmon/hwmon0/temp1_input": 50000, "power/runtime_suspended_time": 0}, "i915", "0x56a0")
        rc6 = self.put("sys/class/drm/card0/gt/gt0/rc6_residency_ms", 0)
        self.clocked(); self.client(10, 3, "drm-pdev:\t0000:03:00.0\ndrm-client-id:\t1\ndrm-resident-system0:\t2 MiB\ndrm-resident-stolen-system0:\t0\ndrm-resident-local0:\t9 MiB\n")
        with ioctl([(1, 16 * GiB, 4 * GiB)]):
            g = self.read()["0000:03:00.0"]
            self.assertEqual((g["name"], g["used"], g["total"], g["part"], g["temp"]), ("Arc A770", 4 * GiB, 16 * GiB, False, 50))
        self.t += 2; rc6.write_text("500")
        with ioctl([(1, 16 * GiB, 0)]):
            g = self.read()["0000:03:00.0"]
            self.assertEqual((g["load"], g["used"], g["part"]), (75, 9 * MiB, True))
        self.t += 2; rc6.write_text("100")   # went back: no reading
        with ioctl([(0, 32 * GiB, 0)]):
            g = self.read()["0000:03:00.0"]
        self.assertEqual((g["load"], g["used"], g["total"], g["shared"], g["part"]), (None, 11 * MiB, 1000 * 1024, True, True))
        (self.root / "dev/dri/renderD128").unlink()
        g = self.read()["0000:03:00.0"]
        self.assertEqual((g["total"], g["shared"]), (None, False))

    def test_rest_that_older_chips_count_apart(self):
        for n, (files, load) in enumerate((({"rc6": 100, "rc6p": 1700, "rc6pp": 100}, 5), ({"rc6": 1900, "media_rc6": 1000}, 50))):   # Ivy Bridge, and a small chip with a part for films
            for place in ("power", "gt/gt0"):
                bus = f"0000:{n}{place == 'power':d}:02.0"; card = 2 * n + (place == "power")
                self.card(card, bus, "0x8086", {"power/runtime_suspended_time": 0}, "i915"); self.clocked()
                for grown in (0, 1):
                    for name, ms in files.items():
                        self.put(f"sys/class/drm/card{card}/{place}/{name}_residency_ms", 7000 + ms * grown)
                    g = self.read()[bus]; self.t += 2
                self.assertEqual((place, g["load"]), (place, load))

    def test_watts_of_the_card_or_only_of_its_chip(self):
        for n, (first, watts) in enumerate((({}, 20.0), ({"hwmon/hwmon0/energy1_input": 0}, 45.0))):
            bus = f"0000:0{n + 3}:00.0"
            dev = self.card(n, bus, "0x8086", {"hwmon/hwmon0/energy2_input": 0, **first}, "xe", "0x56a0"); self.clocked(); self.read()
            self.t += 2; self.put(f"{dev}/hwmon/hwmon0/energy2_input", 40_000_000)
            if first:
                self.put(f"{dev}/hwmon/hwmon0/energy1_input", 90_000_000)
            self.assertEqual(self.read()[bus]["watts"], watts)

    def test_another_driver_is_not_asked_what_only_i915_understands(self):
        self.card(0, "0000:00:02.0", "0x8086", driver="gma500_gfx")
        with mock.patch.object(machine.fcntl, "ioctl") as asked:
            g = self.read()["0000:00:02.0"]
        self.assertEqual((asked.call_count, g["maker"], g["load"], g["used"]), (0, "intel", None, None))


class Others(Tree):
    def test_who_has_fallen_asleep_since_the_look_is_not_asked(self):
        (self.root / "proc/driver/nvidia/version").unlink()
        status = {"power/runtime_status": "active", "power/runtime_suspended_time": 5}
        self.card(0, "0000:01:00.0", "0x1002", {**AMD, **status}, "amdgpu")
        self.card(1, "0000:02:00.0", "0x8086", {"hwmon/hwmon0/temp1_input": 50000, "hwmon/hwmon0/energy1_input": 5, **status}, "i915")
        self.card(2, "0000:03:00.0", "0x8086", {"tile0/gt0/gtidle/idle_residency_ms": 5, "hwmon/hwmon0/temp2_input": 50000, **status}, "xe")
        self.card(3, "0000:04:00.0", "0x10de", {"hwmon/hwmon0/temp1_input": 47000, **status}, "nouveau")
        self.put("sys/class/drm/card1/gt/gt0/rc6_residency_ms", 5)
        for n in range(4):
            self.client(10, n, f"drm-pdev:\t0000:0{n + 1}:00.0\ndrm-client-id:\t{n}\ndrm-resident-vram0:\t5 KiB\n", f"renderD{128 + n}")
        asked, real, low = [], machine.text, os.open
        def spy(path):
            asked.append(os.path.relpath(path, self.root)); return real(path)
        def opened(path, *a, **k):
            asked.append(os.path.relpath(path, self.root)); return low(path, *a, **k)
        def ask():
            asked.clear()
            with mock.patch.object(machine, "text", spy), mock.patch.object(os, "open", opened), ioctl([(1, 16 * GiB, GiB)]):
                return [fn(*a) for fn, *a in questions.values()], {p for p in asked if not p.startswith("proc") and "/power/runtime_" not in p}
        questions = self.m.questions(self.m.cards(), None)
        self.assertEqual(len(questions), 5)
        got, files = ask()
        self.assertEqual(len(files), 13, files)
        self.assertEqual([p for p in asked if "fdinfo" in p], [f"proc/10/fdinfo/{n}" for n in range(4)])
        for f in self.root.glob("sys/devices/*/power/runtime_status"):
            f.write_text("suspended")
        got, files = ask()
        self.assertEqual(files, set()); self.assertEqual([p for p in asked if "fdinfo" in p], [])
        self.assertEqual({v for answer in got if type(answer) is tuple for k, v in answer[0].items() if k in ("load", "used", "total", "temp", "watts")}, {None})

    def test_the_fdinfo_sums(self):
        self.clocked()
        self.card(0, "0000:05:00.0", "0x1af4", driver="virtio-pci")
        self.card(1, "1002000000.v3d", None, driver="v3d"); self.card(2, "axi:gpu", None, driver="vc4-drm")   # a Raspberry Pi has one device to draw and another for the screens
        def step(t, a, b, cycles, total):
            self.t = t
            for pid, fd, cid, ns in ((10, 3, 1, a), (10, 4, 1, a), (11, 3, 2, b)):
                self.client(pid, fd, f"drm-driver:\tv3d\ndrm-client-id:\t{cid}\ndrm-engine-render:\t{ns} ns\ndrm-engine-capacity-render:\t2\n"
                                     f"drm-cycles-rcs:\t{cycles}\ndrm-total-cycles-rcs:\t{total}\ndrm-memory-memory:\t3 KiB\n", "renderD129")
            self.client(11, 4, "drm-driver:\tvc4\ndrm-client-id:\t7\n", "card2")
            got = self.read()
            self.assertEqual(list(got), ["1002000000.v3d"])   # the other two can tell nothing
            return got["1002000000.v3d"]
        g = step(100, 0, 5_000_000_000, 0, 1000)
        self.assertEqual((g["load"], g["used"], g["total"], g["shared"], g["part"]), (None, 6 * 1024, 1000 * 1024, True, True))
        self.assertEqual(step(102, 1_000_000_000, 6_000_000_000, 100, 2000)["load"], 50)   # (1 s + 1 s) / 2 s / 2 engines
        self.assertEqual(step(104, 1_000_000_000, 1, 1100, 3000)["load"], 100)              # the cycles: 2 clients x 1000 / 1000 / 1 (capacity of render only)
        self.assertEqual(step(106, 2_000_000_000, 0, 1100, 4000)["load"], 25)               # the one that went back adds nothing
        shutil.rmtree(self.root / "proc/10"); shutil.rmtree(self.root / "proc/11")
        self.assertEqual(self.read(), {})

    def test_a_slow_look_through_the_programs(self):
        self.clocked(); self.card(0, "1002000000.v3d", None, driver="v3d"); self.client(10, 3, ""); real = machine.text
        def text(path):
            if "fdinfo" not in str(path):
                return real(path)
            self.t += wait; return f"drm-driver:\tv3d\ndrm-client-id:\t1\ndrm-engine-render:\t{self.t * 1e9:.0f} ns"   # it is always busy
        with mock.patch.object(machine, "text", text):
            for wait, load in ((1.5, None), (0, 100), (1.5, 100)):
                self.assertEqual(self.read().get("1002000000.v3d", {}).get("load"), load); self.t += 2

    def test_a_buffer_that_several_programs_share_counts_once(self):
        self.card(0, "0000:00:02.0", "0x8086", driver="i915")
        for pid, resident, shared in ((10, 600, 512), (11, 512, 512), (12, 40, 300)):   # MiB; of the last one's shared buffers not all are there
            self.client(pid, 3, f"drm-driver:\ti915\ndrm-client-id:\t{pid}\ndrm-total-system0:\t900 MiB\ndrm-shared-system0:\t{shared} MiB\ndrm-resident-system0:\t{resident} MiB\ndrm-resident-local0:\t0\n")
        with ioctl([(0, 32 * GiB, 0)]):
            self.assertEqual(self.read()["0000:00:02.0"]["used"], 600 * MiB)

    def test_programs_of_a_card_that_was_swapped(self):
        self.clocked(); go = threading.Event(); id = "0000:03:00.0"
        self.card(0, id, "0x1002", driver="radeon"); self.client(10, 3, "drm-driver:\tradeon\ndrm-client-id:\t1\ndrm-resident-vram:\t8 GiB\n")
        self.assertEqual(self.read()[id]["used"], 8 * GiB)
        (self.root / "sys").rename(self.root / "old"); self.card(0, id, "0x8086", driver="i915", device="0x56a0"); self.t += 2; self.m.patience = 0.1
        with mock.patch.object(self.m, "programs", lambda *_: go.wait(5)):
            g = self.beside("programs")[1][id]; go.set(); self.done()
        self.assertEqual((g["name"], g["used"], g["part"]), ("Arc A770", None, True))

    def test_an_idle_chip_of_a_small_board_is_asleep_and_not_gone(self):
        self.card(0, "fb000000.gpu", None, {"power/runtime_status": "suspended"}, "panthor")
        self.assertEqual(self.read(), {"fb000000.gpu": machine.gpu("fb000000.gpu", "other", "Graphics", asleep=True)})

    def test_an_engine_told_in_two_ways_counts_once(self):
        self.clocked(); self.card(0, "0000:05:00.0", "0x10de", driver="nouveau")
        for t, ns, cycles in ((100, 0, 0), (102, 800_000_000, 400)):
            self.t = t
            self.client(10, 3, f"drm-pdev:\t0000:05:00.0\ndrm-client-id:\t1\ndrm-engine-gfx:\t{ns} ns\ndrm-cycles-gfx:\t{cycles}\ndrm-total-cycles-gfx:\t{cycles * 10}\n")
            g = self.read()["0000:05:00.0"]
        self.assertEqual(g["load"], 40)

    def test_a_mixed_computer(self):
        self.says("nvidia-smi", SMI.split("\n")[0] + "\n00000000:09:00.0, NVIDIA A2, 1, 2, 3, 4, 5")
        self.card(0, "0000:01:00.0", "0x10de", driver="nvidia"); self.card(1, "0000:02:00.0", "0x1002", AMD)
        self.card(2, "0000:00:02.0", "0x8086", driver="i915")
        self.link("sys/class/drm/card0-DP-1/device", self.root / "sys/class/drm/card0")
        got = self.m.read()["gpus"]
        self.assertEqual([(g["id"], g["maker"]) for g in got], [("0000:00:02.0", "intel"), ("0000:01:00.0", "nvidia"), ("0000:02:00.0", "amd"), ("0000:09:00.0", "nvidia")])

    def test_eight_cards(self):
        for n in range(8):
            self.card(n, f"0000:{8 - n:02}:00.0", "0x1002", AMD)
        self.assertEqual(list(self.read()), [f"0000:{n:02}:00.0" for n in range(1, 9)])


class Mac(Tree):
    def setUp(self):
        super().setUp()
        self.m = machine.Machine(str(self.root), str(self.bin), "Darwin")
        self.m.patience, self.m.glance = 5, 0
        self.script("sysctl", 'case $2 in machdep.cpu.brand_string) echo Apple M5 Max;; hw.memsize) echo 137438953472;; *) echo "total = 5120.00M  used = 3956.12M  free = 1163.88M";; esac')
        self.says("vm_stat", 'Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages wired down: 10.\nAnonymous pages: 100.\nPages purgeable: 5.\nPages occupied by compressor: 20.')

    def ioreg(self, *cards, slots=()):
        """Each card and each slot as the system tells of it. The names of the cards in the slots are bytes with a zero at the end."""
        for name, what in (("cards", list(cards)), ("slots", [{"model": model, "IORegistryEntryChildren": [{"IORegistryEntryID": n} for n in ids]} for model, *ids in slots])):
            (self.root / name).write_bytes(plistlib.dumps(what))
        self.script("ioreg", f"{SAID}for last; do :; done\n[ $last = IOPCIDevice ] && cat {self.root}/slots || cat {self.root}/cards")

    def gpus(self):
        return self.m.read()["gpus"]

    def test_apple(self):
        self.ioreg({"model": "Apple M5 Max", "IOClass": "AGXAcceleratorG17X", "gpu-core-count": 40, "AGCInfo": {"fLastSubmissionPID": 1}, "IORegistryEntryID": 1,
                    "PerformanceStatistics": {"Device Utilization %": 33, "In use system memory": GiB, "Alloc system memory": 9 * GiB}})
        ticks = iter([[2 ** 32 - 10, 0, 0, 0], [20, 10, 0, 60]])
        self.m.ticks = lambda: next(ticks)
        r = self.m.read()
        self.assertEqual((r["cpu"]["name"], r["cpu"]["load"], r["cpu"]["temp"]), ("Apple M5 Max", 40, None))
        self.assertEqual(r["ram"], {"used": 125 * 16384, "total": 128 * GiB})
        self.assertEqual(r["swap"], {"used": round(3956.12 * MiB), "total": 5120 * MiB})
        self.assertEqual(r["gpus"], [machine.gpu("gpu0", "apple", "Apple M5 Max", load=33, used=GiB, total=128 * GiB, shared=True)])
        self.assertEqual(len(self.ran()), 1)   # its name is known, so nobody is asked for it

    def test_macs_with_a_processor_from_intel(self):
        self.ioreg({"IOClass": "AMDRadeonX6000_AMDNavi14GraphicsAccelerator", "IORegistryEntryID": 11, "PerformanceStatistics": {"Device Utilization %": 12, "GPU Activity(%)": 9,
                        "inUseVidMemoryBytes": 1188827136, "vramFreeBytes": 57253888, "inUseSysMemoryBytes": MiB, "gartUsedBytes": 5 * MiB, "Temperature(C)": 61, "Total Power(W)": 23}},
                   {"IOClass": "IntelAccelerator", "IORegistryEntryID": 12, "PerformanceStatistics": {"Device Utilization %": 3, "gartUsedBytes": 256995328, "inUseSysMemoryBytes": 18446744073613955072, "inUseVidMemoryBytes": 0}},
                   {"IOClass": "nvAccelerator", "IORegistryEntryID": 13, "PerformanceStatistics": {"GPU Core Utilization": 60000000, "gartUsedBytes": 59518976, "vramUsedBytes": 1724907520, "vramFreeBytes": 422248448}},
                   {"IOClass": "AMDTahitiGraphicsAccelerator", "IORegistryEntryID": 14, "PerformanceStatistics": {"Device Utilization %": 0, "inUseVidMemoryBytes": 0, "vramFreeBytes": 0, "Temperature(C)": 0, "Total Power(W)": 0}},
                   {"IOClass": "Gen6Accelerator", "IORegistryEntryID": 15, "PerformanceStatistics": {"gartUsedBytes": 560914432, "vramFreeBytes": 470085632, "vramUsedBytes": 66785280}},
                   {"IOClass": "NVKernel", "IORegistryEntryID": 16, "PerformanceStatistics": {"GPU Core Utilization": 0, "vramUsedBytes": 0}},
                   {"IOClass": "com_kairos_driver_DuetDisplayAccelerator", "IORegistryEntryID": 17},   # a screen that is only pretended
                   slots=((b"AMD Radeon Pro 5500M\0", 11), (b"Intel UHD Graphics 630\0", 12), (b"NVIDIA GeForce GT 750M\0", 13), (b"AMD FirePro D700\0", 14, 18), (b"Thunderbolt 3\0", 99)))
        ram, names = 128 * GiB, ["AMD Radeon Pro 5500M", "Intel UHD Graphics 630", "NVIDIA GeForce GT 750M", "AMD FirePro D700", "Intel graphics", "NVIDIA graphics"]
        self.assertEqual(self.gpus(), [
            machine.gpu("gpu0", "amd", names[0], load=12, used=1188827136, temp=61, watts=23.0),   # used and free together would be 1.2 GB, and it has 8
            machine.gpu("gpu1", "intel", names[1], load=3, used=256995328, total=ram, shared=True),
            machine.gpu("gpu2", "nvidia", names[2], load=6, used=1724907520, total=2 * GiB - 327680),
            machine.gpu("gpu3", "amd", names[3], load=0, used=0),                                  # a zero that means "not told" is not shown as cold
            machine.gpu("gpu4", "intel", names[4], used=560914432, total=ram, shared=True),
            machine.gpu("gpu5", "nvidia", names[5], load=0, used=0)])
        for body in ("exit 1", "echo '<what?'"):
            self.script("ioreg", body); self.m.after.clear()
            self.assertEqual(self.gpus(), [machine.gpu(f"gpu{n}", maker, names[n], shared=maker == "intel") for n, maker in enumerate(("amd", "intel", "nvidia", "amd", "intel", "nvidia"))])

    def test_the_slots_are_asked_only_for_a_card_without_a_name(self):
        def asked():
            return [line.split()[-1] for line in self.ran()].count("IOPCIDevice")
        self.clocked(); intel, radeon = {"IOClass": "IntelAccelerator", "IORegistryEntryID": 12}, {"IOClass": "AMDTongaGraphicsAccelerator", "IORegistryEntryID": 11}
        self.ioreg(intel, slots=((b"Intel UHD Graphics 630\0", 12),))
        whole = (self.bin / "ioreg").read_text()
        self.script("ioreg", whole.replace(f"cat {self.root}/slots", "exit 9"))
        for later, times in ((0, 1), (29, 1), (2, 2)):                # it fails: then the driver says who made it, and half a minute later it is asked again
            self.t += later; self.assertEqual([g["name"] for g in self.gpus()], ["Intel graphics"]); self.assertEqual(asked(), times)
        self.script("ioreg", whole.split("\n", 2)[2]); self.t += 31
        for _ in range(3):
            self.assertEqual([g["name"] for g in self.gpus()], ["Intel UHD Graphics 630"]); self.assertEqual(asked(), 3)
        self.ioreg(radeon, intel, {"IORegistryEntryID": 13, "IOClass": "NVKernel"}, slots=((b"Intel UHD Graphics 630\0", 12), (b"AMD Radeon R9 M395X\0", 11)))   # one is plugged in
        for _ in range(3):
            self.assertEqual([g["name"] for g in self.gpus()], ["AMD Radeon R9 M395X", "Intel UHD Graphics 630", "NVIDIA graphics"]); self.assertEqual(asked(), 4)

    def test_the_second_card_of_a_macbook_is_switched_off(self):
        card = {"model": "AMD Radeon Pro 5500M", "PerformanceStatistics": {"Device Utilization %": 4, "inUseVidMemoryBytes": 2 ** 64 - 4096}}   # some counters slip below zero
        self.ioreg({**card, "AGCInfo": {"poweredOffByAGC": True}}, {**card, "AGCInfo": {"poweredOffByAGC": False}})
        self.assertEqual(self.gpus(), [machine.gpu("gpu0", "amd", "AMD Radeon Pro 5500M", asleep=True), machine.gpu("gpu1", "amd", "AMD Radeon Pro 5500M", load=4)])

    def test_the_system_is_asked_only_once_who_it_is(self):   # it counts how often
        class Lib:
            hosts, now = 0, [0, 0, 0, 0]
            def mach_host_self(self):
                self.hosts += 1; return 515
            def host_statistics(self, host, what, out, count):
                self.now = [a + b for a, b in zip(self.now, (20, 10, 60, 10))]; out[:] = self.now
                return (host, what) != (515, 3)
        lib = Lib()
        with mock.patch.object(ctypes, "CDLL", lambda name: lib):
            self.assertEqual([self.m.read()["cpu"]["load"] for _ in range(3)], [40, 40, 40])
        self.assertEqual(lib.hosts, 1)

    def test_the_language_of_the_user_changes_no_number(self):
        self.script("sysctl", '[ "$LC_ALL" = C ] && echo "total = 5120.00M  used = 1024.00M  free = 4096.00M" || echo "total = 5120,00M  used = 1024,00M  free = 4096,00M"')
        with mock.patch.dict(os.environ, {"LC_ALL": "de_DE.UTF-8"}):
            self.assertEqual(self.m.read()["swap"], {"used": GiB, "total": 5 * GiB})

    def test_nonsense(self):
        for name in ("sysctl", "vm_stat", "ioreg"):
            self.says(name, "<what?")
        self.script("sysctl", "echo '<what?'; exit 1")
        r = self.m.read()
        self.assertEqual((r["ram"], r["swap"], r["gpus"], r["cpu"]["name"]), (None, None, [], "CPU"))


class Shown(Tree):
    def test_at_once_one_thread_and_an_end(self):
        self.script("nvidia-smi", "sleep 60")
        self.m.every, self.m.fresh, self.m.patience = 0.02, 1.5, 0.2
        readers = lambda: [t for t in threading.enumerate() if not isinstance(t, machine.Job)]   # without those that ask one question
        before, start = len(readers()), time.monotonic()
        self.assertIsNone(self.m.shown())
        thread = self.m.thread
        for _ in range(50):
            self.m.shown()
        self.assertLess(time.monotonic() - start, 1)      # if it waited for the readings it would be ten seconds
        self.assertEqual((len(readers()), self.m.thread), (before + 1, thread))
        while not self.m.shown() and time.monotonic() - start < 1:
            time.sleep(0.02)
        self.assertIsNotNone(self.m.shown()["cpu"])
        self.assertIsNone(self.procs[0].returncode)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.done(); self.gone(*self.procs)    # with the last page the reading ends, and the command has its time and no more
        self.assertIsNone(self.m.shown())
        self.assertIsNot(self.m.thread, thread)
        self.m.thread.join(5)

    def test_an_old_reading_is_none(self):
        self.clocked(); self.m.every = 0.01
        first, go = self.m.read(), threading.Event()
        answers = iter([first])
        def read():
            for one in answers:
                return one
            go.wait(5)                     # a driver that hangs
        self.m.read = read
        self.m.shown(); thread, end = self.m.thread, time.monotonic() + 5
        while not self.m.last and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(self.m.shown(), first)
        self.t += 11
        self.assertIsNone(self.m.shown())
        self.assertIs(self.m.thread, thread)   # and no second thread runs into the same trouble
        self.t += 11; go.set(); thread.join(5)
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
