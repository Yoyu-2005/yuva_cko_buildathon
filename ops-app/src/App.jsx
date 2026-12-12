import { useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { clearOpsKey, getOpsKey, ops } from './api'
import Login from './pages/Login'
import Queue from './pages/Queue'
import ClaimDetail from './pages/ClaimDetail'
import Intakes from './pages/Intakes'
import Shell from './Shell'

export default function App() {
  const [authed, setAuthed] = useState(Boolean(getOpsKey()))

  function signOut() {
    clearOpsKey()
    setAuthed(false)
  }

  return (
    <BrowserRouter>
      {!authed ? (
        <Login onSuccess={() => setAuthed(true)} />
      ) : (
        <Shell onSignOut={signOut}>
          <Routes>
            <Route path="/" element={<Queue />} />
            <Route path="/claims/:id" element={<ClaimDetail />} />
            <Route path="/intakes" element={<Intakes />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Shell>
      )}
    </BrowserRouter>
  )
}
