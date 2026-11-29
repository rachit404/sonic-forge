import { useEffect, useState } from 'react'
import { Download, Loader2, Music2, X } from 'lucide-react'
import { exportApi } from '@/services/api'
import type { Project } from '@/types'

interface ExportJob {
  id: string
  status: 'queued' | 'running' | 'done' | 'failed'
  progress: number
  error?: string | null
}

export function ExportDialog({ project }: { project: Project }) {
  const [open, setOpen] = useState(false)
  const [format, setFormat] = useState('wav')
  const [sampleRate, setSampleRate] = useState(44100)
  const [bitDepth, setBitDepth] = useState(16)
  const [job, setJob] = useState<ExportJob | null>(null)
  const [error, setError] = useState('')
  const bitDepthOptions = format === 'wav' ? [16, 24, 32] : format === 'flac' ? [16, 24] : [16]

  useEffect(() => {
    if (!job || job.status === 'done' || job.status === 'failed') return
    const timer = window.setInterval(async () => {
      try {
        const response = await exportApi.getStatus(project.id, job.id)
        const updated = response.data as ExportJob
        setJob(updated)
        if (updated.status === 'done') {
          const fileResponse = await exportApi.download(project.id, job.id)
          const blobUrl = URL.createObjectURL(fileResponse.data as Blob)
          const anchor = document.createElement('a')
          anchor.href = blobUrl
          anchor.download = `sonicforge-export.${format}`
          anchor.click()
          window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
        }
      } catch (err) {
        setError(`Could not check export progress: ${String(err)}`)
      }
    }, 1000)
    return () => window.clearInterval(timer)
  }, [format, job, project.id])

  const startExport = async () => {
    setError('')
    setJob(null)
    try {
      const response = await exportApi.export(project.id, {
        format,
        sample_rate: sampleRate,
        bit_depth: bitDepth,
      })
      setJob(response.data as ExportJob)
    } catch (err) {
      setError(`Export could not be started: ${String(err)}`)
    }
  }

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm text-gray-300 hover:text-white hover:bg-white/5"
      >
        <Download size={15} />
        Export
      </button>
      {open && (
        <div className="fixed inset-0 z-[100] bg-black/70 flex items-center justify-center p-4">
          <section className="w-full max-w-md bg-surface-raised border border-white/10 rounded-xl p-6 shadow-2xl">
            <header className="flex items-center justify-between mb-5">
              <h2 className="text-lg font-semibold text-white flex items-center gap-2">
                <Music2 size={18} className="text-accent" />
                Export Composition
              </h2>
              <button onClick={() => setOpen(false)} className="text-gray-500 hover:text-white" aria-label="Close export dialog">
                <X size={18} />
              </button>
            </header>
            <div className="space-y-4">
              <label className="block text-sm text-gray-400">
                Format
                <select
                  value={format}
                  onChange={(event) => {
                    const nextFormat = event.target.value
                    setFormat(nextFormat)
                    if (nextFormat !== 'wav' && bitDepth !== 16 && nextFormat !== 'flac') {
                      setBitDepth(16)
                    } else if (nextFormat === 'flac' && bitDepth === 32) {
                      setBitDepth(16)
                    }
                  }}
                  disabled={Boolean(job && ['queued', 'running'].includes(job.status))}
                  className="mt-1 w-full bg-surface border border-white/10 rounded-lg px-3 py-2 text-white"
                >
                  {['wav', 'mp3', 'flac', 'ogg'].map((value) => (
                    <option key={value} value={value}>{value.toUpperCase()}</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm text-gray-400">
                Sample rate
                <select
                  value={sampleRate}
                  onChange={(event) => setSampleRate(Number(event.target.value))}
                  disabled={Boolean(job && ['queued', 'running'].includes(job.status))}
                  className="mt-1 w-full bg-surface border border-white/10 rounded-lg px-3 py-2 text-white"
                >
                  {[22050, 44100, 48000, 96000].map((rate) => (
                    <option key={rate} value={rate}>{rate.toLocaleString()} Hz</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm text-gray-400">
                Bit depth
                <select
                  value={bitDepth}
                  onChange={(event) => setBitDepth(Number(event.target.value))}
                  disabled={Boolean(job && ['queued', 'running'].includes(job.status))}
                  className="mt-1 w-full bg-surface border border-white/10 rounded-lg px-3 py-2 text-white"
                >
                  {bitDepthOptions.map((depth) => (
                    <option key={depth} value={depth}>{depth}-bit</option>
                  ))}
                </select>
                <span className="block text-[11px] text-gray-500 mt-1">
                  WAV supports 16/24/32-bit, FLAC supports 16/24-bit. MP3 and OGG precision is encoder-defined.
                </span>
              </label>
              {job && ['queued', 'running'].includes(job.status) && (
                <div>
                  <div className="flex justify-between text-xs text-gray-400 mb-1">
                    <span className="flex items-center gap-2"><Loader2 size={13} className="animate-spin" /> Rendering mixdown</span>
                    <span>{Math.round(job.progress)}%</span>
                  </div>
                  <div className="h-1.5 bg-surface rounded-full overflow-hidden">
                    <div className="h-full bg-accent transition-all" style={{ width: `${job.progress}%` }} />
                  </div>
                </div>
              )}
              {job?.status === 'done' && <p className="text-sm text-green-400">Export complete. Download started.</p>}
              {(job?.status === 'failed' || error) && (
                <p className="text-sm text-red-400">{error || job?.error}</p>
              )}
              <button
                onClick={startExport}
                disabled={Boolean(job && ['queued', 'running'].includes(job.status))}
                className="w-full bg-accent hover:bg-accent-hover disabled:opacity-50 text-white rounded-lg px-4 py-2 text-sm font-medium"
              >
                {job?.status === 'failed' ? 'Try Again' : 'Start Export'}
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  )
}
