import sys, csv, matplotlib.pyplot as plt
rows = list(csv.DictReader(open(sys.argv[1])))
t0 = float(rows[0]["pc_time"])
t = [float(r["pc_time"]) - t0 for r in rows]
T = [float(r["temp_c"]) for r in rows]
plt.plot(t, T, lw=0.8)
plt.xlabel("time (s)"); plt.ylabel("die temperature (°C)")
plt.title(sys.argv[1]); plt.grid(alpha=0.3); plt.tight_layout()
plt.savefig(sys.argv[1].replace(".csv", ".png"), dpi=120); plt.show()
