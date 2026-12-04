import math
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from mpl_toolkits.axes_grid1 import make_axes_locatable

from openseespy.opensees import (
    wipe, model, nDMaterial, element, node, mass, fix,
    timeSeries, pattern, constraints, numberer, system,
    test, algorithm, integrator, analysis, analyze,
    rayleigh, nodeDisp, eleResponse
)

# Geometry / mesh (units: m)
W, H = 20.0, 40.0
nx, ny = 24, 48
thick = 0.30

# Material / mass
E = 25e9                 # Pa
nu = 0.20
rho = 2500.0             # kg/m^3
zeta = 0.03              # damping ratiot   

# Time / ground motion
dt = 0.01                # s
Tend = 8.0               # s
g = 9.81                 # m/s^2
USE_GM_FILE = False
GM_FILE_IN_G = True
GM_SCALE = 3.0           # input scale

# Visualization
DEF_SCALE = 50.0         # deformation scale (visual)
CMAP = "RdYlBu_r"
VMIN, VMAX = 0.0, 10.0e6 # Pa (fixed)

# View control (keep camera fixed)
FIXED_VIEW = True
AX_PAD_FRAC_X = 0.15
AX_PAD_FRAC_Y = 0.15
# -------------------------------------------------------

def build_ground_motion():
    if USE_GM_FILE:
        acc = np.loadtxt("gm.txt", dtype=float).reshape(-1)
        if GM_FILE_IN_G:
            acc *= g
        acc *= GM_SCALE
        t = np.arange(0.0, dt*len(acc), dt)
        return t.astype(float), acc.astype(float), dt

    # Segmented synthetic wave with clearly varying amplitude/frequency
    nSteps = int(Tend / dt + 0.5)
    t = np.arange(0, nSteps + 1, dtype=float) * dt
    N = len(t)
    acc = np.zeros(N, dtype=float)

    # Segment boundaries (fractions of total time)
    frac = np.array([0.00, 0.15, 0.35, 0.55, 0.75, 0.90, 1.00], dtype=float)
    idx = (frac * (N - 1)).astype(int)

    # Local cosine taper (10% at both ends of each segment)
    def local_taper(n):
        if n <= 2:
            return np.ones(n, dtype=float)
        L = max(2, int(0.10 * n))
        w = np.ones(n, dtype=float)
        if L < n//2:
            ramp = 0.5 * (1.0 - np.cos(np.pi * np.arange(L) / (L - 1.0)))
            w[:L] = ramp
            w[-L:] = ramp[::-1]
        return w

    # Pure sine segment
    def seg_sine(i0, i1, A_g, f_hz, phase=0.0):
        n = i1 - i0
        if n <= 1: return
        tt = t[i0:i1] - t[i0]
        w = local_taper(n)
        acc[i0:i1] += (A_g * g) * w * np.sin(2.0 * np.pi * f_hz * tt + phase)

    # Linear chirp segment: f(t) = f0 + k*t, amplitude A0_g -> A1_g
    def seg_chirp(i0, i1, A0_g, A1_g, f0_hz, f1_hz, phase0=0.0):
        n = i1 - i0
        if n <= 1: return
        tt = t[i0:i1] - t[i0]
        Tseg = tt[-1] if tt[-1] > 0 else 1.0
        k = (f1_hz - f0_hz) / Tseg
        phi = 2.0 * np.pi * (f0_hz * tt + 0.5 * k * tt**2) + phase0
        A_t = (A0_g + (A1_g - A0_g) * (tt / Tseg))
        w = local_taper(n)
        acc[i0:i1] += (A_t * g) * w * np.sin(phi)

    # Parameters (clear contrast)
    A_low, A_high = 0.10, 0.40  # g
    f_low, f_high, f_mid = 1.2, 6.0, 3.0  # Hz

    # S1..S6
    seg_sine(idx[0], idx[1], A_low,  f_low,  phase=0.0)
    seg_sine(idx[1], idx[2], A_high, f_low,  phase=np.pi/8)
    seg_sine(idx[2], idx[3], A_low,  f_high, phase=np.pi/6)
    seg_sine(idx[3], idx[4], A_high, f_high, phase=np.pi/4)
    seg_chirp(idx[4], idx[5], A0_g=A_low, A1_g=A_high, f0_hz=f_low, f1_hz=f_high)
    seg_sine(idx[5], idx[6], A_high, f_mid, phase=np.pi/3)

    # Zero-mean and scale
    acc -= np.mean(acc)
    acc *= GM_SCALE
    return t, acc.astype(float), dt

def vm(sigx, sigy, tauxy):
    """von Mises (plane stress)"""
    return math.sqrt(sigx*sigx + sigy*sigy - sigx*sigy + 3.0*tauxy*tauxy)

