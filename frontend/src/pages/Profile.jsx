import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Globe, Loader2, LogOut, Shield, User } from 'lucide-react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { changePassword } from '../services/authService.js'

function Profile() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [preferredLang, setPreferredLang] = useState(
    () => localStorage.getItem('legalease_pref_lang') || 'English',
  )
  const [notifications, setNotifications] = useState(true)
  const [savedMsg, setSavedMsg] = useState('')

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [changingPw, setChangingPw] = useState(false)
  const [pwMsg, setPwMsg] = useState('')
  const [pwErr, setPwErr] = useState('')

  function handleSavePrefs(event) {
    event.preventDefault()
    localStorage.setItem('legalease_pref_lang', preferredLang)
    setSavedMsg('Preferences saved locally.')
  }

  async function handleChangePassword(event) {
    event.preventDefault()
    setPwErr('')
    setPwMsg('')
    if (newPassword.length < 8) {
      setPwErr('New password must be at least 8 characters long.')
      return
    }
    if (newPassword !== confirmPassword) {
      setPwErr('New password and confirmation do not match.')
      return
    }

    setChangingPw(true)
    try {
      const res = await changePassword({ currentPassword, newPassword })
      setPwMsg(res.message || 'Password updated successfully.')
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
    } catch (err) {
      setPwErr(err.message || 'Could not update password.')
    } finally {
      setChangingPw(false)
    }
  }

  async function handleLogout() {
    await logout()
    navigate('/')
  }

  return (
    <DashboardLayout
      title="Profile & Settings"
      subtitle="Manage your account details, password, language preference, and privacy controls"
    >
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="glass-card rounded-2xl p-6 space-y-4">
          <div className="flex items-center gap-2 text-teal-300">
            <User className="h-5 w-5" />
            <h2 className="text-base font-semibold text-white">Account Information</h2>
          </div>

          <div className="space-y-3 text-xs">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="text-[11px] text-slate-400">Full Name</p>
              <p className="mt-1 font-semibold text-white">{user?.name || '—'}</p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="text-[11px] text-slate-400">Email Address</p>
              <p className="mt-1 font-semibold text-white">{user?.email || '—'}</p>
            </div>
          </div>

          <form onSubmit={handleChangePassword} className="space-y-3 border-t border-slate-800 pt-4 text-xs">
            <h3 className="flex items-center gap-1.5 font-semibold text-white">
              <Shield className="h-4 w-4 text-teal-400" /> Change Password
            </h3>
            <input
              type="password"
              required
              placeholder="Current password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
            />
            <input
              type="password"
              required
              minLength={8}
              placeholder="New password (min 8 chars)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
            />
            <input
              type="password"
              required
              minLength={8}
              placeholder="Confirm new password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
            />
            {pwErr && <p role="alert" className="text-rose-300">{pwErr}</p>}
            {pwMsg && <p role="status" className="text-teal-300">{pwMsg}</p>}
            <button
              type="submit"
              disabled={changingPw}
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-500 px-4 py-2 font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
            >
              {changingPw && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Update Password
            </button>
          </form>

          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/20"
          >
            <LogOut className="h-4 w-4" /> Logout
          </button>
        </section>

        <section className="glass-card rounded-2xl p-6 space-y-4">
          <div className="flex items-center gap-2 text-cyan-300">
            <Globe className="h-5 w-5" />
            <h2 className="text-base font-semibold text-white">Language &amp; Notification Preferences</h2>
          </div>

          <form onSubmit={handleSavePrefs} className="space-y-4 text-xs">
            <div>
              <label htmlFor="pref-lang" className="mb-1.5 block font-medium text-slate-200">
                Preferred Explanation Language
              </label>
              <select
                id="pref-lang"
                value={preferredLang}
                onChange={(e) => setPreferredLang(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
              >
                <option value="English">English</option>
                <option value="Telugu">Telugu (తెలుగు)</option>
                <option value="Hindi">Hindi (हिन्दी)</option>
                <option value="Tamil">Tamil (தமிழ்)</option>
                <option value="Kannada">Kannada (ಕನ್ನಡ)</option>
              </select>
            </div>

            <label className="flex items-center gap-2.5 text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={notifications}
                onChange={(e) => setNotifications(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500"
              />
              Show in-app deadline review reminders
            </label>

            {savedMsg && <p className="text-teal-300">{savedMsg}</p>}

            <button
              type="submit"
              className="rounded-lg bg-teal-500 px-5 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400"
            >
              Save Preferences
            </button>
          </form>
        </section>
      </div>
    </DashboardLayout>
  )
}

export default Profile
