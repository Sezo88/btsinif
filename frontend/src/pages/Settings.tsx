import { useEffect, useState } from 'react'
import { Save, RefreshCw, ShieldAlert, Volume2 } from 'lucide-react'
import { api, type Settings } from '../lib/api'
import { Button, Card, PageHeader, Toggle, useToast } from '../components/ui'

export default function SettingsPage() {
  const toast = useToast()
  const [s, setS] = useState<Settings | null>(null)
  const [cams, setCams] = useState<{ index: number; name: string }[]>([])
  const [mics, setMics] = useState<{ index: number; name: string }[]>([])
  const [llmModels, setLlmModels] = useState<string[]>([])

  useEffect(() => {
    api.get<Settings>('/api/settings').then(setS)
    api.get<{ index: number; name: string }[]>('/api/cameras').then(setCams).catch(() => {})
    api.get<{ index: number; name: string }[]>('/api/mics').then(setMics).catch(() => {})
    api.get<{ models: string[] }>('/api/ollama/models').then(r => setLlmModels(r.models || [])).catch(() => {})
  }, [])

  if (!s) return null

  const set = (k: string, v: string | number | boolean) => setS({ ...s, [k]: v })
  const save = async () => {
    await api.put('/api/settings', s)
    toast('ok', 'Ayarlar kaydedildi')
  }

  return (
    <div className="fade-up max-w-4xl">
      <PageHeader title="Ayarlar" subtitle="Kamera, yüz tanıma hassasiyeti, sesli asistan ve KVKK yapılandırması.">
        <Button onClick={save}><Save className="size-4" />Kaydet</Button>
      </PageHeader>

      <div className="space-y-4">
        <Card className="p-5 space-y-4">
          <h2 className="font-semibold text-white">Okul & Asistan</h2>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Okul Adı">
              <input value={String(s.school_name)} onChange={e => set('school_name', e.target.value)}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none focus:border-indigo-400/50" />
            </Field>
            <Field label="Asistan Adı (Akıllı Tahtada görünür)">
              <input value={String(s.assistant_name)} onChange={e => set('assistant_name', e.target.value)}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none focus:border-indigo-400/50" />
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-4 pt-2">
            <Field label="Ses Modeli">
              <select value={String(s.tts_voice || 'ilkiz')} onChange={e => set('tts_voice', e.target.value)}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none [color-scheme:dark]">
                <option value="ilkiz">İlkiz (Kadın / Genç - En Net Robot Tonu)</option>
                <option value="antalia">Antalia (Stüdyo Kadın)</option>
                <option value="fahrettin">Fahrettin (Erkek)</option>
                <option value="dfki">DFKI (Standart)</option>
                <option value="fettah">Fettah (Erkek 2)</option>
              </select>
            </Field>
            <Field label="Ses Karakteri / Efekt">
              <select value={String(s.tts_style || 'robot_mini')} onChange={e => set('tts_style', e.target.value)}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none [color-scheme:dark]">
                <option value="robot_mini">🤖 Minik Neşeli Robot (Bip + Çocuksu Robot)</option>
                <option value="wall_e">🛸 Uzaylı Minik Robot (Daha Tiz & Efektli)</option>
                <option value="cheerful">✨ Neşeli Çocuksu Ton (Robotsuz)</option>
                <option value="natural">🎙️ Doğal İnsan Sesi</option>
              </select>
            </Field>
            <Field label={`Konuşma Hızı (${s.tts_speed}x)`}>
              <input type="range" min={0.75} max={1.4} step={0.05} value={Number(s.tts_speed)} onChange={e => set('tts_speed', Number(e.target.value))} className="w-full accent-indigo-500 mt-2" />
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-4 pt-1">
            <Field label="Mikrofon Seçimi (Sesli Sohbet İçin)">
              <select value={Number(s.mic_device ?? -1)} onChange={e => set('mic_device', Number(e.target.value))}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none [color-scheme:dark]">
                <option value={-1}>✨ Otomatik (Ses Gelen Canlı Mikrofonu Seç)</option>
                {mics.map(m => <option key={m.index} value={m.index}>{m.name}</option>)}
              </select>
            </Field>
            <RowToggle label="Sesli Karşılama (TTS)" desc="Öğrenci girdiğinde sesli hoş geldin der" checked={Boolean(s.tts_enabled)} onChange={v => set('tts_enabled', v)} />
            <div className="flex items-end">
              <Button variant="soft" className="w-full" onClick={async () => { await api.put('/api/settings', s); await api.post('/api/assistant/say', { text: 'Bip bup! Merhaba çocuklar, bilişim sınıfına hoş geldiniz!' }); toast('ok', 'Yeni ses tonuyla deneme yapılıyor') }}>
                <Volume2 className="size-4 text-cyan-300" />Kaydet & Sesi Dene
              </Button>
            </div>
          </div>
        </Card>

        <Card className="p-5 space-y-4 border-cyan-500/20">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold text-white">🧠 Yerel Yapay Zeka Beyni (Ollama Sohbet & Kişilik Komutu)</h2>
              <p className="text-xs text-slate-400">Asistan basmakalıp cümleler yerine tüm sorulara buradaki kişilik komutuyla yerel yapay zekadan cevap üretir.</p>
            </div>
            <Toggle checked={Boolean(s.ollama_enabled)} onChange={v => set('ollama_enabled', v)} />
          </div>
          <div className="grid grid-cols-3 gap-4">
            <Field label="Yerel Dil Modeli (Ollama)">
              <select value={String(s.ollama_model || 'gemma3:4b')} onChange={e => set('ollama_model', e.target.value)}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none [color-scheme:dark]">
                {llmModels.length ? llmModels.map(m => <option key={m} value={m}>{m}</option>) : (
                  <>
                    <option value="gemma3:4b">gemma3:4b (Hızlı & Doğal Türkçe - Önerilen)</option>
                    <option value="qwen2.5-coder:7b">qwen2.5-coder:7b</option>
                  </>
                )}
              </select>
            </Field>
            <div className="col-span-2">
              <Field label="Yapay Zeka Kişilik & Davranış Komutu (İstediğiniz gibi değiştirin)" hint="{okul}, {asistan}, {ogretmen} değişkenleri ve kameradaki kişi/yoklama verileri modele otomatik eklenir.">
                <textarea rows={4} value={String(s.llm_prompt || '')} onChange={e => set('llm_prompt', e.target.value)}
                  className="w-full rounded-xl bg-ink-950/60 border border-white/10 px-3 py-2 text-xs leading-relaxed outline-none focus:border-indigo-400/50" />
              </Field>
            </div>
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-white">Kamera</h2>
            <Button variant="ghost" size="sm" onClick={() => api.get<{ index: number; name: string }[]>('/api/cameras').then(setCams)}><RefreshCw className="size-3.5" />Kameraları Tara</Button>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <Field label="USB Kamera Seçimi">
              <select value={Number(s.camera_index)} onChange={e => set('camera_index', Number(e.target.value))}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none [color-scheme:dark]">
                {cams.length ? cams.map(c => <option key={c.index} value={c.index}>{c.name}</option>) : [0, 1, 2].map(i => <option key={i} value={i}>Kamera {i}</option>)}
              </select>
            </Field>
            <Field label="Çözünürlük">
              <select value={`${s.camera_width}x${s.camera_height}`} onChange={e => { const [w, h] = e.target.value.split('x').map(Number); setS({ ...s, camera_width: w, camera_height: h }) }}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none [color-scheme:dark]">
                <option value="1280x720">1280 × 720 (HD - Önerilen)</option>
                <option value="1920x1080">1920 × 1080 (Full HD)</option>
                <option value="640x480">640 × 480</option>
              </select>
            </Field>
            <Field label="Akıllı Tahta Ekran No">
              <select value={Number(s.kiosk_screen)} onChange={e => set('kiosk_screen', Number(e.target.value))}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none [color-scheme:dark]">
                <option value={1}>2. Ekran / Projeksiyon</option>
                <option value={0}>1. Ekran (Ana Monitör)</option>
              </select>
            </Field>
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <h2 className="font-semibold text-white">Yüz Tanıma Hassasiyeti</h2>
          <div className="grid grid-cols-3 gap-4">
            <Field label={`Benzerlik Eşiği (%${Math.round(Number(s.rec_threshold) * 100)})`} hint="Yükseldikçe karıştırma ihtimali azalır, tanıma zorlaşır (Önerilen: %45)">
              <input type="range" min={0.35} max={0.65} step={0.01} value={Number(s.rec_threshold)} onChange={e => set('rec_threshold', Number(e.target.value))} className="w-full accent-indigo-500 mt-2" />
            </Field>
            <Field label={`Aday Ayrım Farkı (%${Math.round(Number(s.rec_margin) * 100)})`} hint="1. ve 2. en yakın öğrenci arasındaki minimum fark">
              <input type="range" min={0.02} max={0.15} step={0.01} value={Number(s.rec_margin)} onChange={e => set('rec_margin', Number(e.target.value))} className="w-full accent-indigo-500 mt-2" />
            </Field>
            <Field label={`Onay Kare Sayısı (${s.min_votes} kare)`} hint="Karar vermeden önce kaç karede aynı kişi çıkmalı">
              <input type="range" min={2} max={6} step={1} value={Number(s.min_votes)} onChange={e => set('min_votes', Number(e.target.value))} className="w-full accent-indigo-500 mt-2" />
            </Field>
            <Field label={`Minimum Yüz Boyutu (${s.min_face} px)`}>
              <input type="number" value={Number(s.min_face)} onChange={e => set('min_face', Number(e.target.value))}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none" />
            </Field>
            <Field label="Tekrar Karşılama Süresi (dk)" hint="Aynı öğrenciyi bu süre içinde tekrar kaydetmez">
              <input type="number" value={Number(s.cooldown_min)} onChange={e => set('cooldown_min', Number(e.target.value))}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none" />
            </Field>
            <RowToggle label="Bilinmeyen Yüzleri Kaydet" desc="Tanınmayan kişileri eşleştirme ekranına düşürür" checked={Boolean(s.unknown_enabled)} onChange={v => set('unknown_enabled', v)} />
          </div>
        </Card>

        <Card className="p-5 space-y-4 border-emerald-500/20">
          <h2 className="font-semibold text-white flex items-center gap-2"><ShieldAlert className="size-4 text-emerald-400" />KVKK & Gizlilik</h2>
          <div className="grid grid-cols-2 gap-4">
            <RowToggle label="Giriş Anı Yüz Karesi Sakla" desc="Kapalıysa yalnızca giriş saati kaydedilir, fotoğraf tutulmaz" checked={Boolean(s.save_snapshots)} onChange={v => set('save_snapshots', v)} />
            <Field label="Otomatik Silme Süresi (Gün)" hint="Bu süreden eski giriş kareleri ve bilinmeyen yüzler otomatik silinir">
              <input type="number" min={1} max={365} value={Number(s.retention_days)} onChange={e => set('retention_days', Number(e.target.value))}
                className="w-full h-10 rounded-xl bg-ink-950/60 border border-white/10 px-3 text-sm outline-none" />
            </Field>
          </div>
        </Card>
      </div>
    </div>
  )
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <div className="text-xs text-slate-300 mb-1">{label}</div>
      {children}
      {hint && <div className="text-[11px] text-slate-500 mt-1">{hint}</div>}
    </label>
  )
}

function RowToggle({ label, desc, checked, onChange }: { label: string; desc: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl bg-white/[.02] border border-white/5 px-3.5 py-2.5">
      <div>
        <div className="text-sm text-white">{label}</div>
        <div className="text-xs text-slate-500">{desc}</div>
      </div>
      <Toggle checked={checked} onChange={onChange} />
    </div>
  )
}
