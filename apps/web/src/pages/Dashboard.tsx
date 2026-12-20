import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowDownUp, Clock, Music, Pencil, Plus, Search, Trash2, Undo2, X } from 'lucide-react'
import { useProjectStore } from '@/stores/projectStore'
import { projectsApi } from '@/services/api'
import type { Project } from '@/types'

type SortOrder = 'recent' | 'oldest' | 'name'
type ProjectDialog = { mode: 'create' } | { mode: 'rename'; project: Project } | null

export function Dashboard() {
  const navigate = useNavigate()
  const { projects, setProjects, isLoading, setLoading, error, setError } = useProjectStore()
  const [pendingDelete, setPendingDelete] = useState<{ id: string; name: string } | null>(null)
  const [dialog, setDialog] = useState<ProjectDialog>(null)
  const [search, setSearch] = useState('')
  const [sortOrder, setSortOrder] = useState<SortOrder>('recent')
  const [formError, setFormError] = useState<string | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const deleteTimerRef = useRef<number | null>(null)

  useEffect(() => {
    setLoading(true)
    projectsApi.list()
      .then((res) => {
        setProjects(res.data as Project[])
        setError(null)
      })
      .catch(() => setError('Could not load local projects. Check that the SonicForge API is running, then refresh.'))
      .finally(() => setLoading(false))
  }, [setProjects, setLoading, setError])

  const visibleProjects = useMemo(() => {
    const query = search.trim().toLocaleLowerCase()
    return projects
      .filter((project) => project.name.toLocaleLowerCase().includes(query))
      .sort((a, b) => {
        if (sortOrder === 'name') return a.name.localeCompare(b.name)
        const difference = new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()
        return sortOrder === 'recent' ? difference : -difference
      })
  }, [projects, search, sortOrder])

  const openDialog = (nextDialog: Exclude<ProjectDialog, null>) => {
    setFormError(null)
    setDialog(nextDialog)
  }

  const saveProject = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!dialog) return
    const formData = new FormData(event.currentTarget)
    const name = String(formData.get('name') ?? '').trim()
    const bpm = Number(formData.get('bpm'))
    if (!name) {
      setFormError('Enter a project name.')
      return
    }
    if (dialog.mode === 'create' && (!Number.isInteger(bpm) || bpm < 20 || bpm > 300)) {
      setFormError('Tempo must be a whole number between 20 and 300 BPM.')
      return
    }

    setIsSaving(true)
    setFormError(null)
    try {
      if (dialog.mode === 'create') {
        const res = await projectsApi.create({ name, bpm })
        navigate(`/workspace/${(res.data as Project).id}`)
      } else {
        const { project } = dialog
        const res = await projectsApi.update(project.id, { name })
        const updatedProject = res.data as Project
        setProjects(useProjectStore.getState().projects.map((item) =>
          item.id === project.id ? { ...item, ...updatedProject } : item,
        ))
        setDialog(null)
      }
    } catch {
      setFormError('Could not save the project. Check that the SonicForge API is running, then try again.')
    } finally {
      setIsSaving(false)
    }
  }

  const requestDeleteProject = (project: Project) => {
    if (deleteTimerRef.current !== null) window.clearTimeout(deleteTimerRef.current)
    setPendingDelete({ id: project.id, name: project.name })
    deleteTimerRef.current = window.setTimeout(async () => {
      try {
        await projectsApi.delete(project.id)
        setProjects(useProjectStore.getState().projects.filter((item) => item.id !== project.id))
      } catch (err) {
        setError(String(err))
      } finally {
        setPendingDelete(null)
        deleteTimerRef.current = null
      }
    }, 10_000)
  }

  const undoDelete = () => {
    if (deleteTimerRef.current !== null) window.clearTimeout(deleteTimerRef.current)
    deleteTimerRef.current = null
    setPendingDelete(null)
  }

  useEffect(() => () => {
    if (deleteTimerRef.current !== null) window.clearTimeout(deleteTimerRef.current)
  }, [])

  return (
    <div className="h-full overflow-y-auto bg-surface px-5 py-7 sm:px-8 sm:py-9">
      <div className="mx-auto max-w-6xl">
        {error && <p role="alert" className="mb-4 border border-red-400/30 bg-red-950/30 px-4 py-3 text-sm text-red-200">{error}</p>}
        <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-accent">Studio / Projects</p>
            <h1 className="text-3xl font-semibold tracking-tight text-white">Your sessions</h1>
            <p className="mt-2 text-sm text-gray-400">
              {projects.length} project{projects.length !== 1 ? 's' : ''} in your local library
            </p>
          </div>
          <button
            onClick={() => openDialog({ mode: 'create' })}
            className="flex items-center gap-2 rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-accent-hover focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            <Plus size={17} /> New project
          </button>
        </div>

        <div className="mb-5 flex flex-col gap-3 border-y border-white/10 py-3 sm:flex-row sm:items-center">
          <label className="relative flex min-w-0 flex-1 items-center">
            <Search size={16} className="pointer-events-none absolute left-3 text-gray-500" aria-hidden="true" />
            <span className="sr-only">Search projects</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search projects"
              className="w-full rounded-md border border-white/10 bg-surface-raised py-2 pl-9 pr-3 text-sm text-white placeholder:text-gray-500 focus:border-accent focus:outline-none"
            />
          </label>
          <label className="flex items-center gap-2 text-xs text-gray-400">
            <ArrowDownUp size={14} aria-hidden="true" />
            <span>Sort by</span>
            <select
              value={sortOrder}
              onChange={(event) => setSortOrder(event.target.value as SortOrder)}
              className="rounded-md border border-white/10 bg-surface-raised px-3 py-2 text-sm text-gray-200 focus:border-accent focus:outline-none"
            >
              <option value="recent">Recently modified</option>
              <option value="oldest">Least recently modified</option>
              <option value="name">Name, A to Z</option>
            </select>
          </label>
        </div>

        {isLoading && (
          <div className="flex h-64 items-center justify-center" role="status" aria-label="Loading projects">
            <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-accent" />
          </div>
        )}

        {!isLoading && projects.length === 0 && (
          <div className="flex min-h-72 flex-col items-center justify-center border border-dashed border-white/15 px-6 text-center">
            <Music size={36} className="mb-4 text-gray-500" aria-hidden="true" />
            <h2 className="text-lg font-semibold text-gray-200">Start with a blank session</h2>
            <p className="mb-5 mt-2 max-w-sm text-sm leading-relaxed text-gray-400">
              Your projects and audio stay in your local SonicForge library.
            </p>
            <button onClick={() => openDialog({ mode: 'create' })} className="flex items-center gap-2 rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent-hover">
              <Plus size={16} /> Create project
            </button>
          </div>
        )}

        {!isLoading && projects.length > 0 && visibleProjects.length === 0 && (
          <div className="border border-dashed border-white/15 px-6 py-16 text-center">
            <p className="font-medium text-gray-200">No projects match “{search}”</p>
            <button onClick={() => setSearch('')} className="mt-2 text-sm text-accent hover:text-white">Clear search</button>
          </div>
        )}

        {!isLoading && visibleProjects.length > 0 && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {visibleProjects.map((project) => (
              <ProjectCard
                key={project.id}
                project={project}
                onClick={() => navigate(`/workspace/${project.id}`)}
                onRename={() => openDialog({ mode: 'rename', project })}
                onDelete={() => requestDeleteProject(project)}
              />
            ))}
          </div>
        )}
      </div>

      {dialog && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4" onMouseDown={(event) => {
          if (event.target === event.currentTarget && !isSaving) setDialog(null)
        }}>
          <section role="dialog" aria-modal="true" aria-labelledby="project-dialog-title" className="w-full max-w-md border border-white/10 bg-surface-raised p-5 shadow-2xl">
            <div className="mb-5 flex items-center justify-between">
              <h2 id="project-dialog-title" className="text-lg font-semibold text-white">
                {dialog.mode === 'create' ? 'New project' : 'Rename project'}
              </h2>
              <button type="button" onClick={() => setDialog(null)} disabled={isSaving} aria-label="Close dialog" className="rounded p-1 text-gray-400 hover:bg-white/5 hover:text-white disabled:opacity-50">
                <X size={18} />
              </button>
            </div>
            <form onSubmit={saveProject} className="space-y-4">
              <label className="block text-sm text-gray-300">
                Project name
                <input
                  name="name"
                  autoFocus
                  maxLength={255}
                  required
                  defaultValue={dialog.mode === 'rename' ? dialog.project.name : ''}
                  placeholder="e.g. Midnight Signals"
                  className="mt-1.5 w-full rounded-md border border-white/10 bg-surface px-3 py-2.5 text-sm text-white placeholder:text-gray-500 focus:border-accent focus:outline-none"
                />
              </label>
              {dialog.mode === 'create' && (
                <label className="block text-sm text-gray-300">
                  Tempo
                  <div className="mt-1.5 flex items-center gap-2">
                    <input name="bpm" type="number" min={20} max={300} step={1} defaultValue={120} required className="w-28 rounded-md border border-white/10 bg-surface px-3 py-2.5 text-sm text-white focus:border-accent focus:outline-none" />
                    <span className="text-sm text-gray-500">BPM</span>
                  </div>
                </label>
              )}
              {formError && <p role="alert" className="text-sm text-red-300">{formError}</p>}
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setDialog(null)} disabled={isSaving} className="rounded-md px-3 py-2 text-sm text-gray-300 hover:bg-white/5 disabled:opacity-50">Cancel</button>
                <button type="submit" disabled={isSaving} className="rounded-md bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-hover disabled:cursor-wait disabled:opacity-60">
                  {isSaving ? 'Saving…' : dialog.mode === 'create' ? 'Create project' : 'Save name'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {pendingDelete && (
        <div className="fixed bottom-6 right-6 z-50 flex max-w-[calc(100vw-3rem)] items-center gap-4 border border-white/10 bg-surface-raised px-4 py-3 shadow-xl" role="status">
          <span className="text-sm text-gray-300">Deleting <strong className="text-white">{pendingDelete.name}</strong></span>
          <button onClick={undoDelete} className="flex items-center gap-1.5 text-sm text-accent hover:text-white">
            <Undo2 size={14} /> Undo
          </button>
        </div>
      )}
    </div>
  )
}

