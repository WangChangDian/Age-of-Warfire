"""Mesh-driven anatomical landmark fitting for the 18-bone humanoid template.

The fitter works on world-space vertices after grounding and optional height
normalisation. It estimates limb centerlines from actual cross sections rather
than stretching one fixed template by the full mesh bounding box:

* arm root, wrist and finger tip come from lateral cross-section centres;
* the wrist is the distal radius minimum before the hand flare;
* the elbow uses centreline curvature / radial bulge with a measured-span
  anatomical prior only as a fallback for straight, unbent limbs;
* ankle comes from the lower-leg radius minimum, toe from the distal foot;
* hip is extrapolated from the visible leg centreline when clothing occludes it.

All coordinates returned to Blender are in world space. Diagnostics are JSON
serialisable and consumed by the Warfire Validator / Studio manifests.
"""
from __future__ import annotations

import math
import os
from typing import Any, Callable, Iterable, Sequence

try:
    import numpy as np
except Exception:  # pragma: no cover - only Blender invokes the fitter
    np = None  # type: ignore[assignment]


FIT_RULE_VERSION = "rig-anatomical-fit-v1"
FIT_THRESHOLDS: dict[str, float] = {
    "terminal_outside_height_ratio": 0.01,
    "min_segment_inside_ratio": 0.85,
    "joint_centerline_deviation_height_ratio": 0.05,
    "symmetry_length_error": 0.25,
    "min_confidence": 0.62,
}


def _debug(message: str) -> None:
    if os.environ.get("WAS_RIG_FIT_DEBUG"):
        print("WAS_RIG_FIT_DEBUG", message, flush=True)


def _f(value: Any, digits: int = 6) -> float:
    return round(float(value), digits)


def _q(values: Any, fraction: float) -> float:
    if len(values) == 0:
        return 0.0
    ordered = sorted(float(v) for v in values)
    pos = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return ordered[pos]


def _smooth(values: Sequence[float], window: int = 3) -> list[float]:
    if len(values) < 3 or window <= 1:
        return [float(v) for v in values]
    radius = window // 2
    result: list[float] = []
    for index in range(len(values)):
        lo = max(0, index - radius)
        hi = min(len(values), index + radius + 1)
        result.append(sum(float(v) for v in values[lo:hi]) / (hi - lo))
    return result


def _normalise_points(points: Iterable[Any], bounds: tuple[Any, Any]) -> tuple[Any, dict[str, float]]:
    if np is None:
        raise RuntimeError("numpy unavailable in current Python runtime")
    mn, mx = bounds
    height = float(mx.z - mn.z)
    if height <= 1e-6:
        raise RuntimeError("模型高度为 0，无法拟合骨骼")
    cx = (float(mn.x) + float(mx.x)) * 0.5
    cy = (float(mn.y) + float(mx.y)) * 0.5
    z0 = float(mn.z)
    rows = [
        ((float(p.x) - cx) / height, (float(p.y) - cy) / height, (float(p.z) - z0) / height)
        for p in points
    ]
    frame = {"height": height, "cx": cx, "cy": cy, "z0": z0}
    return np.asarray(rows, dtype=np.float64), frame


def _world(frame: dict[str, float], triple: Sequence[float]) -> list[float]:
    h = frame["height"]
    return [
        _f(frame["cx"] + float(triple[0]) * h),
        _f(frame["cy"] + float(triple[1]) * h),
        _f(frame["z0"] + float(triple[2]) * h),
    ]


