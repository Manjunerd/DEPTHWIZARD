"""Sun position (NOAA low-precision algorithm) for the shadow simulator."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from .scene_store import Scene


def sun_position(lat: float, lon: float, dt_utc: datetime) -> tuple[float, float]:
    """(azimuth deg clockwise from north, elevation deg)."""
    jd = dt_utc.timestamp() / 86400.0 + 2440587.5
    T = (jd - 2451545.0) / 36525.0
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = math.radians(357.52911 + T * (35999.05029 - 0.0001537 * T))
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    C = math.sin(M) * (1.914602 - T * (0.004817 + 0.000014 * T)) + math.sin(2 * M) * (0.019993 - 0.000101 * T) + math.sin(3 * M) * 0.000289
    true_long = L0 + C
    omega = math.radians(125.04 - 1934.136 * T)
    lam = math.radians(true_long - 0.00569 - 0.00478 * math.sin(omega))
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = math.radians(eps0 + 0.00256 * math.cos(omega))
    decl = math.asin(math.sin(eps) * math.sin(lam))
    y = math.tan(eps / 2) ** 2; l0 = math.radians(L0)
    eqt = 4 * math.degrees(y * math.sin(2 * l0) - 2 * e * math.sin(M) + 4 * e * y * math.sin(M) * math.cos(2 * l0) - 0.5 * y * y * math.sin(4 * l0) - 1.25 * e * e * math.sin(2 * M))
    minutes = dt_utc.hour * 60 + dt_utc.minute + dt_utc.second / 60
    tst = (minutes + eqt + 4 * lon) % 1440
    H = math.radians(tst / 4 - 180)
    phi = math.radians(lat)
    cz = math.sin(phi) * math.sin(decl) + math.cos(phi) * math.cos(decl) * math.cos(H)
    elev = 90 - math.degrees(math.acos(max(-1, min(1, cz))))
    az = (math.degrees(math.atan2(math.sin(H), math.cos(H) * math.sin(phi) - math.tan(decl) * math.cos(phi))) + 180) % 360
    return az, elev


def _hhmm(m: float | None) -> str | None:
    return None if m is None else f"{int(m // 60):02d}:{int(m % 60):02d}"


def simulate(scene: Scene, date: str, time_hhmm: str | None = None, utc_offset: float | None = None) -> dict:
    c = scene.tf.center; lat, lon = c["lat"], c["lon"]
    tz = utc_offset if utc_offset is not None else round(lon / 15 * 2) / 2
    day = datetime.strptime(date, "%Y-%m-%d")
    def at(minute: float):
        local = day + timedelta(minutes=minute); return sun_position(lat, lon, (local - timedelta(hours=tz)).replace(tzinfo=timezone.utc))
    samples = []
    for m in range(4 * 60, 20 * 60 + 1, 10):
        az, el = at(m); samples.append({"minutes": m, "time": _hhmm(m), "azimuth": round(az, 2), "elevation": round(el, 2)})
    rise = sset = None; best = max(samples, key=lambda s: s["elevation"])
    fine = [(m, at(m)[1]) for m in range(0, 24 * 60, 2)]
    for (m0, e0), (m1, e1) in zip(fine[:-1], fine[1:]):
        if e0 < 0 <= e1 and rise is None: rise = m0
        if e0 >= 0 > e1: sset = m0
    out = {"project_id": scene.id, "date": date, "lat": lat, "lon": lon, "utc_offset_h": tz, "sunrise": _hhmm(rise), "sunset": _hhmm(sset), "solar_noon": best["time"], "max_elevation": best["elevation"],
           "day_length_h": round((sset - rise) / 60, 2) if rise is not None and sset is not None else None, "samples": samples,
           "note": "Simulated sun illumination for visualisation. Not historical shadow imagery."}
    if time_hhmm:
        h, mi = map(int, time_hhmm.split(":")); az, el = at(h * 60 + mi)
        out["current"] = {"time": time_hhmm, "azimuth": az, "elevation": el, "daylight": el > 0}
        if el > 0:
            k = 1 / math.tan(math.radians(max(el, 1.5)))
            out["buildings"] = [{"id": b["id"], "shadow_length_m": round(b["height"] * k, 1), "shadow_direction_deg": round((az + 180) % 360, 1)} for b in scene.buildings]
    return out
