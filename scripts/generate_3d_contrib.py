#!/usr/bin/env python3
"""
Generate a 3D Continuous Gradient-Surface GitHub Contribution Manifold SVG
from live GitHub contribution data.

Layout:
  - Left Panel:  Live telemetry, KPI metrics, peak breakdown & elevation legend
  - Right Panel: 3D Viridis continuous mesh surface plot inside a wireframe
                 coordinate box (inspired by ML loss landscapes & volatility surfaces)

Fetches real data via:
  1. GitHub GraphQL API (when CONTRIB_TOKEN or GITHUB_TOKEN is set)
  2. GitHub public contributions endpoint (fallback, zero-auth)

Zero external Python dependencies (uses standard library only).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

USERNAME = os.environ.get("GITHUB_USERNAME", "ArnavAgarwal-Mr-AR")
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "contrib-3d.svg"


def fetch_via_graphql(username: str, token: str) -> List[Dict]:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                weekday
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "contrib-3d-surface-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days: List[Dict] = []
    for week in cal["weeks"]:
        for day in week["contributionDays"]:
            days.append(
                {
                    "date": day["date"],
                    "count": int(day["contributionCount"]),
                    "weekday": int(day["weekday"]),
                }
            )
    return days


def fetch_via_public_calendar(username: str) -> List[Dict]:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; contrib-3d-surface/1.0)",
            "Accept": "text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    id_to_date: Dict[str, str] = {}
    date_to_level: Dict[str, int] = {}

    for td in re.findall(r"<td\b[^>]*>", html):
        dm = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', td)
        im = re.search(r'id="(contribution-day-component-\d+-\d+)"', td)
        lm = re.search(r'data-level="(\d+)"', td)
        if dm and im:
            id_to_date[im.group(1)] = dm.group(1)
            date_to_level[dm.group(1)] = int(lm.group(1)) if lm else 0

    date_to_count: Dict[str, int] = {}
    tip_pattern = re.compile(
        r'<tool-tip[^>]*?for="(contribution-day-component-\d+-\d+)"[^>]*>(.*?)</tool-tip>',
        re.S,
    )
    for m in tip_pattern.finditer(html):
        cid, text = m.group(1), m.group(2).strip()
        date_str = id_to_date.get(cid)
        if not date_str:
            continue
        cm = re.search(r"(\d+)\s+contribution", text)
        if cm:
            date_to_count[date_str] = int(cm.group(1))
        elif "No contributions" in text:
            date_to_count[date_str] = 0

    if not id_to_date:
        raise RuntimeError("Could not parse contribution cells from GitHub HTML.")

    days: List[Dict] = []
    for date_str in sorted(date_to_level.keys()):
        d = dt.date.fromisoformat(date_str)
        weekday = (d.weekday() + 1) % 7  # Sunday=0 .. Saturday=6
        count = date_to_count.get(date_str, date_to_level[date_str])
        days.append({"date": date_str, "count": count, "weekday": weekday})
    return days


def fetch_contributions(username: str) -> List[Dict]:
    token = os.environ.get("CONTRIB_TOKEN") or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        try:
            return fetch_via_graphql(username, token)
        except Exception as exc:
            print(f"GraphQL fetch failed ({exc}), falling back to public HTML...", file=sys.stderr)
    return fetch_via_public_calendar(username)


# --- Authentic Viridis Colormap (tuned for dark obsidian floor at z=0) ---
def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb: Tuple[float, float, float]) -> str:
    r = max(0, min(255, int(round(rgb[0]))))
    g = max(0, min(255, int(round(rgb[1]))))
    b = max(0, min(255, int(round(rgb[2]))))
    return f"#{r:02X}{g:02X}{b:02X}"


VIRIDIS_DARK_STOPS: List[Tuple[float, Tuple[int, int, int]]] = [
    (0.00, hex_to_rgb("#130C24")),  # Zero-activity valley: calm dark indigo-violet
    (0.12, hex_to_rgb("#31105A")),  # Deep Viridis purple
    (0.28, hex_to_rgb("#443983")),  # Indigo-violet slope
    (0.45, hex_to_rgb("#31688E")),  # Ocean slate-blue
    (0.62, hex_to_rgb("#21918C")),  # Viridis teal
    (0.78, hex_to_rgb("#35B779")),  # Vibrant emerald
    (0.91, hex_to_rgb("#90D743")),  # Luminous lime
    (1.00, hex_to_rgb("#FDE725")),  # Radiant Viridis peak yellow
]


def sample_viridis(t: float) -> Tuple[float, float, float]:
    t = max(0.0, min(1.0, t))
    for i in range(len(VIRIDIS_DARK_STOPS) - 1):
        t0, c0 = VIRIDIS_DARK_STOPS[i]
        t1, c1 = VIRIDIS_DARK_STOPS[i + 1]
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            return (
                c0[0] + (c1[0] - c0[0]) * u,
                c0[1] + (c1[1] - c0[1]) * u,
                c0[2] + (c1[2] - c0[2]) * u,
            )
    return tuple(float(v) for v in VIRIDIS_DARK_STOPS[-1][1])


def build_weeks(days: List[Dict]) -> List[List[Dict | None]]:
    if not days:
        return []
    weeks: List[List[Dict | None]] = []
    current_week: List[Dict | None] = [None] * 7
    for idx, d in enumerate(days):
        wd = d["weekday"]
        if idx > 0 and wd == 0:
            weeks.append(current_week)
            current_week = [None] * 7
        current_week[wd] = d
    if any(x is not None for x in current_week):
        weeks.append(current_week)
    return weeks


def compute_stats(days: List[Dict]) -> Dict:
    total = sum(d["count"] for d in days)
    active_days = sum(1 for d in days if d["count"] > 0)
    peak_day = max(days, key=lambda d: d["count"]) if days else {"date": "", "count": 0}

    longest_streak = 0
    cur = 0
    for d in days:
        if d["count"] > 0:
            cur += 1
            if cur > longest_streak:
                longest_streak = cur
        else:
            cur = 0

    month_names = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    month_totals: Dict[str, int] = {}
    weekday_names = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]
    weekday_totals = [0] * 7

    for d in days:
        dt_obj = dt.date.fromisoformat(d["date"])
        mk = f"{month_names[dt_obj.month - 1]} {dt_obj.year}"
        month_totals[mk] = month_totals.get(mk, 0) + d["count"]
        weekday_totals[d["weekday"]] += d["count"]

    top_month, top_month_val = max(month_totals.items(), key=lambda kv: kv[1]) if month_totals else ("—", 0)
    top_wd_idx = max(range(7), key=lambda i: weekday_totals[i])
    top_weekday = weekday_names[top_wd_idx]
    top_weekday_val = weekday_totals[top_wd_idx]

    return {
        "total": total,
        "active_days": active_days,
        "peak": peak_day["count"],
        "peak_date": peak_day["date"],
        "longest_streak": longest_streak,
        "top_month": top_month,
        "top_month_val": top_month_val,
        "top_weekday": top_weekday,
        "top_weekday_val": top_weekday_val,
        "avg_active": round(total / active_days, 1) if active_days else 0.0,
    }


def build_smooth_surface(
    weeks: List[List[Dict | None]], nu: int = 44, nv: int = 18
) -> Tuple[List[List[float]], float]:
    """
    Construct a continuous 2D Gaussian-kernel smoothed surface Z[iu][iv]
    from the discrete (week, weekday) commit matrix.
    Zero-commit regions smoothly decay to 0 while commit clusters form
    sculptural Viridis peaks like an ML loss / volatility surface.
    """
    n_weeks = max(len(weeks), 1)
    sources: List[Tuple[float, float, float]] = []
    for c, week in enumerate(weeks):
        for r in range(7):
            d = week[r]
            if d and d["count"] > 0:
                sources.append((float(c), float(r), float(d["count"])))

    # Kernel bandwidths in (weeks, weekdays) — smooth, sculptural, faithful to clusters
    sigma_w = 1.65
    sigma_d = 0.88
    inv_2sw2 = 1.0 / (2.0 * sigma_w * sigma_w)
    inv_2sd2 = 1.0 / (2.0 * sigma_d * sigma_d)

    grid: List[List[float]] = []
    max_z = 0.0
    for iu in range(nu + 1):
        w = (iu / nu) * (n_weeks - 1)
        row_vals: List[float] = []
        for iv in range(nv + 1):
            d = (iv / nv) * 6.0
            val = 0.0
            for sw, sd, cnt in sources:
                dw = w - sw
                if abs(dw) > 5.5:
                    continue
                dd = d - sd
                val += cnt * math.exp(-(dw * dw * inv_2sw2 + dd * dd * inv_2sd2))
            if val > max_z:
                max_z = val
            row_vals.append(val)
        grid.append(row_vals)

    return grid, max(max_z, 1.0)


def generate_svg(days: List[Dict], username: str) -> str:
    weeks = build_weeks(days)
    stats = compute_stats(days)

    nu, nv = 42, 18
    raw_grid, max_raw_z = build_smooth_surface(weeks, nu=nu, nv=nv)

    # Power-compressed elevation so both moderate clusters and tall bursts read clearly
    def norm_z(val: float) -> float:
        if val <= 0.02:
            return 0.0
        r = val / max_raw_z
        return min(1.0, (r ** 0.72))

    z_grid = [[norm_z(raw_grid[iu][iv]) for iv in range(nv + 1)] for iu in range(nu + 1)]

    # --- Canvas & 3D Coordinate Box Projection (matches Matplotlib 3D surface angle) ---
    W, H = 1200, 470

    # Right-side 3D plot box origin (back-left bottom corner: u=0, v=0, z=0)
    # u (weeks 0..1) sweeps right & slightly up (+415, -62)
    # v (weekday 0..1) sweeps right & down (+132, +124)
    # z (elevation 0..1) sweeps straight up (0, -212)
    ox, oy = 528.0, 296.0
    ux, uy = 416.0, -62.0
    vx, vy = 132.0, 124.0
    zh = 212.0

    def proj(u: float, v: float, z: float) -> Tuple[float, float]:
        return (
            ox + u * ux + v * vx,
            oy + u * uy + v * vy - z * zh,
        )

    # 3D Back Walls & Floor of Coordinate Box
    # Wall 1: Long Back Wall (v = 0, u in [0,1], z in [0,1])
    b00 = proj(0, 0, 0)
    b10 = proj(1, 0, 0)
    b11 = proj(1, 0, 1)
    b01 = proj(0, 0, 1)
    wall_back_pts = f"{b00[0]:.1f},{b00[1]:.1f} {b10[0]:.1f},{b10[1]:.1f} {b11[0]:.1f},{b11[1]:.1f} {b01[0]:.1f},{b01[1]:.1f}"

    # Wall 2: Right Side Wall (u = 1, v in [0,1], z in [0,1])
    r00 = proj(1, 0, 0)
    r10 = proj(1, 1, 0)
    r11 = proj(1, 1, 1)
    r01 = proj(1, 0, 1)
    wall_right_pts = f"{r00[0]:.1f},{r00[1]:.1f} {r10[0]:.1f},{r10[1]:.1f} {r11[0]:.1f},{r11[1]:.1f} {r01[0]:.1f},{r01[1]:.1f}"

    # Wall 3: Floor Plane (z = 0, u in [0,1], v in [0,1])
    f00 = proj(0, 0, 0)
    f10 = proj(1, 0, 0)
    f11 = proj(1, 1, 0)
    f01 = proj(0, 1, 0)
    floor_pts = f"{f00[0]:.1f},{f00[1]:.1f} {f10[0]:.1f},{f10[1]:.1f} {f11[0]:.1f},{f11[1]:.1f} {f01[0]:.1f},{f01[1]:.1f}"

    # Coordinate Gridlines inside the 3D Box
    box_grid: List[str] = []
    # Horizontal Z-level lines on Back Wall & Right Wall + Z-axis ticks
    z_ticks = [0.0, 0.25, 0.50, 0.75, 1.0]
    z_labels: List[str] = []
    for zt in z_ticks:
        p1, p2 = proj(0, 0, zt), proj(1, 0, zt)
        p3 = proj(1, 1, zt)
        box_grid.append(
            f'<line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p2[0]:.1f}" y2="{p2[1]:.1f}" stroke="#1E2D45" stroke-width="0.8"/>'
        )
        box_grid.append(
            f'<line x1="{p2[0]:.1f}" y1="{p2[1]:.1f}" x2="{p3[0]:.1f}" y2="{p3[1]:.1f}" stroke="#1E2D45" stroke-width="0.8"/>'
        )
        # Z tick mark + value label on the far-right vertical edge (u=1, v=1)
        tick_val = int(round((zt ** (1.0 / 0.72)) * max_raw_z)) if zt > 0 else 0
        box_grid.append(
            f'<line x1="{p3[0]:.1f}" y1="{p3[1]:.1f}" x2="{p3[0] + 5:.1f}" y2="{p3[1]:.1f}" stroke="#475569" stroke-width="1"/>'
        )
        z_labels.append(
            f'<text x="{p3[0] + 10:.1f}" y="{p3[1] + 3.5:.1f}" fill="#64748B" font-size="9.5" class="mono">{tick_val}</text>'
        )

    # Vertical U-lines (Months along weeks) on Back Wall & Floor + X-axis labels
    month_names = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    n_weeks = max(len(weeks), 1)
    x_labels: List[str] = []
    seen_m = set()
    last_u = -1.0
    for c, week in enumerate(weeks):
        first_d = next((d for d in week if d is not None), None)
        if not first_d:
            continue
        dt_obj = dt.date.fromisoformat(first_d["date"])
        ym = (dt_obj.year, dt_obj.month)
        u_pos = c / max(n_weeks - 1, 1)
        if ym not in seen_m and (c == 0 or dt_obj.day <= 7):
            seen_m.add(ym)
            if u_pos - last_u < 0.145:
                continue
            last_u = u_pos
            p_top = proj(u_pos, 0, 1)
            p_mid = proj(u_pos, 0, 0)
            p_front = proj(u_pos, 1, 0)
            box_grid.append(
                f'<line x1="{p_top[0]:.1f}" y1="{p_top[1]:.1f}" x2="{p_mid[0]:.1f}" y2="{p_mid[1]:.1f}" stroke="#19263B" stroke-width="0.75"/>'
            )
            box_grid.append(
                f'<line x1="{p_mid[0]:.1f}" y1="{p_mid[1]:.1f}" x2="{p_front[0]:.1f}" y2="{p_front[1]:.1f}" stroke="#19263B" stroke-width="0.75"/>'
            )
            box_grid.append(
                f'<line x1="{p_front[0]:.1f}" y1="{p_front[1]:.1f}" x2="{p_front[0] + 2:.1f}" y2="{p_front[1] + 5:.1f}" stroke="#475569" stroke-width="1"/>'
            )
            x_labels.append(
                f'<text x="{p_front[0] + 4:.1f}" y="{p_front[1] + 17:.1f}" fill="#64748B" font-size="9.5" text-anchor="middle" class="mono">{month_names[dt_obj.month - 1]}</text>'
            )

    # V-lines (Weekdays) on Right Wall & Floor + Y-axis labels
    y_labels: List[str] = []
    for wd_idx, wd_lbl in [(0, "SUN"), (2, "TUE"), (4, "THU"), (6, "SAT")]:
        v_pos = wd_idx / 6.0
        p_left = proj(0, v_pos, 0)
        p_right = proj(1, v_pos, 0)
        p_rtop = proj(1, v_pos, 1)
        box_grid.append(
            f'<line x1="{p_left[0]:.1f}" y1="{p_left[1]:.1f}" x2="{p_right[0]:.1f}" y2="{p_right[1]:.1f}" stroke="#19263B" stroke-width="0.75"/>'
        )
        box_grid.append(
            f'<line x1="{p_right[0]:.1f}" y1="{p_right[1]:.1f}" x2="{p_rtop[0]:.1f}" y2="{p_rtop[1]:.1f}" stroke="#19263B" stroke-width="0.75"/>'
        )
        box_grid.append(
            f'<line x1="{p_left[0]:.1f}" y1="{p_left[1]:.1f}" x2="{p_left[0] - 5:.1f}" y2="{p_left[1] + 1:.1f}" stroke="#475569" stroke-width="1"/>'
        )
        y_labels.append(
            f'<text x="{p_left[0] - 10:.1f}" y="{p_left[1] + 4:.1f}" fill="#64748B" font-size="9" text-anchor="end" class="mono">{wd_lbl}</text>'
        )

    # --- Render 3D Surface Mesh Quads with Directional Lighting & Strict Depth Sorting ---
    # Camera views from front-left-above toward back-right (u=1, v=0).
    # Back-to-front painter's order: u descending (nu-1 -> 0), v ascending (0 -> nv-1)
    light_dir = (-0.42, -0.35, 0.84)  # Normalized directional sun from upper-left
    l_mag = math.sqrt(sum(c * c for c in light_dir))
    lx, ly, lz = light_dir[0] / l_mag, light_dir[1] / l_mag, light_dir[2] / l_mag

    quads: List[str] = []
    peak_points: List[Tuple[float, float, float]] = []

    for iu in range(nu - 1, -1, -1):
        u0, u1 = iu / nu, (iu + 1) / nu
        for iv in range(nv):
            v0, v1 = iv / nv, (iv + 1) / nv

            z00 = z_grid[iu][iv]
            z10 = z_grid[iu + 1][iv]
            z11 = z_grid[iu + 1][iv + 1]
            z01 = z_grid[iu][iv + 1]

            z_avg = 0.25 * (z00 + z10 + z11 + z01)

            # Surface normal in normalized 3D coordinates for sculptural Lambertian shading
            du = u1 - u0
            dv = v1 - v0
            dz_du = ((z10 - z00) + (z11 - z01)) * 0.5 / du
            dz_dv = ((z01 - z00) + (z11 - z10)) * 0.5 / dv
            # Scale slopes to match visual aspect
            nx, ny, nz = -dz_du * 0.28, -dz_dv * 0.28, 1.0
            n_mag = math.sqrt(nx * nx + ny * ny + nz * nz)
            nx, ny, nz = nx / n_mag, ny / n_mag, nz / n_mag

            ndotl = max(0.0, nx * lx + ny * ly + nz * lz)
            shade = 0.72 + 0.34 * ndotl  # Gentle sculptural contrast without washing out colors

            base_rgb = sample_viridis(z_avg)
            shaded = (
                min(255.0, base_rgb[0] * shade),
                min(255.0, base_rgb[1] * shade),
                min(255.0, base_rgb[2] * shade),
            )
            fill_hex = rgb_to_hex(shaded)

            # Mesh wireframe line: subtle dark violet in valleys, crisp glowing mesh on slopes/peaks
            wire_opacity = 0.14 if z_avg < 0.06 else 0.28
            wire_color = "#6366F1" if z_avg < 0.15 else "#E2E8F0"

            p00 = proj(u0, v0, z00)
            p10 = proj(u1, v0, z10)
            p11 = proj(u1, v1, z11)
            p01 = proj(u0, v1, z01)

            pts = f"{p00[0]:.1f},{p00[1]:.1f} {p10[0]:.1f},{p10[1]:.1f} {p11[0]:.1f},{p11[1]:.1f} {p01[0]:.1f},{p01[1]:.1f}"
            quads.append(
                f'<polygon points="{pts}" fill="{fill_hex}" stroke="{wire_color}" stroke-opacity="{wire_opacity:.2f}" stroke-width="0.5"/>'
            )

            if z_avg >= 0.86:
                cx = 0.25 * (p00[0] + p10[0] + p11[0] + p01[0])
                cy = 0.25 * (p00[1] + p10[1] + p11[1] + p01[1])
                peak_points.append((z_avg, cx, cy))

    # Pick top 2 distinct peak markers for subtle animated telemetry beacon
    peak_points.sort(reverse=True)
    peak_beacons: List[str] = []
    chosen_peaks: List[Tuple[float, float]] = []
    for _, px, py in peak_points:
        if all(math.hypot(px - cx, py - cy) > 45 for cx, cy in chosen_peaks):
            chosen_peaks.append((px, py))
            peak_beacons.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="9" fill="#FDE725" opacity="0.22" filter="url(#peakGlow)" class="peak-pulse"/>'
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="#FEF08A" stroke="#060B14" stroke-width="0.9"/>'
            )
            if len(chosen_peaks) >= 2:
                break

    # Axis edge spines (front edges of the 3D coordinate box)
    front_x_start, front_x_end = proj(0, 1, 0), proj(1, 1, 0)
    front_y_start, front_y_end = proj(0, 0, 0), proj(0, 1, 0)
    z_bot, z_top = proj(1, 1, 0), proj(1, 1, 1)

    # Axis titles
    x_title_pt = proj(0.50, 1.0, 0)
    z_title_pt = proj(1.0, 1.0, 0.5)

    start_date = days[0]["date"] if days else ""
    end_date = days[-1]["date"] if days else ""

    svg = f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="surfBg" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#060B14"/>
      <stop offset="48%" stop-color="#0A1324"/>
      <stop offset="100%" stop-color="#070D19"/>
    </linearGradient>
    <radialGradient id="surfAura" cx="72%" cy="48%" r="42%">
      <stop offset="0%" stop-color="#21918C" stop-opacity="0.14"/>
      <stop offset="55%" stop-color="#443983" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="#060B14" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="topBar" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#443983"/>
      <stop offset="38%" stop-color="#21918C"/>
      <stop offset="72%" stop-color="#5EC962"/>
      <stop offset="100%" stop-color="#FDE725"/>
    </linearGradient>
    <linearGradient id="viridisBar" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#130C24"/>
      <stop offset="18%" stop-color="#443983"/>
      <stop offset="42%" stop-color="#31688E"/>
      <stop offset="64%" stop-color="#21918C"/>
      <stop offset="84%" stop-color="#5EC962"/>
      <stop offset="100%" stop-color="#FDE725"/>
    </linearGradient>
    <filter id="peakGlow" x="-150%" y="-150%" width="400%" height="400%">
      <feGaussianBlur stdDeviation="5"/>
    </filter>
    <pattern id="bgMicroGrid" width="32" height="32" patternUnits="userSpaceOnUse">
      <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#1E293B" stroke-width="0.55" stroke-opacity="0.32"/>
    </pattern>
    <clipPath id="surfClip">
      <rect width="{W}" height="{H}" rx="14"/>
    </clipPath>
  </defs>

  <style>
    .mono {{ font-family: 'SF Mono', 'Fira Code', 'JetBrains Mono', 'Cascadia Code', Consolas, monospace; }}
    .sans {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
    .peak-pulse {{ animation: pulseHalo 3.0s ease-in-out infinite; }}
    @keyframes pulseHalo {{
      0%, 100% {{ opacity: 0.14; }}
      50% {{ opacity: 0.45; }}
    }}
  </style>

  <g clip-path="url(#surfClip)">
    <!-- Background Canvas -->
    <rect width="{W}" height="{H}" fill="url(#surfBg)"/>
    <rect width="{W}" height="{H}" fill="url(#bgMicroGrid)"/>
    <rect width="{W}" height="{H}" fill="url(#surfAura)"/>
    <rect x="0" y="0" width="{W}" height="2.5" fill="url(#topBar)"/>

    <!-- Vertical Divider between Details Panel (Left) and 3D Surface (Right) -->
    <line x1="428" y1="26" x2="428" y2="444" stroke="#1E293B" stroke-width="1" stroke-dasharray="3 5"/>

    <!-- ==================== LEFT PANEL: DETAILS & TELEMETRY ==================== -->
    <g transform="translate(34, 34)">
      <!-- Section Header -->
      <text x="0" y="14" fill="#2DD4BF" font-size="10" font-weight="600" letter-spacing="1.5" class="mono">CONTRIBUTION MANIFOLD // 3D KDE SURFACE</text>
      <text x="0" y="44" fill="#F8FAFC" font-size="23" font-weight="700" letter-spacing="0.3" class="sans">Commit Density Surface</text>
      <text x="0" y="66" fill="#64748B" font-size="11" class="mono">@{username} · {start_date} → {end_date}</text>

      <!-- 2x2 Primary KPI Grid -->
      <g transform="translate(0, 88)">
        <!-- Card 1: Total Contributions -->
        <rect x="0" y="0" width="174" height="72" rx="9" fill="#0B1526" stroke="#1E3A5F" stroke-width="1"/>
        <rect x="0" y="0" width="174" height="2.5" rx="1.2" fill="#38BDF8"/>
        <text x="14" y="24" fill="#64748B" font-size="9" letter-spacing="1" class="mono">CONTRIBUTIONS</text>
        <text x="14" y="54" fill="#F8FAFC" font-size="25" font-weight="700" class="mono">{stats["total"]:,}</text>

        <!-- Card 2: Active Days -->
        <rect x="186" y="0" width="174" height="72" rx="9" fill="#0B1526" stroke="#1E3A5F" stroke-width="1"/>
        <rect x="186" y="0" width="174" height="2.5" rx="1.2" fill="#21918C"/>
        <text x="200" y="24" fill="#64748B" font-size="9" letter-spacing="1" class="mono">ACTIVE DAYS</text>
        <text x="200" y="54" fill="#2DD4BF" font-size="25" font-weight="700" class="mono">{stats["active_days"]}</text>

        <!-- Card 3: Peak Day -->
        <rect x="0" y="84" width="174" height="72" rx="9" fill="#0B1526" stroke="#3E3619" stroke-width="1"/>
        <rect x="0" y="84" width="174" height="2.5" rx="1.2" fill="#FDE725"/>
        <text x="14" y="108" fill="#64748B" font-size="9" letter-spacing="1" class="mono">PEAK / DAY</text>
        <text x="14" y="138" fill="#FDE725" font-size="25" font-weight="700" class="mono">{stats["peak"]}</text>
        <text x="68" y="138" fill="#64748B" font-size="10.5" class="mono">commits</text>

        <!-- Card 4: Avg per Active Day -->
        <rect x="186" y="84" width="174" height="72" rx="9" fill="#0B1526" stroke="#1E3A5F" stroke-width="1"/>
        <rect x="186" y="84" width="174" height="2.5" rx="1.2" fill="#5EC962"/>
        <text x="200" y="108" fill="#64748B" font-size="9" letter-spacing="1" class="mono">AVG / ACTIVE DAY</text>
        <text x="200" y="138" fill="#5EC962" font-size="25" font-weight="700" class="mono">{stats["avg_active"]}</text>
      </g>

      <!-- Signal Breakdown Table -->
      <g transform="translate(0, 266)">
        <rect x="0" y="0" width="360" height="92" rx="9" fill="#091120" stroke="#18263C" stroke-width="1"/>
        <text x="14" y="24" fill="#64748B" font-size="9.5" class="mono">PEAK MONTH</text>
        <text x="346" y="24" fill="#E2E8F0" font-size="10.5" font-weight="600" text-anchor="end" class="mono">{stats["top_month"]} · {stats["top_month_val"]} commits</text>
        <line x1="14" y1="34" x2="346" y2="34" stroke="#152236" stroke-width="0.8"/>

        <text x="14" y="54" fill="#64748B" font-size="9.5" class="mono">DOMINANT DAY</text>
        <text x="346" y="54" fill="#E2E8F0" font-size="10.5" font-weight="600" text-anchor="end" class="mono">{stats["top_weekday"]} · {stats["top_weekday_val"]} commits</text>
        <line x1="14" y1="64" x2="346" y2="64" stroke="#152236" stroke-width="0.8"/>

        <text x="14" y="82" fill="#64748B" font-size="9.5" class="mono">LONGEST STREAK</text>
        <text x="346" y="82" fill="#38BDF8" font-size="10.5" font-weight="600" text-anchor="end" class="mono">{stats["longest_streak"]} days</text>
      </g>

      <!-- Viridis Elevation Colorbar -->
      <g transform="translate(0, 376)">
        <text x="0" y="10" fill="#64748B" font-size="9" letter-spacing="0.8" class="mono">ELEVATION SCALE (0 VALLEY → PEAK DENSITY)</text>
        <rect x="0" y="18" width="360" height="9" rx="4.5" fill="url(#viridisBar)" stroke="#1E293B" stroke-width="0.7"/>
        <text x="0" y="38" fill="#64748B" font-size="8.8" class="mono">0 (quiet)</text>
        <text x="180" y="38" fill="#21918C" font-size="8.8" text-anchor="middle" class="mono">moderate</text>
        <text x="360" y="38" fill="#FDE725" font-size="8.8" text-anchor="end" class="mono">peak burst</text>
      </g>
    </g>

    <!-- ==================== RIGHT PANEL: 3D VIRIDIS SURFACE ==================== -->
    <!-- 3D Coordinate Box Back Planes -->
    <polygon points="{wall_back_pts}" fill="#0B1324" fill-opacity="0.72" stroke="#1E2D45" stroke-width="1"/>
    <polygon points="{wall_right_pts}" fill="#091020" fill-opacity="0.76" stroke="#1E2D45" stroke-width="1"/>
    <polygon points="{floor_pts}" fill="#070D19" fill-opacity="0.90" stroke="#1E2D45" stroke-width="1"/>

    <!-- 3D Coordinate Box Gridlines -->
    {"".join(box_grid)}

    <!-- Continuous 3D Viridis Mesh Surface -->
    {"".join(quads)}

    <!-- Subtle Animated Peak Beacons -->
    {"".join(peak_beacons)}

    <!-- Crisp Front Coordinate Spines -->
    <line x1="{front_x_start[0]:.1f}" y1="{front_x_start[1]:.1f}" x2="{front_x_end[0]:.1f}" y2="{front_x_end[1]:.1f}" stroke="#475569" stroke-width="1.2"/>
    <line x1="{front_y_start[0]:.1f}" y1="{front_y_start[1]:.1f}" x2="{front_y_end[0]:.1f}" y2="{front_y_end[1]:.1f}" stroke="#475569" stroke-width="1.2"/>
    <line x1="{z_bot[0]:.1f}" y1="{z_bot[1]:.1f}" x2="{z_top[0]:.1f}" y2="{z_top[1]:.1f}" stroke="#475569" stroke-width="1.2"/>

    <!-- Axis Tick Labels -->
    {"".join(x_labels)}
    {"".join(y_labels)}
    {"".join(z_labels)}

    <!-- Subtle Axis Captions -->
    <text x="{x_title_pt[0] + 18:.1f}" y="{x_title_pt[1] + 38:.1f}" fill="#475569" font-size="9" letter-spacing="1.4" text-anchor="middle" class="mono">TIMELINE (12 MONTHS)</text>
    <text x="{z_title_pt[0] + 46:.1f}" y="{z_title_pt[1]:.1f}" fill="#475569" font-size="9" letter-spacing="1.4" text-anchor="middle" transform="rotate(-90 {z_title_pt[0] + 46:.1f} {z_title_pt[1]:.1f})" class="mono">DENSITY</text>

    <!-- Outer Border -->
    <rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="13.5" stroke="#1E293B" stroke-width="1.5"/>
  </g>
</svg>
"""
    return svg


def main() -> None:
    days = fetch_contributions(USERNAME)
    svg = generate_svg(days, USERNAME)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(svg, encoding="utf-8")
    stats = compute_stats(days)
    print(
        f"Generated 3D Viridis surface {OUTPUT_PATH} for @{USERNAME}: "
        f"{len(days)} days, {stats['total']} contributions, "
        f"{stats['active_days']} active days, peak {stats['peak']}/day."
    )


if __name__ == "__main__":
    main()
