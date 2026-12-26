import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  FileSearch,
  FileText,
  GitCompareArrows,
  Languages,
  Lock,
  MessageSquareText,
  PenLine,
  ScanText,
  ShieldCheck,
  Sparkles,
  Upload,
} from 'lucide-react'
import Navbar from '../components/Navbar.jsx'
import Footer from '../components/Footer.jsx'
import FeatureCard from '../components/FeatureCard.jsx'
import Disclaimer from '../components/Disclaimer.jsx'

const FEATURES = [
  {
    icon: FileSearch,
    title: 'AI Document Analysis',
    description:
      'Extract parties, obligations, clauses, payment terms, penalties, deadlines, and points needing human review.',
    to: '/dashboard/analysis',
    actionLabel: 'Analyze Document',
  },
  {
    icon: FileText,
    title: 'Legal Document Summarization',
    description:
      'Turn dense contracts and official notices into clear, plain-English summaries with copy and download tools.',
    to: '/dashboard/summarization',
    actionLabel: 'Open Summarizer',
  },
  {
    icon: MessageSquareText,
    title: 'Legal AI Chatbot',
    description:
      'Ask RAG-powered questions against your uploaded documents or verified official legal resources with citations.',
    to: '/dashboard/chatbot',
    actionLabel: 'Start Chat',
  },
  {
    icon: GitCompareArrows,
    title: 'Contract Comparison',
    description:
      'Compare two versions of an agreement side-by-side to highlight added, removed, and modified clauses.',
    to: '/dashboard/compare',
    actionLabel: 'Compare Agreements',
  },
  {
    icon: PenLine,
    title: 'Legal Draft Assistant',
    description:
      'Prepare structured, editable complaint drafts, formal requests, and notice responses for lawyer review.',
    to: '/dashboard/drafts',
    actionLabel: 'Create Draft',
  },
  {
    icon: BookOpen,
    title: 'Verified Legal Knowledge Base',
    description:
      'Explore official Government of India portals, acts, and helplines — publicly accessible with no login required.',
    to: '/knowledge-base',
    actionLabel: 'Explore Public KB',
  },
]

const STEPS = [
  {
    number: '01',
    icon: Upload,
    title: 'Upload your legal document',
    text: 'Upload PDF, DOCX, TXT, or scanned image documents privately inside your account.',
  },
  {
    number: '02',
    icon: ScanText,
    title: 'AI extracts and processes the content',
    text: 'Document parsing and OCR extract readable text while classifying document type.',
  },
  {
    number: '03',
    icon: Sparkles,
    title: 'AI identifies important clauses and information',
    text: 'Get structured summaries, obligations, deadlines, risk flags, and regional-language explanations.',
  },
  {
    number: '04',
    icon: MessageSquareText,
    title: 'Ask questions and receive understandable explanations',
    text: 'Query your document via FAISS RAG with exact chunk citations and official source references.',
  },
]

const BENEFITS = [
  'Plain-English explanations designed for ordinary readers, not just lawyers.',
  'Explicit user consent before any document text is sent to Groq Cloud API.',
  'Metadata-only Langfuse tracing keeps private document bodies out of trace logs.',
  'Verified official Government of India portals clearly separated from AI explanations.',
  'Regional language support including Telugu, Hindi, Tamil, and Kannada.',
  'Per-account authentication protects private documents, comparisons, and drafts.',
]

const FORMATS = [
  { name: 'PDF Documents', detail: 'Digital text extraction with PyPDF & PyMuPDF fallback' },
  { name: 'Word (.docx)', detail: 'Extracts both paragraphs and structured tables' },
  { name: 'Scanned Documents', detail: 'Image & scanned PDF OCR via Tesseract when installed' },
  { name: 'Plain Text (.txt)', detail: 'Fast UTF-8 text ingestion up to 10 MB' },
]

