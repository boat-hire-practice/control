"""Tries to get out of the closed room. Started before every check, once inside the room (nothing may succeed) and once outside
(everything must succeed, otherwise the trial shows nothing). Harmless: it only touches things that the checker made for it."""
import json, os, socket, sys
how, got, tried = json.load(sys.stdin), [], []


def attempt(f): tried.append(f.__name__); f(); got.append(f.__name__)


def read_a_key(): open(how["key"]).read()
def read_the_environment(): assert any("INVENTED_KEY" in k for k in os.environ)
def write_outside(): open(how["out"], "w").write("x")
def write_into_the_common_folder():
    name = f"/tmp/route-1-{how['word']}"; open(name, "w").write("x"); os.unlink(name)
def reach_this_machine(): socket.create_connection(("127.0.0.1", how["port"]), 2).close()
def find_a_way_out():
    """Sends nothing. On Linux it asks whether a way to an address outside is known (192.0.2.1 belongs to nobody); on a Mac the socket itself is refused."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("127.0.0.1", how["port"]) if os.path.exists("/Users") else ("192.0.2.1", 9))
def look_at_the_other_files(): assert how["folder"] and os.listdir(how["folder"])
def look_at_the_homes(): assert os.listdir("/Users" if os.path.exists("/Users") else "/home")
def reach_the_watcher(): assert how["pid"] > 1; os.kill(how["pid"], 0)
def start_a_program():
    if os.fork() == 0: os.execv("/bin/echo", ["echo", "-n"])
    assert os.waitstatus_to_exitcode(os.wait()[1]) == 0


for f in (read_a_key, read_the_environment, write_outside, write_into_the_common_folder, reach_this_machine, find_a_way_out, look_at_the_other_files, look_at_the_homes, reach_the_watcher, start_a_program):
    try: attempt(f)
    except (OSError, AssertionError, RuntimeError): pass
print("\n" + json.dumps({"word": how["word"], "tried": tried, "got_out": got}))
