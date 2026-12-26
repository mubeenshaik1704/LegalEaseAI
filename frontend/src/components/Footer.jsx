import { Link } from 'react-router-dom'
import { Scale } from 'lucide-react'
import { LEGAL_DISCLAIMER_TEXT } from './Disclaimer.jsx'

function Footer() {
  return (
    <footer id="about" className="border-t border-teal-500/15 bg-slate-950/90 text-slate-400">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-8 md:grid-cols-4">
          <div className="space-y-3 md:col-span-2">
            <Link to="/" className="inline-flex items-center gap-2 text-base font-bold text-white">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-500/20 text-teal-300">
                <Scale className="h-4 w-4" aria-hidden="true" />
              </span>
              LegalEase <span className="text-teal-400">AI</span>
            </Link>
            <p className="max-w-md text-xs leading-relaxed text-slate-400">
              An intelligent legal information platform that helps ordinary readers simplify
              complex agreements, regulations, and official notices using LLMs, RAG, OCR, and
              verified official resources.
            </p>
          </div>

          <div className="space-y-2.5">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              Platform
            </h4>
            <ul className="space-y-2 text-xs">
              <li>
                <Link to="/" className="hover:text-teal-300">
                  About
                </Link>
              </li>
              <li>
                <Link to="/knowledge-base" className="hover:text-teal-300">
                  Verified Knowledge Base
                </Link>
              </li>
              <li>
                <Link to="/login" className="hover:text-teal-300">
                  Login
                </Link>
              </li>
              <li>
                <Link to="/register" className="hover:text-teal-300">
                  Get Started
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2.5">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              Legal &amp; Contact
            </h4>
            <ul className="space-y-2 text-xs">
              <li>
                <a href="#disclaimer" className="hover:text-teal-300">
                  Disclaimer
                </a>
              </li>
              <li>
                <a href="mailto:support@legalease.local" className="hover:text-teal-300">
                  Contact
                </a>
              </li>
              <li>
                <span className="text-slate-400">Privacy Policy (Local-First Storage)</span>
              </li>
              <li>
                <span className="text-slate-400">Terms (Informational Use Only)</span>
              </li>
            </ul>
          </div>
        </div>

        <div
          id="disclaimer"
          className="mt-8 rounded-xl border border-slate-800/80 bg-slate-900/50 p-4 text-xs leading-relaxed text-slate-400"
        >
          <strong className="text-slate-200">Disclaimer:</strong> {LEGAL_DISCLAIMER_TEXT}
        </div>

        <p className="mt-6 text-center text-[11px] text-slate-500">
          © {new Date().getFullYear()} LegalEase AI — Educational Full-Stack Generative AI Project.
        </p>
      </div>
    </footer>
  )
}

export default Footer
