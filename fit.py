import sys
import csv
import numpy as np 
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit

fname, t_start = sys.argv[1], float(sys.argv[2])
rows = list(csv.DictReader(open(fname)))
t0 = float(rows[0]["pc_time"])
t = np.array([float(r["pc_time"]) - t0 for r in rows])
T = np.array([float(r["temp_c"]) for r in rows])
m = t >= t_start
tc, Tc = t[m] - t_start, T[m]

def one(x, Tinf, A, tau):              return Tinf + A*np.exp(-x/tau)
def two(x, Tinf, A1, tau1, A2, tau2):  return Tinf + A1*np.exp(-x/tau1) + A2*np.exp(-x/tau2)

p1, c1 = curve_fit(one, tc, Tc, p0=[Tc[-1], Tc[0]-Tc[-1], 10])
p2, c2 = curve_fit(two, tc, Tc, p0=[Tc[-1], 0.6*(Tc[0]-Tc[-1]), 8, 0.4*(Tc[0]-Tc[-1]), 60], maxfev=20000)
e1, e2 = np.sqrt(np.diag(c1)), np.sqrt(np.diag(c2))
r1 = np.std(Tc - one(tc, *p1)); r2 = np.std(Tc - two(tc, *p2))

print(f"1-exp: tau = {p1[2]:.1f} +/- {e1[2]:.1f} s, T_inf = {p1[0]:.3f} C, residual sd {r1*1000:.0f} mC")
print(f"2-exp: tau1 = {p2[2]:.1f} +/- {e2[2]:.1f} s, tau2 = {p2[4]:.0f} +/- {e2[4]:.0f} s, "
      f"T_inf = {p2[0]:.3f} C, residual sd {r2*1000:.0f} mC")

plt.plot(t, T, lw=0.6, color="0.6", label="data")
plt.plot(tc + t_start, one(tc, *p1), "r--", label=f"1-exp, tau={p1[2]:.1f} s")
plt.plot(tc + t_start, two(tc, *p2), "b-", label=f"2-exp, tau={p2[2]:.1f} / {p2[4]:.0f} s")
plt.xlabel("time (s)"); plt.ylabel("die temperature (°C)"); plt.legend(); plt.grid(alpha=0.3)
plt.tight_layout(); plt.savefig(fname.replace(".csv", "_fit.png"), dpi=120); plt.show()