def _distance(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def _segment_length(points: dict[str, dict[str, list[float]]], name: str) -> float:
    spec = points[name]
    return _distance(spec["head"], spec["tail"])


def _track_interpolate(rows: list[dict[str, float]], key: str, value: float) -> float:
    if not rows:
        return 0.0
    if value <= rows[0][key]:
        return rows[0]["zc"] if key == "s" else rows[0]["z"]
    if value >= rows[-1][key]:
        return rows[-1]["zc"] if key == "s" else rows[-1]["z"]
    for left, right in zip(rows, rows[1:]):
        lo, hi = left[key], right[key]
        if lo <= value <= hi and hi > lo:
            t = (value - lo) / (hi - lo)
            if key == "s":
                return left["zc"] + (right["zc"] - left["zc"]) * t
            return left["zc"] + (right["zc"] - left["zc"]) * t
    return rows[-1]["zc"]


def _nearest_center_deviation(point: Sequence[float], centres: Sequence[Sequence[float]]) -> float:
    if not centres:
        return 1.0
    return min(_distance(point, c) for c in centres)


def _fit_arm(arr: Any, sign: float) -> dict[str, Any] | None:
    """Fit shoulder -> elbow -> wrist -> tip from lateral cross-section tracks."""
    s_all = arr[:, 0] * sign
    z_all = arr[:, 2]
    y_all = arr[:, 1]
    arm_mask = (s_all >= 0.105) & (z_all >= 0.20) & (z_all <= 0.93)
    if int(arm_mask.sum()) < 40:
        _debug(f"arm sign={sign} low point count {int(arm_mask.sum())}")
        return None
    s_arm = s_all[arm_mask]
    z_arm = z_all[arm_mask]
    y_arm = y_all[arm_mask]
    s_max = float(np.quantile(s_arm, 0.998))
    if s_max < 0.25:
        _debug(f"arm sign={sign} s_max={s_max:.4f}")
        return None
    far = s_arm >= 0.15
    if int(far.sum()) < 12:
        _debug(f"arm sign={sign} far count={int(far.sum())}")
        return None
    z_lo = max(0.20, float(np.quantile(z_arm[far], 0.005)) - 0.04)
    z_hi = min(0.93, float(np.quantile(z_arm[far], 0.995)) + 0.04)
    band = arm_mask & (z_all >= z_lo) & (z_all <= z_hi)
    s_band = s_all[band]
    z_band = z_all[band]
    y_band = y_all[band]
    ds = 0.01
    bin_centres = list(np.arange(0.085, s_max + ds * 0.4, ds))
    bins: list[dict[str, Any] | None] = []
    for centre in bin_centres:
        mask = np.abs(s_band - centre) <= ds * 0.62
        n = int(mask.sum())
        if n < 3:
            bins.append(None)
            continue
        zs = z_band[mask]
        ys = y_band[mask]
        zc = float(np.median(zs))
        yc = float(np.median(ys))
        q10, q90 = float(np.quantile(zs, 0.1)), float(np.quantile(zs, 0.9))
        y10, y90 = float(np.quantile(ys, 0.1)), float(np.quantile(ys, 0.9))
        radii = np.sqrt((zs - zc) ** 2 + (ys - yc) ** 2)
        # Diagonal arms intersect fixed-x slices obliquely, so the vertical
        # span is naturally larger than on a T-pose while torso contamination
        # is much wider (>0.35H). Keep the tolerance slope-aware.
        clean = (q90 - q10) <= 0.30 and (y90 - y10) <= 0.20
        bins.append({"s": float(centre), "n": n, "zc": zc, "yc": yc, "r80": float(np.quantile(radii, 0.8)), "clean": bool(clean)})

    clean_indices = [i for i, item in enumerate(bins) if item is not None and item["clean"] and item["s"] >= 0.085]
    if len(clean_indices) < 8:
        _debug(f"arm sign={sign} clean bins={len(clean_indices)} zband={z_lo:.3f}-{z_hi:.3f}")
        return None
    outer = clean_indices[-1]
    inner = outer
    misses = 0
    while inner > 0:
        previous = inner - 1
        item = bins[previous]
        if item is not None and item["clean"]:
            inner = previous
            misses = 0
        elif item is None or item["n"] < 4:
            misses += 1
            if misses > 2:
                break
            inner = previous
        else:
            break
    raw = [bins[i] for i in range(inner, outer + 1) if bins[i] is not None and bins[i]["clean"]]
    if len(raw) < 8:
        _debug(f"arm sign={sign} raw={len(raw)} inner={inner} outer={outer}")
        return None
    s_vals = [item["s"] for item in raw]
    z_vals = _smooth([item["zc"] for item in raw], 5)
    y_vals = _smooth([item["yc"] for item in raw], 5)
    r_vals = _smooth([item["r80"] for item in raw], 3)
    track = [
        {"s": s, "zc": z, "yc": y, "r80": r}
        for s, z, y, r in zip(s_vals, z_vals, y_vals, r_vals)
    ]
    s_root = track[0]["s"]
    s_end = max(s_root + 0.05, track[-1]["s"] - 0.004)
    s_tip = min(track[-1]["s"], s_end)
    # The innermost clean slice can still include the under-arm/torso blend.
    # The deltoid/shoulder ball is the radial maximum in the inward arm tube;
    # starting there removes torso fringe without guessing from overall bbox.
    inner_limit = max(4, min(len(track) - 3, int(round(len(track) * 0.38))))
    crest_idx = max(range(inner_limit), key=lambda i: track[i]["r80"])
    shoulder_window = track[:inner_limit]
    shoulder_bin = max(shoulder_window, key=lambda item: item["zc"])
    shoulder_s = track[crest_idx]["s"]
    root_idx = crest_idx
    if root_idx:
        track = track[root_idx:]
        s_root = track[0]["s"]
        s_end = max(s_root + 0.05, track[-1]["s"] - 0.004)
        s_tip = min(track[-1]["s"], s_end)
    shoulder = [shoulder_s, shoulder_bin["yc"], shoulder_bin["zc"]]
    tip_s = s_tip
    tip = [tip_s, track[-1]["yc"], _track_interpolate(track, "s", tip_s)]

    # True perpendicular cross sections along the shoulder->tip chord. Fixed-x
    # slices are oblique on lowered arms and smear the wrist taper, so radial
    # measurements are taken in the plane orthogonal to the chord direction.
    axis_vec = np.asarray([tip_s - s_root, tip[1] - track[0]["yc"], tip[2] - track[0]["zc"]], dtype=np.float64)
    axis_len = float(np.linalg.norm(axis_vec))
    if axis_len < 0.05:
        _debug(f"arm sign={sign} axis_len={axis_len:.4f}")
        return None
    axis = axis_vec / axis_len
    rel_s = s_band - s_root
    rel_y = y_band - track[0]["yc"]
    rel_z = z_band - track[0]["zc"]
    t_proj = rel_s * axis[0] + rel_y * axis[1] + rel_z * axis[2]
    t_proj = t_proj / axis_len
    perp = np.sqrt(np.maximum(0.0, rel_s ** 2 + rel_y ** 2 + rel_z ** 2 - (t_proj * axis_len) ** 2))
    profile: list[dict[str, float]] = []
    for tc in np.arange(0.04, 0.981, 0.025):
        mask = (np.abs(t_proj - tc) <= 0.022) & (perp <= 0.13)
        if int(mask.sum()) < 5:
            continue
        coords = np.column_stack([rel_s[mask], rel_y[mask], rel_z[mask]])
        centre = coords.mean(axis=0)
        q = coords - centre
        proj = q @ axis
        radial = np.linalg.norm(q - np.outer(proj, axis), axis=1)
        profile.append({"t": float(tc), "r80": float(np.quantile(radial, 0.8)), "n": int(mask.sum())})
    if len(profile) < 8:
        _debug(f"arm sign={sign} profile len={len(profile)} axis_len={axis_len:.4f}")
        return None
    prof_r = _smooth([item["r80"] for item in profile], 3)
    wrist_candidates = [i for i, item in enumerate(profile) if 0.52 <= item["t"] <= 0.93]
    if len(wrist_candidates) < 3:
        _debug(f"arm sign={sign} wrist candidates={len(wrist_candidates)} profile={len(profile)}")
        return None
    wrist_prof_idx = min(
        wrist_candidates,
        key=lambda i: prof_r[i] + 0.0025 * abs(profile[i]["t"] - 0.74),
    )
    wrist_t = profile[wrist_prof_idx]["t"]
    wrist_s = s_root + wrist_t * (tip_s - s_root)
    wrist = [wrist_s, _track_interpolate(track, "s", wrist_s), 0.0]
    wrist_y = float(np.interp(wrist_s, [row["s"] for row in track], [row["yc"] for row in track]))
    wrist_z = float(np.interp(wrist_s, [row["s"] for row in track], [row["zc"] for row in track]))
    wrist = [wrist_s, wrist_y, wrist_z]
    wrist_item = {"r80": prof_r[wrist_prof_idx], "s": wrist_s, "yc": wrist_y, "zc": wrist_z}
    prof_neighbours = [prof_r[i] for i in range(max(0, wrist_prof_idx - 2), min(len(profile), wrist_prof_idx + 3)) if i != wrist_prof_idx]
    wrist_contrast = 0.0
    if prof_neighbours:
        wrist_contrast = max(0.0, (sum(prof_neighbours) / len(prof_neighbours) - wrist_item["r80"]) / max(1e-6, wrist_item["r80"]))

    # Arc-length coordinates from root to wrist for a bend-aware elbow fit.
    wrist_track_idx = max(index for index, item in enumerate(track) if item["s"] <= wrist_s)
    section = track[: wrist_track_idx + 1]
    arc = [0.0]
    for left, right in zip(section, section[1:]):
        arc.append(arc[-1] + math.sqrt((right["s"] - left["s"]) ** 2 + (right["zc"] - left["zc"]) ** 2 + (right["yc"] - left["yc"]) ** 2))
    total_arc = arc[-1]
    if total_arc <= 1e-5:
        return None
    previous_frac = 0.545
    prior_arc = total_arc * previous_frac

    def point_at_arc(target: float) -> list[float]:
        target = max(0.0, min(total_arc, target))
        for i in range(1, len(section)):
            if arc[i] >= target:
                t = (target - arc[i - 1]) / max(1e-9, arc[i] - arc[i - 1])
                return [
                    section[i - 1]["s"] + (section[i]["s"] - section[i - 1]["s"]) * t,
                    section[i - 1]["yc"] + (section[i]["yc"] - section[i - 1]["yc"]) * t,
                    section[i - 1]["zc"] + (section[i]["zc"] - section[i - 1]["zc"]) * t,
                ]
        last = section[-1]
        return [last["s"], last["yc"], last["zc"]]

    window = max(3, int(round(len(section) * 0.16)))
    best_curvature = 0.0
    best_curvature_frac = previous_frac
    for i in range(window, len(section) - window):
        frac = arc[i] / total_arc
        if not (0.22 <= frac <= 0.76):
            continue
        a = [section[i - window]["s"], section[i - window]["yc"], section[i - window]["zc"]]
        b = [section[i]["s"], section[i]["yc"], section[i]["zc"]]
        c = [section[i + window]["s"], section[i + window]["yc"], section[i + window]["zc"]]
        v1 = [b[j] - a[j] for j in range(3)]
        v2 = [c[j] - b[j] for j in range(3)]
        n1 = math.sqrt(sum(v * v for v in v1))
        n2 = math.sqrt(sum(v * v for v in v2))
        if n1 <= 1e-9 or n2 <= 1e-9:
            continue
        cosine = max(-1.0, min(1.0, sum(v1[j] * v2[j] for j in range(3)) / (n1 * n2)))
        angle = math.degrees(math.acos(cosine))
        # Prefer smooth bends near the anatomical middle third over shoulder bumps.
        weighted = angle * (1.0 - 0.35 * abs(frac - previous_frac))
        if weighted > best_curvature:
            best_curvature = weighted
            best_curvature_frac = frac

    best_bulge = -1.0
    best_bulge_frac = previous_frac
    r_root = track[0]["r80"]
    r_wrist = wrist_item["r80"]
    for i, item in enumerate(section):
        frac = arc[i] / total_arc
        if not (0.22 <= frac <= 0.70):
            continue
        predicted = r_root + (r_wrist - r_root) * frac
        bulge = item["r80"] - predicted
        if bulge > best_bulge:
            best_bulge = bulge
            best_bulge_frac = frac
    # A real bent elbow produces a statistically meaningful improvement from
    # two straight centreline segments. Small surface/vertex-density wobble on
    # an extended arm must not be mistaken for an elbow; in that case the
    # measured shoulder->wrist span is used with a single anatomical prior.
    sec_s = np.asarray([item["s"] for item in section], dtype=np.float64)
    sec_z = np.asarray([item["zc"] for item in section], dtype=np.float64)
    sec_y = np.asarray([item["yc"] for item in section], dtype=np.float64)
    single_x = np.polyfit(sec_s, sec_z, 1)
    single_y = np.polyfit(sec_s, sec_y, 1)
    rss_single = float(np.sum((np.polyval(single_x, sec_s) - sec_z) ** 2 + (np.polyval(single_y, sec_s) - sec_y) ** 2))
    best_split_rss = rss_single
    best_split_frac = previous_frac
    min_side = max(3, int(round(len(section) * 0.28)))
    for split in range(min_side, len(section) - min_side + 1):
        left_s, right_s = sec_s[:split], sec_s[split:]
        if len(left_s) < 3 or len(right_s) < 3 or np.ptp(left_s) <= 1e-8 or np.ptp(right_s) <= 1e-8:
            continue
        left_z = np.polyfit(left_s, sec_z[:split], 1)
        right_z = np.polyfit(right_s, sec_z[split:], 1)
        left_y = np.polyfit(left_s, sec_y[:split], 1)
        right_y = np.polyfit(right_s, sec_y[split:], 1)
        rss = float(
            np.sum((np.polyval(left_z, left_s) - sec_z[:split]) ** 2)
            + np.sum((np.polyval(right_z, right_s) - sec_z[split:]) ** 2)
            + np.sum((np.polyval(left_y, left_s) - sec_y[:split]) ** 2)
            + np.sum((np.polyval(right_y, right_s) - sec_y[split:]) ** 2)
        )
        split_frac = float(arc[split] / total_arc)
        if 0.36 <= split_frac <= 0.62 and rss < best_split_rss:
            best_split_rss = rss
            best_split_frac = split_frac
    bend_gain = max(0.0, (rss_single - best_split_rss) / max(1e-9, rss_single))
    if best_curvature >= 12.0 and bend_gain >= 0.42 and 0.36 <= best_split_frac <= 0.64:
        elbow_frac = 0.55 * best_split_frac + 0.45 * previous_frac
        elbow_evidence = "piecewise_centerline_bend"
        elbow_confidence = 0.91
    else:
        elbow_frac = previous_frac
        elbow_evidence = "anatomical_prior_from_mesh_span"
        elbow_confidence = 0.74
    elbow = point_at_arc(total_arc * elbow_frac)

    raw_centres = [[item["s"], item["yc"], item["zc"]] for item in raw]
    shoulder_dev = _nearest_center_deviation(shoulder, raw_centres)
    elbow_dev = _nearest_center_deviation(elbow, raw_centres)
    wrist_dev = _nearest_center_deviation(wrist, raw_centres)
    tip_dev = _nearest_center_deviation(tip, raw_centres)
    smooth_dev = math.sqrt(sum(((a["zc"] - b["zc"]) ** 2 + (a["yc"] - b["yc"]) ** 2) for a, b in zip(track, raw)) / max(1, len(raw)))
    profile_score = min(1.0, len(raw) / 14.0)
    smooth_score = max(0.0, 1.0 - smooth_dev / 0.025)
    wrist_score = min(1.0, 0.68 + wrist_contrast * 0.8)
    confidence = max(0.0, min(1.0, 0.30 * profile_score + 0.22 * elbow_confidence + 0.20 * wrist_score + 0.18 * smooth_score + 0.10))
    return {
        "side": "L" if sign > 0 else "R",
        "shoulder": shoulder,
        "elbow": elbow,
        "wrist": wrist,
        "tip": tip,
        "evidence": {
            "elbow": elbow_evidence,
            "elbow_curvature_deg": _f(best_curvature, 3),
            "elbow_bulge_std": _f(best_bulge, 5),
            "elbow_bend_fit_gain": _f(bend_gain, 4),
            "elbow_arc_fraction": _f(elbow_frac, 4),
            "wrist_radius_min": _f(r_wrist, 5),
            "wrist_contrast": _f(wrist_contrast, 4),
            "profile_bins": len(raw),
        },
        "confidence": _f(confidence, 4),
        "centerline_rms_m": _f(smooth_dev * 1.0, 6),  # scaled to metres below
        "joint_centerline_deviation_norm": {
            "shoulder": shoulder_dev,
            "elbow": elbow_dev,
            "wrist": wrist_dev,
            "tip": tip_dev,
        },
        "track_centres_norm": raw_centres,
        "track_debug": track,
        "profile_debug": profile,
    }


def _fit_leg(arr: Any, sign: float) -> dict[str, Any] | None:
    """Fit hip -> knee -> ankle -> toe from lower-limb centreline slices."""
    sx_all = arr[:, 0] * sign
    z_all = arr[:, 2]
    y_all = arr[:, 1]
    side_mask = (sx_all > 0.006) & (sx_all < 0.25) & (z_all >= 0.0) & (z_all <= 0.36)
    if int(side_mask.sum()) < 80:
        return None

    def slice_stats(z_centre: float, half: float, window: tuple[float, float] | None = None) -> dict[str, Any] | None:
        mask = side_mask & (np.abs(z_all - z_centre) <= half)
        if window is not None:
            mask &= np.abs(sx_all - window[0]) <= window[1]
        n = int(mask.sum())
        if n < 3:
            return None
        xs = sx_all[mask]
        ys = y_all[mask]
        xc = float(np.median(xs))
        yc = float(np.median(ys))
        radii = np.sqrt((xs - xc) ** 2 + (ys - yc) ** 2)
        return {
            "z": float(z_centre), "n": n, "xc": xc, "yc": yc,
            "r80": float(np.quantile(radii, 0.8)),
            "q10x": float(np.quantile(xs, 0.1)), "q90x": float(np.quantile(xs, 0.9)),
            "q10y": float(np.quantile(ys, 0.1)), "q90y": float(np.quantile(ys, 0.9)),
        }

    ankle_bins: list[dict[str, Any]] = []
    for zc in np.arange(0.045, 0.156, 0.01):
        item = slice_stats(float(zc), 0.006)
        if item is not None:
            ankle_bins.append(item)
    if len(ankle_bins) < 3:
        return None
    raw_r = [item["r80"] for item in ankle_bins]
    smooth_r = _smooth(raw_r, 3)
    min_ankle_radius = min(raw_r)
    ankle_candidates = [i for i, radius in enumerate(raw_r) if radius <= min_ankle_radius * 1.15]
    ankle_idx = min(ankle_candidates, key=lambda i: ankle_bins[i]["z"])
    ankle = ankle_bins[ankle_idx]
    ankle_z = ankle["z"]
    ankle_x = ankle["xc"]
    ankle_y = ankle["yc"]

    foot_mask = side_mask & (z_all <= ankle_z + 0.012) & (np.abs(sx_all - ankle_x) <= 0.075)
    foot_ys = y_all[foot_mask]
    foot_n = int(foot_mask.sum())
    if foot_n < 10:
        return None
    y_low = float(np.quantile(foot_ys, 0.03))
    y_high = float(np.quantile(foot_ys, 0.97))
    forward_extent = ankle_y - y_low
    backward_extent = y_high - ankle_y
    if backward_extent > forward_extent * 1.15:
        return None
    toe_y = float(np.quantile(foot_ys, 0.08))
    near_toe = foot_mask & (np.abs(y_all - toe_y) <= 0.012)
    if int(near_toe.sum()) < 3:
        near_toe = foot_mask & (y_all <= float(np.quantile(foot_ys, 0.16)))
    toe_x = float(np.median(sx_all[near_toe]))
    toe_z = float(np.median(z_all[near_toe]))
    toe = [_f(toe_x, 6), _f(toe_y, 6), _f(toe_z, 6)]

    track: list[dict[str, float]] = [{"z": ankle_z, "xc": ankle_x, "yc": ankle_y, "r80": ankle["r80"], "n": ankle["n"]}]
    x_est, y_est = ankle_x, ankle_y
    for zc in np.arange(ankle_z + 0.012, 0.345, 0.01):
        item = slice_stats(float(zc), 0.0065, (x_est, 0.052))
        if item is None:
            continue
        dx = max(-0.011, min(0.011, item["xc"] - x_est))
        dy = max(-0.014, min(0.014, item["yc"] - y_est))
        x_use = item["xc"] if abs(item["xc"] - (x_est + dx)) < 0.008 else x_est + dx
        y_use = item["yc"] if abs(item["yc"] - (y_est + dy)) < 0.012 else y_est + dy
        radii = np.sqrt((sx_all[side_mask & (np.abs(z_all - zc) <= 0.0065) & (np.abs(sx_all - x_use) <= 0.052)] - x_use) ** 2 + (y_all[side_mask & (np.abs(z_all - zc) <= 0.0065) & (np.abs(sx_all - x_use) <= 0.052)] - y_use) ** 2)
        r80 = float(np.quantile(radii, 0.8)) if len(radii) else item["r80"]
        recent = [row["r80"] for row in track[-5:]]
        rolling = float(np.median(recent)) if recent else r80
        if len(track) >= 5 and r80 > max(0.070, rolling * 1.58):
            break
        if len(track) >= 4 and item["n"] > max(120, 4 * int(np.median([row["n"] for row in track[-4:]]))):
            break
        x_est = max(0.035, min(0.17, x_use))
        y_est = max(-0.08, min(0.10, y_use))
        track.append({"z": float(zc), "xc": x_est, "yc": y_est, "r80": r80, "n": item["n"]})
    if len(track) < 10:
        return None
    zs = np.asarray([row["z"] for row in track], dtype=np.float64)
    xs = np.asarray([row["xc"] for row in track], dtype=np.float64)
    ys = np.asarray([row["yc"] for row in track], dtype=np.float64)
    try:
        slope_x, intercept_x = np.polyfit(zs, xs, 1)
        slope_y, intercept_y = np.polyfit(zs, ys, 1)
    except Exception:
        return None
    residuals = (slope_x * zs + intercept_x - xs) ** 2 + (slope_y * zs + intercept_y - ys) ** 2
    regression_rmse = float(np.sqrt(np.mean(residuals)))
    hip_z = 0.478
    hip_x = float(slope_x * hip_z + intercept_x)
    hip_y = float(slope_y * hip_z + intercept_y)
    hip_x = max(0.035, min(0.16, hip_x))
    hip_y = max(-0.08, min(0.10, hip_y))
    knee_prior = (ankle_z + hip_z) * 0.5
    r_track = _smooth([row["r80"] for row in track], 3)
    top_limit = track[-1]["z"] - 0.022
    knee_indices = [i for i, row in enumerate(track) if abs(row["z"] - knee_prior) <= 0.03 and row["z"] <= top_limit]
    if not knee_indices:
        return None
    # Radius evidence refines the knee around the measured hip/ankle
    # midpoint. Strong regularisation is required because clothing hems and
    # sparse vertex rings otherwise create false radius peaks near the top.
    knee_idx = max(knee_indices, key=lambda i: r_track[i] - 0.40 * abs(track[i]["z"] - knee_prior))
    knee_z = max(ankle_z + 0.06, min(hip_z - 0.08, track[knee_idx]["z"]))
    knee_x = float(np.interp(knee_z, zs, xs))
    knee_y = float(np.interp(knee_z, zs, ys))
    raw_centres = [[row["xc"], row["yc"], row["z"]] for row in track]
    ankle_pt = [ankle_x, ankle_y, ankle_z]
    knee_pt = [knee_x, knee_y, knee_z]
    hip_pt = [hip_x, hip_y, hip_z]
    ankle_dev = _nearest_center_deviation(ankle_pt, raw_centres)
    knee_dev = _nearest_center_deviation(knee_pt, raw_centres)
    coverage = max(0.0, min(1.0, (track[-1]["z"] - ankle_z) / 0.20))
    fit_score = max(0.0, 1.0 - regression_rmse / 0.035)
    confidence = max(0.0, min(1.0, 0.35 * coverage + 0.30 * fit_score + 0.25 + 0.10))
    return {
        "side": "L" if sign > 0 else "R",
        "hip": hip_pt,
        "knee": knee_pt,
        "ankle": ankle_pt,
        "toe": toe,
        "evidence": {
            "visible_leg_top_norm": _f(track[-1]["z"], 4),
            "ankle_radius_min": _f(ankle["r80"], 5),
            "knee_radius": _f(r_track[knee_idx], 5),
            "regression_rmse_norm": _f(regression_rmse, 5),
            "hip_extrapolated": True,
            "profile_bins": len(track),
        },
        "confidence": _f(confidence, 4),
        "joint_centerline_deviation_norm": {
            "hip": regression_rmse,
            "knee": knee_dev,
            "ankle": ankle_dev,
        },
        "track_centres_norm": raw_centres,
    }


def fit_humanoid_anatomy(points: Iterable[Any], bounds: tuple[Any, Any], template: dict[str, Any]) -> dict[str, Any]:
    """Return world-space limb joint plans and fit diagnostics."""
    arr, frame = _normalise_points(points, bounds)
    h = frame["height"]
    arms = {}
    legs = {}
    errors: list[str] = []
    for sign, side in ((1.0, "L"), (-1.0, "R")):
        arm = _fit_arm(arr, sign)
        if arm is None:
            errors.append(f"arm_{side}_landmark_profile_unavailable")
        else:
            arms[side] = arm
        leg = _fit_leg(arr, sign)
        if leg is None:
            errors.append(f"leg_{side}_landmark_profile_unavailable")
        else:
            legs[side] = leg
    if errors:
        return {
            "rule_version": FIT_RULE_VERSION,
            "status": "needs_manual_rig_review",
            "confidence": 0.0,
            "errors": errors,
            "arms": {},
            "legs": {},
            "world_bones": {},
        }

    world_bones: dict[str, dict[str, list[float]]] = {}
    for side in ("L", "R"):
        sign = 1.0 if side == "L" else -1.0
        arm = arms[side]
        # Convert normalised [x, y, z] triples to world coordinates.
        shoulder = _world(frame, [arm["shoulder"][0] * sign, arm["shoulder"][1], arm["shoulder"][2]])
        elbow = _world(frame, [arm["elbow"][0] * sign, arm["elbow"][1], arm["elbow"][2]])
        wrist = _world(frame, [arm["wrist"][0] * sign, arm["wrist"][1], arm["wrist"][2]])
        tip = _world(frame, [arm["tip"][0] * sign, arm["tip"][1], arm["tip"][2]])
        world_bones[f"upper_arm.{side}"] = {"head": shoulder, "tail": elbow}
        world_bones[f"forearm.{side}"] = {"head": elbow, "tail": wrist}
        world_bones[f"hand.{side}"] = {"head": wrist, "tail": tip}
        world_bones[f"clavicle.{side}"] = {"tail": shoulder}
        arm["world"] = {"shoulder": shoulder, "elbow": elbow, "wrist": wrist, "tip": tip}
        arm["centerline_rms_m"] = _f(float(arm.get("centerline_rms_m", 0.0)) * h)
        arm["joint_centerline_deviation_m"] = {k: _f(float(v) * h) for k, v in arm["joint_centerline_deviation_norm"].items()}
        leg = legs[side]
        hip = _world(frame, [leg["hip"][0] * sign, leg["hip"][1], leg["hip"][2]])
        knee = _world(frame, [leg["knee"][0] * sign, leg["knee"][1], leg["knee"][2]])
        ankle = _world(frame, [leg["ankle"][0] * sign, leg["ankle"][1], leg["ankle"][2]])
        toe_raw = leg["toe"]
        toe = [
            _f(frame["cx"] + sign * float(toe_raw[0]) * h),
            _f(frame["cy"] + float(toe_raw[1]) * h),
            _f(frame["z0"] + float(toe_raw[2]) * h),
        ]
        world_bones[f"thigh.{side}"] = {"head": hip, "tail": knee}
        world_bones[f"shin.{side}"] = {"head": knee, "tail": ankle}
        world_bones[f"foot.{side}"] = {"head": ankle, "tail": toe}
        leg["world"] = {"hip": hip, "knee": knee, "ankle": ankle, "toe": toe}
        leg["joint_centerline_deviation_m"] = {k: _f(float(v) * h) for k, v in leg["joint_centerline_deviation_norm"].items()}
    for side in ("L", "R"):
        for item in (arms[side], legs[side]):
            item.pop("track_centres_norm", None)
            item.pop("joint_centerline_deviation_norm", None)
            item.pop("track_debug", None)
            item.pop("profile_debug", None)
    return {
        "rule_version": FIT_RULE_VERSION,
        "status": "measured",
        "height": _f(h),
        "arms": arms,
        "legs": legs,
        "world_bones": world_bones,
        "errors": [],
    }


def evaluate_anatomical_fit(
    fit: dict[str, Any],
    height: float,
    *,
    inside_point: Callable[[Sequence[float]], bool],
    nearest_distance: Callable[[Sequence[float]], float],
) -> dict[str, Any]:
    """Compute validator metrics and the publish/no-publish confidence gate."""
    if fit.get("status") == "needs_manual_rig_review" or not fit.get("world_bones"):
        out = dict(fit)
        out.setdefault("thresholds", dict(FIT_THRESHOLDS))
        out.setdefault("errors", [])
        out.setdefault("confidence", 0.0)
        return out
    bones = fit["world_bones"]
    inside_ratios: dict[str, float] = {}
    terminal_outside: dict[str, float] = {}
    sample_count = 41
    for name, spec in bones.items():
        if name.startswith("clavicle."):
            continue
        head, tail = spec["head"], spec["tail"]
        hits = 0
        for index in range(sample_count):
            t = index / (sample_count - 1)
            point = [head[j] + (tail[j] - head[j]) * t for j in range(3)]
            if inside_point(point):
                hits += 1
        inside_ratios[name] = hits / sample_count
    for name in ("hand.L", "hand.R", "foot.L", "foot.R"):
        tail = bones[name]["tail"]
        terminal_outside[name] = 0.0 if inside_point(tail) else float(nearest_distance(tail))
    deviations: dict[str, float] = {}
    for side in ("L", "R"):
        for key, value in (fit["arms"][side].get("joint_centerline_deviation_m") or {}).items():
            if key != "tip":
                deviations[f"{key}.{side}"] = float(value)
        for key, value in (fit["legs"][side].get("joint_centerline_deviation_m") or {}).items():
            deviations[f"{key}.{side}"] = float(value)
    lengths = {name: _segment_length(bones, name) for name in bones if not name.startswith("clavicle.")}
    symmetry_errors: dict[str, float] = {}
    for pair in ("upper_arm", "forearm", "hand", "thigh", "shin", "foot"):
        left, right = lengths[f"{pair}.L"], lengths[f"{pair}.R"]
        symmetry_errors[pair] = abs(left - right) / max(1e-6, max(left, right))
    mirror_errors: dict[str, float] = {}
    for key in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle"):
        if key in fit["arms"]["L"]["world"]:
            l, r = fit["arms"]["L"]["world"][key], fit["arms"]["R"]["world"][key]
        else:
            l, r = fit["legs"]["L"]["world"][key], fit["legs"]["R"]["world"][key]
        mirrored = [-l[0], l[1], l[2]]
        mirror_errors[key] = _distance(mirrored, r)
    max_terminal = max(terminal_outside.values()) if terminal_outside else 1e9
    min_inside = min(inside_ratios.values()) if inside_ratios else 0.0
    max_dev = max(deviations.values()) if deviations else 1e9
    max_sym = max(symmetry_errors.values()) if symmetry_errors else 1.0
    max_mirror = max(mirror_errors.values()) if mirror_errors else 1.0
    base_conf = sum(float(fit[k][side]["confidence"]) for k in ("arms", "legs") for side in ("L", "R")) / 4.0
    inside_score = sum(inside_ratios.values()) / max(1, len(inside_ratios))
    symmetry_score = max(0.0, 1.0 - max_sym / 0.6)
    mirror_score = max(0.0, 1.0 - (max_mirror / max(1e-6, height)) / 0.16)
    confidence = max(0.0, min(1.0, 0.42 * base_conf + 0.32 * inside_score + 0.14 * symmetry_score + 0.12 * mirror_score))
    thresholds = dict(FIT_THRESHOLDS)
    errors: list[str] = []
    if max_terminal > height * thresholds["terminal_outside_height_ratio"]:
        errors.append(f"terminal_bone_outside_mesh:{max_terminal:.4f}m")
    if min_inside < thresholds["min_segment_inside_ratio"]:
        worst = min(inside_ratios, key=inside_ratios.get)
        errors.append(f"limb_segment_inside_ratio_too_low:{worst}={min_inside:.3f}")
    if max_dev > height * thresholds["joint_centerline_deviation_height_ratio"]:
        worst = max(deviations, key=deviations.get)
        errors.append(f"joint_centerline_deviation_too_large:{worst}={max_dev:.4f}m")
    if max_sym > thresholds["symmetry_length_error"]:
        worst = max(symmetry_errors, key=symmetry_errors.get)
        errors.append(f"left_right_symmetry_length_error:{worst}={max_sym:.3f}")
    if confidence < thresholds["min_confidence"]:
        errors.append(f"anatomical_fit_confidence_too_low:{confidence:.3f}")
    status = "passed" if not errors else "needs_manual_rig_review"
    return {
        "rule_version": FIT_RULE_VERSION,
        "status": status,
        "confidence": _f(confidence, 4),
        "base_confidence": _f(base_conf, 4),
        "thresholds": thresholds,
        "max_terminal_outside_m": _f(max_terminal),
        "terminal_outside_m": {k: _f(v) for k, v in terminal_outside.items()},
        "min_segment_inside_ratio": _f(min_inside, 4),
        "segment_inside_ratio": {k: _f(v, 4) for k, v in inside_ratios.items()},
        "max_joint_centerline_deviation_m": _f(max_dev),
        "joint_centerline_deviation_m": {k: _f(v) for k, v in deviations.items()},
        "max_symmetry_length_error": _f(max_sym, 4),
        "symmetry_length_error": {k: _f(v, 4) for k, v in symmetry_errors.items()},
        "max_mirror_position_error_m": _f(max_mirror),
        "mirror_position_error_m": {k: _f(v) for k, v in mirror_errors.items()},
        "bone_lengths_m": {k: _f(v) for k, v in lengths.items()},
        "arms": fit["arms"],
        "legs": fit["legs"],
        "errors": errors,
    }
