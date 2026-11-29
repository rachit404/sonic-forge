import { useState, useEffect, useRef } from 'react'
import { Sparkles, Loader2, CheckCircle, XCircle, Clock, Plus, Ban, RefreshCcw } from 'lucide-react'
import { useGenerationStore } from '@/stores/generationStore'
import { useProjectStore } from '@/stores/projectStore'
import { generationApi, audioApi } from '@/services/api'
import { subscribeToJobProgress } from '@/services/sse'
import type { GenerationJob, Provider, Clip } from '@/types'

export function GenerationPanel({ projectId }: { projectId: string }) {
  const { jobs, providers, addJob, updateJob, setJobs, setProviders, selectedProviderId, setSelectedProvider } =
    useGenerationStore()
  const { activeProject, addClipToTrack } = useProjectStore()
  const [prompt, setPrompt] = useState('')
  const [duration, setDuration] = useState(10)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [actionError, setActionError] = useState('')
  const autoAddedJobsRef = useRef<Set<string>>(new Set())

  const normalizeProvider = (raw: Record<string, unknown>): Provider => ({
    id: String(raw.id),
    displayName: String(raw.displayName ?? raw.display_name ?? raw.id),
    isAvailable: Boolean(raw.isAvailable ?? raw.is_available),
    isLocal: Boolean(raw.isLocal ?? raw.is_local),
    capabilities: {
      maxDurationSeconds: Number((raw.capabilities as Record<string, unknown>)?.maxDurationSeconds ??
        (raw.capabilities as Record<string, unknown>)?.max_duration_seconds ?? 30),
      supportsPrompt: Boolean((raw.capabilities as Record<string, unknown>)?.supportsPrompt ??
        (raw.capabilities as Record<string, unknown>)?.supports_prompt),
      supportsAudioInput: Boolean((raw.capabilities as Record<string, unknown>)?.supportsAudioInput ??
        (raw.capabilities as Record<string, unknown>)?.supports_audio_input),
      typicalCpuMinutes: Number((raw.capabilities as Record<string, unknown>)?.typicalCpuMinutes ??
        (raw.capabilities as Record<string, unknown>)?.typical_cpu_minutes ?? 3),
    },
  })

  const normalizeJob = (raw: Record<string, unknown>): GenerationJob => ({
    id: String(raw.id),
    prompt: String(raw.prompt),
    providerId: String(raw.providerId ?? raw.provider_id),
    status: String(raw.status) as GenerationJob['status'],
    progress: Number(raw.progress ?? 0),
    resultPath: raw.resultPath != null ? String(raw.resultPath) :
      raw.result_path != null ? String(raw.result_path) : undefined,
    error: raw.error != null ? String(raw.error) : undefined,
    createdAt: String(raw.createdAt ?? raw.created_at),
  })

  useEffect(() => {
    generationApi
      .getProviders()
      .then((res) => {
        const normalizedProviders = (res.data as Record<string, unknown>[]).map(normalizeProvider)
        setProviders(normalizedProviders)
        const available = normalizedProviders.find((provider) => provider.isAvailable)
        if (available && !selectedProviderId) {
          setSelectedProvider(available.id)
        }
      })
      .catch(() => setProviders([]))
    generationApi.listJobs(projectId)
      .then((res) => setJobs((res.data as Record<string, unknown>[]).map(normalizeJob)))
      .catch(() => setJobs([]))
  }, [projectId, setJobs, setProviders, setSelectedProvider, selectedProviderId])

  useEffect(() => {
    const unsubscribers = jobs
      .filter((job) => job.status === 'queued' || job.status === 'running')
      .map((job) => subscribeToJobProgress(
        job.id,
        (data) => updateJob(job.id, normalizeJob({
          id: job.id,
          prompt: job.prompt,
          provider_id: job.providerId,
          created_at: job.createdAt,
          ...data,
        })),
      ))
    return () => unsubscribers.forEach((unsubscribe) => unsubscribe())
  }, [jobs, updateJob])

  const handleGenerate = async () => {
    if (!prompt.trim() || !selectedProviderId) return
    setIsSubmitting(true)
    try {
      const res = await generationApi.createJob({
        project_id: projectId,
        prompt: prompt.trim(),
        provider_id: selectedProviderId,
        duration_seconds: duration,
      })
      addJob(normalizeJob(res.data as Record<string, unknown>))
      setPrompt('')
    } catch (err) {
      setActionError(`Failed to start generation: ${String(err)}`)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleAddToTimeline = async (job: GenerationJob) => {
    if (!job.resultPath || !activeProject || activeProject.tracks.length === 0) return
    const targetTrack = activeProject.tracks[0]

    let peaks: number[] = []
    try {
      const waveformRes = await audioApi.getWaveform(projectId, job.resultPath)
      peaks = waveformRes.data.peaks || []
    } catch {
      // fallback to empty peaks
    }

    let durationSeconds = 10
    try {
      const metadataRes = await audioApi.getWaveform(projectId, job.resultPath)
      const data = metadataRes.data as { duration_seconds?: number }
      durationSeconds = data.duration_seconds ?? durationSeconds
    } catch {
      // Keep the requested/default duration if metadata is unavailable.
    }
    const durationBeats = Math.max(1, Math.round(durationSeconds * (activeProject.bpm / 60)))
    const newClip: Clip = {
      id: crypto.randomUUID(),
      name: job.prompt.slice(0, 24),
      assetPath: job.resultPath,
      startBeat: 0,
      durationBeats: durationBeats,
      trimStart: 0,
      trimEnd: 0,
      fadeIn: 0,
      fadeOut: 0,
      volume: 1.0,
      peaks: peaks,
    }

    addClipToTrack(targetTrack.id, newClip)
  }

  useEffect(() => {
    if (!activeProject || activeProject.tracks.length === 0) return
    jobs
      .filter((job) => job.status === 'done' && job.resultPath)
      .forEach((job) => {
        if (autoAddedJobsRef.current.has(job.id)) return
        autoAddedJobsRef.current.add(job.id)
        void handleAddToTimeline(job)
      })
  }, [jobs, activeProject])

  return (
    <div className="h-full flex flex-col bg-surface p-6 overflow-y-auto">
      <h2 className="text-lg font-semibold text-white mb-6 flex items-center gap-2">
        <Sparkles size={18} className="text-accent" />
        AI Music Generation
      </h2>

      <div className="bg-surface-raised rounded-xl p-4 mb-4 border border-white/5 shadow-md">
        <label className="block text-sm text-gray-400 mb-2">Describe your music</label>
        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="e.g. lo-fi hip hop with mellow piano and soft drums, 90s nostalgic feel"
          className="w-full h-24 bg-surface border border-white/10 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-accent resize-none"
        />

        <div className="flex items-center gap-4 mt-3">
          <div className="flex items-center gap-2 text-sm">
            <label className="text-gray-400">Duration:</label>
            <select
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
              className="bg-surface border border-white/10 rounded px-2 py-1 text-white text-sm focus:outline-none focus:border-accent"
            >
              {[5, 10, 15, 20, 30].map((s) => (
                <option key={s} value={s}>{s}s</option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2 text-sm flex-1">
            <label className="text-gray-400">Model:</label>
            <select
              value={selectedProviderId ?? ''}
              onChange={(e) => setSelectedProvider(e.target.value)}
              className="flex-1 bg-surface border border-white/10 rounded px-2 py-1 text-white text-sm focus:outline-none focus:border-accent"
            >
              {providers.map((p) => (
                <option key={p.id} value={p.id} disabled={!p.isAvailable}>
                  {p.displayName} {p.isLocal ? '(local)' : '(External API)'}
                  {!p.isAvailable ? ' — unavailable' : ''}
                </option>
              ))}
              {providers.length === 0 && (
                <option value="">No models available</option>
              )}
            </select>
          </div>

          <button
            onClick={handleGenerate}
            disabled={isSubmitting || !prompt.trim() || !selectedProviderId}
            className="flex items-center gap-2 bg-accent hover:bg-accent-hover disabled:opacity-40 disabled:cursor-not-allowed text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors shadow-md"
          >
            {isSubmitting ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
            Generate
          </button>
        </div>

        {providers.find((p) => p.id === selectedProviderId)?.isLocal && (
          <p className="text-xs text-yellow-500/80 mt-2">
            ⚠ Local inference on CPU may take 2–5 minutes. You can continue working while it runs.
          </p>
        )}
        {providers.find((p) => p.id === selectedProviderId)?.isLocal === false && (
          <p className="text-xs text-yellow-500/80 mt-2">
            External provider: your prompt will be sent to Hugging Face. Review the API key setting before use.
          </p>
        )}
      </div>

      {jobs.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-gray-400 mb-3">Generation Queue</h3>
          <div className="space-y-2">
            {jobs.map((job) => (
              <JobCard
                key={job.id}
                job={job}
                onAddToTimeline={() => handleAddToTimeline(job)}
                onCancel={async () => {
                  try {
                    const res = await generationApi.cancelJob(job.id)
                    updateJob(job.id, normalizeJob(res.data as Record<string, unknown>))
                  } catch (err) {
                    setActionError(`Could not cancel job: ${String(err)}`)
                  }
                }}
                onRetry={async () => {
                  try {
                    const res = await generationApi.retryJob(job.id)
                    updateJob(job.id, normalizeJob(res.data as Record<string, unknown>))
                  } catch (err) {
                    setActionError(`Could not retry job: ${String(err)}`)
                  }
                }}
              />
            ))}
          </div>
        </div>
      )}
      {actionError && <p className="text-sm text-red-400 mt-3">{actionError}</p>}
    </div>
  )
}

function JobCard({
  job,
  onAddToTimeline,
  onCancel,
  onRetry,
}: {
  job: GenerationJob
  onAddToTimeline: () => void
  onCancel: () => void
  onRetry: () => void
}) {
  const icon = {
    queued: <Clock size={14} className="text-gray-400" />,
    running: <Loader2 size={14} className="animate-spin text-accent" />,
    done: <CheckCircle size={14} className="text-green-400" />,
    failed: <XCircle size={14} className="text-red-400" />,
    cancelled: <Ban size={14} className="text-gray-400" />,
  }[job.status]

  return (
    <div className="bg-surface-raised rounded-lg p-3 flex items-start gap-3 border border-white/5">
      <div className="mt-0.5">{icon}</div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-white truncate">{job.prompt}</p>
        <p className="text-xs text-gray-500 capitalize mt-0.5">{job.status}</p>
        {job.status === 'running' && (
          <div className="mt-2 h-1 bg-surface rounded-full overflow-hidden">
            <div
              className="h-full bg-accent transition-all duration-500"
              style={{ width: `${job.progress}%` }}
            />
          </div>
        )}
        {job.error && <p className="text-xs text-red-400 mt-1">{job.error}</p>}
      </div>

      {job.status === 'done' && (
        <button
          onClick={onAddToTimeline}
          className="flex items-center gap-1 text-xs bg-surface-overlay hover:bg-accent/20 text-accent border border-accent/30 rounded px-2.5 py-1.5 transition-colors shrink-0"
        >
          <Plus size={12} />
          Add to Track
        </button>
      )}
      {(job.status === 'queued' || job.status === 'running') && (
        <button
          onClick={onCancel}
          className="flex items-center gap-1 text-xs text-gray-400 hover:text-red-400"
        >
          <Ban size={12} />
          Cancel
        </button>
      )}
      {(job.status === 'failed' || job.status === 'cancelled') && (
        <button
          onClick={onRetry}
          className="flex items-center gap-1 text-xs text-accent hover:text-white"
        >
          <RefreshCcw size={12} />
          Retry
        </button>
      )}
    </div>
  )
}
