import type { ActivityItem, Facility, ScanResponse } from "./types"

const BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"

export async function scanImage(file: File): Promise<ScanResponse> {
  const form = new FormData()
  form.append("file", file)
  const r = await fetch(`${BASE}/api/scan`, { method: "POST", body: form })
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? "Scan failed")
  return r.json()
}

export async function searchFacilities(
  location: string,
  category: string,
  coords?: { lat: number; lon: number }
): Promise<Facility[]> {
  const body: Record<string, unknown> = { location, category }
  if (coords) {
    body.lat = coords.lat
    body.lon = coords.lon
  }
  const r = await fetch(`${BASE}/api/facilities/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error("Search failed")
  return (await r.json()).results
}

export async function checkHealth(): Promise<{ ai_status: string }> {
  const r = await fetch(`${BASE}/api/health`)
  return r.json()
}

export async function fetchImpact(): Promise<ActivityItem[]> {
  const r = await fetch(`${BASE}/api/impact`)
  if (!r.ok) throw new Error("Failed to load impact history")
  return (await r.json()).activities
}

export async function logImpact(entry: {
  item: string
  action: "Scanned" | "Reused" | "Repaired" | "Recycled"
  date: string
  status: "Incomplete" | "Confirmed"
  scan_id?: number
}): Promise<ActivityItem> {
  const r = await fetch(`${BASE}/api/impact/log`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(entry),
  })
  if (!r.ok) throw new Error("Failed to record action")
  return (await r.json()).entry
}

export async function resetImpact(): Promise<void> {
  const r = await fetch(`${BASE}/api/impact`, { method: "DELETE" })
  if (!r.ok) throw new Error("Failed to reset impact history")
}