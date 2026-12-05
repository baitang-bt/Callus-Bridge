import os, time, subprocess
os.environ["DISPLAY"] = ":77"
open("/tmp/t.gif", "wb").write(b"GIF89a" + b"\x00" * 40)
t0 = time.time()
p = subprocess.Popen(
    [
        "xclip",
        "-selection",
        "clipboard",
        "-t",
        "image/gif",
        "-i",
        "/tmp/t.gif",
        "-loops",
        "1",
    ],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    start_new_session=True,
)
time.sleep(0.2)
print("poll_before_read", p.poll(), "t", round(time.time() - t0, 2))
out = subprocess.run(
    ["xclip", "-selection", "clipboard", "-o", "-t", "image/gif"],
    capture_output=True,
    timeout=5,
)
print("read_len", len(out.stdout), "rc", out.returncode, "t", round(time.time() - t0, 2))
print("xclip_exit", p.wait(timeout=3), "t", round(time.time() - t0, 2))
print("ok")
