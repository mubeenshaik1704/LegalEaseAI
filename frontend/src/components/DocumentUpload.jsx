import { useRef, useState } from 'react'
import { FileUp, Loader2, Trash2, UploadCloud } from 'lucide-react'
import { uploadDocument } from '../services/documentService.js'

const ACCEPTED_EXTENSIONS = [
  '.txt',
  '.pdf',
  '.docx',
  '.png',
  '.jpg',
  '.jpeg',
  '.webp',
  '.tif',
  '.tiff',
]
const MAX_FILE_SIZE = 10 * 1024 * 1024 // 10 MB

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function DocumentUpload({ onUploaded, onStageChange }) {
  const inputRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const [file, setFile] = useState(null)
  const [consent, setConsent] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  function validateAndSelect(candidate) {
    setError('')
    setSuccess('')
    if (!candidate) return

    const lower = candidate.name.toLowerCase()
    if (!ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
      setError(
        `Unsupported format. Allowed: ${ACCEPTED_EXTENSIONS.join(', ')}.`,
      )
      return
    }
    if (candidate.size === 0) {
      setError('The selected file is empty.')
      return
    }
    if (candidate.size > MAX_FILE_SIZE) {
      setError('File is too large. Maximum allowed size is 10 MB.')
      return
    }
    setFile(candidate)
  }

  function handleDrop(event) {
    event.preventDefault()
    setDragging(false)
    const dropped = event.dataTransfer?.files?.[0]
    validateAndSelect(dropped)
  }

  function handleRemoveFile() {
    setFile(null)
    setProgress(0)
    setError('')
    if (inputRef.current) inputRef.current.value = ''
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (!file) {
      setError('Please select a document first.')
      return
    }
    if (!consent) {
      setError('Please confirm the privacy notice before uploading.')
      return
    }

    setError('')
    setSuccess('')
    setUploading(true)
    setProgress(25)
    if (onStageChange) onStageChange(1)

    try {
      const progressTimer = setInterval(() => {
        setProgress((prev) => (prev < 80 ? prev + 15 : prev))
      }, 250)
      if (onStageChange) onStageChange(2)
      const result = await uploadDocument(file)
      clearInterval(progressTimer)
      setProgress(100)
      if (onStageChange) {
        onStageChange(result.extraction_method?.includes('ocr') ? 3 : 4)
      }
      setSuccess(
        `Uploaded "${result.filename}" (${result.characters.toLocaleString()} characters via ${result.extraction_method}).`,
      )
      setFile(null)
      setConsent(false)
      if (inputRef.current) inputRef.current.value = ''
      if (onUploaded) onUploaded(result)
    } catch (err) {
      setProgress(0)
      if (onStageChange) onStageChange(0)
      setError(err.message || 'Upload failed. Please try again.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition ${
          dragging
            ? 'border-teal-400 bg-teal-500/10'
            : 'border-slate-700 bg-slate-950/60 hover:border-teal-500/50'
        }`}
      >
        <div className="mb-3 rounded-xl bg-teal-500/15 p-3 text-teal-300">
          <UploadCloud className="h-6 w-6" aria-hidden="true" />
        </div>
        <p className="text-sm font-medium text-white">
          Drag &amp; drop your legal document here
        </p>
        <p className="mt-1 text-xs text-slate-400">
          Supports PDF, DOCX, TXT, and scanned images (PNG, JPG, WEBP, TIFF) up to 10 MB
        </p>

        <input
          ref={inputRef}
          id="upload-file-input"
          type="file"
          accept=".txt,.pdf,.docx,.png,.jpg,.jpeg,.webp,.tif,.tiff"
          onChange={(e) => validateAndSelect(e.target.files?.[0])}
          className="sr-only"
        />
        <label
          htmlFor="upload-file-input"
          className="mt-4 cursor-pointer rounded-lg border border-teal-400/50 bg-teal-500/10 px-4 py-2 text-xs font-semibold text-teal-200 transition hover:bg-teal-500/20"
        >
          Browse Files
        </label>
      </div>

      {file && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/80 px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <FileUp className="h-4 w-4 shrink-0 text-teal-400" aria-hidden="true" />
            <div className="min-w-0">
              <p className="truncate text-xs font-semibold text-white">{file.name}</p>
              <p className="text-[11px] text-slate-400">{formatBytes(file.size)}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleRemoveFile}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-500/10 hover:text-rose-300"
            aria-label="Remove selected file"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      )}

      {uploading && (
        <div className="space-y-1.5">
          <div className="flex justify-between text-[11px] text-teal-300">
            <span>Uploading &amp; extracting text...</span>
            <span>{progress}%</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-teal-400 transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
          className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500 focus:ring-teal-400"
        />
        <span>
          I understand this file is stored privately inside my account workspace and MongoDB Atlas for informational review only. Nothing is sent to Groq until I explicitly request AI analysis.
        </span>
      </label>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      )}
      {success && (
        <div role="status" className="rounded-lg border border-teal-400/40 bg-teal-500/10 px-4 py-2.5 text-xs text-teal-200">
          {success}
        </div>
      )}

      <button
        type="submit"
        disabled={uploading || !file || !consent}
        className="inline-flex items-center gap-2 rounded-lg bg-teal-500 px-5 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {uploading && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
        {uploading ? 'Processing Upload...' : 'Upload & Extract Text'}
      </button>
    </form>
  )
}

export default DocumentUpload
