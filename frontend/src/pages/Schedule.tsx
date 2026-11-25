import { useEffect, useRef, useState } from 'react'
import { Clock, Calendar, Plus, Trash2, Save, FileSpreadsheet, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import { Badge, Button, Card, PageHeader, useToast } from '../components/ui'

type Period = { period: number; start_time: string; end_time: string }
type Slot = { day_of_week: number; period: number; class_name: string; subject: string }
type CurrentLesson = {
  day_of_week: number; day_name: string; time: string
  active_period: (Period & { in_break: boolean; minutes_into: number; minutes_left: number }) | null
  active_class: string | null; active_subject: string | null
  next_period: (Period & { starts_in: number }) | null; next_class: string | null
}
type ScheduleResp = { periods: Period[]; timetable: Slot[]; current: CurrentLesson; classes: string[] }

const DAYS = [
  { id: 0, name: 'Pazartesi' },
  { id: 1, name: 'Salı' },
  { id: 2, name: 'Çarşamba' },
  { id: 3, name: 'Perşembe' },
  { id: 4, name: 'Cuma' },
]

export default function SchedulePage() {
  const toast = useToast()
  const [periods, setPeriods] = useState<Period[]>([])
  const [grid, setGrid] = useState<Record<string, string>>({})
  const [classes, setClasses] = useState<string[]>([])
  const [current, setCurrent] = useState<CurrentLesson | null>(null)
  const [newCls, setNewCls] = useState('')
  const importRef = useRef<HTMLInputElement>(null)

  const load = async () => {
    const r = await api.get<ScheduleResp>('/api/schedule')
    setPeriods(r.periods)
    setCurrent(r.current)
    const m: Record<string, string> = {}
    const clsSet = new Set(r.classes)
    r.timetable.forEach(t => {
      m[`${t.day_of_week}-${t.period}`] = t.class_name
      if (t.class_name) clsSet.add(t.class_name)
    })
    setGrid(m)
    setClasses(Array.from(clsSet).sort())
  }

  useEffect(() => { load() }, [])

  const updatePeriod = (idx: number, field: 'start_time' | 'end_time', val: string) => {
    setPeriods(p => p.map((x, i) => i === idx ? { ...x, [field]: val } : x))
  }

  const addPeriod = () => {
    const nextNo = (periods[periods.length - 1]?.period || 0) + 1
    setPeriods([...periods, { period: nextNo, start_time: '15:00', end_time: '15:40' }])
  }

  const removePeriod = (pno: number) => {
    setPeriods(periods.filter(p => p.period !== pno).map((p, i) => ({ ...p, period: i + 1 })))
  }

  const saveAll = async () => {
    try {
      await api.put('/api/schedule/periods', { periods })
      const items: Slot[] = []
      Object.entries(grid).forEach(([k, cls]) => {
        if (cls.trim()) {
          const [d, p] = k.split('-').map(Number)
          items.push({ day_of_week: d, period: p, class_name: cls.trim().toUpperCase(), subject: 'Bilişim Teknolojileri' })
        }
      })
      await api.put('/api/schedule/timetable', { timetable: items })
      toast('ok', 'Ders saatleri ve haftalık program kaydedildi')
      load()
    } catch (e) { toast('err', (e as Error).message) }
  }

  const doImport = async (f: File) => {
    try {
      const r = await api.upload<{ imported: number }>('/api/schedule/import', 'file', f)
      toast('ok', `Excel'den ${r.imported} ders saati aktarıldı`)
      load()
    } catch (e) { toast('err', (e as Error).message) }
  }

  const addCustomClass = () => {
    const c = newCls.trim().toUpperCase()
    if (!c) return
    if (!classes.includes(c)) setClasses([...classes, c].sort())
    setNewCls('')
  }

  return (
    <div className="fade-up">
      <PageHeader title="Ders Programı & Zil Saatleri" subtitle="Ders saatlerini ayarlayın ve hangi saatte hangi sınıfın bilişim dersi olduğunu seçin. Yoklama ve asistan buna göre otomatik çalışır.">
        <input ref={importRef} type="file" accept=".xlsx" hidden onChange={e => { const f = e.target.files?.[0]; if (f) doImport(f); e.target.value = '' }} />
        <Button variant="soft" onClick={() => importRef.current?.click()}><FileSpreadsheet className="size-4" />Excel'den Program Yükle</Button>
        <Button onClick={saveAll}><Save className="size-4" />Tümünü Kaydet</Button>
      </PageHeader>

      {/* Şu anki ders durumu */}
      {current && (
        <Card className="p-4 mb-6 flex items-center justify-between border-indigo-400/25 bg-indigo-500/5">
          <div className="flex items-center gap-3">
            <div className="size-10 rounded-xl bg-indigo-500/20 text-indigo-300 grid place-items-center">
              <Sparkles className="size-5" />
            </div>
            <div>
              <div className="text-sm font-semibold text-white">
                {current.day_name} · Saat {current.time}
                {current.active_period
                  ? ` · ${current.active_period.period}. Ders (${current.active_period.start_time} - ${current.active_period.end_time})`
                  : ' · Ders saatleri dışı'}
              </div>
              <div className="text-xs text-slate-400">
                {current.active_class
                  ? <>Şu anki aktif sınıf: <strong className="text-emerald-300">{current.active_class}</strong> ({current.active_period?.in_break ? 'Teneffüste, ders birazdan başlayacak' : `Bitmesine ${current.active_period?.minutes_left} dk kaldı`})</>
                  : current.next_class && current.next_period
                    ? <>Sıradaki ders: <strong className="text-cyan-300">{current.next_period.period}. Ders ({current.next_period.start_time}) → {current.next_class}</strong></>
                    : 'Şu an veya sırada tanımlı ders yok'}
              </div>
            </div>
          </div>
          {current.active_class && <Badge color="green">Aktif Sınıf: {current.active_class}</Badge>}
        </Card>
      )}

      <div className="grid grid-cols-12 gap-5">
        {/* Sol: Ders / Zil Saatleri */}
        <Card className="col-span-4 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-white flex items-center gap-2"><Clock className="size-4 text-cyan-300" />Ders Saatleri (Ziller)</h2>
            <Button size="sm" variant="soft" onClick={addPeriod}><Plus className="size-3.5" />Ders Ekle</Button>
          </div>
          <div className="space-y-2">
            {periods.map((p, idx) => (
              <div key={p.period} className="flex items-center gap-2 rounded-xl bg-white/[.02] border border-white/5 px-3 py-2">
                <span className="text-xs font-semibold text-indigo-300 w-14">{p.period}. Ders</span>
                <input type="time" value={p.start_time} onChange={e => updatePeriod(idx, 'start_time', e.target.value)}
                  className="h-8 rounded-lg bg-ink-950/70 border border-white/10 px-2 text-xs outline-none [color-scheme:dark]" />
                <span className="text-slate-500">–</span>
                <input type="time" value={p.end_time} onChange={e => updatePeriod(idx, 'end_time', e.target.value)}
                  className="h-8 rounded-lg bg-ink-950/70 border border-white/10 px-2 text-xs outline-none [color-scheme:dark]" />
                <button onClick={() => removePeriod(p.period)} className="ml-auto text-slate-500 hover:text-rose-400">
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            ))}
          </div>
          <p className="text-[11px] text-slate-500 mt-4">
            Not: Ders başlangıcından 10 dakika önceki teneffüste kapıdan giren öğrenciler otomatik olarak o dersin sınıf yoklamasına sayılır.
          </p>
        </Card>

        {/* Sağ: Haftalık Ders Programı Tablosu */}
        <Card className="col-span-8 p-5 overflow-x-auto">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-white flex items-center gap-2"><Calendar className="size-4 text-indigo-300" />Haftalık Ders Programı</h2>
            <div className="flex items-center gap-2">
              <input value={newCls} onChange={e => setNewCls(e.target.value)} onKeyDown={e => e.key === 'Enter' && addCustomClass()}
                placeholder="Listeye sınıf ekle (örn: 7/B)" className="h-8 w-44 rounded-lg bg-ink-950/70 border border-white/10 px-2.5 text-xs outline-none" />
              <Button size="sm" variant="soft" onClick={addCustomClass}><Plus className="size-3.5" />Sınıf Ekle</Button>
            </div>
          </div>

          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="text-slate-400 border-b border-white/10">
                <th className="text-left py-2.5 px-2 w-24">Gün</th>
                {periods.map(p => (
                  <th key={p.period} className="text-center py-2.5 px-1.5">
                    <div className="text-white font-semibold">{p.period}. Ders</div>
                    <div className="text-[10px] text-slate-500 font-normal">{p.start_time}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {DAYS.map(d => (
                <tr key={d.id} className="border-b border-white/5">
                  <td className="py-3 px-2 font-medium text-slate-200">{d.name}</td>
                  {periods.map(p => {
                    const key = `${d.id}-${p.period}`
                    const val = grid[key] || ''
                    const isNow = current?.day_of_week === d.id && current?.active_period?.period === p.period
                    return (
                      <td key={p.period} className="p-1">
                        <select value={val} onChange={e => setGrid({ ...grid, [key]: e.target.value })}
                          className={`w-full h-9 rounded-lg border px-1.5 text-center font-medium outline-none transition [color-scheme:dark] ${
                            val
                              ? 'bg-indigo-500/20 border-indigo-400/40 text-white'
                              : 'bg-ink-950/50 border-white/10 text-slate-500'
                          } ${isNow ? 'ring-2 ring-emerald-400' : ''}`}>
                          <option value="">— Boş —</option>
                          {classes.map(c => <option key={c} value={c}>{c}</option>)}
                        </select>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-[11px] text-slate-500 mt-3">
            İpucu: Excel'den yüklemek isterseniz ilk sütunda gün adları (Pazartesi..Cuma), diğer sütunlarda ise sırasıyla 1. ders, 2. ders sınıf adları (örn. 6/A) olan bir Excel dosyası seçebilirsiniz.
          </p>
        </Card>
      </div>
    </div>
  )
}
