import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'

function FeatureCard({ icon: Icon, title, description, to, actionLabel = 'Explore' }) {
  return (
    <article className="glass-card group flex flex-col justify-between rounded-2xl p-6 shadow-lg shadow-slate-950/40 transition hover:border-teal-400/40 hover:bg-slate-900/85">
      <div>
        <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl bg-teal-500/15 text-teal-300 transition group-hover:bg-teal-500/25">
          {Icon && <Icon className="h-5 w-5" aria-hidden="true" />}
        </div>
        <h3 className="text-base font-semibold text-white">{title}</h3>
        <p className="mt-2 text-xs leading-relaxed text-slate-400">{description}</p>
      </div>

      {to && (
        <Link
          to={to}
          className="mt-5 inline-flex items-center gap-1.5 text-xs font-semibold text-teal-300 transition group-hover:gap-2 group-hover:text-teal-200"
        >
          {actionLabel}
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      )}
    </article>
  )
}

export default FeatureCard
