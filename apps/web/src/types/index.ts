export interface Project {
  id: string
  name: string
  bpm: number
  masterVolume: number
  timeSignature: [number, number]
  createdAt: string
  updatedAt: string
  tracks: Track[]
}

export interface Track {
  id: string
  name: string
  volume: number
  pan: number
  muted: boolean
  solo: boolean
  color: string
  clips: Clip[]
}

export interface Clip {
  id: string
  assetPath: string
  startBeat: number
  durationBeats: number
  trimStart: number
  trimEnd: number
  fadeIn: number
  fadeOut: number
  volume: number
  volumeEnvelope?: VolumeEnvelopePoint[]
  peaks?: number[]
  name?: string
}

export interface VolumeEnvelopePoint {
  beat: number
  value: number
}

export type GenerationStatus = 'queued' | 'running' | 'done' | 'failed' | 'cancelled'

export interface GenerationJob {
  id: string
  prompt: string
  providerId: string
  status: GenerationStatus
  progress: number
  resultPath?: string
  error?: string
  createdAt: string
}

export interface Provider {
  id: string
  displayName: string
  isAvailable: boolean
  isLocal: boolean
  capabilities: ProviderCapabilities
}

export interface ProviderCapabilities {
  maxDurationSeconds: number
  supportsPrompt: boolean
  supportsAudioInput: boolean
  typicalCpuMinutes: number
}

export type PlaybackState = 'stopped' | 'playing' | 'paused'
export type PanelView = 'timeline' | 'mixer' | 'generation'

export type ModelInstallStatus =
  | 'not_installed'
  | 'downloading'
  | 'installed'
  | 'failed'
  | 'available'
  | 'not_found'

export interface ModelStatus {
  providerId?: string
  provider_id: string
  status: ModelInstallStatus
  progress: number
  error?: string | null
  modelId?: string | null
  model_id: string | null
  estimatedSizeGb: number
  estimated_size_gb: number
  minimumRamGb: number
  minimum_ram_gb: number
  minimumDiskGb: number
  minimum_disk_gb: number
  licenseName: string
  license_name: string
  cacheDir: string
  cache_dir: string
  cacheSizeGb: number
  cache_size_gb: number
  availableRamGb: number
  available_ram_gb: number
  availableDiskGb: number
  available_disk_gb: number
  canDownload: boolean
  can_download: boolean
}

export interface GenerationSettings {
  projectsRoot: string
  projects_root: string
  modelsCacheDir: string
  models_cache_dir: string
  huggingfaceApiKeyConfigured: boolean
  huggingface_api_key_configured: boolean
  remoteProvidersExternal: boolean
  remote_providers_external: boolean
}
