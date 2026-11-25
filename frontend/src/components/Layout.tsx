import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { LayoutDashboard, Camera, Users, ClipboardCheck, CalendarClock, UserX, Settings, MonitorUp, ShieldCheck, Sparkles, Maximize2, Minimize2, Mic, MicOff, X } from 'lucide-react'
import { api } from '../lib/api'
import { useConnected, useEngineStatus } from '../lib/ws'
import { useToast } from './ui'

const NAV = [
  { to: '/', label: 'Gösterge', icon: LayoutDashboard, end: true },
  { to: '/canli', label: 'Kamera & Tanıma', icon: Camera },
  { to: '/ogrenciler', label: 'Öğrenciler', icon: Users },
  { to: '/yoklama', label: 'Yoklama', icon: ClipboardCheck },
  { to: '/program', label: 'Ders Programı', icon: CalendarClock },
  { to: '/bilinmeyenler', label: 'Bilinmeyenler', icon: UserX },
  { to: '/ayarlar', label: 'Ayarlar', icon: Settings },
]

export async function openKiosk(toast: ReturnType<typeof useToast>) {
  if (window.pywebview?.api) {
    try {
      const s = await fetch('/api/settings').then(r => r.json())
      const r = await window.pywebview.api.open_kiosk(Number(s.kiosk_screen), true)
      toast('ok', r.count > 1 ? `Asistan ekranı ${r.screen + 1}. ekranda açıldı` : 'Asistan ekranı açıldı (sağ üstteki butonlarla tam ekrandan çıkabilir veya kapatabilirsiniz)')
    } catch (e) { toast('err', String(e)) }
  } else {
    window.open('/#/kiosk', 'kiosk', 'popup,width=1280,height=760')
  }
}

export async function closeKiosk(toast: ReturnType<typeof useToast>) {
  if (window.pywebview?.api) {
    await window.pywebview.api.close_kiosk()
    toast('ok', 'Akıllı tahta penceresi kapatıldı')
  }
}

