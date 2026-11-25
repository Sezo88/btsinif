import { useEffect, useRef, useState } from 'react'
import { Play, Square, EyeOff, Eye, Activity, Gauge } from 'lucide-react'
import { api, fmtTime, type Arrival, type TrackItem } from '../lib/api'
import { useEngineStatus, useEvents } from '../lib/ws'
import { Avatar, Badge, Button, Card, PageHeader } from '../components/ui'

const COLORS: Record<TrackItem['state'], string> = {
  known: '#34d399', analyzing: '#60a5fa', unknown: '#f87171', lowq: '#64748b',
}
const LABEL: Record<TrackItem['state'], string> = {
  known: '', analyzing: 'Analiz ediliyor…', unknown: 'Tanınmıyor', lowq: 'Yaklaş / kameraya bak',
}

export default function Live() {
  const st = useEngineStatus()
  const [tracks, setTracks] = useState<TrackItem[]>([])
  const [feed, setFeed] = useState<Arrival[]>([])
  const [streamKey, setStreamKey] = useState(Date.now())
  const [debug, setDebug] = useState(false)
  const [aspect, setAspect] = useState(9 / 16)
  const VH = 1000 * aspect
  const lastTrack = useRef(0)

  useEffect(() => { api.get<Arrival[]>('/api/arrivals/recent?limit=20').then(setFeed).catch(() => {}) }, [])
  useEffect(() => { if (st?.state === 'running') setStreamKey(Date.now()) }, [st?.state])
  useEffect(() => {
    const t = setInterval(() => { if (Date.now() - lastTrack.current > 800) setTracks([]) }, 500)
    return () => clearInterval(t)
  }, [])

  useEvents(m => {
    if (m.type === 'tracks') { lastTrack.current = Date.now(); setTracks(m.data.items); setAspect(m.data.h / m.data.w) }
    if (m.type === 'arrival' && !m.data.test) setFeed(f => [m.data, ...f].slice(0, 30))
  })

  const running = st?.state === 'running'

  return (
    <div className="fade-up">
      <PageHeader title="Kamera & Tanıma" subtitle="Canlı görüntü yalnızca bu ekranda görünür, kaydedilmez.">
        <Button variant="ghost" size="sm" onClick={() => setDebug(d => !d)}><Gauge className="size-4" />{debug ? 'Detayları gizle' : 'Detaylar'}</Button>
        {running && (
          <Button variant="soft" onClick={() => api.post(`/api/engine/pause?value=${!st?.paused}`)}>
            {st?.paused ? <><Eye className="size-4" />Kamerayı Aç</> : <><EyeOff className="size-4" />Gizlilik Modu</>}
          </Button>
        )}
        {running || st?.state === 'loading'
          ? <Button variant="danger" onClick={() => api.post('/api/engine/stop')}><Square className="size-4" />Durdur</Button>
          : <Button onClick={() => api.post('/api/engine/start')}><Play className="size-4" />Başlat</Button>}
      </PageHeader>

      <div className="grid grid-cols-[1fr_340px] gap-4">
        <Card className="p-2 overflow-hidden">
          <div className="relative aspect-video rounded-xl overflow-hidden bg-black">
            {running
              ? <>
                  <img key={streamKey} src={`/api/stream?k=${streamKey}`} className="absolute inset-0 w-full h-full object-contain" />
                  <svg className="absolute inset-0 w-full h-full" viewBox={`0 0 1000 ${VH}`} preserveAspectRatio="xMidYMid meet">
                    {!st?.paused && tracks.map(t => {
                      const [x1, y1, x2, y2] = t.box
                      const X = x1 * 1000, Y = y1 * VH, W = (x2 - x1) * 1000, H = (y2 - y1) * VH
                      const c = COLORS[t.state]
                      const label = t.state === 'known' ? `${t.name}` : LABEL[t.state]
                      return (
                        <g key={t.id}>
                          <rect x={X} y={Y} width={W} height={H} rx={10} fill="none" stroke={c} strokeWidth={2.5} />
                          <rect x={X} y={Y - 26} width={Math.max(W, label.length * 7.4 + 60)} height={22} rx={6} fill={c} fillOpacity={0.9} />
                          <text x={X + 7} y={Y - 10} fontSize={13} fontWeight={600} fill="#0b0d17">
                            {label}{t.state === 'known' ? `  ·  ${t.class_name}  ·  %${Math.round(t.sim * 100)}` : ''}
                          </text>
                          {debug && t.q && (
                            <text x={X} y={Y + H + 16} fontSize={11} fill="#cbd5e1">
                              boyut {Math.round(t.q.size)} · netlik {Math.round(t.q.blur)} · açı {t.q.yaw} · benzerlik {t.sim}
                            </text>
                          )}
                        </g>
                      )
                    })}
                  </svg>
                  {st?.paused && <div className="absolute inset-0 grid place-items-center text-slate-300"><div className="text-center"><EyeOff className="size-10 mx-auto mb-2" />Gizlilik modu – tanıma durduruldu</div></div>}
                </>
              : <div className="absolute inset-0 grid place-items-center text-slate-500 text-sm">
                  {st?.state === 'loading' ? 'Modeller ve kamera yükleniyor…' : st?.error ? <span className="text-rose-300">{st.error}</span> : 'Kamera kapalı'}
                </div>}
          </div>
          <div className="flex items-center gap-4 px-3 py-2.5 text-xs text-slate-400">
            <span className="flex items-center gap-1.5"><Activity className="size-3.5" />{st?.fps ?? 0} fps</span>
            <span>{st?.latency_ms ?? 0} ms / kare</span>
            <span>{st?.provider?.replace('ExecutionProvider', '') || '–'}</span>
            <span className="ml-auto flex items-center gap-3">
              {Object.entries(COLORS).map(([k, c]) => <span key={k} className="flex items-center gap-1"><span className="size-2 rounded-full" style={{ background: c }} />{{ known: 'Tanındı', analyzing: 'Analiz', unknown: 'Bilinmeyen', lowq: 'Düşük kalite' }[k]}</span>)}
            </span>
          </div>
        </Card>

        <Card className="p-4 flex flex-col max-h-[calc(100vh-160px)]">
          <h2 className="font-semibold text-white mb-3">Canlı Girişler</h2>
          <div className="space-y-2 overflow-y-auto flex-1">
            {!feed.length && <p className="text-sm text-slate-500 text-center py-8">Bugün henüz giriş yok</p>}
            {feed.map(a => (
              <div key={`${a.id}-${a.ts}`} className="fade-up flex items-center gap-3 rounded-xl bg-white/[.03] p-2.5">
                <Avatar src={a.snapshot || a.face} name={a.full_name} size={44} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm text-white truncate">{a.full_name}</div>
                  <div className="text-xs text-slate-500 flex gap-2">{a.class_name} {a.birthday && <Badge color="amber">🎂 Doğum günü</Badge>}</div>
                </div>
                <div className="text-right">
                  <div className="text-xs tabular-nums text-slate-300">{fmtTime(a.ts)}</div>
                  {a.similarity != null && <div className="text-[11px] text-indigo-300">%{Math.round(a.similarity * 100)}</div>}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  )
}
