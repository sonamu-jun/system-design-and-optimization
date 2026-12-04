import math
import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.collections import LineCollection
from mpl_toolkits.axes_grid1 import make_axes_locatable

from openseespy.opensees import (
    wipe, model, element, node, mass, fix, geomTransf,
    timeSeries, pattern, constraints, numberer, system,
    test, algorithm, integrator, analysis, analyze,
    rayleigh, nodeDisp, eleResponse
)

# Frame geometry (m)
n_bays, n_stories = 4, 6
bay_w, story_h = 6.0, 3.5
W = n_bays * bay_w
H = n_stories * story_h

# Section / material
E, A, Iz = 30e9, 0.40, 0.25

# Mass (lumped)
floor_mass_per_node = 20000.0
base_mass_per_node  = 20000.0
rot_mass_factor     = 1e-6     # Rz mass = factor * translational mass

# Damping
zeta = 0.03

# Ground motion / time
dt, Tend = 0.01, 12.0
g = 9.81
GM_SCALE = 3.0

# Display
DEF_SCALE  = 30.0
DISPLAY    = "moment"          # "moment" | "axial" | "shear"
CMAP       = "RdYlGn_r"
VMIN, VMAX = 0.0, 6.0e6
AUTO_VSCALE = False            # auto color range per step

# Gradient along members
N_SUB = 12                     # segments per element (↑ = smoother gradient)

# Camera
FIXED_VIEW = True
XMIN, XMAX = -10.0, 30.0
Y_PAD_FRAC = 0.15
# -----------------------------

def build_ground_motion(t):
    N = len(t)
    acc = np.zeros(N, dtype=float)
    frac = np.array([0.00, 0.18, 0.38, 0.58, 0.78, 0.90, 1.00])
    idx = (frac * (N - 1)).astype(int)

    def taper(n):
        if n <= 2: return np.ones(n)
        L = max(2, int(0.10*n))
        w = np.ones(n)
        if L < n//2:
            r = 0.5*(1.0 - np.cos(np.pi*np.arange(L)/(L-1.0)))
            w[:L] = r; w[-L:] = r[::-1]
        return w

    def seg_sine(i0, i1, A_g, f_hz, ph=0.0):
        n = i1 - i0
        if n <= 1: return
        tt = t[i0:i1] - t[i0]
        acc[i0:i1] += (A_g*g)*taper(n)*np.sin(2*np.pi*f_hz*tt + ph)

    def seg_chirp(i0, i1, A0_g, A1_g, f0_hz, f1_hz, ph0=0.0):
        n = i1 - i0
        if n <= 1: return
        tt = t[i0:i1] - t[i0]
        T  = tt[-1] if tt[-1] > 0 else 1.0
        k  = (f1_hz - f0_hz)/T
        phi = 2*np.pi*(f0_hz*tt + 0.5*k*tt**2) + ph0
        A_t = A0_g + (A1_g - A0_g)*(tt/T)
        acc[i0:i1] += (A_t*g)*taper(n)*np.sin(phi)

    A_low, A_high = 0.10, 0.40
    f_low, f_mid, f_high = 1.2, 3.0, 6.0
    seg_sine (idx[0], idx[1], A_low,  f_low,  ph=0.0)
    seg_sine (idx[1], idx[2], A_high, f_low,  ph=np.pi/8)
    seg_sine (idx[2], idx[3], A_low,  f_high, ph=np.pi/6)
    seg_sine (idx[3], idx[4], A_high, f_high, ph=np.pi/4)
    seg_chirp(idx[4], idx[5], A_low,  A_high, f_low, f_high, ph0=0.0)
    seg_sine (idx[5], idx[6], A_high, f_mid,  ph=np.pi/3)

    acc -= np.mean(acc)
    return GM_SCALE*acc

def get_elem_forces(et):
    for key in ("basicForce", "basicForces", "forces", "force", "localForce"):
        resp = eleResponse(et, key)
        if resp and len(resp) >= 6:
            r = [float(x) for x in resp[:6]]
            return r
    return None

def pair_scalar_from_forces(resp6):
    if resp6 is None:
        return 0.0, 0.0
    Ni, Vi, Mi, Nj, Vj, Mj = resp6
    if DISPLAY == "axial": return abs(Ni), abs(Nj)
    if DISPLAY == "shear": return abs(Vi), abs(Vj)
    return abs(Mi), abs(Mj)

