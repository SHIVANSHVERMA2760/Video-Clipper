import React, { useState, useEffect } from 'react';
import {
  Plus, Film, Trash2, X, Search, Play, Scissors, Layers,
  Sparkles, FolderOpen, FolderPlus, Cpu, Pencil, Download
} from 'lucide-react';
import Header from './components/Header';
import WelcomeModal from './components/WelcomeModal';
import ProjectModal from './components/ProjectModal';
import JobSubmitModal from './components/JobSubmitModal';
import PipelineProgress from './components/PipelineProgress';
import MultiVideoProgress from './components/MultiVideoProgress';
import ClipCard from './components/ClipCard';
import VideoPlayerModal from './components/VideoPlayerModal';
import SettingsDrawer from './components/SettingsDrawer';
import TrashModal from './components/TrashModal';
import VideoMergerModal from './components/VideoMergerModal';
import ManualCutterModal from './components/ManualCutterModal';
import DownloaderModal from './components/DownloaderModal';
import {
  fetchSystemStatus, fetchProfile, saveProfile,
  fetchProjects, createProject, updateProject, deleteProject,
  fetchJobs, fetchJobDetails, createJob, retryJob,
  renderClip, renderAllClips, BACKEND_URL,
  fetchTrashedJobs, trashJob, restoreJob, deleteJobPermanently, emptyTrash
} from './api';

