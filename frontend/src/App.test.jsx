import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App.jsx'

describe('LegalEase AI Multi-Page Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    localStorage.clear()
    window.history.pushState({}, '', '/')
  })

  it('renders the landing page hero, features, how it works, and disclaimer', () => {
    render(<App />)

    expect(
      screen.getByRole('heading', { name: /Understand Legal Documents\./i }),
    ).toBeInTheDocument()
    expect(screen.getByText('AI Document Analysis')).toBeInTheDocument()
    expect(screen.getByText('Legal Document Summarization')).toBeInTheDocument()
    expect(screen.getByText('Contract Comparison')).toBeInTheDocument()
    expect(screen.getByText('How It Works')).toBeInTheDocument()
    expect(
      screen.getAllByText(/does not provide professional legal advice/i).length,
    ).toBeGreaterThanOrEqual(1)
  })

  it('allows browsing the public Verified Legal Knowledge Base and Act Explorer without login', async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: 'ok',
          count: 1,
          topics: ['Consumer Protection'],
          index_status: { exists: true, indexed_chunks: 12 },
          resources: [
            {
              id: 'kb1',
              title: 'National Consumer Helpline (Consumer Protection Act, 2019)',
              topic: 'Consumer Protection',
              authority: 'Department of Consumer Affairs, Government of India',
              official_url: 'https://consumerhelpline.gov.in',
              summary: 'Toll-free helpline 1915.',
              verified: true,
              verified_date: '2026-12-24',
            },
          ],
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: 'ok',
          count: 1,
          acts: [
            {
              id: 'indian-contract-act-1872',
              act_name: 'Indian Contract Act, 1872',
              act_number: 'Act No. 9 of 1872',
              category: 'Contract Law',
              amendment_info: 'Check India Code for latest updates.',
              chapters: [
                {
                  chapter_title: 'Chapter II — Contracts',
                  sections: [
                    {
                      section_id: 'ica-sec-10',
                      section_number: 'Section 10',
                      title: 'What agreements are contracts',
                      text_type: 'verbatim_provision',
                      original_text: 'All agreements are contracts if made by free consent.',
                      amendment_note: 'Core requirement.',
                      official_url: 'https://www.indiacode.nic.in',
                      last_checked: '2026-12-24',
                    },
                  ],
                },
              ],
            },
          ],
        }),
      })

    window.history.pushState({}, '', '/knowledge-base')
    render(<App />)

    await waitFor(() => {
      expect(screen.getByText(/National Consumer Helpline/i)).toBeInTheDocument()
      expect(screen.getByText('Verified Official')).toBeInTheDocument()
      expect(screen.getByText(/Public Access — No Login Required/i)).toBeInTheDocument()
      expect(screen.getByText(/All agreements are contracts if made by free consent/i)).toBeInTheDocument()
    })
  })

  it('shows Retry button when fetching Knowledge Base resources fails', async () => {
    globalThis.fetch = vi
      .fn()
      .mockRejectedValueOnce(new Error('Failed to fetch'))
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: 'ok', count: 0, acts: [] }),
      })

    window.history.pushState({}, '', '/knowledge-base')
    render(<App />)

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Retry/i })).toBeInTheDocument()
      expect(screen.getByText(/Could not reach the LegalEase AI backend server/i)).toBeInTheDocument()
    })
  })

  it('redirects unauthenticated users from /dashboard to /login', async () => {
    window.history.pushState({}, '', '/dashboard')
    render(<App />)

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Welcome Back/i })).toBeInTheDocument()
    })
  })

  it('renders authenticated Dashboard overview with user name and live counts', async () => {
    localStorage.setItem('legalease_auth_token', 'valid-token')
    globalThis.fetch = vi
      .fn()
      // GET /api/auth/me
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ id: 'u1', name: 'Mobina', email: 'mobina@example.com' }),
      })
      // GET /api/documents
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: 'ok',
          count: 1,
          documents: [
            {
              id: 'doc-1',
              filename: 'rental.pdf',
              doc_type: 'Rental Agreement',
              extraction_method: 'pypdf',
              has_summary: true,
              has_index: false,
            },
          ],
        }),
      })
      // GET /api/tools/drafts
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: 'ok', count: 0, drafts: [] }),
      })
      // GET /api/reminders
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: 'ok', count: 0, reminders: [] }),
      })

    window.history.pushState({}, '', '/dashboard')
    render(<App />)

    await waitFor(() => {
      expect(screen.getByText(/Welcome back, Mobina/i)).toBeInTheDocument()
      expect(screen.getAllByText('rental.pdf').length).toBeGreaterThanOrEqual(1)
    })
  })

  it('validates registration password confirmation mismatch', async () => {
    window.history.pushState({}, '', '/register')
    render(<App />)

    fireEvent.change(screen.getByLabelText(/Full Name/i), { target: { value: 'Test User' } })
    fireEvent.change(screen.getByLabelText(/Email Address/i), { target: { value: 'test@example.com' } })
    fireEvent.change(screen.getByLabelText(/^Password$/i), { target: { value: 'Password123!' } })
    fireEvent.change(screen.getByLabelText(/Confirm Password/i), { target: { value: 'Different123!' } })
    fireEvent.click(screen.getByRole('button', { name: /Create Account/i }))

    await waitFor(() => {
      expect(screen.getByText(/do not match/i)).toBeInTheDocument()
    })
  })

  it('shows PDF, DOCX, and TXT download buttons and exports the edited draft text', async () => {
    localStorage.setItem('legalease_auth_token', 'valid-token')
    const fakeBlob = new Blob(['%PDF-fake'], { type: 'application/pdf' })
    const origCreateObjectURL = URL.createObjectURL
    const origRevokeObjectURL = URL.revokeObjectURL
    URL.createObjectURL = vi.fn(() => 'blob:mock-url')
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    const fetchMock = vi
      .fn()
      // GET /api/auth/me
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ id: 'u1', name: 'Mobina', email: 'mobina@example.com' }),
      })
      // GET /api/tools/draft-templates
      .mockResolvedValueOnce({
        ok: true,
        json: async () => [
          { id: 'rental_notice', label: 'Rental / Tenancy Notice', description: 'Rental notice' },
        ],
      })
      // GET /api/tools/drafts
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: 'ok',
          count: 1,
          drafts: [
            {
              id: 'draft-1',
              draft_type: 'rental_notice',
              template_label: 'Rental / Tenancy Notice',
              subject: 'Deposit Refund Request',
              sender_name: 'Mobina',
              recipient_name: 'Green Valley',
              draft_text: 'Original AI text for ₹10,000',
            },
          ],
        }),
      })
      // POST /api/tools/drafts/export
      .mockResolvedValueOnce({
        ok: true,
        blob: async () => fakeBlob,
        headers: new Headers({
          'Content-Disposition': 'attachment; filename="deposit-refund-request.pdf"',
        }),
      })

    globalThis.fetch = fetchMock
    window.history.pushState({}, '', '/dashboard/drafts')
    render(<App />)

    await waitFor(() => {
      expect(screen.getByText('Deposit Refund Request')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Download PDF' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Download DOCX' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Download TXT' })).toBeInTheDocument()
    })

    const textarea = screen.getByDisplayValue('Original AI text for ₹10,000')
    fireEvent.change(textarea, {
      target: { value: 'Edited user text for ₹24,000' },
    })

    fireEvent.click(screen.getByRole('button', { name: 'Download PDF' }))

    await waitFor(() => {
      expect(
        screen.getByText(/Downloaded "deposit-refund-request\.pdf" \(PDF\)/i),
      ).toBeInTheDocument()
    })

    const exportCall = fetchMock.mock.calls.find(([url]) =>
      String(url).includes('/api/tools/drafts/export'),
    )
    expect(exportCall).toBeTruthy()
    const sentBody = JSON.parse(exportCall[1].body)
    expect(sentBody.format).toBe('pdf')
    expect(sentBody.draft_text).toBe('Edited user text for ₹24,000')

    URL.createObjectURL = origCreateObjectURL
    URL.revokeObjectURL = origRevokeObjectURL
  })
})
