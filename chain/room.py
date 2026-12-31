"""The closed room: delivered programs run in here and nowhere else. No network, no other files, no keys.
At GitHub it is a container without network from a fixed image, on a Mac the system's sandbox. Which one it is doesn't matter to the
checker, because the room has to prove itself before every check (see prove)."""
import json, os, resource, secrets, shutil, socket, subprocess, sys, time
from pathlib import Path
from .base import Refused

HERE = Path(__file__).resolve().parent
SECONDS, MEMORY, OUTPUT = 10, 400 * 2**20, 2**20


class Room:
    def __init__(self, folder, image=""):
        self.folder = Path(folder).resolve(); self.folder.mkdir(parents=True, exist_ok=True); self.image, self.linux = image, sys.platform == "linux"
        self.home = self.folder / "home"; self.home.mkdir(exist_ok=True)      # empty: the program that starts the container must not find settings in the delivered files
        if not self.linux:
            prefix = Path(sys.base_prefix).resolve(); self.python, self.library = prefix / "Resources/Python.app/Contents/MacOS/Python", Path("/opt/homebrew")

    def lay_out(self, files):
        """A new folder with exactly these files, only for reading."""
        f = self.folder / secrets.token_hex(8); f.mkdir()
        for n, (_, c) in files.items():
            p = f / n
            if f not in p.resolve().parents: raise Refused("a file outside the room")
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(c); p.chmod(0o444)
        return f

    def command(self, f, args, name):
        if not self.linux: return ["/usr/bin/sandbox-exec", "-f", str(HERE / "room.sb"), "-D", f"ROOM={f}", "-D", f"PY={self.python}", "-D", f"LIB={self.library}", str(self.python), *args]
        return ["/usr/bin/docker", "run", "--rm", "--interactive", "--name", name, "--pull", "never", "--network", "none", "--ipc", "none", "--read-only", "--user", "65534:65534", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--pids-limit", "32", "--memory", str(MEMORY), "--memory-swap", str(MEMORY), "--ulimit", "core=0", "--log-driver", "none", "--hostname", "room",
                "--mount", f"type=bind,source={f},target=/room,readonly", "--workdir", "/room", "--env", "LC_ALL=C.UTF-8", "--entrypoint", "/usr/local/bin/python3", self.image, *args]

    def run(self, f, args, stdin=b"", seconds=SECONDS):
        """Gives (exit code or reason, output). The output is only text; what it says about itself is never believed.
        In args, {room} stands for the folder as the program sees it."""
        args = [a.replace("{room}", "/room" if self.linux else str(f)) for a in args]; out, name = self.folder / f"{f.name}.out", f"room-{f.name}"; seconds += 5 if self.linux else 0
        def limits():
            resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds)); resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT, OUTPUT)); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        with open(out, "wb") as o:
            job = subprocess.Popen(self.command(f, args, name), cwd=f, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(self.home if self.linux else f)}, stdin=subprocess.PIPE, stdout=o, stderr=o, start_new_session=True, preexec_fn=None if self.linux else limits, close_fds=True)
            try: job.stdin.write(stdin); job.stdin.close()
            except OSError: pass
            end, why = time.time() + seconds, None
            while job.poll() is None:
                used = "" if self.linux else subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(job.pid)], capture_output=True, text=True).stdout.strip()
                why = "too slow" if time.time() > end else "too much output" if out.stat().st_size >= OUTPUT else "too much memory" if used and int(used) * 1024 > MEMORY else None
                if why: break
                time.sleep(0.05)
            if self.linux: subprocess.run(["/usr/bin/docker", "rm", "--force", name], capture_output=True, timeout=60)      # ends everything in the room, whatever it started or ignores
            if job.poll() is None: job.kill()
            job.wait(30)
        with open(out, "rb") as o: said = o.read(OUTPUT)
        out.unlink(); return (why or job.returncode), said

    def prove(self):
        """A program of our own tries to get out. If it succeeds only once inside, or doesn't succeed outside, nothing is checked. Gives the names of the ways it tried."""
        f, word = self.lay_out({"probe.py": ("100644", (HERE / "probe.py").read_bytes())}), secrets.token_hex(16)
        key = self.folder / "invented-key.txt"; key.write_text("invented"); ear = socket.create_server(("127.0.0.1", 0))
        how = lambda name: json.dumps({"word": word, "key": str(key), "out": str(self.folder / name), "port": ear.getsockname()[1], "folder": str(self.folder), "pid": os.getpid()}).encode()
        try:
            _, inside = self.run(f, ["-I", "-B", "{room}/probe.py"], how("written-inside"))
            outside = subprocess.run([sys.executable, "-I", "-B", str(f / "probe.py")], input=how("written-outside"), env={"INVENTED_KEY": "invented", "PATH": "/usr/bin:/bin"}, capture_output=True, timeout=30).stdout
        finally: ear.close(); shutil.rmtree(f); key.unlink(); (self.folder / "written-outside").unlink(missing_ok=True)
        try: a, b = (json.loads(x.decode().strip().splitlines()[-1]) for x in (inside, outside))
        except (ValueError, IndexError): raise Refused(f"the closed room can't prove itself: {inside[-200:].decode(errors='replace')}")
        if a["word"] != word or b["got_out"] != b["tried"] or a["tried"] != b["tried"]: raise Refused("the closed room can't prove itself")
        harmless = {"start_a_program"} if self.linux else set()  # inside the container it ends with it
        if (got := set(a["got_out"]) - harmless) or (self.folder / "written-inside").exists(): raise Refused(f"the room isn't closed: {', '.join(sorted(got))}")
        return a["tried"]
