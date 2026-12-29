import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, ErrorBanner, Icon } from '../../components/ui'
import { api } from '../../services/api'

interface TemplateInfo {
  dataset_type: string
  filename: string
  description: string
  required_columns: string[]
  dependency_order: number
}

interface PreviewError {
  id: string
  row_number: number
  column_name: string | null
  invalid_value: string | null
  error_code: string
  message: string
  severity: string
}

interface PreviewResponse {
  batch_id: string
  dataset_type: string
  filename: string
  status: string
  detected_columns: string[]
  missing_required_columns: string[]
  total_rows: number
  valid_rows: number
  error_rows: number
  warning_count: number
  would_create: number
  would_update: number
  would_skip: number
  preview_rows: Record<string, string>[]
  errors: PreviewError[]
  warnings: string[]
}

interface CommitResponse {
  batch_id: string
  dataset_type: string
  status: string
  created_count: number
  updated_count: number
  skipped_count: number
  warning_count: number
  message: string
}

export function DataUploadPage() {
  const [templates, setTemplates] = useState<TemplateInfo[]>([])
  const [datasetType, setDatasetType] = useState('products')
  const [importMode, setImportMode] = useState<'append' | 'update' | 'initial'>('append')
  const [file, setFile] = useState<File | null>(null)
  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [preview, setPreview] = useState<PreviewResponse | null>(null)
  const [commitResult, setCommitResult] = useState<CommitResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<TemplateInfo[]>('/import/templates').then(setTemplates).catch(() => {})
  }, [])

  const selectedTemplate = templates.find((t) => t.dataset_type === datasetType)

  const handlePreview = async () => {
    if (!file) {
      setError('Please select a UTF-8 .csv file first.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const form = new FormData()
      form.append('dataset_type', datasetType)
      form.append('import_mode', importMode)
      form.append('file', file)
      const res = await api.post<PreviewResponse>('/import/preview', form)
      setPreview(res)
      setStep(2)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Preview failed.')
    } finally {
      setBusy(false)
    }
  }

  const handleCommit = async () => {
    if (!preview) return
    setBusy(true)
    setError('')
    try {
      const res = await api.post<CommitResponse>(`/import/batches/${preview.batch_id}/commit`)
      setCommitResult(res)
      setStep(3)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Import commit failed.')
    } finally {
      setBusy(false)
    }
  }

  const reset = () => {
    setFile(null)
    setPreview(null)
    setCommitResult(null)
    setError('')
    setStep(1)
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink-main tracking-tight">Data Upload</h1>
        <p className="text-sm text-ink-secondary mt-0.5">
          Import sales, inventory, products, or customer spreadsheets in three safe, validated steps.
        </p>
      </div>

      {/* 3-Step Stitch Indicator */}
      <Card className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {[
            { num: 1, title: 'Choose Dataset & File', sub: 'Select CSV template & upload' },
            { num: 2, title: 'Preview & Check Columns', sub: 'Verify sample rows & errors' },
            { num: 3, title: 'Import Complete', sub: 'Digital twin updated atomically' },
          ].map((s) => {
            const active = step === s.num
            const done = step > s.num
            return (
              <div
                key={s.num}
                className={`flex items-center gap-3 rounded-lg p-3 border ${
                  active
                    ? 'bg-cream-tint border-roast/40'
                    : done
                    ? 'bg-emerald-bg/50 border-emerald-200'
                    : 'bg-surface-subtle border-hairline'
                }`}
              >
                <div
                  className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${
                    active ? 'bg-espresso text-white' : done ? 'bg-emerald-ink text-white' : 'bg-white border border-hairline text-ink-secondary'
                  }`}
                >
                  {done ? '✓' : s.num}
                </div>
                <div>
                  <div className="text-sm font-semibold text-ink-main">{s.title}</div>
                  <div className="text-[11px] text-ink-secondary">{s.sub}</div>
                </div>
              </div>
            )
          })}
        </div>
      </Card>

      {error && <ErrorBanner message={error} />}

      {step === 1 && (
        <Card className="p-6 space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-ink-secondary mb-1.5">Dataset Type (in dependency order)</label>
              <select
                value={datasetType}
                onChange={(e) => setDatasetType(e.target.value)}
                className="w-full px-3 py-2.5 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
              >
                {templates.map((t) => (
                  <option key={t.dataset_type} value={t.dataset_type}>
                    {t.dependency_order}. {t.filename} — {t.dataset_type}
                  </option>
                ))}
              </select>
              {selectedTemplate && (
                <p className="text-xs text-ink-secondary mt-1.5">{selectedTemplate.description}</p>
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold text-ink-secondary mb-1.5">Import Mode</label>
              <select
                value={importMode}
                onChange={(e) => setImportMode(e.target.value as 'append' | 'update' | 'initial')}
                className="w-full px-3 py-2.5 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
              >
                <option value="append">Append new records (skip duplicates)</option>
                <option value="update">Update existing master records by SKU/code</option>
                <option value="initial">Initial load</option>
              </select>
              <button
                type="button"
                onClick={() => api.downloadCsv(`/import/templates/${datasetType}/download`, `${datasetType}.csv`)}
                className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-roast hover:underline"
              >
                <Icon name="download" className="text-sm" />
                Download empty CSV template ({datasetType}.csv)
              </button>
            </div>
          </div>

          <label className="block border-2 border-dashed border-hairline rounded-xl bg-surface-subtle/60 p-10 text-center cursor-pointer hover:border-roast/50 transition-colors">
            <input
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
            <div className="w-12 h-12 rounded-full bg-cream-tint text-roast flex items-center justify-center mx-auto mb-3">
              <Icon name="cloud_upload" className="text-2xl" />
            </div>
            <div className="text-sm font-semibold text-ink-main">
              {file ? file.name : 'Select a CSV file from your computer'}
            </div>
            <div className="text-xs text-ink-secondary mt-1">
              {file ? `${(file.size / 1024).toFixed(1)} KB ready for validation` : 'UTF-8 CSV matching the template header row'}
            </div>
          </label>

          <div className="flex justify-end">
            <button
              type="button"
              disabled={!file || busy}
              onClick={handlePreview}
              className="px-5 py-2.5 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold disabled:opacity-50"
            >
              {busy ? 'Validating...' : 'Continue to Preview →'}
            </button>
          </div>
        </Card>
      )}

      {step === 2 && preview && (
        <Card className="p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-ink-main">Validation Preview: {preview.filename}</h2>
              <p className="text-xs text-ink-secondary mt-0.5">
                {preview.total_rows} rows scanned · {preview.valid_rows} valid · {preview.error_rows} error rows · {preview.warning_count} warnings
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant="success">Create: {preview.would_create}</Badge>
              <Badge variant="accent">Update: {preview.would_update}</Badge>
              <Badge variant="neutral">Skip: {preview.would_skip}</Badge>
            </div>
          </div>

          {preview.errors.length > 0 && (
            <div className="rounded-lg border border-red-200 bg-red-bg/50 p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-red-ink">Row-level issues detected ({preview.errors.length})</span>
                <button
                  type="button"
                  onClick={() => api.downloadCsv(`/import/batches/${preview.batch_id}/errors?format=csv`, `errors_${preview.dataset_type}.csv`)}
                  className="text-xs font-medium text-red-ink underline"
                >
                  Download Error CSV
                </button>
              </div>
              <div className="max-h-40 overflow-y-auto text-xs space-y-1">
                {preview.errors.slice(0, 15).map((e) => (
                  <div key={e.id} className="text-red-ink">
                    Row {e.row_number} [{e.column_name || 'row'}]: {e.message}
                  </div>
                ))}
              </div>
            </div>
          )}

          {preview.preview_rows.length > 0 && (
            <div className="overflow-x-auto border border-hairline rounded-lg">
              <table className="w-full text-xs">
                <thead className="bg-surface-subtle">
                  <tr>
                    {preview.detected_columns.map((c) => (
                      <th key={c} className="px-3 py-2 text-left font-semibold text-ink-secondary whitespace-nowrap">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline">
                  {preview.preview_rows.slice(0, 8).map((row, idx) => (
                    <tr key={idx}>
                      {preview.detected_columns.map((c) => (
                        <td key={c} className="px-3 py-2 text-ink-main whitespace-nowrap font-mono">
                          {row[c] || ''}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={reset}
              className="px-4 py-2 rounded-lg border border-hairline text-sm font-medium text-ink-main hover:bg-surface-subtle"
            >
              ← Choose Another File
            </button>
            <button
              type="button"
              disabled={busy || preview.status === 'failed'}
              onClick={handleCommit}
              className="px-5 py-2.5 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold disabled:opacity-50"
            >
              {busy ? 'Committing...' : `Commit ${preview.valid_rows} Valid Rows`}
            </button>
          </div>
        </Card>
      )}

      {step === 3 && commitResult && (
        <Card className="p-8 text-center space-y-4">
          <div className="w-14 h-14 rounded-full bg-emerald-bg text-emerald-ink flex items-center justify-center mx-auto">
            <Icon name="check_circle" className="text-3xl" />
          </div>
          <h2 className="text-xl font-bold text-ink-main">Import Complete</h2>
          <p className="text-sm text-ink-secondary max-w-lg mx-auto">{commitResult.message}</p>
          <div className="flex items-center justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={reset}
              className="px-4 py-2 rounded-lg border border-hairline text-sm font-medium hover:bg-surface-subtle"
            >
              Upload Next CSV
            </button>
            <Link
              to="/"
              className="px-5 py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold"
            >
              View Dashboard
            </Link>
          </div>
        </Card>
      )}
    </div>
  )
}
