import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, ErrorBanner, Icon } from '../../components/ui'
import { api } from '../../services/api'

interface TemplateInfo {
  dataset_type: string
  filename: string
  description: string
  required_columns: string[]
  optional_columns: string[]
  all_columns: string[]
  dependency_order: number
}

interface InspectedSheet {
  sheet_name: string
  row_count: number
  headers: string[]
  suggested_dataset_type: string
  suggested_mapping: Record<string, string>
  sample_rows: Record<string, string>[]
}

interface InspectResponse {
  filename: string
  file_format: 'csv' | 'xlsx'
  file_size_bytes: number
  sheets: InspectedSheet[]
  warnings: string[]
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
  file_format: string
  sheet_name: string | null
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
  total_rows: number
  created_count: number
  updated_count: number
  skipped_count: number
  error_rows: number
  warning_count: number
  message: string
}

export function DataUploadPage() {
  const [templates, setTemplates] = useState<TemplateInfo[]>([])
  const [datasetType, setDatasetType] = useState('products')
  const [importMode, setImportMode] = useState<'append' | 'update' | 'initial'>('append')
  const [file, setFile] = useState<File | null>(null)
  const [dragActive, setDragActive] = useState(false)
  const [inspectInfo, setInspectInfo] = useState<InspectResponse | null>(null)
  const [selectedSheet, setSelectedSheet] = useState<string>('')
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({})

  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [preview, setPreview] = useState<PreviewResponse | null>(null)
  const [commitResult, setCommitResult] = useState<CommitResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [inspecting, setInspecting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<TemplateInfo[]>('/import/templates').then(setTemplates).catch(() => {})
  }, [])

  const selectedTemplate = templates.find((t) => t.dataset_type === datasetType)
  const activeSheetInfo = inspectInfo?.sheets.find((s) => s.sheet_name === selectedSheet) || inspectInfo?.sheets[0]

  const handleFileSelected = async (picked: File | null) => {
    if (!picked) return
    const low = picked.name.toLowerCase()
    if (!low.endsWith('.csv') && !low.endsWith('.xlsx')) {
      setError('Unsupported file type. Please select an Excel (.xlsx) or CSV (.csv) file.')
      return
    }
    setFile(picked)
    setError('')
    setInspectInfo(null)
    setInspecting(true)
    try {
      const form = new FormData()
      form.append('file', picked)
      const info = await api.post<InspectResponse>('/import/inspect', form)
      setInspectInfo(info)
      if (info.sheets.length > 0) {
        const first = info.sheets[0]
        setSelectedSheet(first.sheet_name)
        setDatasetType(first.suggested_dataset_type)
        setColumnMapping(first.suggested_mapping)
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not read file.')
      setFile(null)
    } finally {
      setInspecting(false)
    }
  }

  const handleSheetChange = (sname: string) => {
    setSelectedSheet(sname)
    const sh = inspectInfo?.sheets.find((s) => s.sheet_name === sname)
    if (sh) {
      setDatasetType(sh.suggested_dataset_type)
      setColumnMapping(sh.suggested_mapping)
    }
  }

  const handleDatasetTypeChange = (ds: string) => {
    setDatasetType(ds)
    if (activeSheetInfo) {
      const tpl = templates.find((t) => t.dataset_type === ds)
      const allowed = new Set(tpl?.all_columns || [])
      const nextMap: Record<string, string> = {}
      for (const h of activeSheetInfo.headers) {
        if (allowed.has(h)) nextMap[h] = h
        else if (activeSheetInfo.suggested_mapping[h] && allowed.has(activeSheetInfo.suggested_mapping[h])) {
          nextMap[h] = activeSheetInfo.suggested_mapping[h]
        }
      }
      setColumnMapping(nextMap)
    }
  }

  const handlePreview = async () => {
    if (!file) {
      setError('Please select an Excel (.xlsx) or CSV (.csv) file first.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const form = new FormData()
      form.append('dataset_type', datasetType)
      form.append('import_mode', importMode)
      if (inspectInfo?.file_format === 'xlsx' && selectedSheet) {
        form.append('sheet_name', selectedSheet)
      }
      form.append('column_mapping', JSON.stringify(columnMapping))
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
    setInspectInfo(null)
    setSelectedSheet('')
    setColumnMapping({})
    setPreview(null)
    setCommitResult(null)
    setError('')
    setStep(1)
  }

  // Build quick error lookup for highlighting preview cells
  const cellErrors = new Map<string, string>()
  if (preview) {
    for (const e of preview.errors) {
      if (e.severity === 'error' && e.column_name) {
        cellErrors.set(`${e.row_number}:${e.column_name}`, e.message)
      }
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink-main tracking-tight">Data Upload</h1>
        <p className="text-sm text-ink-secondary mt-0.5">
          Upload Excel (.xlsx) workbooks or CSV (.csv) files directly — preview, map columns, and validate before importing.
        </p>
      </div>

      {/* 3-Step Indicator */}
      <Card className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {[
            { num: 1, title: 'Upload Excel or CSV', sub: 'Select worksheet & map columns' },
            { num: 2, title: 'Preview & Validate', sub: 'Inspect rows, types & errors' },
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
        <Card className="p-6 space-y-6">
          {/* Drag-and-drop Upload Excel or CSV */}
          <label
            onDragOver={(e) => {
              e.preventDefault()
              setDragActive(true)
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragActive(false)
              handleFileSelected(e.dataTransfer.files?.[0] || null)
            }}
            className={`block border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
              dragActive ? 'border-roast bg-cream-tint/40' : 'border-hairline bg-surface-subtle/60 hover:border-roast/50'
            }`}
          >
            <input
              type="file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              className="hidden"
              onChange={(e) => handleFileSelected(e.target.files?.[0] || null)}
            />
            <div className="w-12 h-12 rounded-full bg-cream-tint text-roast flex items-center justify-center mx-auto mb-3">
              <Icon name="cloud_upload" className="text-2xl" />
            </div>
            <div className="text-sm font-semibold text-ink-main">
              {inspecting ? 'Inspecting file...' : file ? file.name : 'Upload Excel or CSV'}
            </div>
            <div className="text-xs text-ink-secondary mt-1">
              {file ? (
                <span className="inline-flex items-center gap-2">
                  <Badge variant="accent">{file.name.toLowerCase().endsWith('.xlsx') ? 'XLSX' : 'CSV'}</Badge>
                  <span>{(file.size / 1024).toFixed(1)} KB</span>
                  {activeSheetInfo && <span>· {activeSheetInfo.row_count} rows detected</span>}
                </span>
              ) : (
                'Drag and drop a .xlsx or .csv file here, or click to browse'
              )}
            </div>
          </label>

          {/* Excel Worksheet Selector (shown when .xlsx is uploaded) */}
          {inspectInfo?.file_format === 'xlsx' && (
            <div className="p-4 rounded-xl bg-surface-subtle border border-hairline space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-ink-main">
                    Detected Worksheets ({inspectInfo.sheets.length})
                  </h3>
                  <p className="text-xs text-ink-secondary">
                    Choose the worksheet you want to validate and import.
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                {inspectInfo.sheets.map((sh) => (
                  <button
                    key={sh.sheet_name}
                    type="button"
                    onClick={() => handleSheetChange(sh.sheet_name)}
                    className={`text-left p-3 rounded-lg border transition-colors ${
                      selectedSheet === sh.sheet_name
                        ? 'bg-cream-tint border-roast/50'
                        : 'bg-surface border-hairline hover:border-roast/30'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-ink-main truncate">{sh.sheet_name}</span>
                      <Badge variant="neutral">{sh.row_count} rows</Badge>
                    </div>
                    <div className="text-[11px] text-ink-secondary mt-1 truncate">
                      Suggested: <span className="font-medium text-roast">{sh.suggested_dataset_type}</span>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Dataset Type & Import Mode */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-ink-secondary mb-1.5">
                Target Vipanika Dataset {activeSheetInfo ? '(auto-detected)' : ''}
              </label>
              <select
                value={datasetType}
                onChange={(e) => handleDatasetTypeChange(e.target.value)}
                className="w-full px-3 py-2.5 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
              >
                {templates.map((t) => (
                  <option key={t.dataset_type} value={t.dataset_type}>
                    {t.dependency_order}. {t.dataset_type} ({t.filename})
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
                Download blank CSV template ({datasetType}.csv)
              </button>
            </div>
          </div>

          {/* Column Mapping UI (for both Excel & CSV when column names differ) */}
          {activeSheetInfo && selectedTemplate && (
            <div className="p-4 rounded-xl bg-surface-subtle border border-hairline space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-ink-main">Column Mapping</h3>
                  <p className="text-xs text-ink-secondary">
                    Verify how your file&apos;s columns map to Vipanika fields. Required fields:{' '}
                    <span className="font-mono text-ink-main">{selectedTemplate.required_columns.join(', ')}</span>
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                {activeSheetInfo.headers.map((srcCol) => (
                  <div key={srcCol} className="flex items-center gap-2 bg-surface p-2 rounded-lg border border-hairline">
                    <span className="text-xs font-mono text-ink-main truncate flex-1" title={srcCol}>
                      {srcCol}
                    </span>
                    <span className="text-xs text-ink-muted">→</span>
                    <select
                      value={columnMapping[srcCol] || ''}
                      onChange={(e) =>
                        setColumnMapping((prev) => ({
                          ...prev,
                          [srcCol]: e.target.value,
                        }))
                      }
                      className="text-xs px-2 py-1 rounded border border-hairline bg-surface-subtle max-w-[150px]"
                    >
                      <option value="">(Ignore)</option>
                      {selectedTemplate.all_columns.map((targetCol) => (
                        <option key={targetCol} value={targetCol}>
                          {targetCol}
                          {selectedTemplate.required_columns.includes(targetCol) ? ' *' : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="button"
              disabled={!file || busy || inspecting}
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
              <div className="flex items-center gap-2">
                <h2 className="text-base font-semibold text-ink-main">Validation Preview: {preview.filename}</h2>
                <Badge variant="accent">{preview.file_format.toUpperCase()}</Badge>
                {preview.sheet_name && <Badge>{preview.sheet_name}</Badge>}
              </div>
              <p className="text-xs text-ink-secondary mt-0.5">
                {preview.total_rows} rows scanned · {preview.valid_rows} valid · {preview.error_rows} invalid · {preview.warning_count} warnings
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
                <span className="text-xs font-semibold text-red-ink">Row &amp; column issues detected ({preview.errors.length})</span>
                <button
                  type="button"
                  onClick={() => api.downloadCsv(`/import/batches/${preview.batch_id}/errors?format=csv`, `errors_${preview.dataset_type}.csv`)}
                  className="text-xs font-medium text-red-ink underline"
                >
                  Download Rejected Rows CSV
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
                    <th className="px-2.5 py-2 text-left font-semibold text-ink-muted">#</th>
                    {preview.detected_columns.map((c) => (
                      <th key={c} className="px-3 py-2 text-left font-semibold text-ink-secondary whitespace-nowrap">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline">
                  {preview.preview_rows.slice(0, 10).map((row, idx) => {
                    const rowNum = idx + 2
                    return (
                      <tr key={idx}>
                        <td className="px-2.5 py-2 text-ink-muted font-mono">{rowNum}</td>
                        {preview.detected_columns.map((c) => {
                          const cellErr = cellErrors.get(`${rowNum}:${c}`)
                          return (
                            <td
                              key={c}
                              title={cellErr || undefined}
                              className={`px-3 py-2 whitespace-nowrap font-mono ${
                                cellErr ? 'bg-red-bg text-red-ink font-semibold' : 'text-ink-main'
                              }`}
                            >
                              {row[c] || ''}
                            </td>
                          )
                        })}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setStep(1)}
              className="px-4 py-2 rounded-lg border border-hairline text-sm font-medium text-ink-main hover:bg-surface-subtle"
            >
              ← Fix Mapping or File
            </button>
            <button
              type="button"
              disabled={busy || preview.status === 'failed' || preview.valid_rows === 0}
              onClick={handleCommit}
              className="px-5 py-2.5 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold disabled:opacity-50"
            >
              {busy ? 'Importing...' : `Confirm & Import ${preview.valid_rows} Valid Rows`}
            </button>
          </div>
        </Card>
      )}

      {step === 3 && commitResult && (
        <Card className="p-8 text-center space-y-5">
          <div className="w-14 h-14 rounded-full bg-emerald-bg text-emerald-ink flex items-center justify-center mx-auto">
            <Icon name="check_circle" className="text-3xl" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-ink-main">Import Complete</h2>
            <p className="text-sm text-ink-secondary max-w-lg mx-auto mt-1">{commitResult.message}</p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 max-w-2xl mx-auto text-left">
            <div className="p-3 rounded-lg bg-surface-subtle border border-hairline">
              <div className="text-[11px] text-ink-secondary">Total Processed</div>
              <div className="text-lg font-bold tabular-nums">{commitResult.total_rows}</div>
            </div>
            <div className="p-3 rounded-lg bg-emerald-bg/40 border border-emerald-200">
              <div className="text-[11px] text-emerald-ink">Imported</div>
              <div className="text-lg font-bold tabular-nums text-emerald-ink">
                {commitResult.created_count + commitResult.updated_count}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-red-bg/40 border border-red-200">
              <div className="text-[11px] text-red-ink">Rejected</div>
              <div className="text-lg font-bold tabular-nums text-red-ink">{commitResult.error_rows}</div>
            </div>
            <div className="p-3 rounded-lg bg-surface-subtle border border-hairline">
              <div className="text-[11px] text-ink-secondary">Skipped / Dup</div>
              <div className="text-lg font-bold tabular-nums">{commitResult.skipped_count}</div>
            </div>
            <div className="p-3 rounded-lg bg-surface-subtle border border-hairline">
              <div className="text-[11px] text-ink-secondary">Status</div>
              <div className="text-xs font-semibold capitalize mt-1">{commitResult.status.replace(/_/g, ' ')}</div>
            </div>
          </div>

          <div className="flex items-center justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={reset}
              className="px-4 py-2 rounded-lg border border-hairline text-sm font-medium hover:bg-surface-subtle"
            >
              Upload Another File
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
