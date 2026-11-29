import { useEffect, useState } from 'react'
import { Download, Loader2, RefreshCcw, Save } from 'lucide-react'
import { generationApi } from '@/services/api'
import type { GenerationSettings, ModelStatus } from '@/types'

export function Settings() {
  const [settings, setSettings] = useState<GenerationSettings | null>(null)
  const [projectsRoot, setProjectsRoot] = useState('')
  const [modelsCacheDir, setModelsCacheDir] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [models, setModels] = useState<ModelStatus[]>([])
  const [message, setMessage] = useState('')
  const [saving, setSaving] = useState(false)

  const loadModels = async () => {
    try {
      const res = await generationApi.getModels()
      setModels(res.data as ModelStatus[])
    } catch {
      setModels([])
    }
  }

  useEffect(() => {
    generationApi
      .getSettings()
      .then((res) => {
        const data = res.data as GenerationSettings
        setSettings(data)
        setProjectsRoot(data.projects_root)
        setModelsCacheDir(data.models_cache_dir)
      })
      .catch(() => setMessage('Could not load backend settings'))
    loadModels()
  }, [])

  useEffect(() => {
    const downloading = models.some((model) => model.status === 'downloading')
    if (!downloading) return
    const timer = window.setInterval(loadModels, 1500)
    return () => window.clearInterval(timer)
  }, [models])

  const saveSettings = async () => {
    setSaving(true)
    setMessage('')
    try {
      const res = await generationApi.updateSettings({
        projects_root: projectsRoot,
        models_cache_dir: modelsCacheDir,
        ...(apiKey ? { huggingface_api_key: apiKey } : {}),
      })
      setSettings(res.data as GenerationSettings)
      setApiKey('')
      setMessage('Settings saved')
    } catch (err) {
      setMessage(`Could not save settings: ${String(err)}`)
    } finally {
      setSaving(false)
    }
  }

  const installModel = async (providerId: string, retry = false) => {
    setMessage('')
    try {
      await (retry
        ? generationApi.retryModel(providerId)
        : generationApi.installModel(providerId))
      await loadModels()
    } catch (err) {
      setMessage(`Model action failed: ${String(err)}`)
    }
  }

  return (
    <div className="h-full bg-surface p-8 overflow-y-auto">
      <div className="max-w-2xl mx-auto">
        <h1 className="text-2xl font-bold text-white mb-8">Settings</h1>

        <section className="bg-surface-raised rounded-xl p-6 mb-6">
          <h2 className="text-lg font-semibold mb-4">Storage</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Projects folder</label>
              <input
                value={projectsRoot}
                onChange={(event) => setProjectsRoot(event.target.value)}
                className="w-full bg-surface border border-white/10 rounded-lg px-3 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">AI model cache folder</label>
              <input
                value={modelsCacheDir}
                onChange={(event) => setModelsCacheDir(event.target.value)}
                className="w-full bg-surface border border-white/10 rounded-lg px-3 py-2 text-sm text-white"
              />
            </div>
          </div>
        </section>

        <section className="bg-surface-raised rounded-xl p-6 mb-6">
          <h2 className="text-lg font-semibold mb-4">AI Models</h2>
          <div className="space-y-3">
            {models.map((model) => (
              <div key={model.provider_id} className="border border-white/5 rounded-lg p-4">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <p className="text-sm font-medium text-white">{model.model_id || model.provider_id}</p>
                    <p className="text-xs text-gray-500 mt-1">
                      {model.license_name} · {model.estimated_size_gb.toFixed(1)} GB estimate
                    </p>
                    <p className="text-xs text-gray-500 mt-1">
                      RAM: {model.available_ram_gb.toFixed(1)} GB available · requires {model.minimum_ram_gb} GB
                    </p>
                    <p className="text-xs text-gray-500">
                      Disk: {model.available_disk_gb.toFixed(1)} GB available · requires {model.minimum_disk_gb} GB
                    </p>
                    {model.error && <p className="text-xs text-red-400 mt-2">{model.error}</p>}
                  </div>
                  {model.can_download && (
                    model.status === 'downloading' ? (
                      <Loader2 size={18} className="animate-spin text-accent" />
                    ) : model.status === 'installed' ? (
                      <span className="text-xs text-green-400">Installed</span>
                    ) : (
                      <button
                        onClick={() => installModel(model.provider_id, model.status === 'failed')}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-accent/20 text-accent text-xs"
                      >
                        {model.status === 'failed' ? <RefreshCcw size={13} /> : <Download size={13} />}
                        {model.status === 'failed' ? 'Retry' : 'Install'}
                      </button>
                    )
                  )}
                </div>
                {model.status === 'downloading' && (
                  <div className="mt-3 h-1.5 bg-surface rounded-full overflow-hidden">
                    <div
                      className="h-full bg-accent transition-all"
                      style={{ width: `${model.progress}%` }}
                    />
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        <section className="bg-surface-raised rounded-xl p-6 mb-6">
          <h2 className="text-lg font-semibold mb-4">API Keys</h2>
          <label className="block text-sm text-gray-400 mb-1">Hugging Face API Key (optional)</label>
          <input
            type="password"
            value={apiKey}
            onChange={(event) => setApiKey(event.target.value)}
            placeholder="hf_..."
            className="w-full bg-surface border border-white/10 rounded-lg px-3 py-2 text-sm text-white"
          />
          <p className="text-xs text-yellow-500/80 mt-2">
            External API: prompts and generation data are sent to Hugging Face when this provider is used.
          </p>
          {settings?.huggingface_api_key_configured && (
            <p className="text-xs text-green-400 mt-2">A backend API key is configured.</p>
          )}
        </section>

        <button
          onClick={saveSettings}
          disabled={saving}
          className="flex items-center gap-2 bg-accent hover:bg-accent-hover disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm"
        >
          <Save size={15} />
          Save Settings
        </button>
        {message && <p className="text-sm text-gray-300 mt-3">{message}</p>}
      </div>
    </div>
  )
}
