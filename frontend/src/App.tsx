import { HashRouter, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { ToastProvider } from './components/ui'
import Dashboard from './pages/Dashboard'
import Live from './pages/Live'
import Students from './pages/Students'
import Attendance from './pages/Attendance'
import SchedulePage from './pages/Schedule'
import Unknowns from './pages/Unknowns'
import SettingsPage from './pages/Settings'
import Kiosk from './pages/Kiosk'

export default function App() {
  return (
    <ToastProvider>
      <HashRouter>
        <Routes>
          <Route path="/kiosk" element={<Kiosk />} />
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="/canli" element={<Live />} />
            <Route path="/ogrenciler" element={<Students />} />
            <Route path="/yoklama" element={<Attendance />} />
            <Route path="/program" element={<SchedulePage />} />
            <Route path="/bilinmeyenler" element={<Unknowns />} />
            <Route path="/ayarlar" element={<SettingsPage />} />
          </Route>
        </Routes>
      </HashRouter>
    </ToastProvider>
  )
}
