import { ShieldAlert } from 'lucide-react'

export const LEGAL_DISCLAIMER_TEXT =
  'LegalEase AI provides legal information and document explanations for educational and informational purposes only. It does not provide professional legal advice, determine legal validity, guarantee legal outcomes, or replace a qualified lawyer.'

function Disclaimer({ compact = false, className = '' }) {
  if (compact) {
    return (
      <div
        className={`flex items-start gap-2.5 rounded-xl border border-teal-500/25 bg-teal-500/5 px-3.5 py-2.5 text-xs text-slate-300 ${className}`}
      >
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-teal-400" aria-hidden="true" />
        <p>{LEGAL_DISCLAIMER_TEXT}</p>
      </div>
    )
  }

  return (
    <div
      className={`glass-card flex items-start gap-3.5 rounded-2xl p-5 shadow-lg shadow-slate-950/40 ${className}`}
    >
      <div className="rounded-lg bg-teal-500/15 p-2 text-teal-300">
        <ShieldAlert className="h-5 w-5" aria-hidden="true" />
      </div>
      <div className="space-y-1">
        <h3 className="text-sm font-semibold text-white">Legal Information Disclaimer</h3>
        <p className="text-xs leading-relaxed text-slate-300">{LEGAL_DISCLAIMER_TEXT}</p>
      </div>
    </div>
  )
}

export default Disclaimer
