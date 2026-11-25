export type Photo = { id: number; student_id: number; url: string; face_url: string | null; quality: number | null; source: string }
export type Student = {
  id: number; school_no: string; full_name: string; class_name: string; birth_date: string | null
  role?: 'student' | 'teacher'; title?: string | null
  consent: number; photos: Photo[]
}
export type ClassInfo = { name: string; role?: string; total: number; enrolled: number }
export type Arrival = {
  id: number; student_id: number; full_name: string; first_name: string; class_name: string; ts: number
  role?: 'student' | 'teacher'; title?: string | null
  similarity: number | null; snapshot: string | null; face?: string | null; greeting?: string; birthday?: boolean
  class_count?: number; class_total?: number; test?: boolean
}
export type VoiceStatus = {
  available: boolean; listening: boolean
  state?: 'off' | 'loading' | 'ready' | 'hearing' | 'thinking' | 'speaking'
  partial?: string; level?: number; mic?: string | null
  ollama_ready?: boolean; ollama_model?: string | null
  error: string | null; last_heard: string | null; last_reply: string | null
}
export type EngineStatus = {
  state: 'stopped' | 'loading' | 'running' | 'error'; error: string | null; provider: string | null
  fps: number; latency_ms: number; gallery: number; paused: boolean; tts?: boolean; voice?: VoiceStatus
}
export type TrackItem = {
  id: number; box: [number, number, number, number]; state: 'known' | 'unknown' | 'analyzing' | 'lowq'
  name: string | null; class_name: string | null; sim: number; q: { size: number; blur: number; yaw: number; det: number } | null
}
export type Settings = Record<string, string | number | boolean>
export type Unknown = { id: number; ts: number; snapshot: string | null; best_student_id: number | null; best_sim: number | null; best_name: string | null; best_class: string | null }
export type AttendanceRow = { id: number; school_no: string; full_name: string; class_name: string; consent: number; first_ts: number | null; cnt: number | null; face: string | null }

async function handle<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `Hata ${r.status}`
    try { const j = await r.json(); msg = j.detail || msg } catch { /* yoksay */ }
    throw new Error(msg)
  }
  return r.json()
}

export const api = {
  get: <T,>(url: string) => fetch(url).then(r => handle<T>(r)),
  post: <T,>(url: string, body?: unknown) =>
    fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) }).then(r => handle<T>(r)),
  put: <T,>(url: string, body: unknown) =>
    fetch(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(r => handle<T>(r)),
  patch: <T,>(url: string, body: unknown) =>
    fetch(url, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(r => handle<T>(r)),
  del: <T,>(url: string) => fetch(url, { method: 'DELETE' }).then(r => handle<T>(r)),
  upload: <T,>(url: string, field: string, files: File[] | File) => {
    const fd = new FormData()
    ;(Array.isArray(files) ? files : [files]).forEach(f => fd.append(field, f))
    return fetch(url, { method: 'POST', body: fd }).then(r => handle<T>(r))
  },
}

export const fmtTime = (ts: number) => new Date(ts * 1000).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })
export const todayISO = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
export const initials = (name: string) => name.split(' ').filter(Boolean).slice(0, 2).map(s => s[0]).join('')
export const trTitle = (s: string) =>
  s.split(' ').map(w => { const l = w.toLocaleLowerCase('tr-TR'); return l.charAt(0).toLocaleUpperCase('tr-TR') + l.slice(1) }).join(' ')

declare global {
  interface Window {
    pywebview?: {
      api: {
        open_kiosk: (i?: number | null, fullscreen?: boolean) => Promise<{ ok: boolean; screen: number; count: number; fullscreen: boolean }>
        close_kiosk: () => Promise<boolean>
        toggle_main_fullscreen: () => Promise<{ fullscreen: boolean }>
        toggle_kiosk_fullscreen: () => Promise<{ fullscreen: boolean }>
        screens: () => Promise<{ index: number; width: number; height: number }[]>
      }
    }
  }
}
