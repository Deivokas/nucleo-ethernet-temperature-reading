import socket, threading, time, collections, csv, datetime
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

WINDOW_S = 60          # seconds shown on screen
MA = 10                # moving-average length (samples)

buf = collections.deque()
lock = threading.Lock()
st = {"seq": None, "lost": 0, "n": 0, "t0": None}
fname = datetime.datetime.now().strftime("z4_live_%Y%m%d_%H%M%S.csv")

def rx():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("192.168.50.1", 5005))
    with open(fname, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pc_time", "seq", "t_ms", "temp_c"])
        while True:
            data, _ = sock.recvfrom(256)
            now = time.time()
            f = dict(kv.split("=") for kv in data.decode().split())
            seq, T = int(f["seq"]), float(f["temp_c"])
            with lock:
                if st["t0"] is None:
                    st["t0"] = now
                if st["seq"] is not None and seq > st["seq"] + 1:
                    st["lost"] += seq - st["seq"] - 1
                st["seq"] = seq
                st["n"] += 1
                buf.append((now - st["t0"], T))
                while buf and buf[-1][0] - buf[0][0] > WINDOW_S:
                    buf.popleft()
            w.writerow([f"{now:.3f}", seq, f["t_ms"], T])
            if st["n"] % 50 == 0:
                fh.flush()

threading.Thread(target=rx, daemon=True).start()
print(f"listening on 192.168.50.1:5005, logging to {fname}")

fig, ax = plt.subplots(figsize=(9, 4.5))
raw, = ax.plot([], [], lw=0.7, color="0.6", label="raw")
avg, = ax.plot([], [], lw=2.0, color="tab:red", label=f"{MA}-sample average")
ax.set_xlabel("time (s)"); ax.set_ylabel("die temperature (°C)")
ax.grid(alpha=0.3); ax.legend(loc="upper left")

def update(_):
    with lock:
        d = list(buf); n, lost = st["n"], st["lost"]
    if len(d) < 2:
        return raw, avg
    t = np.array([x[0] for x in d]); T = np.array([x[1] for x in d])
    raw.set_data(t, T)
    if len(T) >= MA:
        avg.set_data(t[MA-1:], np.convolve(T, np.ones(MA)/MA, mode="valid"))
    ax.set_xlim(t[0], max(t[0] + WINDOW_S, t[-1]))
    pad = max(0.05, 0.1 * (T.max() - T.min()))
    ax.set_ylim(T.min() - pad, T.max() + pad)
    rate = np.sum(t > t[-1] - 2) / 2.0
    ax.set_title(f"{T[-1]:.3f} °C   |   {n} rx, {lost} lost   |   {rate:.1f} Hz")
    return raw, avg

ani = FuncAnimation(fig, update, interval=200, cache_frame_data=False)
plt.show()