export default function App() {
  const [profileLoading, setProfileLoading] = useState(true);
  const [userName, setUserName] = useState('');
  const [onboardingDone, setOnboardingDone] = useState(false);

  const [systemStatus, setSystemStatus] = useState(null);
  const [projects, setProjects] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState(''); // '' = All / Default
  const [projectModalOpen, setProjectModalOpen] = useState(false);
  const [editingProject, setEditingProject] = useState(null);

  const [jobs, setJobs] = useState([]);
  const [selectedJobId, setSelectedJobId] = useState(null);
  const [currentJob, setCurrentJob] = useState(null);
  const [trashedJobs, setTrashedJobs] = useState([]);
  const [viewMode, setViewMode] = useState('side_by_side');

  const [newJobOpen, setNewJobOpen] = useState(false);
  const [mergerOpen, setMergerOpen] = useState(false);
  const [manualCutOpen, setManualCutOpen] = useState(false);
  const [downloaderOpen, setDownloaderOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [trashModalOpen, setTrashModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isBatchRendering, setIsBatchRendering] = useState(false);

  const [previewClip, setPreviewClip] = useState(null);
  const [previewMediaUrl, setPreviewMediaUrl] = useState(null);

  const [activeTab, setActiveTab] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [toast, setToast] = useState(null);

  const showToast = (message, kind = 'error') => {
    setToast({ message, kind });
    window.clearTimeout(window.__autoshorts_toast_timer);
    window.__autoshorts_toast_timer = window.setTimeout(() => setToast(null), 5000);
  };

  const activeProject = projects.find((p) => p.id === selectedProjectId) || null;
  const defaultOutputDir = systemStatus?.storage?.output_dir || '';
  const hw = systemStatus?.hardware || null;

  const loadProfile = async () => {
    const cachedName = localStorage.getItem('autoshorts_user_name') || '';
    const cachedDone = localStorage.getItem('autoshorts_onboarding_done') === '1';
    try {
      const data = await fetchProfile();
      if (data?.onboarding_completed && data?.user_name) {
        setUserName(data.user_name);
        setOnboardingDone(true);
        localStorage.setItem('autoshorts_user_name', data.user_name);
        localStorage.setItem('autoshorts_onboarding_done', '1');
      } else if (cachedDone && cachedName) {
        setUserName(cachedName);
        setOnboardingDone(true);
      } else {
        setOnboardingDone(false);
      }
    } catch {
      if (cachedDone && cachedName) {
        setUserName(cachedName);
        setOnboardingDone(true);
      } else {
        setOnboardingDone(false);
      }
    } finally {
      setProfileLoading(false);
    }
  };

  const handleCompleteOnboarding = async (name) => {
    const saved = await saveProfile(name);
    setUserName(saved.user_name);
    setOnboardingDone(true);
    localStorage.setItem('autoshorts_user_name', saved.user_name);
    localStorage.setItem('autoshorts_onboarding_done', '1');
  };

  const loadProjects = async () => {
    try {
      const list = await fetchProjects();
      setProjects(list);
      return list;
    } catch {
      return [];
    }
  };

  const loadJobsForProject = async (pid = selectedProjectId) => {
    try {
      const jobList = await fetchJobs(false, pid || '');
      setJobs(jobList);
      return jobList;
    } catch {
      return [];
    }
  };

  const loadInitialData = async () => {
    try {
      const status = await fetchSystemStatus();
      setSystemStatus(status);
    } catch (e) {
      console.warn('Could not fetch system status:', e);
    }
    await loadProjects();
    const jobList = await loadJobsForProject('');
    if (jobList.length > 0 && !selectedJobId) {
      setSelectedJobId(jobList[0].id);
    }
    try {
      const trashed = await fetchTrashedJobs();
      setTrashedJobs(trashed);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadProfile();
    loadInitialData();

    const statusTimer = setInterval(async () => {
      try {
        const status = await fetchSystemStatus();
        setSystemStatus(status);
      } catch {
        // ignore transient poll errors
      }
    }, 8000);

    return () => clearInterval(statusTimer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const jobsTimer = setInterval(async () => {
      await loadJobsForProject(selectedProjectId);
    }, 3000);
    return () => clearInterval(jobsTimer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProjectId]);

  useEffect(() => {
    loadJobsForProject(selectedProjectId).then((list) => {
      if (list.length > 0) {
        if (!list.some((j) => j.id === selectedJobId)) {
          setSelectedJobId(list[0].id);
        }
      } else {
        setSelectedJobId(null);
        setCurrentJob(null);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProjectId]);

  useEffect(() => {
    if (!selectedJobId) return;

    let eventSource = null;
    let pollInterval = null;

    fetchJobDetails(selectedJobId).then(setCurrentJob).catch(console.error);

    try {
      eventSource = new EventSource(`${BACKEND_URL}/api/jobs/${selectedJobId}/events`);
      eventSource.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data);
          if (parsed.event === 'init') {
            setCurrentJob(parsed.data);
          } else if (parsed.event === 'progress') {
            setCurrentJob((prev) =>
              prev
                ? {
                    ...prev,
                    status: parsed.data.status || prev.status,
                    progress: parsed.data.progress !== undefined ? parsed.data.progress : prev.progress,
                    current_step: parsed.data.step || prev.current_step,
                    clips: parsed.data.clips || prev.clips,
                  }
                : null
            );
          } else if (
            parsed.event === 'clip_ready' ||
            parsed.event === 'clip_uploaded' ||
            parsed.event === 'job_completed' ||
            parsed.event === 'job_failed'
          ) {
            fetchJobDetails(selectedJobId).then(setCurrentJob).catch(console.error);
            loadJobsForProject(selectedProjectId);
          }
        } catch {
          // ignore
        }
      };

      eventSource.onerror = () => {
        if (!pollInterval) {
          pollInterval = setInterval(() => {
            fetchJobDetails(selectedJobId).then(setCurrentJob).catch(console.error);
          }, 3000);
        }
      };
    } catch {
      pollInterval = setInterval(() => {
        fetchJobDetails(selectedJobId).then(setCurrentJob).catch(console.error);
      }, 3000);
    }

    return () => {
      if (eventSource) eventSource.close();
      if (pollInterval) clearInterval(pollInterval);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedJobId]);

  const handleSaveProject = async (payload) => {
    if (editingProject) {
      const updated = await updateProject(editingProject.id, payload);
      await loadProjects();
      setSelectedProjectId(updated.id);
      setEditingProject(null);
    } else {
      const created = await createProject(payload);
      await loadProjects();
      setSelectedProjectId(created.id);
    }
  };

  const handleDeleteProject = async (pid) => {
    if (!pid) return;
    if (!window.confirm('Remove this project from the list? Your saved video files on disk will NOT be deleted.')) return;
    try {
      await deleteProject(pid);
      await loadProjects();
      if (selectedProjectId === pid) setSelectedProjectId('');
    } catch (err) {
      showToast('Failed to remove project: ' + err.message);
    }
  };

  const handleCreateJob = async (
    videoPath,
    autoPublish,
    resolution = '1080p',
    aspectRatio = 'vertical',
    targetClipCount = 30,
    layout = 'auto',
    contentType = 'gaming',
    contentTitle = '',
    audioLanguage = 'auto',
    clipDurationMode = 'auto_mix',
    effectPreset = 'none',
    fadeEdges = false,
    projectId = '',
    outputDir = '',
    captionOptions = {}
  ) => {
    setIsSubmitting(true);
    const paths = Array.isArray(videoPath) ? videoPath : [videoPath];
    try {
      const createdJobs = [];
      for (const p of paths) {
        if (p && p.trim()) {
          const newJob = await createJob(
            p.trim(),
            autoPublish,
            resolution,
            aspectRatio,
            targetClipCount,
            layout,
            contentType,
            contentTitle,
            audioLanguage,
            clipDurationMode,
            effectPreset,
            fadeEdges,
            projectId,
            outputDir,
            captionOptions
          );
          createdJobs.push(newJob);
        }
      }
      await loadProjects();
      await loadJobsForProject(selectedProjectId);
      if (createdJobs.length > 0) {
        setSelectedJobId(createdJobs[0].id);
        setCurrentJob(createdJobs[0]);
      }
      setViewMode('side_by_side');
      setNewJobOpen(false);
    } catch (err) {
      showToast('Failed to submit video(s): ' + err.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleTrashJob = async (jobId) => {
    if (!jobId) return;
    try {
      await trashJob(jobId);
      const [remainingJobs, junkJobs] = await Promise.all([
        loadJobsForProject(selectedProjectId),
        fetchTrashedJobs()
      ]);
      setTrashedJobs(junkJobs);
      if (selectedJobId === jobId) {
        const nextId = remainingJobs.length > 0 ? remainingJobs[0].id : null;
        setSelectedJobId(nextId);
        if (nextId) fetchJobDetails(nextId).then(setCurrentJob).catch(console.error);
        else setCurrentJob(null);
      }
    } catch (err) {
      showToast('Failed to end session: ' + err.message);
    }
  };

  const handleRestoreJob = async (jobId) => {
    try {
      await restoreJob(jobId);
      const [, junkList] = await Promise.all([
        loadJobsForProject(selectedProjectId),
        fetchTrashedJobs()
      ]);
      setTrashedJobs(junkList);
      setSelectedJobId(jobId);
      const details = await fetchJobDetails(jobId);
      setCurrentJob(details);
    } catch (err) {
      showToast('Failed to restore session: ' + err.message);
    }
  };

  const handleDeletePermanently = async (jobId) => {
    try {
      await deleteJobPermanently(jobId);
      const junkList = await fetchTrashedJobs();
      setTrashedJobs(junkList);
    } catch (err) {
      showToast('Failed to permanently delete session: ' + err.message);
    }
  };

  const handleEmptyTrash = async () => {
    try {
      await emptyTrash();
      setTrashedJobs([]);
    } catch (err) {
      showToast('Failed to empty trash: ' + err.message);
    }
  };

  const handleRetryJob = async (jobId) => {
    if (!jobId) return;
    try {
      await retryJob(jobId);
      const updated = await fetchJobDetails(jobId);
      setCurrentJob(updated);
    } catch (err) {
      showToast('Failed to restart extraction: ' + err.message);
    }
  };

  const handleRenderClip = async (
    clipId,
    stylePreset,
    resolution = '1080p',
    aspectRatio = 'vertical',
    layout = 'auto',
    forceRerender = false,
    effectPreset = 'none',
    fadeEdges = false
  ) => {
    if (!selectedJobId) return;
    try {
      setCurrentJob((prev) =>
        prev
          ? {
              ...prev,
              clips: prev.clips.map((c) =>
                c.id === clipId
                  ? { ...c, resolution, aspect_ratio: aspectRatio, layout, effect_preset: effectPreset, fade_edges: fadeEdges ? 1 : 0, render_status: 'rendering' }
                  : c
              ),
            }
          : prev
      );

      const res = await renderClip(selectedJobId, clipId, stylePreset, resolution, aspectRatio, layout, forceRerender, effectPreset, fadeEdges);
      if (res && res.instant && res.clip) {
        setCurrentJob((prev) =>
          prev ? { ...prev, clips: prev.clips.map((c) => (c.id === clipId ? { ...c, ...res.clip } : c)) } : prev
        );
      } else {
        fetchJobDetails(selectedJobId).then(setCurrentJob).catch(console.error);
      }
    } catch (err) {
      showToast('Failed to start clip render: ' + err.message);
      fetchJobDetails(selectedJobId).then(setCurrentJob).catch(console.error);
    }
  };

  const handleRenderAll = async () => {
    if (!selectedJobId || !currentJob) return;
    setIsBatchRendering(true);
    try {
      await renderAllClips(
        selectedJobId,
        currentJob.resolution || '1080p',
        currentJob.aspect_ratio || 'vertical',
        currentJob.layout || 'auto',
        currentJob.effect_preset || 'none',
        Boolean(currentJob.fade_edges)
      );
      setCurrentJob((prev) =>
        prev ? { ...prev, clips: prev.clips.map((c) => ({ ...c, render_status: 'rendering' })) } : prev
      );
    } catch (err) {
      showToast('Failed to start batch render: ' + err.message);
    } finally {
      setTimeout(() => setIsBatchRendering(false), 2000);
    }
  };

  // Show first-time-only Welcome Screen until name is saved ONCE
  if (profileLoading) {
    return (
      <div className="min-h-screen bg-dark-950 flex items-center justify-center text-xs text-slate-500">
        Loading studio...
      </div>
    );
  }
  if (!onboardingDone) {
    return <WelcomeModal onComplete={handleCompleteOnboarding} />;
  }

  const clips = currentJob?.clips || [];
  const filteredClips = clips.filter((c) => {
    if (activeTab === '15s' && c.duration_category !== '15s') return false;
    if (activeTab === '30-45s' && c.duration_category !== '30-45s') return false;
    if (activeTab === '60-120s' && c.duration_category !== '60-120s' && c.duration_category !== '120s+') return false;
    if (activeTab === 'best' && !c.is_best_pick) return false;
    if (activeTab === 'vertical' && (c.aspect_ratio || 'vertical') !== 'vertical') return false;
    if (activeTab === 'horizontal' && (c.aspect_ratio || 'vertical') !== 'horizontal') return false;
    if (activeTab === 'combat' && !['combat_action', 'action_climax'].includes(c.moment_type || '')) return false;
    if (activeTab === 'dialogue' && !['crucial_dialogue', 'emotional_dialogue', 'nice_talking'].includes(c.moment_type)) return false;
    if (activeTab === 'sad' && c.moment_type !== 'sad_scene') return false;
    if (activeTab === 'intense' && c.moment_type !== 'intense_scene') return false;
    if (activeTab === 'twist' && !['twist_reveal', 'thrill_scene'].includes(c.moment_type)) return false;

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      if (
        !(c.youtube_title || '').toLowerCase().includes(q) &&
        !(c.hook_reason || '').toLowerCase().includes(q)
      ) {
        return false;
      }
    }
    return true;
  });

  const tabs = [
    { id: 'all', label: `All (${clips.length})` },
    { id: 'best', label: 'Best' },
    { id: 'combat', label: 'Action' },
    { id: 'twist', label: 'Thrill' },
    { id: 'sad', label: 'Sad' },
    { id: 'intense', label: 'Intense' },
    { id: 'dialogue', label: 'Talking' },
    { id: '15s', label: '15s' },
    { id: '30-45s', label: '30–55s' },
    { id: '60-120s', label: '60–120s' },
    { id: 'vertical', label: '9:16' },
    { id: 'horizontal', label: '16:9' },
  ];

  const isRenderingAll = clips.length > 0 && clips.every((c) => c.render_status === 'ready');
  const activeCount = jobs.filter((j) => !['completed', 'failed'].includes(j.status)).length;
  const hwLabel = hw?.encoder_label || (systemStatus?.ffmpeg?.encoder || 'Detecting hardware...');

  return (
    <div className="min-h-screen bg-dark-950 text-slate-200 flex flex-col">
      <Header
        systemStatus={systemStatus}
        trashedCount={trashedJobs.length}
        onOpenNewJob={() => setNewJobOpen(true)}
        onOpenManualCut={() => setManualCutOpen(true)}
        onOpenMerger={() => setMergerOpen(true)}
        onOpenDownloader={() => setDownloaderOpen(true)}
        onOpenTrash={() => setTrashModalOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
        {/* Welcome Again + Mode Selector + Project & Destination */}
        <section className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="text-xl font-semibold text-slate-100 tracking-tight">
                Welcome Again {userName}
              </h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Select what you want to make, pick a project, and choose where outputs are saved.
              </p>
            </div>
            <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-md bg-dark-900 border border-dark-700 text-[11px] font-mono text-slate-400">
              <Cpu className="w-3.5 h-3.5 text-brand-400 shrink-0" />
              <span className="truncate max-w-xs" title={hwLabel}>{hwLabel}</span>
            </div>
          </div>

          {/* 4 Mode Cards: AI, Manual Cut, Merge, Download */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <button
              type="button"
              onClick={() => setNewJobOpen(true)}
              className="p-4 rounded-lg bg-dark-900 hover:bg-dark-850 border border-dark-700 hover:border-brand-500 text-left transition space-y-1.5"
            >
              <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
                <Sparkles className="w-4 h-4 text-brand-400" />
                <span>AI Clips</span>
              </div>
              <p className="text-xs text-slate-500">
                Auto-detect action, thrill, sad/emotional, intense &amp; talking scenes in 9:16 or 16:9.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setManualCutOpen(true)}
              className="p-4 rounded-lg bg-dark-900 hover:bg-dark-850 border border-dark-700 hover:border-brand-500 text-left transition space-y-1.5"
            >
              <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
                <Scissors className="w-4 h-4 text-brand-400" />
                <span>Manual Cut</span>
              </div>
              <p className="text-xs text-slate-500">
                Cut multiple exact timestamp clips (15s to 2min+) with effects &amp; built-in merge tab.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setMergerOpen(true)}
              className="p-4 rounded-lg bg-dark-900 hover:bg-dark-850 border border-dark-700 hover:border-brand-500 text-left transition space-y-1.5"
            >
              <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
                <Layers className="w-4 h-4 text-brand-400" />
                <span>Merge Videos</span>
              </div>
              <p className="text-xs text-slate-500">
                Stack any two videos top &amp; bottom in 9:16 with custom split ratio and audio choice.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setDownloaderOpen(true)}
              className="p-4 rounded-lg bg-dark-900 hover:bg-dark-850 border border-dark-700 hover:border-brand-500 text-left transition space-y-1.5"
            >
              <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
                <Download className="w-4 h-4 text-brand-400" />
                <span>Download Video</span>
              </div>
              <p className="text-xs text-slate-500">
                Download from YouTube or video links straight to local .mp4 or .mkv files.
              </p>
            </button>
          </div>

          {/* Project Selector & Output Destination Bar */}
          <div className="p-3.5 rounded-lg bg-dark-900 border border-dark-700 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2.5 flex-1 min-w-0">
              <div className="flex items-center gap-1.5 text-xs text-slate-400 shrink-0">
                <FolderOpen className="w-4 h-4 text-brand-400" />
                <span>Project</span>
              </div>
              <select
                value={selectedProjectId}
                onChange={(e) => setSelectedProjectId(e.target.value)}
                className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500 max-w-xs"
              >
                <option value="">All / Default Folder</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.content_type})
                  </option>
                ))}
              </select>
              <span className="text-[11px] font-mono text-slate-500 truncate max-w-md" title={activeProject?.output_dir || defaultOutputDir}>
                Output: {activeProject?.output_dir || defaultOutputDir || 'outputs/'}
              </span>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {activeProject && (
                <>
                  <button
                    type="button"
                    onClick={() => { setEditingProject(activeProject); setProjectModalOpen(true); }}
                    className="flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300"
                    title="Change project name or output destination"
                  >
                    <Pencil className="w-3 h-3" />
                    <span>Edit</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteProject(activeProject.id)}
                    className="p-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-400 hover:text-accent-red"
                    title="Remove project"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => { setEditingProject(null); setProjectModalOpen(true); }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white"
              >
                <FolderPlus className="w-3.5 h-3.5" />
                <span>New Project</span>
              </button>
            </div>
          </div>
        </section>

        {/* Empty State */}
        {jobs.length === 0 ? (
          <div className="py-16 px-4 text-center rounded-lg border border-dark-700 bg-dark-900 space-y-3">
            <div className="w-10 h-10 rounded-lg bg-dark-850 border border-dark-700 flex items-center justify-center mx-auto">
              <Film className="w-5 h-5 text-slate-400" />
            </div>
            <div className="space-y-1">
              <h2 className="text-sm font-semibold text-slate-200">
                {activeProject ? `No sessions in "${activeProject.name}" yet` : 'No video sessions yet'}
              </h2>
              <p className="text-xs text-slate-500">
                Pick AI Clips, Manual Cut, or Merge Videos above to get started.
              </p>
            </div>
            <div className="flex items-center justify-center gap-2 pt-2">
              <button
                type="button"
                onClick={() => setNewJobOpen(true)}
                className="flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white transition"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>{activeProject ? `Add Video to ${activeProject.name}` : 'Add Video'}</span>
              </button>
              {activeProject && (
                <button
                  type="button"
                  onClick={() => setSelectedProjectId('')}
                  className="px-3.5 py-2 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300 transition"
                >
                  View All Folders
                </button>
              )}
            </div>
          </div>
        ) : (
          <div className="space-y-6">
            {/* Session Strip */}
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-dark-800">
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1 custom-scrollbar max-w-full">
                {jobs.map((j) => {
                  const isActive = j.id === selectedJobId;
                  const isRunning = !['completed', 'failed'].includes(j.status);
                  return (
                    <div
                      key={j.id}
                      onClick={() => { setSelectedJobId(j.id); setViewMode('focus'); }}
                      className={`group flex items-center gap-2 px-3 py-1.5 rounded-md cursor-pointer border text-xs transition shrink-0 ${
                        isActive
                          ? 'bg-dark-800 border-brand-500 text-slate-100'
                          : 'bg-dark-900 border-dark-700 text-slate-400 hover:text-slate-200 hover:border-dark-600'
                      }`}
                    >
                      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                        j.status === 'completed' ? 'bg-accent-green'
                          : j.status === 'failed' ? 'bg-accent-red'
                          : 'bg-accent-yellow'
                      }`} />
                      <span className="truncate max-w-[160px]">{j.file_name}</span>
                      {isRunning && <span className="font-mono text-[10px] text-slate-400">{j.progress}%</span>}
                      <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); handleTrashJob(j.id); }}
                        className="p-0.5 rounded text-slate-500 hover:text-accent-red opacity-60 group-hover:opacity-100 transition"
                        title="End session and move to Trash"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {jobs.length > 1 && (
                  <div className="flex items-center p-0.5 rounded-md bg-dark-900 border border-dark-700 text-[11px]">
                    <button
                      onClick={() => setViewMode('side_by_side')}
                      className={`px-2.5 py-1 rounded transition ${viewMode === 'side_by_side' ? 'bg-dark-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      Overview{activeCount > 0 ? ` (${activeCount})` : ''}
                    </button>
                    <button
                      onClick={() => setViewMode('focus')}
                      className={`px-2.5 py-1 rounded transition ${viewMode === 'focus' ? 'bg-dark-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      Clips
                    </button>
                  </div>
                )}

                <button
                  onClick={() => setNewJobOpen(true)}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200 transition"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add</span>
                </button>
              </div>
            </div>

            {jobs.length > 1 && viewMode === 'side_by_side' && (
              <MultiVideoProgress
                jobs={jobs}
                selectedJobId={selectedJobId}
                onSelectJob={(id) => { setSelectedJobId(id); setViewMode('focus'); }}
                onTrashJob={handleTrashJob}
                onRetryJob={handleRetryJob}
              />
            )}

            {currentJob && (
              <div className="space-y-6">
                <PipelineProgress job={currentJob} onRetry={() => handleRetryJob(currentJob.id)} />

                {clips.length > 0 && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <h2 className="text-base font-semibold text-slate-100">
                          Clips <span className="font-mono text-xs text-slate-500 ml-1">{clips.length}</span>
                        </h2>
                        <button
                          onClick={() => handleTrashJob(currentJob.id)}
                          className="flex items-center gap-1 px-2 py-1 rounded text-[11px] text-slate-400 hover:text-accent-red hover:bg-accent-red/10 border border-transparent hover:border-accent-red/20 transition"
                        >
                          <Trash2 className="w-3 h-3" />
                          <span>End Session</span>
                        </button>
                      </div>

                      <div className="flex items-center gap-2">
                        <div className="relative">
                          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                          <input
                            type="text"
                            placeholder="Filter clips..."
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            className="pl-8 pr-3 py-1.5 rounded-md bg-dark-900 border border-dark-700 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500 w-44 sm:w-56"
                          />
                        </div>

                        {!isRenderingAll && (
                          <button
                            onClick={handleRenderAll}
                            disabled={isBatchRendering}
                            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white transition disabled:opacity-50"
                          >
                            <Play className="w-3 h-3" />
                            <span>{isBatchRendering ? 'Starting...' : 'Render All'}</span>
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 overflow-x-auto pb-1 custom-scrollbar">
                      {tabs.map((tab) => (
                        <button
                          key={tab.id}
                          onClick={() => setActiveTab(tab.id)}
                          className={`px-2.5 py-1 rounded-md text-xs border transition shrink-0 ${
                            activeTab === tab.id
                              ? 'bg-dark-800 border-brand-500 text-slate-100'
                              : 'bg-dark-900 border-dark-700 text-slate-400 hover:text-slate-200 hover:border-dark-600'
                          }`}
                        >
                          {tab.label}
                        </button>
                      ))}
                    </div>

                    {filteredClips.length === 0 ? (
                      <div className="p-10 text-center rounded-lg border border-dark-700 bg-dark-900 text-xs text-slate-500">
                        No clips match this filter.
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                        {filteredClips.map((clip) => (
                          <ClipCard
                            key={clip.id}
                            clip={clip}
                            onPreview={(c, mediaUrl) => {
                              setPreviewClip(c);
                              setPreviewMediaUrl(mediaUrl);
                            }}
                            onRender={handleRenderClip}
                          />
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </main>

      <JobSubmitModal
        isOpen={newJobOpen}
        onClose={() => setNewJobOpen(false)}
        onSubmit={handleCreateJob}
        onOpenManualCut={() => { setNewJobOpen(false); setManualCutOpen(true); }}
        onOpenMerger={() => { setNewJobOpen(false); setMergerOpen(true); }}
        isSubmitting={isSubmitting}
        activeProject={activeProject}
        defaultOutputDir={defaultOutputDir}
      />

      <ProjectModal
        isOpen={projectModalOpen}
        onClose={() => { setProjectModalOpen(false); setEditingProject(null); }}
        onSave={handleSaveProject}
        existingProject={editingProject}
        defaultOutputDir={defaultOutputDir}
      />

      <VideoMergerModal
        isOpen={mergerOpen}
        onClose={() => setMergerOpen(false)}
        activeProject={activeProject}
      />

      <DownloaderModal
        isOpen={downloaderOpen}
        onClose={() => setDownloaderOpen(false)}
        activeProject={activeProject}
        defaultOutputDir={defaultOutputDir}
        onUseInAiClips={() => {
          setDownloaderOpen(false);
          setNewJobOpen(true);
        }}
      />

      <ManualCutterModal
        isOpen={manualCutOpen}
        onClose={() => setManualCutOpen(false)}
        activeProject={activeProject}
        defaultOutputDir={defaultOutputDir}
        onCutsCreated={async (createdJob) => {
          await loadProjects();
          await loadJobsForProject(selectedProjectId);
          setSelectedJobId(createdJob.id);
          setCurrentJob(createdJob);
          setViewMode('focus');
        }}
      />

      <VideoPlayerModal
        isOpen={!!previewClip}
        clip={previewClip}
        mediaUrl={previewMediaUrl}
        onClose={() => { setPreviewClip(null); setPreviewMediaUrl(null); }}
      />

      <SettingsDrawer
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        systemStatus={systemStatus}
        onRefreshStatus={() => fetchSystemStatus().then(setSystemStatus)}
      />

      <TrashModal
        isOpen={trashModalOpen}
        trashedJobs={trashedJobs}
        onClose={() => setTrashModalOpen(false)}
        onRestore={handleRestoreJob}
        onDeletePermanently={handleDeletePermanently}
        onEmptyTrash={handleEmptyTrash}
      />

      {toast && (
        <div
          role="alert"
          className={`fixed bottom-4 right-4 z-[60] max-w-sm px-4 py-2.5 rounded-md border text-xs flex items-center gap-3 shadow-lg ${
            toast.kind === 'error'
              ? 'bg-dark-900 border-accent-red/50 text-accent-red'
              : 'bg-dark-900 border-accent-green/50 text-accent-green'
          }`}
        >
          <span className="flex-1 break-words">{toast.message}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            className="text-slate-400 hover:text-slate-100 shrink-0"
            aria-label="Dismiss notification"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}
