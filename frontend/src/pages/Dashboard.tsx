import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Users, ScanFace, CalendarCheck, UserX, Cpu, Volume2, ArrowRight, Megaphone, Mic, MicOff, MessageSquare } from 'lucide-react'
import { api, fmtTime, type Arrival } from '../lib/api'
import { useEngineStatus, useEvents } from '../lib/ws'
import { Avatar, Badge, Button, Card, PageHeader, useToast } from '../components/ui'

type Stats = { students: number; enrolled: number; classes: number; today: number; unknowns: number; recent: Arrival[] }

export default function Dashboard() {
  const [s, setS] = useState<Stats | null>(null)
  const [say, setSay] = useState('')
  const [ask, setAsk] = useState('')
  const [lastReply, setLastReply] = useState<string | null>(null)
  const st = useEngineStatus()
  const toast = useToast()
  const load = () => api.get<Stats>('/api/stats').then(setS).catch(() => {})
  useEffect(() => { load() }, [])
  useEvents(m => {
    if (m.type === 'arrival' || m.type === 'unknown') load()
    if (m.type === 'voice' && m.data?.last_reply) setLastReply(m.data.last_reply)
  })

  const cards = [
    { label: 'Toplam Öğrenci', value: s?.students, sub: `${s?.classes ?? 0} sınıf`, icon: Users, c: 'from-sky-500/20 to-cyan-500/5 text-sky-300' },
    { label: 'Yüzü Kayıtlı', value: s?.enrolled, sub: s ? `%${s.students ? Math.round(s.enrolled / s.students * 100) : 0} tamamlandı` : '', icon: ScanFace, c: 'from-violet-500/20 to-fuchsia-500/5 text-violet-300' },
    { label: 'Bugün Gelen', value: s?.today, sub: 'farklı öğrenci', icon: CalendarCheck, c: 'from-emerald-500/20 to-teal-500/5 text-emerald-300' },
    { label: 'Bilinmeyen Yüz', value: s?.unknowns, sub: 'eşleştirme bekliyor', icon: UserX, c: 'from-amber-500/20 to-orange-500/5 text-amber-300' },
  ]

  const speak = async () => {
    if (!say.trim()) return
    await api.post('/api/assistant/say', { text: say })
    setSay('')
    toast('ok', 'Asistan konuşuyor')
  }

  const askAssistant = async (q?: string) => {
    const text = (q ?? ask).trim()
    if (!text) return
    const r = await api.post<{ reply: string }>('/api/assistant/ask', { text })
    setLastReply(r.reply)
    if (!q) setAsk('')
  }

  const listening = Boolean(st?.voice?.listening)
  const toggleMic = async () => {
    const r = await api.post<{ listening: boolean; error: string | null }>('/api/voice/listen', { enable: !listening })
    if (r.error) toast('err', r.error)
    else toast(r.listening ? 'ok' : 'warn', r.listening ? 'Mikrofon dinleme açıldı' : 'Mikrofon dinleme kapatıldı')
  }

  return (
    <div className="fade-up">
      <PageHeader title="Gösterge Paneli" subtitle={new Date().toLocaleDateString('tr-TR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}>
        <Button variant={listening ? 'primary' : 'soft'} onClick={toggleMic}>
          {listening ? <><Mic className="size-4 animate-pulse" />Mikrofon Açık (Kapat)</> : <><MicOff className="size-4" />Sesli Dinlemeyi Aç</>}
        </Button>
        <Button variant="soft" onClick={() => api.post('/api/assistant/test').then(() => toast('ok', 'Deneme karşılaması gönderildi'))}><Volume2 className="size-4" />Karşılamayı Dene</Button>
      </PageHeader>

      <div className="grid grid-cols-4 gap-4 mb-6">
        {cards.map(c => (
          <Card key={c.label} className="p-5 relative overflow-hidden">
            <div className={`absolute inset-0 bg-gradient-to-br ${c.c.split(' ').slice(0, 2).join(' ')} opacity-60`} />
            <div className="relative">
              <c.icon className={`size-5 ${c.c.split(' ')[2]}`} />
              <div className="mt-4 text-3xl font-semibold text-white">{c.value ?? '–'}</div>
              <div className="text-sm text-slate-300">{c.label}</div>
              <div className="text-xs text-slate-500 mt-0.5">{c.sub}</div>
            </div>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card className="col-span-2 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-white">Bugün Gelenler</h2>
            <Link to="/yoklama" className="text-xs text-indigo-300 hover:text-indigo-200 flex items-center gap-1">Yoklama & Gelmeyenler <ArrowRight className="size-3" /></Link>
          </div>
          {!s?.recent.length && <p className="text-sm text-slate-500 py-10 text-center">Henüz giriş yok. Öğrenciler kapıdan girdikçe burada görünecek.</p>}
          <div className="space-y-1.5 max-h-[420px] overflow-y-auto pr-1">
            {s?.recent.map(a => (
              <div key={a.id} className="fade-up flex items-center gap-3 rounded-xl px-3 py-2 hover:bg-white/[.03]">
                <Avatar src={a.snapshot || a.face} name={a.full_name} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm text-white truncate">{a.full_name}</div>
                  <div className="text-xs text-slate-500">{a.class_name}</div>
                </div>
                {a.similarity != null && <Badge color="indigo">%{Math.round(a.similarity * 100)}</Badge>}
                <span className="text-sm tabular-nums text-slate-300 w-14 text-right">{fmtTime(a.ts)}</span>
              </div>
            ))}
          </div>
        </Card>

        <div className="space-y-4">
          <Card className="p-5">
            <div className="flex items-center justify-between mb-2">
              <h2 className="font-semibold text-white flex items-center gap-2"><MessageSquare className="size-4 text-cyan-300" />Asistanla Sohbet & Yoklama</h2>
              {listening && (
                <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                  st?.voice?.state === 'hearing'
                    ? 'bg-amber-500/20 text-amber-200 border border-amber-400/40'
                    : st?.voice?.state === 'speaking'
                      ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-400/40'
                      : 'bg-emerald-500/20 text-emerald-200 border border-emerald-400/40'
                }`}>
                  <span className="size-1.5 rounded-full bg-current animate-ping" />
                  {st?.voice?.state === 'hearing' ? 'Sizi Duyuyor…' : st?.voice?.state === 'speaking' ? 'Konuşuyor (Bekleyin)' : 'Şimdi Konuşun'}
                </span>
              )}
            </div>
            {listening && (
              <div className={`mb-3 rounded-xl border px-3 py-2 text-xs font-medium ${
                st?.voice?.state === 'hearing'
                  ? 'border-amber-400/40 bg-amber-500/10 text-amber-100'
                  : st?.voice?.state === 'speaking'
                    ? 'border-cyan-400/30 bg-cyan-500/10 text-cyan-100'
                    : 'border-emerald-400/30 bg-emerald-500/10 text-emerald-100'
              }`}>
                <div className="flex items-center justify-between gap-2">
                  <span>
                    {st?.voice?.state === 'hearing'
                      ? `👂 Duyulan: “${st.voice.partial}…”`
                      : st?.voice?.state === 'speaking'
                        ? '🔊 Asistan konuşuyor, bitince konuşabilirsiniz…'
                        : '🎙️ Mikrofon hazır — şimdi konuşabilirsiniz!'}
                  </span>
                  {st?.voice?.mic && <span className="text-[10px] text-slate-400 truncate max-w-[160px]" title={st.voice.mic}>{st.voice.mic}</span>}
                </div>
              </div>
            )}
            <p className="text-xs text-slate-400 mb-3">Muhabbet edebilir, ders programını, fıkra/bilmece veya yoklamayı sorabilirsiniz:</p>
            <div className="flex flex-wrap gap-1.5 mb-3">
              <button onClick={() => askAssistant('Ben kimim?')} className="rounded-lg bg-amber-500/15 hover:bg-amber-500/25 border border-amber-400/30 px-2.5 py-1 text-xs text-amber-200 font-medium">👑 Ben kimim?</button>
              <button onClick={() => askAssistant('Bana biraz yağ çek')} className="rounded-lg bg-amber-500/15 hover:bg-amber-500/25 border border-amber-400/30 px-2.5 py-1 text-xs text-amber-200 font-medium">✨ Bana yağ çek</button>
              <button onClick={() => askAssistant('Bize bir fıkra anlat')} className="rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 px-2.5 py-1 text-xs text-cyan-200">😄 Fıkra anlat</button>
              <button onClick={() => askAssistant('Şimdi hangi ders var?')} className="rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 px-2.5 py-1 text-xs text-cyan-200">Şimdi hangi ders var?</button>
              <button onClick={() => askAssistant('Gelmeyen kim var?')} className="rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 px-2.5 py-1 text-xs text-cyan-200">Gelmeyen kim var?</button>
            </div>
            <div className="flex gap-2">
              <input value={ask} onChange={e => setAsk(e.target.value)} onKeyDown={e => e.key === 'Enter' && askAssistant()}
                placeholder="Sohbet et veya soru sor (Örn: Yapay zeka nedir?)" className="flex-1 h-9 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-xs outline-none focus:border-indigo-400/50" />
              <Button size="sm" onClick={() => askAssistant()} disabled={!ask.trim()}>Gönder</Button>
            </div>
            {(lastReply || st?.voice?.last_reply) && (
              <div className="mt-3 rounded-xl bg-cyan-500/10 border border-cyan-400/20 p-2.5 text-xs text-cyan-100 leading-relaxed">
                🤖 {lastReply || st?.voice?.last_reply}
              </div>
            )}
          </Card>

          <Card className="p-5">
            <h2 className="font-semibold text-white mb-3 flex items-center gap-2"><Cpu className="size-4 text-indigo-300" />Tanıma Motoru</h2>
            <dl className="text-sm space-y-2">
              <Row k="Durum" v={st?.paused ? 'Gizlilik modu' : { running: 'Çalışıyor', loading: 'Yükleniyor', stopped: 'Durdu', error: 'Hata' }[st?.state || 'stopped']} />
              <Row k="Hızlandırıcı" v={{ CUDA: 'NVIDIA GPU (CUDA)', Dml: 'GPU (DirectML)', CPU: 'İşlemci (CPU)' }[st?.provider?.replace('ExecutionProvider', '') || ''] || st?.provider || '–'} />
              <Row k="Hız" v={st ? `${st.fps} fps · ${st.latency_ms} ms` : '–'} />
              <Row k="Galeri" v={`${st?.gallery ?? 0} öğrenci`} />
            </dl>
            {st?.error && <p className="mt-3 text-xs text-rose-300 bg-rose-500/10 rounded-lg p-2">{st.error}</p>}
          </Card>

          <Card className="p-5">
            <h2 className="font-semibold text-white mb-3 flex items-center gap-2"><Megaphone className="size-4 text-fuchsia-300" />Asistana Duyuru Söylet</h2>
            <textarea value={say} onChange={e => setSay(e.target.value)} rows={2} placeholder="Örn: Arkadaşlar, bilgisayarlarınızı açıp derse hazırlanın."
              className="w-full resize-none rounded-xl bg-ink-950/60 border border-white/10 px-3 py-2 text-sm outline-none focus:border-indigo-400/50" />
            <Button className="w-full mt-2" onClick={speak} disabled={!say.trim()}>Seslendir</Button>
          </Card>
        </div>
      </div>
    </div>
  )
}

const Row = ({ k, v }: { k: string; v: string }) => (
  <div className="flex justify-between"><dt className="text-slate-500">{k}</dt><dd className="text-slate-200">{v}</dd></div>
)
