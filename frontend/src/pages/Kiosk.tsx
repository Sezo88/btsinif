import { useEffect, useRef, useState } from 'react'
import { Sparkles, Cake, Users, WifiOff, Maximize2, Minimize2, X, Mic, Crown } from 'lucide-react'
import { api, fmtTime, type Arrival, type Settings } from '../lib/api'
import { useEngineStatus, useEvents } from '../lib/ws'

const TIPS = [
  'Biliyor muydun? İlk bilgisayar programcısı 1843 yılında Ada Lovelace idi.',
  'İpucu: Ctrl + Z geri alır, Ctrl + Y ileri alır. Kod yazarken en yakın dostundur!',
  'Biliyor muydun? 1 Byte = 8 Bit. Bir harf bellekte genellikle 1 Byte yer kaplar.',
  'Güçlü bir şifre en az 12 karakter olmalı ve hiçbir yerde tekrar kullanılmamalı.',
  'Algoritma, bir problemi çözmek için izlenen adım adım yol haritasıdır.',
  'Yapay zeka, örneklerden örüntüler öğrenerek karar veren matematiksel bir modeldir.',
]

type SpeakEvent = { text: string; envelope: number[]; fps: number; duration: number; arrival?: Arrival }

export default function Kiosk() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [settings, setSettings] = useState<Settings>({ school_name: 'Bilişim Teknolojileri Sınıfı', assistant_name: 'Bilge' })
  const [current, setCurrent] = useState<Arrival | null>(null)
  const [recent, setRecent] = useState<Arrival[]>([])
  const [subtitle, setSubtitle] = useState<string>('')
  const [speaking, setSpeaking] = useState(false)
  const [lastQA, setLastQA] = useState<{ q: string; a: string } | null>(null)
  const [tipIdx, setTipIdx] = useState(0)
  const [now, setNow] = useState(new Date())
  const [isFull, setIsFull] = useState(true)
  const st = useEngineStatus()

  const toggleFull = async () => {
    if (window.pywebview?.api) {
      const r = await window.pywebview.api.toggle_kiosk_fullscreen()
      setIsFull(r.fullscreen)
    } else if (!document.fullscreenElement) {
      await document.documentElement.requestFullscreen().catch(() => {})
      setIsFull(true)
    } else {
      await document.exitFullscreen().catch(() => {})
      setIsFull(false)
    }
  }

  const exitKiosk = () => {
    if (window.pywebview?.api) window.pywebview.api.close_kiosk()
    else window.close()
  }

  const ampRef = useRef(0)
  const envRef = useRef<{ env: number[]; fps: number; t0: number } | null>(null)
  const hideTimer = useRef<number | undefined>(undefined)

  useEffect(() => {
    api.get<Settings>('/api/settings').then(setSettings).catch(() => {})
    api.get<Arrival[]>('/api/arrivals/recent?limit=8').then(setRecent).catch(() => {})
    const clock = setInterval(() => setNow(new Date()), 1000)
    const tip = setInterval(() => setTipIdx(i => (i + 1) % TIPS.length), 14000)
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (window.pywebview?.api) window.pywebview.api.close_kiosk()
        else window.close()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => { clearInterval(clock); clearInterval(tip); window.removeEventListener('keydown', onKey) }
  }, [])

  useEvents(m => {
    if (m.type === 'arrival') {
      const a: Arrival = m.data
      setCurrent(a)
      setSubtitle(a.greeting || `Hoş geldin ${a.first_name}!`)
      if (!a.test) setRecent(r => [a, ...r.filter(x => x.id !== a.id)].slice(0, 8))
      clearTimeout(hideTimer.current)
      hideTimer.current = window.setTimeout(() => setCurrent(null), 11000)
    }
    if (m.type === 'speak') {
      const d: SpeakEvent & { query?: string } = m.data
      setSpeaking(true)
      setSubtitle(d.text)
      if (d.query) setLastQA({ q: d.query, a: d.text })
      envRef.current = { env: d.envelope || [], fps: d.fps || 30, t0: performance.now() }
      if (d.arrival) setCurrent(d.arrival)
    }
    if (m.type === 'speak_end') {
      setSpeaking(false)
      envRef.current = null
    }
    if (m.type === 'voice' && m.data?.last_heard && m.data?.last_reply) {
      setLastQA({ q: m.data.last_heard, a: m.data.last_reply })
    }
  })

  // ---- Ses duyarlı 3B enerji küresi + ses dalgası animasyonu ----
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')!
    let raf = 0

    const N = 260
    const pts = Array.from({ length: N }, (_, i) => {
      const phi = Math.acos(1 - (2 * (i + 0.5)) / N)
      const theta = Math.PI * (1 + Math.sqrt(5)) * i
      return { phi, theta, hue: 185 + (i / N) * 110 }
    })

    const render = (t: number) => {
      const dpr = window.devicePixelRatio || 1
      const w = canvas.clientWidth, h = canvas.clientHeight
      if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
        canvas.width = w * dpr; canvas.height = h * dpr
      }
      ctx.save()
      ctx.scale(dpr, dpr)
      ctx.clearRect(0, 0, w, h)

      // Anlık ses yüksekliği (envelope varsa oradan, yoksa yumuşak nefes)
      let target = 0.08 + 0.04 * Math.sin(t * 0.0025)
      const e = envRef.current
      if (e) {
        if (e.env.length > 0) {
          const idx = Math.floor(((t - e.t0) / 1000) * e.fps)
          target = idx >= 0 && idx < e.env.length ? 0.15 + e.env[idx] * 0.95 : 0.1
        } else {
          target = 0.35 + 0.3 * Math.sin(t * 0.018) * Math.sin(t * 0.007)
        }
      }
      ampRef.current += (target - ampRef.current) * 0.22
      const amp = ampRef.current

      const cx = w / 2, cy = h / 2
      const baseR = Math.min(w, h) * 0.27

      // Dış parıltı
      const glow = ctx.createRadialGradient(cx, cy, baseR * 0.2, cx, cy, baseR * (1.85 + amp * 0.6))
      glow.addColorStop(0, `rgba(56, 189, 248, ${0.28 + amp * 0.35})`)
      glow.addColorStop(0.45, `rgba(129, 140, 248, ${0.18 + amp * 0.22})`)
      glow.addColorStop(0.75, `rgba(217, 70, 239, ${0.08 + amp * 0.12})`)
      glow.addColorStop(1, 'rgba(0,0,0,0)')
      ctx.fillStyle = glow
      ctx.beginPath()
      ctx.arc(cx, cy, baseR * 2.2, 0, Math.PI * 2)
      ctx.fill()

      // Dönen ses halkaları
      for (let ring = 0; ring < 3; ring++) {
        const rr = baseR * (1.12 + ring * 0.16 + amp * 0.22)
        ctx.beginPath()
        for (let a = 0; a <= 120; a++) {
          const ang = (a / 120) * Math.PI * 2
          const wave = Math.sin(ang * (5 + ring * 2) + t * 0.004 * (ring + 1)) * (4 + amp * (26 - ring * 5))
          const r = rr + wave
          const x = cx + Math.cos(ang) * r
          const y = cy + Math.sin(ang) * r
          a === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)
        }
        ctx.closePath()
        ctx.strokeStyle = ring === 0
          ? `rgba(165, 243, 252, ${0.35 + amp * 0.45})`
          : ring === 1
            ? `rgba(167, 139, 250, ${0.24 + amp * 0.3})`
            : `rgba(244, 114, 182, ${0.16 + amp * 0.25})`
        ctx.lineWidth = 2 - ring * 0.4
        ctx.stroke()
      }

      // 3B parçacık küresi
      const rotY = t * 0.00055
      const rotX = Math.sin(t * 0.0003) * 0.35
      const cosY = Math.cos(rotY), sinY = Math.sin(rotY)
      const cosX = Math.cos(rotX), sinX = Math.sin(rotX)

      const projected = pts.map(p => {
        const deform = 1 + amp * 0.38 * Math.sin(p.phi * 5 + t * 0.008) * Math.cos(p.theta * 3 - t * 0.006)
        const r = baseR * (0.92 + amp * 0.18) * deform
        const x0 = r * Math.sin(p.phi) * Math.cos(p.theta)
        const y0 = r * Math.cos(p.phi)
        const z0 = r * Math.sin(p.phi) * Math.sin(p.theta)
        const x1 = x0 * cosY - z0 * sinY
        const z1 = x0 * sinY + z0 * cosY
        const y2 = y0 * cosX - z1 * sinX
        const z2 = y0 * sinX + z1 * cosX
        const scale = 420 / (420 + z2)
        return { x: cx + x1 * scale, y: cy + y2 * scale, z: z2, scale, hue: p.hue }
      }).sort((a, b) => b.z - a.z)

      for (const p of projected) {
        const alpha = Math.max(0.12, Math.min(1, (baseR - p.z) / (baseR * 1.9)))
        const sz = (1.6 + amp * 2.4) * p.scale
        ctx.fillStyle = `hsla(${p.hue}, 95%, ${65 + amp * 20}%, ${alpha})`
        ctx.beginPath()
        ctx.arc(p.x, p.y, sz, 0, Math.PI * 2)
        ctx.fill()
      }

      // Merkez çekirdek
      const core = ctx.createRadialGradient(cx, cy, 2, cx, cy, baseR * (0.55 + amp * 0.25))
      core.addColorStop(0, `rgba(255,255,255,${0.75 + amp * 0.25})`)
      core.addColorStop(0.35, `rgba(103, 232, 249, ${0.45 + amp * 0.35})`)
      core.addColorStop(1, 'rgba(99, 102, 241, 0)')
      ctx.fillStyle = core
      ctx.beginPath()
      ctx.arc(cx, cy, baseR * 0.85, 0, Math.PI * 2)
      ctx.fill()

      ctx.restore()
      raf = requestAnimationFrame(render)
    }
    raf = requestAnimationFrame(render)
    return () => cancelAnimationFrame(raf)
  }, [])

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-[#04050d] text-white flex flex-col justify-between p-10 select-none">
      {/* Arka plan ışık lekeleri */}
      <div className="pointer-events-none absolute -top-40 -left-40 size-[520px] rounded-full bg-indigo-600/15 blur-[130px]" />
      <div className="pointer-events-none absolute -bottom-40 -right-40 size-[520px] rounded-full bg-cyan-500/15 blur-[130px]" />

      {/* Üst bar */}
      <header className="relative z-10 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div className="size-12 rounded-2xl bg-gradient-to-br from-cyan-300 via-indigo-500 to-fuchsia-500 grid place-items-center shadow-lg shadow-indigo-500/30">
            <Sparkles className="size-6 text-white" />
          </div>
          <div>
            <div className="text-xl font-semibold tracking-tight">{String(settings.school_name)}</div>
            <div className="text-sm text-cyan-300/80 flex items-center gap-2">
              <span className="size-2 rounded-full bg-emerald-400 pulse-dot" />
              Yapay Zeka Sınıf Asistanı · <span className="font-semibold text-white">{String(settings.assistant_name)}</span>
              <span className="ml-2 inline-flex items-center gap-1 text-xs text-slate-400"><WifiOff className="size-3" />Yerel Sistem</span>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-5">
          {st?.voice?.listening && (
            <div className="flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3.5 py-1.5 text-xs text-emerald-200">
              <Mic className="size-3.5 animate-pulse" /> Sesli Komut Dinleniyor
            </div>
          )}
          <div className="text-right">
            <div className="text-4xl font-semibold tabular-nums tracking-tight">
              {now.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })}
            </div>
            <div className="text-sm text-slate-400">
              {now.toLocaleDateString('tr-TR', { weekday: 'long', day: 'numeric', month: 'long' })}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={toggleFull} title={isFull ? 'Tam Ekrandan Çık' : 'Tam Ekran Yap'}
              className="flex items-center gap-2 rounded-xl border border-white/15 bg-white/10 hover:bg-white/20 px-3.5 py-2 text-xs font-medium text-slate-200 transition">
              {isFull ? <><Minimize2 className="size-4" />Tam Ekrandan Çık</> : <><Maximize2 className="size-4" />Tam Ekran</>}
            </button>
            <button onClick={exitKiosk} title="Asistan Ekranını Kapat (ESC)"
              className="flex items-center gap-1.5 rounded-xl border border-rose-400/30 bg-rose-500/20 hover:bg-rose-500/35 px-3.5 py-2 text-xs font-medium text-rose-200 transition">
              <X className="size-4" />Kapat
            </button>
          </div>
        </div>
      </header>

      {/* Orta: Yapay zeka küresi + karşılama */}
      <div className="relative z-10 flex-1 grid grid-cols-12 items-center gap-6 my-2">
        <div className="col-span-6 h-full min-h-[360px] relative flex items-center justify-center">
          <canvas ref={canvasRef} className="w-full h-full max-h-[560px]" />
          {/* Büyük Durum Göstergesi: Ne zaman konuşulacağını net gösterir */}
          <div className="pointer-events-none absolute bottom-2 inset-x-4 flex flex-col items-center gap-2">
            {speaking ? (
              <div className="flex items-center gap-3 rounded-2xl border-2 border-cyan-300/60 bg-cyan-500/20 backdrop-blur-md px-6 py-3 shadow-2xl shadow-cyan-500/30">
                <span className="size-3.5 rounded-full bg-cyan-300 animate-ping" />
                <div className="text-left">
                  <div className="text-base font-bold uppercase tracking-wider text-cyan-100">🔊 {String(settings.assistant_name)} Konuşuyor…</div>
                  <div className="text-xs text-cyan-200/80">Lütfen bitmesini bekleyin</div>
                </div>
              </div>
            ) : st?.voice?.listening ? (
              st.voice.state === 'hearing' ? (
                <div className="flex items-center gap-3 rounded-2xl border-2 border-amber-300/70 bg-amber-500/20 backdrop-blur-md px-6 py-3 shadow-2xl shadow-amber-500/30">
                  <Mic className="size-6 text-amber-300 animate-bounce" />
                  <div className="text-left">
                    <div className="text-base font-bold uppercase tracking-wider text-amber-100">👂 Sizi Duyuyorum, Devam Edin…</div>
                    <div className="text-sm text-white font-medium">“{st.voice.partial}…”</div>
                  </div>
                </div>
              ) : st.voice.state === 'thinking' ? (
                <div className="flex items-center gap-3 rounded-2xl border-2 border-violet-300/60 bg-violet-500/20 backdrop-blur-md px-6 py-3">
                  <span className="size-3.5 rounded-full bg-violet-300 animate-ping" />
                  <div className="text-base font-bold uppercase tracking-wider text-violet-100">💭 Düşünüyor…</div>
                </div>
              ) : (
                <div className="flex items-center gap-3 rounded-2xl border-2 border-emerald-400/70 bg-emerald-500/20 backdrop-blur-md px-6 py-3 shadow-2xl shadow-emerald-500/25">
                  <div className="relative grid place-items-center">
                    <span className="absolute size-8 rounded-full bg-emerald-400/40 animate-ping" />
                    <Mic className="relative size-6 text-emerald-300" />
                  </div>
                  <div className="text-left">
                    <div className="text-lg font-bold uppercase tracking-wider text-emerald-200">🎙️ ŞİMDİ KONUŞABİLİRSİNİZ — SİZİ DİNLİYORUM</div>
                    <div className="text-xs text-emerald-100/80">Sorunuzu yüksek ve net sesle söyleyin</div>
                  </div>
                </div>
              )
            ) : (
              <span className="inline-flex items-center gap-2 rounded-full border border-indigo-400/20 bg-indigo-400/5 px-4 py-1.5 text-xs uppercase tracking-widest text-indigo-200">
                <span className="size-2 rounded-full bg-indigo-400" />
                {String(settings.assistant_name)} Kapıyı İzliyor (Mikrofon Kapalı)
              </span>
            )}
          </div>
        </div>

        <div className="col-span-6 pr-6">
          {current ? (
            <div key={`${current.id}-${current.ts}`} className="name-in space-y-5">
              {current.birthday ? (
                <div className="inline-flex items-center gap-2 rounded-full bg-amber-400/15 border border-amber-300/30 px-4 py-1.5 text-amber-200 text-sm font-medium">
                  <Cake className="size-4" /> İyi ki doğdun!
                </div>
              ) : current.role === 'teacher' ? (
                <div className="inline-flex items-center gap-2 rounded-full bg-amber-400/20 border border-amber-300/50 px-5 py-1.5 text-amber-200 text-sm font-semibold shadow-lg shadow-amber-500/20">
                  <Crown className="size-4 text-amber-300" /> Bilişim Sınıfının Hükümdarı · {current.title || 'Efsane Öğretmenimiz'}
                </div>
              ) : (
                <div className="inline-flex items-center gap-2 rounded-full bg-emerald-400/10 border border-emerald-300/20 px-4 py-1.5 text-emerald-200 text-sm">
                  Hoş Geldin · Sınıf {current.class_name}
                </div>
              )}

              <h1 className="text-6xl font-bold tracking-tight shimmer-text leading-tight">
                {current.full_name}
              </h1>

              <p className={`text-2xl text-slate-200 font-light leading-relaxed ${speaking ? 'caret' : ''}`}>
                “{subtitle || current.greeting}”
              </p>

              {(current.class_total ?? 0) > 0 && (
                <div className="pt-2 flex items-center gap-4 text-sm text-slate-300">
                  <Users className="size-5 text-cyan-300" />
                  <span>{current.class_name} sınıfından bugün gelen: <strong className="text-white">{current.class_count} / {current.class_total}</strong></span>
                  <div className="flex-1 max-w-xs h-2 rounded-full bg-white/10 overflow-hidden">
                    <div className="h-full bg-gradient-to-r from-cyan-400 to-indigo-500 transition-all duration-700"
                      style={{ width: `${Math.min(100, ((current.class_count || 0) / (current.class_total || 1)) * 100)}%` }} />
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-5 float-y">
              <div className="inline-flex items-center gap-2 rounded-full bg-white/5 border border-white/10 px-4 py-1.5 text-cyan-200 text-sm">
                Bilişim Teknolojileri ve Yazılım
              </div>
              <h1 className="text-5xl font-bold tracking-tight leading-tight">
                Merhaba! Ben <span className="shimmer-text">{String(settings.assistant_name)}</span>.
              </h1>
              <p className="text-2xl text-slate-300 font-light leading-relaxed">
                {speaking
                  ? <span className="caret">“{subtitle}”</span>
                  : st?.voice?.state === 'hearing' && st.voice.partial
                    ? <span className="text-amber-200 font-normal">🎤 Duyulan: “{st.voice.partial}…”</span>
                    : lastQA
                      ? <span><span className="text-sm text-cyan-300 block mb-1">Son Soru: “{lastQA.q}”</span>“{lastQA.a}”</span>
                      : 'Sınıfa hoş geldiniz! Kapıdan girdiğinizde sizi tanıyıp yoklamanızı otomatik alacağım.'}
              </p>
              <div className="rounded-2xl border border-white/10 bg-white/[.03] p-5 text-base text-cyan-100/90">
                💡 {TIPS[tipIdx]}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Alt bar: Son gelenler (fotoğrafsız - sadece isim, sınıf, saat) */}
      <footer className="relative z-10">
        <div className="text-xs uppercase tracking-widest text-slate-500 mb-2">Son Giriş Yapanlar</div>
        <div className="flex items-center gap-3 overflow-hidden">
          {!recent.length && <div className="text-sm text-slate-500">Henüz giriş yapılmadı</div>}
          {recent.map(a => (
            <div key={`${a.id}-${a.ts}`} className="fade-up flex items-center gap-3 rounded-2xl border border-white/10 bg-white/[.04] backdrop-blur px-4 py-2.5 shrink-0">
              <div className="size-9 rounded-xl bg-gradient-to-br from-cyan-400/30 to-indigo-500/30 border border-cyan-300/30 grid place-items-center font-bold text-sm text-cyan-100">
                {a.first_name?.[0] || a.full_name[0]}
              </div>
              <div>
                <div className="text-sm font-medium text-white">{a.first_name || a.full_name}</div>
                <div className="text-[11px] text-slate-400">{a.class_name} · {fmtTime(a.ts)}</div>
              </div>
            </div>
          ))}
        </div>
      </footer>
    </div>
  )
}