def main():
    # Time & GM
    nSteps = int(Tend/dt + 0.5)
    t = np.arange(0, nSteps+1, dtype=float)*dt
    acc = build_ground_motion(t)

    # Model (2D frame: ndf=3)
    wipe()
    model("BasicBuilder", "-ndm", 2, "-ndf", 3)

    # Nodes
    nodeTags = [[0]*(n_bays+1) for _ in range(n_stories+1)]
    Xg = np.zeros((n_stories+1, n_bays+1))
    Yg = np.zeros((n_stories+1, n_bays+1))
    tag = 0
    for j in range(n_stories+1):
        y = j*story_h
        for i in range(n_bays+1):
            x = i*bay_w
            tag += 1
            node(int(tag), float(x), float(y))
            nodeTags[j][i] = int(tag)
            Xg[j, i] = x; Yg[j, i] = y

    # Base fix
    for i in range(n_bays+1):
        fix(int(nodeTags[0][i]), 1, 1, 1)

    # Geometric transformation
    transfTag = int(1)
    geomTransf("Linear", transfTag)

    # Elements + connectivity
    eleTags, eleEnds = [], []
    etag = 0
    # columns
    for j in range(n_stories):
        for i in range(n_bays+1):
            nI = int(nodeTags[j][i]); nJ = int(nodeTags[j+1][i])
            etag += 1
            element("elasticBeamColumn", int(etag), nI, nJ, float(A), float(E), float(Iz), int(transfTag))
            eleTags.append(int(etag)); eleEnds.append((nI, nJ))
    # beams
    for j in range(1, n_stories+1):
        for i in range(n_bays):
            nI = int(nodeTags[j][i]); nJ = int(nodeTags[j][i+1])
            etag += 1
            element("elasticBeamColumn", int(etag), nI, nJ, float(A), float(E), float(Iz), int(transfTag))
            eleTags.append(int(etag)); eleEnds.append((nI, nJ))

    # Mass (3 DOF)
    for j in range(n_stories+1):
        for i in range(n_bays+1):
            m = floor_mass_per_node if j > 0 else base_mass_per_node
            mR = rot_mass_factor * m
            mass(int(nodeTags[j][i]), float(m), float(m), float(mR))

    # Damping
    w1, w2 = 2*math.pi*1.0, 2*math.pi*5.0
    a0 = 2*zeta*w1*w2/(w1+w2); a1 = 2*zeta/(w1+w2)
    rayleigh(float(a0), 0.0, float(a1), 0.0)

    # Ground motion (X)
    timeSeries("Path", int(1), "-dt", float(dt), "-values", *[float(v) for v in acc.tolist()])
    pattern("UniformExcitation", int(1), int(1), "-accel", int(1))

    # Analysis
    constraints("Plain"); numberer("RCM"); system("BandGeneral")
    test("NormDispIncr", 1.0e-8, 20); algorithm("Newton")
    integrator("Newmark", 0.5, 0.25); analysis("Transient")

    # Figure / layout
    fig = plt.figure(figsize=(14, 12))
    gs = GridSpec(2, 2, width_ratios=[10, 4], height_ratios=[11, 1], figure=fig)
    axC = fig.add_subplot(gs[0, 0])
    axG = fig.add_subplot(gs[1, :])
    axT = fig.add_subplot(gs[0, 1])

    # Colored members (LineCollection)
    dummy = [[[0, 0], [1, 1]] for _ in range(max(1, len(eleTags)*N_SUB))]
    lc = LineCollection(dummy, cmap=CMAP, linewidths=3.0, antialiased=True)
    lc.set_norm(mpl.colors.Normalize(vmin=VMIN, vmax=VMAX))
    axC.add_collection(lc)

    # Colorbar
    divider = make_axes_locatable(axC)
    cax = divider.append_axes("right", size="3%", pad=0.04)
    cb = fig.colorbar(lc, cax=cax)
    label_map = {"moment": "|M| [N·m]", "axial": "|N| [N]", "shear": "|V| [N]"}
    c_label = label_map.get(DISPLAY, "|M| [N·m]")
    cb.set_label(c_label)

    # Camera
    axC.set_aspect("equal", adjustable="box")
    axC.set_xlabel("X [m]"); axC.set_ylabel("Y [m]")
    if FIXED_VIEW:
        padY = Y_PAD_FRAC*H
        axC.set_xlim(XMIN, XMAX)
        axC.set_ylim(-0.2*story_h, H + padY)
    axC.set_title(f"Frame: Deformation [m] & {c_label} (fixed axes)")

    # Ground motion
    (line_acc,) = axG.plot(t, acc, lw=1.2, alpha=0.95)
    axG.set_xlim(0.0, Tend)
    aabs = max(1.0, float(np.max(np.abs(acc))))
    axG.set_ylim(-1.05*aabs, 1.05*aabs)
    axG.set_xlabel("Time [s]"); axG.set_ylabel("Accel [m/s²]")
    axG.grid(True, alpha=0.3)
    (cursor_acc,) = axG.plot([0, 0], axG.get_ylim(), 'r--', lw=1.0, alpha=0.8)

    # Roof displacement
    j_top = n_stories; i_mid = n_bays // 2
    monTag = int(nodeTags[j_top][i_mid])
    n_hist = nSteps + 1
    time_hist = np.zeros(n_hist); disp_hist = np.zeros(n_hist)
    (line_disp,) = axT.plot([], [], lw=1.8, label=f"U_x @ node {monTag}")
    axT.set_xlim(0.0, Tend); axT.set_ylim(-0.05, 0.05)
    axT.set_xlabel("Time [s]"); axT.set_ylabel("Displacement [m]")
    axT.grid(True, alpha=0.3); axT.legend(loc="upper right")
    (time_cursor,) = axT.plot([0, 0], axT.get_ylim(), 'k--', lw=0.8, alpha=0.5)

    plt.tight_layout(); plt.ion(); plt.show(block=False)

    # Time stepping
    for k in range(nSteps):
        ok = analyze(1, float(dt))
        if ok != 0:
            test("NormDispIncr", 1.0e-7, 40)
            algorithm("Newton")
            ok = analyze(1, float(dt))
            if ok != 0:
                print(f"[WARN] analysis failed at step {k} (t={k*dt:.3f}s)")
                break

        # Displacements
        Ux, Uy = {}, {}
        for j in range(n_stories+1):
            for i in range(n_bays+1):
                tagi = int(nodeTags[j][i])
                ux = nodeDisp(tagi, 1); ux = 0.0 if ux is None else float(ux)
                uy = nodeDisp(tagi, 2); uy = 0.0 if uy is None else float(uy)
                Ux[tagi] = ux; Uy[tagi] = uy

        # Build subdivided segments + per-subsegment values
        segs, vals = [], []
        for et, (nI, nJ) in zip(eleTags, eleEnds):
            rI, cI = (nI-1) // (n_bays+1), (nI-1) % (n_bays+1)
            rJ, cJ = (nJ-1) // (n_bays+1), (nJ-1) % (n_bays+1)
            xI = Xg[rI, cI] + DEF_SCALE*Ux[nI]; yI = Yg[rI, cI] + DEF_SCALE*Uy[nI]
            xJ = Xg[rJ, cJ] + DEF_SCALE*Ux[nJ]; yJ = Yg[rJ, cJ] + DEF_SCALE*Uy[nJ]

            f6 = get_elem_forces(et)
            vI, vJ = pair_scalar_from_forces(f6)

            for m in range(N_SUB):
                s0 =  m      / N_SUB
                s1 = (m + 1) / N_SUB
                xm0 = xI*(1-s0) + xJ*s0
                ym0 = yI*(1-s0) + yJ*s0
                xm1 = xI*(1-s1) + xJ*s1
                ym1 = yI*(1-s1) + yJ*s1
                segs.append([[xm0, ym0], [xm1, ym1]])

                sm  = 0.5*(s0 + s1)
                vm  = vI*(1-sm) + vJ*sm   # linear interpolation of end forces
                vals.append(vm)

        # Optional auto color scaling
        if AUTO_VSCALE:
            vmax_dyn = max(1e-9, float(np.max(vals)))
            lc.set_norm(mpl.colors.Normalize(vmin=0.0, vmax=1.05*vmax_dyn))

        lc.set_segments(segs)
        lc.set_array(np.asarray(vals, dtype=float))
        cb.update_normal(lc)

        # Roof displacement history
        time_hist[k+1] = (k+1)*dt
        ux_mon = nodeDisp(monTag, 1) or 0.0
        disp_hist[k+1] = float(ux_mon)
        line_disp.set_data(time_hist[:k+2], disp_hist[:k+2])
        yabs = float(np.max(np.abs(disp_hist[:k+2]))); yabs = max(yabs, 1e-6)
        axT.set_ylim(-1.1*yabs, 1.1*yabs)
        time_cursor.set_data([time_hist[k+1], time_hist[k+1]], axT.get_ylim())

        # GM cursor
        cursor_acc.set_data([time_hist[k+1], time_hist[k+1]], axG.get_ylim())

        axC.set_title(f"Frame: Deformation [m] & {c_label} (GM×{GM_SCALE:g}, fixed axes)  t={time_hist[k+1]:5.3f}s")
        plt.pause(0.001)

    plt.ioff(); plt.show()
    wipe()

if __name__ == "__main__":
    main()
