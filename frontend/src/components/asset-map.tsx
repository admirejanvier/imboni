"use client";

import "leaflet/dist/leaflet.css";

import { useEffect, useRef } from "react";

export type MapAsset = { id: string; name: string; status: string; asset_type: string; latitude: string | null; longitude: string | null };

const COLOURS: Record<string, string> = { operational: "#1d7a4c", damaged: "#b42318", under_repair: "#a15c00", decommissioned: "#5b6b7f" };

/** Infrastructure assets on an OpenStreetMap base layer (coordinates only; PostGIS boundaries come later). */
export function AssetMap({ assets }: { assets: MapAsset[] }) {
  const el = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let map: import("leaflet").Map | null = null;
    let cancelled = false;
    import("leaflet").then((L) => {
      if (cancelled || !el.current) return;
      map = L.map(el.current, { scrollWheelZoom: false }).setView([-1.95, 30.06], 9); // Rwanda
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 18, attribution: "&copy; OpenStreetMap contributors",
      }).addTo(map);
      const points: [number, number][] = [];
      for (const a of assets) {
        if (!a.latitude || !a.longitude) continue;
        const ll: [number, number] = [Number(a.latitude), Number(a.longitude)];
        points.push(ll);
        L.circleMarker(ll, { radius: 8, color: COLOURS[a.status] ?? "#0b5394", weight: 2, fillOpacity: 0.7 })
          .bindPopup(`<strong>${escapeHtml(a.name)}</strong><br>${a.asset_type.replaceAll("_", " ")} · ${a.status.replaceAll("_", " ")}`)
          .addTo(map);
      }
      if (points.length) map.fitBounds(L.latLngBounds(points).pad(0.3), { maxZoom: 15 });
    });
    return () => { cancelled = true; map?.remove(); };
  }, [assets]);

  return <div ref={el} className="h-80 w-full overflow-hidden rounded-xl border border-border" role="region" aria-label="Map of infrastructure assets" />;
}

function escapeHtml(s: string) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}
