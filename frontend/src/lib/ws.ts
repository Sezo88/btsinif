import { useEffect, useRef, useState } from 'react'
import type { EngineStatus } from './api'

type Msg = { type: string; data: any }
type Handler = (m: Msg) => void

const handlers = new Set<Handler>()
let socket: WebSocket | null = null
let retry: number | undefined
let connected = false
const connListeners = new Set<(c: boolean) => void>()

function connect() {
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) return
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  socket = new WebSocket(`${proto}://${location.host}/ws`)
  socket.onopen = () => { connected = true; connListeners.forEach(f => f(true)) }
  socket.onmessage = e => {
    try { const m = JSON.parse(e.data); handlers.forEach(h => h(m)) } catch { /* yoksay */ }
  }
  socket.onclose = () => {
    connected = false
    connListeners.forEach(f => f(false))
    clearTimeout(retry)
    retry = window.setTimeout(connect, 1500)
  }
}

export function useEvents(handler: Handler) {
  const ref = useRef(handler)
  ref.current = handler
  useEffect(() => {
    const h: Handler = m => ref.current(m)
    handlers.add(h)
    connect()
    return () => { handlers.delete(h) }
  }, [])
}

export function useConnected() {
  const [c, setC] = useState(connected)
  useEffect(() => { connListeners.add(setC); connect(); return () => { connListeners.delete(setC) } }, [])
  return c
}

export function useEngineStatus() {
  const [s, setS] = useState<EngineStatus | null>(null)
  useEffect(() => { fetch('/api/status').then(r => r.json()).then(setS).catch(() => {}) }, [])
  useEvents(m => {
    if (m.type === 'status') setS(prev => ({ ...(prev || {}), ...m.data }))
    if (m.type === 'voice') setS(prev => prev ? { ...prev, voice: m.data } : prev)
  })
  return s
}
