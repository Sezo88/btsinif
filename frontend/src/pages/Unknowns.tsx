import { useEffect, useMemo, useState } from 'react'
import { Trash2, UserCheck } from 'lucide-react'
import { api, fmtTime, type Student, type Unknown } from '../lib/api'
import { useEvents } from '../lib/ws'
import { Button, Card, PageHeader, useToast } from '../components/ui'

export default function Unknowns() {
  const toast = useToast()
  const [items, setItems] = useState<Unknown[]>([])
  const [students, setStudents] = useState<Student[]>([])
  const load = () => api.get<Unknown[]>('/api/unknowns').then(setItems)
  useEffect(() => { load(); api.get<Student[]>('/api/students').then(setStudents) }, [])
  useEvents(m => { if (m.type === 'unknown') load() })

  const byClass = useMemo(() => {
    const g: Record<string, Student[]> = {}
    students.forEach(s => { (g[s.class_name] ||= []).push(s) })
    return g
  }, [students])

  const assign = async (u: Unknown, sid: number) => {
    await api.post(`/api/unknowns/${u.id}/assign`, { student_id: sid })
    toast('ok', 'Yüz öğrenciye eklendi, sistem bu öğrenciyi artık daha iyi tanıyacak')
    load()
  }

  return (
    <div className="fade-up">
      <PageHeader title="Bilinmeyen Yüzler" subtitle="Sistemin tanıyamadığı kişiler. Doğru öğrenciyi seçerseniz sistem bu görüntüden öğrenir.">
        {items.length > 0 && <Button variant="danger" onClick={async () => { if (confirm('Tümü silinsin mi?')) { await api.del('/api/unknowns'); load() } }}><Trash2 className="size-4" />Tümünü Sil</Button>}
      </PageHeader>
      {!items.length && <Card className="p-16 text-center text-slate-500 text-sm">Bilinmeyen yüz kaydı yok 🎉</Card>}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
        {items.map(u => (
          <Card key={u.id} className="p-3 fade-up">
            {u.snapshot ? <img src={u.snapshot} className="w-full aspect-square object-cover rounded-xl" /> : <div className="aspect-square rounded-xl bg-ink-700" />}
            <div className="mt-3 text-xs text-slate-400 flex justify-between">
              <span>{new Date(u.ts * 1000).toLocaleDateString('tr-TR')} {fmtTime(u.ts)}</span>
            </div>
            {u.best_name && <div className="mt-1 text-xs text-slate-500">En yakın: <span className="text-slate-300">{u.best_name}</span> (%{Math.round((u.best_sim || 0) * 100)})</div>}
            <select defaultValue="" onChange={e => e.target.value && assign(u, Number(e.target.value))}
              className="mt-3 w-full h-9 rounded-lg bg-ink-950/60 border border-white/10 px-2 text-sm outline-none [color-scheme:dark]">
              <option value="">Öğrenci seç…</option>
              {u.best_student_id && <option value={u.best_student_id}>★ {u.best_name}</option>}
              {Object.entries(byClass).map(([c, list]) => (
                <optgroup key={c} label={c}>{list.map(s => <option key={s.id} value={s.id}>{s.full_name}</option>)}</optgroup>
              ))}
            </select>
            <div className="flex gap-2 mt-2">
              {u.best_student_id && <Button size="sm" variant="soft" className="flex-1" onClick={() => assign(u, u.best_student_id!)}><UserCheck className="size-3.5" />Onayla</Button>}
              <Button size="sm" variant="ghost" className="flex-1" onClick={async () => { await api.del(`/api/unknowns/${u.id}`); load() }}><Trash2 className="size-3.5" />Sil</Button>
            </div>
          </Card>
        ))}
      </div>
    </div>
  )
}