def main():
    # Ground motion
    t, acc, dt_used = build_ground_motion()
    nSteps = len(t) - 1

    # ---- OpenSees model ----
    wipe()
    model("BasicBuilder", "-ndm", 2, "-ndf", 2)
    matTag = int(1)
    nDMaterial("ElasticIsotropic", matTag, float(E), float(nu), float(rho))

    dx, dy = W/nx, H/ny
    nodeTags = [[0]*(nx+1) for _ in range(ny+1)]
    tag = 0
    for j in range(ny+1):
        y = float(j*dy)
        for i in range(nx+1):
            x = float(i*dx)
            tag += 1
            node(int(tag), x, y)
            nodeTags[j][i] = int(tag)

    # Base fix
    for i in range(nx+1):
        fix(int(nodeTags[0][i]), 1, 1)

    # Quad elements (PlaneStress)
    eleTags = [[0]*nx for _ in range(ny)]
    etag = 0
    for j in range(ny):
        for i in range(nx):
            n1 = int(nodeTags[j][i])
            n2 = int(nodeTags[j][i+1])
            n3 = int(nodeTags[j+1][i+1])
            n4 = int(nodeTags[j+1][i])
            etag += 1
            element("quad", int(etag), n1, n2, n3, n4, float(thick), "PlaneStress", matTag)
            eleTags[j][i] = int(etag)

    # Lumped masses from element area
    elem_area = dx*dy
    m_elem = rho*thick*elem_area
    share = m_elem/4.0
    nodal_m = [[0.0]*(nx+1) for _ in range(ny+1)]
    for j in range(ny):
        for i in range(nx):
            for (jj, ii) in [(j, i), (j, i+1), (j+1, i+1), (j+1, i)]:
                nodal_m[jj][ii] += share
    for j in range(ny+1):
        for i in range(nx+1):
            mval = float(nodal_m[j][i])
            if mval > 0.0:
                mass(int(nodeTags[j][i]), mval, mval)

    # Rayleigh damping (targets ~1Hz & ~5Hz)
    w1, w2 = 2*math.pi*1.0, 2*math.pi*5.0
    a0 = 2*zeta*w1*w2/(w1+w2)
    a1 = 2*zeta/(w1+w2)
    rayleigh(float(a0), 0.0, float(a1), 0.0)

    # Uniform excitation (X)
    timeSeries("Path", int(1), "-dt", float(dt_used), "-values", *[float(v) for v in acc.tolist()])
    pattern("UniformExcitation", int(1), int(1), "-accel", int(1))

    # Analysis
    constraints("Plain"); numberer("RCM"); system("BandGeneral")
    test("NormDispIncr", 1.0e-8, 20); algorithm("Newton")
    integrator("Newmark", 0.5, 0.25); analysis("Transient")

    # ---- Figure / Layout ----
    fig = plt.figure(figsize=(14, 12))
    gs = GridSpec(2, 2, width_ratios=[10, 4], height_ratios=[11, 1], figure=fig)

    axC = fig.add_subplot(gs[0, 0])   # contour (fixed axes)
    axG = fig.add_subplot(gs[1, :])   # ground motion (short)
    axT = fig.add_subplot(gs[0, 1])   # displacement

    # Grid (undeformed)
    xg = np.linspace(0.0, W, nx+1)
    yg = np.linspace(0.0, H, ny+1)
    Xg, Yg = np.meshgrid(xg, yg)
    stress_vm = np.zeros((ny, nx), dtype=float)

    # Initial contour
    pc = axC.pcolormesh(
        Xg, Yg, stress_vm, shading="auto", cmap=CMAP,
        edgecolors="k", linewidth=0.2, antialiased=True
    )
    pc.set_clim(VMIN, VMAX)

    # Colorbar (does not shrink main axes)
    divider = make_axes_locatable(axC)
    cax = divider.append_axes("right", size="3%", pad=0.04)
    cb = fig.colorbar(pc, cax=cax)
    cb.set_label("von Mises Stress [Pa]")

    # Fixed camera; x-axis forced to [-10, +30]
    axC.set_aspect("equal", adjustable="box")
    axC.set_xlabel("X [m]"); axC.set_ylabel("Y [m]")
    if FIXED_VIEW:
        pad_x0 = AX_PAD_FRAC_X * W
        pad_y0 = AX_PAD_FRAC_Y * H
        axC.set_xlim(-10.0, 30.0)                 # <<< requested fixed X-range
        axC.set_ylim(0.0 - pad_y0, H + pad_y0)    # Y-range with padding
    axC.set_title("Plate (Plane-Stress): Deformation [m] & Stress [Pa] (fixed axes)")

    # Ground motion plot
    (line_acc,) = axG.plot(t, acc, lw=1.2, alpha=0.95)
    axG.set_xlim(0.0, Tend)
    aabs = max(1.0, float(np.max(np.abs(acc))))
    axG.set_ylim(-1.05*aabs, 1.05*aabs)
    axG.set_xlabel("Time [s]"); axG.set_ylabel("Accel [m/s²]")
    axG.grid(True, alpha=0.3)
    (cursor_acc,) = axG.plot([0, 0], axG.get_ylim(), 'r--', lw=1.0, alpha=0.8)

    # Displacement monitor (top-center node)
    j_top = ny; i_mid = nx // 2
    monTag = int(nodeTags[j_top][i_mid])
    n_hist = nSteps + 1
    time_hist = np.zeros(n_hist, dtype=float)
    disp_hist = np.zeros(n_hist, dtype=float)
    (line_disp,) = axT.plot([], [], lw=1.8, label=f"U_x @ node {monTag}")
    axT.set_xlim(0.0, Tend); axT.set_ylim(-0.05, 0.05)
    axT.set_xlabel("Time [s]"); axT.set_ylabel("Displacement [m]")
    axT.grid(True, alpha=0.3); axT.legend(loc="upper right")
    (time_cursor,) = axT.plot([0, 0], axT.get_ylim(), 'k--', lw=0.8, alpha=0.5)

    plt.tight_layout(); plt.ion(); plt.show(block=False)

    # ---- Time stepping ----
    for k in range(nSteps):
        ok = analyze(1, float(dt_used))
        if ok != 0:
            test("NormDispIncr", 1.0e-7, 40)
            algorithm("Newton")
            ok = analyze(1, float(dt_used))
            if ok != 0:
                print(f"[WARN] analysis failed at step {k} (t={k*dt_used:.3f}s)")
                break

        # Element stresses (avg over Gauss points)
        for j in range(ny):
            for i in range(nx):
                et = int(eleTags[j][i])
                vals = []
                for gp in (1, 2, 3, 4):
                    resp = eleResponse(et, "material", int(gp), "stress")
                    if not resp or len(resp) < 3: continue
                    sx, sy, txy = float(resp[0]), float(resp[1]), float(resp[2])
                    vals.append((sx, sy, txy))
                if vals:
                    arr = np.array(vals, dtype=float)
                    sx, sy, txy = arr[:,0].mean(), arr[:,1].mean(), arr[:,2].mean()
                    stress_vm[j, i] = vm(sx, sy, txy)
                else:
                    stress_vm[j, i] = 0.0

        # Nodal displacements → deformed coordinates (for drawing)
        Ux = np.zeros((ny+1, nx+1), dtype=float)
        Uy = np.zeros((ny+1, nx+1), dtype=float)
        for jj in range(ny+1):
            for ii in range(nx+1):
                tagi = int(nodeTags[jj][ii])
                ux = nodeDisp(tagi, 1); ux = 0.0 if ux is None else float(ux)
                uy = nodeDisp(tagi, 2); uy = 0.0 if uy is None else float(uy)
                Ux[jj, ii] = ux; Uy[jj, ii] = uy
        Xd = Xg + DEF_SCALE * Ux
        Yd = Yg + DEF_SCALE * Uy

        # Redraw contour at deformed coords (axes remain fixed)
        pc.remove()
        pc = axC.pcolormesh(
            Xd, Yd, stress_vm, shading="auto", cmap=CMAP,
            edgecolors="k", linewidth=0.2, antialiased=True
        )
        pc.set_clim(VMIN, VMAX); cb.update_normal(pc)

        # Displacement history update
        time_hist[k+1] = (k+1) * dt_used
        ux_mon = nodeDisp(monTag, 1) or 0.0
        disp_hist[k+1] = float(ux_mon)
        line_disp.set_data(time_hist[:k+2], disp_hist[:k+2])
        yabs = float(np.max(np.abs(disp_hist[:k+2]))); yabs = max(yabs, 1e-6)
        axT.set_ylim(-1.1*yabs, 1.1*yabs)
        time_cursor.set_data([time_hist[k+1], time_hist[k+1]], axT.get_ylim())

        # Ground motion cursor
        cursor_acc.set_data([time_hist[k+1], time_hist[k+1]], axG.get_ylim())

        axC.set_title(
            f"Plate (Plane-Stress): Deformation [m] & Stress [Pa] (GM×{GM_SCALE:g}, fixed axes) "
            f"t={time_hist[k+1]:5.3f}s"
        )
        plt.pause(0.001)

    plt.ioff(); plt.show()
    wipe()

if __name__ == "__main__":
    main()