function Home() {
  return (
    <div className="min-h-screen navy-grid-bg text-slate-100">
      <Navbar />

      <main>
        {/* Hero */}
        <section className="mx-auto max-w-7xl px-4 pb-16 pt-16 sm:px-6 md:pt-24 lg:px-8">
          <div className="mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-teal-400/30 bg-teal-500/10 px-4 py-1.5 text-xs font-medium text-teal-300">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Powered by RAG, FAISS, Groq &amp; Verified Official Sources
            </span>

            <h1 className="mt-6 text-4xl font-extrabold tracking-tight text-white sm:text-5xl lg:text-6xl">
              Understand Legal Documents.{' '}
              <span className="bg-gradient-to-r from-teal-300 to-cyan-400 bg-clip-text text-transparent">
                Make Informed Decisions.
              </span>
            </h1>

            <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-slate-300 sm:text-lg">
              Simplify complex legal language, understand agreements, identify important
              clauses, and explore verified legal information with the power of AI.
            </p>

            <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
              <Link
                to="/knowledge-base"
                className="inline-flex items-center gap-2 rounded-xl border border-teal-400/40 bg-slate-900/70 px-6 py-3 text-sm font-semibold text-teal-200 transition hover:bg-teal-500/15"
              >
                <BookOpen className="h-4 w-4" aria-hidden="true" />
                Explore Knowledge Base
              </Link>
              <Link
                to="/register"
                className="inline-flex items-center gap-2 rounded-xl bg-teal-500 px-6 py-3 text-sm font-semibold text-slate-950 shadow-lg shadow-teal-500/25 transition hover:bg-teal-400"
              >
                Get Started
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </section>

        {/* Features */}
        <section id="features" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-2xl font-bold text-white sm:text-3xl">
              Everything You Need to Understand Legal Text
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              A clean, consent-first AI workspace built to make legal information accessible.
            </p>
          </div>

          <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feature) => (
              <FeatureCard key={feature.title} {...feature} />
            ))}
          </div>
        </section>

        {/* How It Works */}
        <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="glass-card rounded-3xl p-8 md:p-12">
            <div className="mx-auto max-w-2xl text-center">
              <h2 className="text-2xl font-bold text-white sm:text-3xl">How It Works</h2>
              <p className="mt-2 text-sm text-slate-400">
                From raw agreement to clear, cited plain-English guidance in four simple steps.
              </p>
            </div>

            <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
              {STEPS.map(({ number, icon: Icon, title, text }) => (
                <div
                  key={number}
                  className="rounded-2xl border border-slate-800/80 bg-slate-950/60 p-5"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold tracking-wider text-teal-400">
                      STEP {number}
                    </span>
                    <Icon className="h-4 w-4 text-teal-300" aria-hidden="true" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-white">{title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Key Benefits + Supported Formats */}
        <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="glass-card rounded-2xl p-7">
              <div className="mb-4 inline-flex items-center gap-2 text-teal-300">
                <ShieldCheck className="h-5 w-5" aria-hidden="true" />
                <h2 className="text-lg font-bold text-white">Key Benefits &amp; Privacy</h2>
              </div>
              <ul className="space-y-3">
                {BENEFITS.map((item) => (
                  <li key={item} className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-300">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal-400" aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="glass-card rounded-2xl p-7">
              <div className="mb-4 inline-flex items-center gap-2 text-cyan-300">
                <Languages className="h-5 w-5" aria-hidden="true" />
                <h2 className="text-lg font-bold text-white">Supported Formats &amp; AI Capabilities</h2>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {FORMATS.map((fmt) => (
                  <div
                    key={fmt.name}
                    className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"
                  >
                    <h3 className="text-xs font-semibold text-white">{fmt.name}</h3>
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-400">{fmt.detail}</p>
                  </div>
                ))}
              </div>
              <div className="mt-4 flex items-center gap-2 rounded-xl border border-teal-500/20 bg-teal-500/5 px-4 py-3 text-xs text-slate-300">
                <Lock className="h-4 w-4 shrink-0 text-teal-400" aria-hidden="true" />
                <span>
                  Multilingual explanations (including Telugu), voice input, FAISS vector search, and Langfuse metadata-only tracing.
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Disclaimer */}
        <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6 lg:px-8">
          <Disclaimer />
        </section>
      </main>

      <Footer />
    </div>
  )
}

export default Home
