import { createContext, useCallback, useContext, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { CheckCircle2, AlertTriangle, XCircle, X } from 'lucide-react'

export function Modal({ children, onClose }: { children: ReactNode; onClose?: () => void }) {
  return createPortal(
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-6 overflow-y-auto"
      onClick={onClose}>
      <div className="my-auto max-h-[92vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        {children}
      </div>
    </div>,
    document.body
  )
}

export function Button({ variant = 'primary', size = 'md', className = '', ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'ghost' | 'danger' | 'soft'; size?: 'sm' | 'md' }) {
  const v = {
    primary: 'bg-gradient-to-r from-indigo-500 to-violet-500 hover:from-indigo-400 hover:to-violet-400 text-white shadow-lg shadow-indigo-500/20',
    soft: 'bg-white/5 hover:bg-white/10 text-slate-200 border border-white/10',
    ghost: 'hover:bg-white/5 text-slate-300',
    danger: 'bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/20',
  }[variant]
  const s = size === 'sm' ? 'h-8 px-3 text-xs gap-1.5' : 'h-10 px-4 text-sm gap-2'
  return <button {...p} className={`inline-flex items-center justify-center rounded-xl font-medium transition-all active:scale-[.97] disabled:opacity-40 disabled:pointer-events-none ${v} ${s} ${className}`} />
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`card ${className}`}>{children}</div>
}

export function Badge({ children, color = 'slate' }: { children: ReactNode; color?: 'slate' | 'green' | 'amber' | 'rose' | 'indigo' | 'cyan' }) {
  const c = {
    slate: 'bg-white/5 text-slate-300 border-white/10',
    green: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20',
    amber: 'bg-amber-500/10 text-amber-300 border-amber-500/20',
    rose: 'bg-rose-500/10 text-rose-300 border-rose-500/20',
    indigo: 'bg-indigo-500/10 text-indigo-300 border-indigo-500/20',
    cyan: 'bg-cyan-500/10 text-cyan-300 border-cyan-500/20',
  }[color]
  return <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${c}`}>{children}</span>
}

export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: string; children?: ReactNode }) {
  return (
    <div className="flex items-end justify-between gap-4 mb-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
        {subtitle && <p className="text-sm text-slate-400 mt-1">{subtitle}</p>}
      </div>
      <div className="flex items-center gap-2">{children}</div>
    </div>
  )
}

export function Avatar({ src, name, size = 40 }: { src?: string | null; name: string; size?: number }) {
  const ini = name.split(' ').filter(Boolean).slice(0, 2).map(s => s[0]).join('')
  return src
    ? <img src={src} className="rounded-xl object-cover bg-ink-700 shrink-0" style={{ width: size, height: size }} />
    : <div className="rounded-xl bg-gradient-to-br from-indigo-500/30 to-violet-500/30 text-indigo-100 grid place-items-center font-semibold shrink-0" style={{ width: size, height: size, fontSize: size * 0.36 }}>{ini}</div>
}

export function Toggle({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <button onClick={() => onChange(!checked)} className={`relative h-6 w-11 rounded-full transition-colors ${checked ? 'bg-indigo-500' : 'bg-white/10'}`}>
      <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${checked ? 'left-[22px]' : 'left-0.5'}`} />
    </button>
  )
}

// ---- Bildirimler ----
type Toast = { id: number; kind: 'ok' | 'warn' | 'err'; text: string }
const ToastCtx = createContext<(kind: Toast['kind'], text: string) => void>(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const push = useCallback((kind: Toast['kind'], text: string) => {
    const id = Date.now() + Math.random()
    setItems(x => [...x, { id, kind, text }])
    setTimeout(() => setItems(x => x.filter(t => t.id !== id)), kind === 'ok' ? 3500 : 7000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2 w-96">
        {items.map(t => (
          <div key={t.id} className="fade-up flex items-start gap-3 rounded-xl border border-white/10 bg-ink-800/95 backdrop-blur px-4 py-3 shadow-2xl">
            {t.kind === 'ok' && <CheckCircle2 className="size-5 text-emerald-400 shrink-0" />}
            {t.kind === 'warn' && <AlertTriangle className="size-5 text-amber-400 shrink-0" />}
            {t.kind === 'err' && <XCircle className="size-5 text-rose-400 shrink-0" />}
            <p className="text-sm text-slate-200 flex-1">{t.text}</p>
            <button onClick={() => setItems(x => x.filter(i => i.id !== t.id))}><X className="size-4 text-slate-500" /></button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