export default function Layout() {
  const connected = useConnected()
  const st = useEngineStatus()
  const toast = useToast()
  const [full, setFull] = useState(false)
  const [kioskOpen, setKioskOpen] = useState(false)
  const stateLabel = { running: 'Tanıma aktif', loading: 'Yükleniyor…', stopped: 'Durduruldu', error: 'Hata' }[st?.state || 'stopped']
  const stateColor = st?.paused ? 'bg-amber-400' : { running: 'bg-emerald-400', loading: 'bg-sky-400', stopped: 'bg-slate-500', error: 'bg-rose-500' }[st?.state || 'stopped']
  const listening = Boolean(st?.voice?.listening)

  const toggleMainFull = async () => {
    if (window.pywebview?.api) {
      const r = await window.pywebview.api.toggle_main_fullscreen()
      setFull(r.fullscreen)
    } else if (!document.fullscreenElement) {
      await document.documentElement.requestFullscreen().catch(() => {})
      setFull(true)
    } else {
      await document.exitFullscreen().catch(() => {})
      setFull(false)
    }
  }

  const toggleVoice = async () => {
    try {
      const r = await api.post<{ listening: boolean; error: string | null }>('/api/voice/listen', { enable: !listening })
      if (r.error) toast('err', r.error)
      else toast(r.listening ? 'ok' : 'warn', r.listening ? 'Sesli dinleme açıldı ("6/A gelmeyen kim var?" diye sorabilirsiniz)' : 'Sesli dinleme kapatıldı')
    } catch (e) { toast('err', (e as Error).message) }
  }

  return (
    <div className="flex h-full">
      <aside className="w-64 shrink-0 border-r border-white/5 bg-ink-950/60 flex flex-col">
        <div className="px-5 pt-6 pb-6 flex items-center gap-3">
          <div className="relative size-10 rounded-2xl bg-gradient-to-br from-cyan-300 via-indigo-500 to-violet-600 grid place-items-center shadow-lg shadow-indigo-500/30">
            <Sparkles className="size-5 text-white" />
          </div>
          <div className="flex-1 min-w-0">
            <div className="font-semibold text-white leading-tight">BT Sınıf</div>
            <div className="text-xs text-slate-400">Akıllı Kapı Asistanı</div>
          </div>
          <button onClick={toggleMainFull} title={full ? 'Tam ekrandan çık' : 'Tam ekran yap'}
            className="size-8 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 grid place-items-center transition">
            {full ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
          </button>
        </div>

        <nav className="flex-1 px-3 space-y-1">
          {NAV.map(n => (
            <NavLink key={n.to} to={n.to} end={n.end}
              className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors ${isActive ? 'bg-gradient-to-r from-indigo-500/20 to-violet-500/10 text-white border border-indigo-400/20' : 'text-slate-400 hover:text-slate-200 hover:bg-white/5 border border-transparent'}`}>
              <n.icon className="size-4.5" />{n.label}
            </NavLink>
          ))}
        </nav>

        <div className="p-3 space-y-2.5">
          {/* Sesli Dinleme Aç/Kapat */}
          <button onClick={toggleVoice}
            className={`w-full flex items-center gap-3 rounded-xl border px-3 py-2.5 text-left transition ${
              !listening
                ? 'border-white/10 bg-white/[.03] text-slate-300 hover:bg-white/[.06]'
                : st?.voice?.state === 'hearing'
                  ? 'border-amber-400/60 bg-amber-500/20 text-white shadow-lg shadow-amber-500/10'
                  : st?.voice?.state === 'speaking'
                    ? 'border-cyan-400/50 bg-cyan-500/15 text-white'
                    : 'border-emerald-400/50 bg-emerald-500/15 text-white shadow-lg shadow-emerald-500/10'
            }`}>
            <div className={`size-8 rounded-lg grid place-items-center ${
              !listening ? 'bg-white/5 text-slate-400' : st?.voice?.state === 'hearing' ? 'bg-amber-400 text-ink-950' : st?.voice?.state === 'speaking' ? 'bg-cyan-400 text-ink-950' : 'bg-emerald-400 text-ink-950'
            }`}>
              {listening ? <Mic className="size-4 animate-pulse" /> : <MicOff className="size-4" />}
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-xs font-semibold">
                {!listening
                  ? 'Sesli Dinleme Kapalı'
                  : st?.voice?.state === 'hearing'
                    ? '👂 Sizi Duyuyor…'
                    : st?.voice?.state === 'speaking'
                      ? '🔊 Asistan Konuşuyor'
                      : st?.voice?.state === 'thinking'
                        ? '💭 Düşünüyor…'
                        : '🎙️ Şimdi Konuşabilirsiniz'}
              </div>
              <div className="text-[11px] text-slate-300 truncate">
                {!listening
                  ? 'Açmak için tıklayın'
                  : st?.voice?.partial
                    ? `“${st.voice.partial}…”`
                    : st?.voice?.last_heard
                      ? `Son: “${st.voice.last_heard}”`
                      : 'Sizi dinliyor…'}
              </div>
            </div>
          </button>

          {/* Akıllı Tahta Yansıt / Kapat */}
          <div className="flex gap-1.5">
            <button onClick={() => { openKiosk(toast); setKioskOpen(true) }}
              className="flex-1 group relative overflow-hidden rounded-xl p-[1px] bg-gradient-to-r from-cyan-400 via-indigo-500 to-fuchsia-500">
              <div className="flex items-center gap-2.5 rounded-[11px] bg-ink-900 px-3 py-2.5 group-hover:bg-ink-900/80 transition">
                <MonitorUp className="size-4.5 text-cyan-300 shrink-0" />
                <div className="text-left min-w-0">
                  <div className="text-xs font-medium text-white truncate">Akıllı Tahtaya Yansıt</div>
                  <div className="text-[10px] text-slate-400">Asistan animasyonu</div>
                </div>
              </div>
            </button>
            {kioskOpen && (
              <button onClick={() => { closeKiosk(toast); setKioskOpen(false) }} title="Akıllı Tahta Penceresini Kapat"
                className="px-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 grid place-items-center">
                <X className="size-4" />
              </button>
            )}
          </div>

          <div className="rounded-xl border border-white/5 bg-white/[.02] p-3 text-xs space-y-2">
            <div className="flex items-center gap-2 text-slate-300">
              <span className={`size-2 rounded-full ${stateColor} ${st?.state === 'running' ? 'pulse-dot' : ''}`} />
              {st?.paused ? 'Gizlilik modu' : stateLabel}
              {st?.state === 'running' && <span className="ml-auto text-slate-500">{st.fps} fps</span>}
            </div>
            <div className="flex items-center gap-2 text-slate-500">
              <ShieldCheck className="size-3.5 text-emerald-400" /> Çevrimdışı · yalnızca bu bilgisayar
            </div>
            {!connected && <div className="text-rose-400">Sunucu bağlantısı yok…</div>}
          </div>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-[1400px] mx-auto px-8 py-8"><Outlet /></div>
      </main>
    </div>
  )
}
