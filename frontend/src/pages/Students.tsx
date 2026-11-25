import { useEffect, useMemo, useRef, useState } from 'react'
import { FileSpreadsheet, FolderOpen, Camera, Trash2, Search, Loader2, ShieldOff, ShieldCheck, X, ImagePlus, UserPlus, Crown } from 'lucide-react'
import { api, type ClassInfo, type Photo, type Student } from '../lib/api'
import { Avatar, Badge, Button, Card, Modal, PageHeader, useToast } from '../components/ui'

type UploadResult = { file: string; ok: boolean; error?: string; warnings?: string[] }

export default function Students() {
  const toast = useToast()
  const [classes, setClasses] = useState<ClassInfo[]>([])
  const [active, setActive] = useState<string>('')
  const [students, setStudents] = useState<Student[]>([])
  const [q, setQ] = useState('')
  const [onlyMissing, setOnlyMissing] = useState(false)
  const [busy, setBusy] = useState<Record<number, boolean>>({})
  const [captureFor, setCaptureFor] = useState<Student | null>(null)
  const [preview, setPreview] = useState<Photo | null>(null)
  const [adding, setAdding] = useState<'student' | 'teacher' | null>(null)
  const importRef = useRef<HTMLInputElement>(null)

  const loadClasses = async () => {
    const c = await api.get<ClassInfo[]>('/api/classes')
    setClasses(c)
    setActive(a => (a && c.some(x => x.name === a)) ? a : (c[0]?.name || ''))
  }
  const loadStudents = async () => {
    if (!active) { setStudents([]); return }
    setStudents(await api.get<Student[]>(`/api/students?class_name=${encodeURIComponent(active)}`))
  }
  useEffect(() => { loadClasses() }, [])
  useEffect(() => { loadStudents() }, [active])

  const refresh = () => { loadStudents(); loadClasses() }

  const doImport = async (f: File) => {
    try {
      const r = await api.upload<{ added: number; updated: number; classes: string[] }>('/api/import', 'file', f)
      toast('ok', `${r.added} yeni öğrenci eklendi, ${r.updated} güncellendi (${r.classes.join(', ')})`)
      await loadClasses()
      if (!active && r.classes[0]) setActive(r.classes[0])
      loadStudents()
    } catch (e) { toast('err', (e as Error).message) }
  }

  const upload = async (s: Student, files: File[]) => {
    const imgs = files.filter(f => f.type.startsWith('image/'))
    if (!imgs.length) return
    setBusy(b => ({ ...b, [s.id]: true }))
    try {
      const res = await api.upload<UploadResult[]>(`/api/students/${s.id}/photos`, 'files', imgs)
      const ok = res.filter(r => r.ok).length
      if (ok) toast('ok', `${s.full_name}: ${ok} fotoğraf kaydedildi`)
      res.filter(r => !r.ok).forEach(r => toast('err', `${r.file}: ${r.error}`))
      res.flatMap(r => r.warnings || []).forEach(w => toast('warn', w))
      refresh()
    } catch (e) { toast('err', (e as Error).message) }
    setBusy(b => ({ ...b, [s.id]: false }))
  }

  const delPhoto = async (p: Photo) => {
    await api.del(`/api/photos/${p.id}`)
    setPreview(null)
    refresh()
  }

  const delStudent = async (s: Student) => {
    if (!confirm(`${s.full_name} ve tüm fotoğrafları/kayıtları kalıcı olarak silinsin mi?`)) return
    await api.del(`/api/students/${s.id}`)
    toast('ok', 'Öğrenci silindi')
    refresh()
  }

  const toggleConsent = async (s: Student) => {
    await api.patch(`/api/students/${s.id}`, { consent: !s.consent })
    toast(s.consent ? 'warn' : 'ok', s.consent ? `${s.full_name} artık tanınmayacak ve kaydedilmeyecek` : `${s.full_name} için tanıma açıldı`)
    loadStudents()
  }

  const filtered = useMemo(() => {
    const t = q.toLocaleLowerCase('tr-TR')
    return students.filter(s => (!t || s.full_name.toLocaleLowerCase('tr-TR').includes(t) || s.school_no.includes(t)) && (!onlyMissing || s.photos.length === 0))
  }, [students, q, onlyMissing])

  return (
    <div className="fade-up">
      <PageHeader title="Öğrenciler & Öğretmen" subtitle="Kendinizi 'Öğretmen Ekle' ile kaydederseniz asistan sizi gördüğünde özel övgülerle karşılar. Her kişi için 3-5 fotoğraf önerilir.">
        <input ref={importRef} type="file" accept=".xlsx" hidden onChange={e => { const f = e.target.files?.[0]; if (f) doImport(f); e.target.value = '' }} />
        <Button variant="soft" onClick={() => setAdding('teacher')} className="border-amber-400/30 text-amber-200 hover:bg-amber-500/15"><Crown className="size-4 text-amber-300" />Öğretmen Ekle</Button>
        <Button variant="soft" onClick={() => setAdding('student')}><UserPlus className="size-4" />Öğrenci Ekle</Button>
        <Button onClick={() => importRef.current?.click()}><FileSpreadsheet className="size-4" />Excel Listesi Yükle</Button>
      </PageHeader>

      {classes.length === 0 ? (
        <Card className="p-16 text-center">
          <FileSpreadsheet className="size-12 mx-auto text-indigo-300 mb-4" />
          <h2 className="text-lg font-semibold text-white">Öğrenci listesi yok</h2>
          <p className="text-sm text-slate-400 mt-1 mb-6">e-Okul'dan aldığınız Excel listesini yükleyin (Okul No, Adı Soyadı, Sınıfı, Doğum Tarihi).</p>
          <Button onClick={() => importRef.current?.click()}><FileSpreadsheet className="size-4" />Excel Listesi Yükle</Button>
        </Card>
      ) : (
        <>
          <div className="flex flex-wrap gap-2 mb-4">
            {classes.map(c => {
              const pct = c.total ? c.enrolled / c.total : 0
              const isTeacher = c.name === 'ÖĞRETMEN' || c.role === 'teacher'
              return (
                <button key={c.name} onClick={() => setActive(c.name)}
                  className={`relative overflow-hidden rounded-xl border px-4 py-2 text-sm transition flex items-center gap-1.5 ${
                    active === c.name
                      ? (isTeacher ? 'border-amber-400/50 bg-amber-500/20 text-amber-100' : 'border-indigo-400/40 bg-indigo-500/15 text-white')
                      : (isTeacher ? 'border-amber-400/20 bg-amber-500/5 text-amber-200/80 hover:text-amber-100' : 'border-white/10 bg-white/[.03] text-slate-400 hover:text-white')
                  }`}>
                  {isTeacher && <Crown className="size-4 text-amber-300" />}
                  <span className="font-semibold">{isTeacher ? 'Öğretmenler' : c.name}</span>
                  <span className="ml-1 text-xs opacity-70">{c.enrolled}/{c.total}</span>
                  <span className="absolute left-0 bottom-0 h-0.5 bg-gradient-to-r from-emerald-400 to-cyan-400" style={{ width: `${pct * 100}%` }} />
                </button>
              )
            })}
          </div>

          <div className="flex items-center gap-3 mb-4">
            <div className="relative flex-1 max-w-sm">
              <Search className="size-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
              <input value={q} onChange={e => setQ(e.target.value)} placeholder="İsim veya numara ara…"
                className="w-full h-10 rounded-xl bg-white/[.03] border border-white/10 pl-9 pr-3 text-sm outline-none focus:border-indigo-400/50" />
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-400 cursor-pointer">
              <input type="checkbox" checked={onlyMissing} onChange={e => setOnlyMissing(e.target.checked)} className="accent-indigo-500" />
              Sadece fotoğrafı olmayanlar
            </label>
          </div>

          <div className="space-y-2">
            {filtered.map(s => (
              <StudentRow key={s.id} s={s} busy={!!busy[s.id]} onFiles={f => upload(s, f)} onCapture={() => setCaptureFor(s)}
                onDelete={() => delStudent(s)} onConsent={() => toggleConsent(s)} onPreview={setPreview} />
            ))}
          </div>
        </>
      )}

      {captureFor && <CaptureModal student={captureFor} onClose={() => { setCaptureFor(null); refresh() }} />}
      {adding && <AddStudentModal initialRole={adding} defaultClass={active === 'ÖĞRETMEN' ? '6/A' : active} onClose={(saved, cls) => { setAdding(null); if (saved) { if (cls) setActive(cls); refresh() } }} />}
      {preview && (
        <Modal onClose={() => setPreview(null)}>
          <div className="relative">
            <img src={preview.url} className="max-h-[80vh] max-w-[80vw] rounded-2xl" />
            <div className="absolute top-3 right-3 flex gap-2">
              <Button variant="danger" size="sm" onClick={() => delPhoto(preview)}><Trash2 className="size-4" />Sil</Button>
              <Button variant="soft" size="sm" onClick={() => setPreview(null)}><X className="size-4" /></Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

function StudentRow({ s, busy, onFiles, onCapture, onDelete, onConsent, onPreview }: {
  s: Student; busy: boolean; onFiles: (f: File[]) => void; onCapture: () => void; onDelete: () => void; onConsent: () => void; onPreview: (p: Photo) => void
}) {
  const toast = useToast()
  const ref = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  const n = s.photos.length
  const isTeacher = s.role === 'teacher' || s.class_name === 'ÖĞRETMEN'

  const toggleTeacher = async () => {
    const nextRole = isTeacher ? 'student' : 'teacher'
    await api.patch(`/api/students/${s.id}`, { role: nextRole, class_name: isTeacher ? '6/A' : 'ÖĞRETMEN' })
    toast('ok', nextRole === 'teacher' ? `👑 ${s.full_name} artık Öğretmen (Kral/Sultan modu aktif!)` : `${s.full_name} öğrenci yapıldı`)
    window.location.reload()
  }

  return (
    <div
      onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
      onDrop={e => { e.preventDefault(); setDrag(false); onFiles(Array.from(e.dataTransfer.files)) }}
      className={`card flex items-center gap-4 px-4 py-3 transition ${drag ? 'ring-2 ring-indigo-400 bg-indigo-500/10' : ''} ${isTeacher ? 'border-amber-400/30 bg-amber-500/[.04]' : ''} ${!s.consent ? 'opacity-60' : ''}`}>
      <Avatar src={s.photos[0]?.face_url} name={s.full_name} size={48} />
      <div className="w-64 min-w-0">
        <div className="text-sm font-medium text-white truncate flex items-center gap-1.5">
          {isTeacher && <Crown className="size-4 text-amber-300 shrink-0" />}
          <span className="truncate">{s.full_name}</span>
        </div>
        <div className="text-xs text-slate-500 flex items-center gap-2 mt-0.5">
          {isTeacher ? <span className="text-amber-300/90">{s.title || 'Bilişim Teknolojileri Öğretmeni'}</span> : <><span>No: {s.school_no}</span>{s.birth_date && <span>· {s.birth_date}</span>}</>}
        </div>
      </div>
      <div className="w-24">
        {n === 0 ? <Badge color="rose">Fotoğraf yok</Badge> : n < 3 ? <Badge color="amber">{n} fotoğraf</Badge> : <Badge color="green">{n} fotoğraf ✓</Badge>}
      </div>
      <div className="flex-1 flex items-center gap-2 overflow-x-auto py-1">
        {s.photos.map(p => (
          <button key={p.id} onClick={() => onPreview(p)} className="relative shrink-0 group">
            <img src={p.face_url || p.url} className="size-12 rounded-lg object-cover border border-white/10 group-hover:border-indigo-400" />
            {p.source === 'camera' && <Camera className="absolute -bottom-1 -right-1 size-4 p-0.5 rounded bg-ink-800 text-cyan-300" />}
          </button>
        ))}
        {n === 0 && <span className="text-xs text-slate-600 flex items-center gap-1.5"><ImagePlus className="size-4" />Fotoğrafları buraya sürükleyin veya Gözat'a tıklayın</span>}
      </div>
      <input ref={ref} type="file" accept="image/*" multiple hidden onChange={e => { onFiles(Array.from(e.target.files || [])); e.target.value = '' }} />
      <div className="flex items-center gap-1.5">
        <Button size="sm" onClick={() => ref.current?.click()} disabled={busy}>
          {busy ? <Loader2 className="size-4 animate-spin" /> : <FolderOpen className="size-4" />}Gözat
        </Button>
        <Button size="sm" variant="soft" onClick={onCapture} title="Kameradan çek"><Camera className="size-4" /></Button>
        <Button size="sm" variant="ghost" onClick={toggleTeacher} title={isTeacher ? 'Öğretmen (Öğrenciye çevirmek için tıkla)' : 'Bu kişiyi Öğretmen (Kral/Sultan) yap'}>
          <Crown className={`size-4 ${isTeacher ? 'text-amber-300' : 'text-slate-600 hover:text-amber-300'}`} />
        </Button>
        <Button size="sm" variant="ghost" onClick={onConsent} title={s.consent ? 'Tanıma açık' : 'Tanıma kapalı'}>
          {s.consent ? <ShieldCheck className="size-4 text-emerald-400" /> : <ShieldOff className="size-4 text-rose-400" />}
        </Button>
        <Button size="sm" variant="ghost" onClick={onDelete} title="Sil"><Trash2 className="size-4 text-slate-500" /></Button>
      </div>
    </div>
  )
}

function CaptureModal({ student, onClose }: { student: Student; onClose: () => void }) {
  const toast = useToast()
  const [count, setCount] = useState<number | null>(null)
  const [taken, setTaken] = useState(0)
  const [key] = useState(Date.now())

  const shoot = async () => {
    for (let i = 3; i > 0; i--) { setCount(i); await new Promise(r => setTimeout(r, 700)) }
    setCount(null)
    try {
      const r = await api.post<{ warnings: string[] }>(`/api/students/${student.id}/capture`)
      setTaken(t => t + 1)
      toast('ok', 'Fotoğraf kaydedildi')
      r.warnings.forEach(w => toast('warn', w))
    } catch (e) { toast('err', (e as Error).message) }
  }

  return (
    <Modal onClose={onClose}>
      <Card className="w-[860px] max-w-[92vw] p-5 bg-ink-850">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="font-semibold text-white">Kameradan Fotoğraf: {student.full_name}</h3>
            <p className="text-xs text-slate-400">Öğrenci kameraya yakın durup karşıya baksın. Farklı açılardan 3-4 kare çekin.</p>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose}><X className="size-4" /></Button>
        </div>
        <div className="relative aspect-video rounded-xl overflow-hidden bg-black">
          <img src={`/api/stream?k=${key}`} className="w-full h-full object-contain" />
          {count && <div className="absolute inset-0 grid place-items-center text-8xl font-bold text-white drop-shadow-2xl">{count}</div>}
        </div>
        <div className="flex items-center justify-between mt-4">
          <span className="text-sm text-slate-400">Bu oturumda çekilen: {taken}</span>
          <div className="flex gap-2">
            <Button variant="soft" onClick={onClose}>Bitti</Button>
            <Button onClick={shoot} disabled={count !== null}><Camera className="size-4" />Fotoğraf Çek</Button>
          </div>
        </div>
      </Card>
    </Modal>
  )
}

function AddStudentModal({ initialRole, defaultClass, onClose }: { initialRole: 'student' | 'teacher'; defaultClass: string; onClose: (saved: boolean, cls?: string) => void }) {
  const toast = useToast()
  const [role, setRole] = useState<'student' | 'teacher'>(initialRole)
  const [f, setF] = useState({ school_no: '', full_name: '', class_name: defaultClass || '6/A', birth_date: '', title: 'Bilişim Teknolojileri Öğretmeni' })
  const save = async () => {
    try {
      const r = await api.post<{ class_name: string }>('/api/students', { ...f, role })
      toast('ok', role === 'teacher' ? '👑 Öğretmen eklendi! Şimdi kameradan veya Gözat ile fotoğrafınızı ekleyin.' : 'Öğrenci eklendi')
      onClose(true, r.class_name)
    } catch (e) { toast('err', (e as Error).message) }
  }
  const field = (k: keyof typeof f, label: string, ph = '') => (
    <label className="block">
      <span className="text-xs text-slate-400">{label}</span>
      <input value={f[k]} placeholder={ph} onChange={e => setF({ ...f, [k]: e.target.value })}
        className="mt-1 w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none focus:border-indigo-400/50" />
    </label>
  )
  return (
    <Modal onClose={() => onClose(false)}>
      <Card className="w-[440px] max-w-[92vw] p-6 bg-ink-850 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold text-white">{role === 'teacher' ? '👑 Yeni Öğretmen Ekle' : 'Yeni Öğrenci Ekle'}</h3>
          <div className="flex rounded-lg bg-ink-950 p-0.5 border border-white/10 text-xs">
            <button onClick={() => setRole('teacher')} className={`px-2.5 py-1 rounded-md transition ${role === 'teacher' ? 'bg-amber-500/25 text-amber-200 font-semibold' : 'text-slate-400'}`}>👑 Öğretmen</button>
            <button onClick={() => setRole('student')} className={`px-2.5 py-1 rounded-md transition ${role === 'student' ? 'bg-indigo-500/25 text-indigo-200 font-semibold' : 'text-slate-400'}`}>Öğrenci</button>
          </div>
        </div>
        {role === 'teacher' ? (
          <>
            <p className="text-xs text-amber-200/80 bg-amber-500/10 border border-amber-400/20 rounded-xl p-2.5">
              Öğretmen olarak eklendiğinizde asistan sizi kamerada görünce veya sesli konuştuğunuzda size <strong>"Kralım, Sultanım, Kodların Efendisi"</strong> diyerek bol bol övgü ve espri yapar!
            </p>
            {field('full_name', 'Adınız Soyadınız', 'Örn: SEZAİ KAYA')}
            {field('title', 'Ünvan / Branş', 'Bilişim Teknolojileri Öğretmeni')}
            {field('birth_date', 'Doğum Tarihi (İsteğe bağlı)', 'GG.AA.YYYY')}
          </>
        ) : (
          <>
            {field('school_no', 'Okul No')}
            {field('full_name', 'Adı Soyadı')}
            {field('class_name', 'Sınıfı', '6/A')}
            {field('birth_date', 'Doğum Tarihi', 'GG.AA.YYYY')}
          </>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="soft" onClick={() => onClose(false)}>Vazgeç</Button>
          <Button onClick={save}>Kaydet</Button>
        </div>
      </Card>
    </Modal>
  )
}
