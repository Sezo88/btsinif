import { useEffect, useState } from 'react'
import { Download, Check, X, Volume2, UserX, UserCheck } from 'lucide-react'
import { api, fmtTime, todayISO, type AttendanceRow, type ClassInfo } from '../lib/api'
import { useEvents } from '../lib/ws'
import { Avatar, Badge, Button, Card, PageHeader, useToast } from '../components/ui'

export default function Attendance() {
  const toast = useToast()
  const [classes, setClasses] = useState<ClassInfo[]>([])
  const [cls, setCls] = useState('')
  const [day, setDay] = useState(todayISO())
  const [rows, setRows] = useState<AttendanceRow[]>([])
  const [filter, setFilter] = useState<'all' | 'absent' | 'present'>('all')

  useEffect(() => {
    Promise.all([
      api.get<ClassInfo[]>('/api/classes'),
      api.get<{ current: { active_class: string | null } }>('/api/schedule').catch(() => ({ current: { active_class: null } })),
    ]).then(([c, sch]) => {
      const onlyStudents = c.filter(x => x.name !== 'ÖĞRETMEN' && x.role !== 'teacher')
      setClasses(onlyStudents)
      const activeCls = sch.current?.active_class
      const pick = (activeCls && onlyStudents.some(x => x.name === activeCls)) ? activeCls : (onlyStudents[0]?.name || '')
      setCls(x => x || pick)
    })
  }, [])
  const load = () => { if (cls) api.get<AttendanceRow[]>(`/api/attendance?class_name=${encodeURIComponent(cls)}&day=${day}`).then(setRows) }
  useEffect(load, [cls, day])
  useEvents(m => { if (m.type === 'arrival' && m.data.class_name === cls && day === todayISO()) load() })

  const mark = async (r: AttendanceRow, present: boolean) => {
    await api.post('/api/attendance/mark', { student_id: r.id, day, present })
    load()
  }

  const speakAbsent = async () => {
    const r = await api.post<{ reply: string }>('/api/assistant/ask', { text: `${cls} gelmeyen kim var`, class_name: cls })
    toast('ok', r.reply)
  }

  const presentRows = rows.filter(r => r.first_ts)
  const absentRows = rows.filter(r => !r.first_ts)
  const shown = filter === 'absent' ? absentRows : filter === 'present' ? presentRows : rows

  return (
    <div className="fade-up">
      <PageHeader title="Yoklama" subtitle="Sınıf bazlı otomatik yoklama. Derse girdiğinizde gelmeyenleri anında görebilir veya sesli okutabilirsiniz.">
        <Button variant="soft" onClick={speakAbsent} disabled={!cls}>
          <Volume2 className="size-4 text-cyan-300" />Gelmeyenleri Sesli Oku
        </Button>
        <input type="date" value={day} onChange={e => setDay(e.target.value)}
          className="h-10 rounded-xl bg-white/[.03] border border-white/10 px-3 text-sm outline-none [color-scheme:dark]" />
        <a href={`/api/attendance/export?class_name=${encodeURIComponent(cls)}&day=${day}`} download>
          <Button variant="soft" disabled={!cls}><Download className="size-4" />Excel'e Aktar</Button>
        </a>
      </PageHeader>

      <div className="flex flex-wrap gap-2 mb-4">
        {classes.map(c => (
          <button key={c.name} onClick={() => setCls(c.name)}
            className={`rounded-xl border px-4 py-2 text-sm font-semibold transition ${cls === c.name ? 'border-indigo-400/40 bg-indigo-500/15 text-white' : 'border-white/10 bg-white/[.03] text-slate-400 hover:text-white'}`}>{c.name}</button>
        ))}
      </div>

      {/* Gelmeyenler Hızlı Kartı */}
      {cls && (
        <Card className={`p-4 mb-4 border ${absentRows.length === 0 ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-rose-500/25 bg-rose-500/5'}`}>
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              {absentRows.length === 0 ? (
                <><UserCheck className="size-4 text-emerald-400" />{cls} sınıfında eksiksiz herkes sınıfta! ({rows.length}/{rows.length})</>
              ) : (
                <><UserX className="size-4 text-rose-400" />{cls} Sınıfı Gelmeyen Öğrenciler ({absentRows.length} kişi)</>
              )}
            </div>
            <div className="flex gap-1.5">
              {(['all', 'absent', 'present'] as const).map(f => (
                <button key={f} onClick={() => setFilter(f)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${filter === f ? 'bg-indigo-500 text-white' : 'bg-white/5 text-slate-400 hover:text-white'}`}>
                  {{ all: `Tümü (${rows.length})`, absent: `Sadece Gelmeyenler (${absentRows.length})`, present: `Sadece Gelenler (${presentRows.length})` }[f]}
                </button>
              ))}
            </div>
          </div>
          {absentRows.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-2">
              {absentRows.map(r => (
                <button key={r.id} onClick={() => mark(r, true)} title="Tıklayarak 'Geldi' olarak işaretle"
                  className="inline-flex items-center gap-2 rounded-xl border border-rose-400/25 bg-ink-900/80 hover:bg-emerald-500/15 hover:border-emerald-400/30 px-3 py-1.5 text-xs text-slate-200 transition">
                  <span className="text-rose-300 font-semibold tabular-nums">#{r.school_no}</span>
                  <span>{r.full_name}</span>
                </button>
              ))}
            </div>
          )}
        </Card>
      )}

      <div className="grid grid-cols-3 gap-4 mb-4">
        <Card className="p-4"><div className="text-xs text-slate-500">Sınıf Mevcudu</div><div className="text-2xl font-semibold text-white">{rows.length}</div></Card>
        <Card className="p-4"><div className="text-xs text-slate-500">Sınıfta Olan (Gelen)</div><div className="text-2xl font-semibold text-emerald-300">{presentRows.length}</div></Card>
        <Card className="p-4"><div className="text-xs text-slate-500">Gelmeyen</div><div className="text-2xl font-semibold text-rose-300">{absentRows.length}</div></Card>
      </div>

      <Card className="overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-xs text-slate-500 border-b border-white/5">
            <tr><th className="text-left px-4 py-3 w-20">No</th><th className="text-left px-4 py-3">Öğrenci</th><th className="text-left px-4 py-3 w-40">Durum</th><th className="text-left px-4 py-3 w-28">Giriş</th><th className="px-4 py-3 w-44"></th></tr>
          </thead>
          <tbody>
            {shown.map(r => (
              <tr key={r.id} className="border-b border-white/[.03] hover:bg-white/[.02]">
                <td className="px-4 py-2.5 text-slate-400 tabular-nums">{r.school_no}</td>
                <td className="px-4 py-2.5"><div className="flex items-center gap-3"><Avatar src={r.face} name={r.full_name} size={34} /><span className="text-white">{r.full_name}</span>{!r.consent && <Badge color="slate">Rıza yok</Badge>}</div></td>
                <td className="px-4 py-2.5">{r.first_ts ? <Badge color="green">Geldi</Badge> : <Badge color="rose">Gelmedi</Badge>}</td>
                <td className="px-4 py-2.5 tabular-nums text-slate-300">{r.first_ts ? fmtTime(r.first_ts) : '–'}</td>
                <td className="px-4 py-2.5 text-right">
                  {r.first_ts
                    ? <Button size="sm" variant="ghost" onClick={() => mark(r, false)}><X className="size-3.5" />Gelmedi yap</Button>
                    : <Button size="sm" variant="soft" onClick={() => mark(r, true)}><Check className="size-3.5" />Geldi yap</Button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!shown.length && <p className="text-center text-sm text-slate-500 py-10">Kayıt yok</p>}
      </Card>
    </div>
  )
}
