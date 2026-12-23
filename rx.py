import socket
import time
import csv
import statistics
import datetime

fname = datetime.datetime.now().strftime("z4_log_%Y%m%d_%H%M%S.csv")
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("192.168.50.1", 5005))
print(f"listening on 192.168.50.1:5005, logging to {fname} ... Ctrl+C to stop")

last_seq, lost, n, temps, t_report = None, 0, 0, [], time.time()
with open(fname, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["pc_time", "seq", "t_ms", "temp_c"])
    try:
        while True:
            data, _ = sock.recvfrom(256)
            f = dict(kv.split("=") for kv in data.decode().split())
            seq, temp = int(f["seq"]), float(f["temp_c"])
            if last_seq is not None and seq != last_seq + 1:
                if seq > last_seq: lost += seq - last_seq - 1; print(f"!! lost {seq-last_seq-1}")
                else: print(f"!! board reset (seq={seq})")
            last_seq = seq; n += 1; temps.append(temp)
            w.writerow([f"{time.time():.3f}", seq, f["t_ms"], temp])
            if time.time() - t_report >= 10:
                fh.flush()
                print(f"{n} rx, {lost} lost | temp mean {statistics.mean(temps):.3f} C, "
                      f"sd {statistics.stdev(temps):.3f} C")
                temps, t_report = [], time.time()
    except KeyboardInterrupt:
        print(f"\nsaved {n} samples to {fname}")