function ProjectCard({ project, onClick, onRename, onDelete }: { project: Project; onClick: () => void; onRename: () => void; onDelete: () => void }) {
  const updatedAt = new Date(project.updatedAt).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
  return (
    <article className="group border border-white/10 bg-surface-raised transition-colors hover:border-white/20">
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
        <span className="font-mono text-[11px] tracking-wide text-gray-500">{String(project.id).slice(0, 8).toUpperCase()}</span>
        <div className="flex items-center gap-1">
          <button onClick={onRename} aria-label={`Rename ${project.name}`} title="Rename project" className="rounded p-1.5 text-gray-500 hover:bg-white/5 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent">
            <Pencil size={14} />
          </button>
          <button onClick={onDelete} aria-label={`Delete ${project.name}`} title="Delete project" className="rounded p-1.5 text-gray-500 hover:bg-white/5 hover:text-red-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-red-400">
            <Trash2 size={14} />
          </button>
        </div>
      </div>
      <button onClick={onClick} className="block w-full px-4 py-4 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-accent">
        <div className="mb-4 flex h-14 items-center gap-1 overflow-hidden border-b border-white/10 pb-2" aria-label={`${project.tracks.length} tracks, ${project.tracks.reduce((count, track) => count + track.clips.length, 0)} clips`}>
          {project.tracks.slice(0, 12).map((track) => (
            <span key={track.id} className="h-2 min-w-1 flex-1 opacity-80" style={{ backgroundColor: track.color }} title={track.name} />
          ))}
          {project.tracks.length === 0 && <span className="text-xs text-gray-600">Empty arrangement</span>}
        </div>
        <h3 className="truncate font-semibold text-white">{project.name}</h3>
        <p className="mt-1 text-xs text-gray-400">{project.bpm} BPM <span className="px-1 text-gray-600">·</span> {project.timeSignature?.join('/')} <span className="px-1 text-gray-600">·</span> {project.tracks.length} tracks</p>
        <div className="mt-3 flex items-center gap-1.5 text-xs text-gray-500">
          <Clock size={12} aria-hidden="true" /> <span>Modified {updatedAt}</span>
        </div>
      </button>
    </article>
  )
}
