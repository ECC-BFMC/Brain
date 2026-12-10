#!/usr/bin/env python3
"""Turn a DataLogger run folder into figures + statistics for the project-status report.

Usage:
    python tools/analyze_logs.py runtime/temp/datalogs/<run> [--out evidence/<run>] [--label "IMU static test"]

Produces (in --out, default: <run>/analysis):
    imu_timeseries.png      roll/pitch/yaw and accelx/y/z against time
    imu_static_noise.png    (with --static) mean and +-1 sigma per channel
    imu_stats.csv           mean, std, min, max for every IMU channel + |a| magnitude
    speed_vs_command.png    commanded speed/steer vs measured speed/steer
    speed_stats.csv         measured speed/steer statistics
    summary.md              short text summary you can paste into the report/evidence folder
"""
import argparse
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

IMU_ANGLES = ["roll", "pitch", "yaw"]
IMU_ACCEL = ["accelx", "accely", "accelz"]


def load(run, name):
    path = os.path.join(run, f"{name}.csv")
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    return df if len(df) else None


def stats(df, cols):
    out = df[cols].agg(["count", "mean", "std", "min", "max"]).T
    return out.round(4)


def plot_imu(imu, out, label):
    fig, ax = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    for c in IMU_ANGLES:
        ax[0].plot(imu["t_rel"], imu[c], label=c)
    ax[0].set_ylabel("Orientation (deg, as reported by the IMU)")
    ax[0].legend(loc="upper right"); ax[0].grid(True, alpha=0.4)
    for c in IMU_ACCEL:
        ax[1].plot(imu["t_rel"], imu[c], label=c)
    ax[1].set_ylabel("Acceleration (IMU units)")
    ax[1].set_xlabel("Time [s]")
    ax[1].legend(loc="upper right"); ax[1].grid(True, alpha=0.4)
    fig.suptitle(f"IMU - {label}")
    fig.savefig(os.path.join(out, "imu_timeseries.png"), dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_static(imu, out, label):
    """One small panel per IMU channel with the mean and the +-1 sigma band marked (use for the 'car at rest' test)."""
    chans = IMU_ANGLES + IMU_ACCEL
    fig, axes = plt.subplots(3, 2, figsize=(11, 8), sharex=True)
    for ax, c in zip(axes.T.flatten(), chans):
        m, sd = imu[c].mean(), imu[c].std()
        ax.plot(imu["t_rel"], imu[c], linewidth=0.8)
        ax.axhline(m, color="k", linestyle="--", linewidth=1, label=f"mean {m:.3f}")
        ax.axhspan(m - sd, m + sd, color="tab:orange", alpha=0.25, label=f"+-1 sigma ({sd:.3f})")
        ax.set_title(c); ax.grid(True, alpha=0.4); ax.legend(fontsize=7, loc="upper right")
    for ax in axes[-1]:
        ax.set_xlabel("Time [s]")
    fig.suptitle(f"IMU at rest - {label}")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "imu_static_noise.png"), dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_motion(speed, cmd, out, label):
    fig, ax = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    if speed is not None:
        s = speed.dropna(subset=["current_speed"])
        ax[0].step(s["t_rel"], s["current_speed"], where="post", label="measured speed")
    if cmd is not None:
        c = cmd.dropna(subset=["speed_cmd"])
        ax[0].step(c["t_rel"], c["speed_cmd"], where="post", linestyle="--", label="commanded speed")
    ax[0].set_ylabel("Speed (firmware units)")
    ax[0].legend(); ax[0].grid(True, alpha=0.4)
    if speed is not None:
        s = speed.dropna(subset=["current_steer"])
        ax[1].step(s["t_rel"], s["current_steer"], where="post", label="measured steer")
    if cmd is not None:
        c = cmd.dropna(subset=["steer_cmd"])
        ax[1].step(c["t_rel"], c["steer_cmd"], where="post", linestyle="--", label="commanded steer")
    ax[1].set_ylabel("Steering (firmware units)")
    ax[1].set_xlabel("Time [s]")
    ax[1].legend(); ax[1].grid(True, alpha=0.4)
    fig.suptitle(f"Motion - {label}")
    fig.savefig(os.path.join(out, "speed_vs_command.png"), dpi=200, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", help="folder written by DataLogger (contains imu.csv, speed.csv, commands.csv)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--label", default="test run")
    ap.add_argument("--static", action="store_true", help="also draw the per-channel mean / +-1 sigma figure (car at rest)")
    args = ap.parse_args()

    out = args.out or os.path.join(args.run, "analysis")
    os.makedirs(out, exist_ok=True)

    imu = load(args.run, "imu")
    speed = load(args.run, "speed")
    cmd = load(args.run, "commands")
    lines = [f"# Analysis: {args.label}", f"Run folder: `{args.run}`", ""]

    if imu is not None:
        imu = imu.copy()
        imu["a_magnitude"] = np.sqrt((imu[IMU_ACCEL] ** 2).sum(axis=1))
        dur = imu["t_rel"].iloc[-1] - imu["t_rel"].iloc[0]
        rate = (len(imu) - 1) / dur if dur > 0 else float("nan")
        st = stats(imu, IMU_ANGLES + IMU_ACCEL + ["a_magnitude"])
        st.to_csv(os.path.join(out, "imu_stats.csv"))
        plot_imu(imu, out, args.label)
        if args.static:
            plot_static(imu, out, args.label)
        lines += [f"## IMU", f"- samples: {len(imu)}, duration: {dur:.1f} s, mean rate: {rate:.2f} Hz",
                  f"- mean |a| = {imu['a_magnitude'].mean():.3f} (IMU units). For a car lying still this should be ~ 1 g; "
                  f"compare with 9.81 (m/s^2) or 1.0 (g) to identify the unit of the sensor output.", "",
                  st.to_markdown(), ""]
    else:
        lines += ["## IMU", "- no IMU samples recorded (is KL 15/30 set and ToggleImuData = True?)", ""]

    if speed is not None or cmd is not None:
        plot_motion(speed, cmd, out, args.label)
    if speed is not None:
        st = stats(speed, ["current_speed", "current_steer"])
        st.to_csv(os.path.join(out, "speed_stats.csv"))
        lines += ["## Measured speed / steering", st.to_markdown(), ""]
    if cmd is not None:
        lines += ["## Commands sent", f"- {len(cmd)} command records", ""]

    with open(os.path.join(out, "summary.md"), "w") as fh:
        fh.write("\n".join(lines))
    print(f"Wrote results to {out}")


if __name__ == "__main__":
    sys.exit(main())
