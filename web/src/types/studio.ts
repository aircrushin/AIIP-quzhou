import type { FinalsShowcase, RichPersonaDetail } from '@/lib/finals';

export interface PersonaInfo {
  name: string;
  brand_slogan: string;
  role: string;
  portrait_url: string;
}

export interface CapabilitiesInfo {
  local_chat?: boolean;
  chat_preview?: boolean;
  chat_stream?: boolean;
  chat_workspace?: boolean;
  chat_history?: boolean;
  chat_history_dir?: string;
  workspace_name?: string;
  desktop_app?: boolean;
  macos?: boolean;
  macos_provider?: 'wav2lip' | 'local_preview';
  musetalk_ready: boolean;
  action_count: number;
  action_ids: string[];
  broll_count: number;
  audio_design_enabled: boolean;
  showcase_url: string;
  live_slicer?: boolean;
}

export interface TopicItineraryStop {
  time_slot: string;
  spot: string;
  activity: string;
  tip?: string;
}

export interface TopicItem {
  id: string;
  title: string;
  category: string;
  summary?: string;
  highlights?: string[];
  region?: string;
  duration_label?: string;
  itinerary?: TopicItineraryStop[];
  transport_note?: string;
  budget_note?: string;
  spice_guide?: string;
  pitfall_tips?: string[];
}

export interface CampaignSummary {
  campaign_id: string;
  topic_id: string;
  topic_title: string;
  created_at: string;
  video_platforms: string[];
  has_actions: boolean;
}

export interface OverviewPayload {
  persona: PersonaInfo;
  rich_persona?: RichPersonaDetail;
  finals?: FinalsShowcase;
  library?: Library;
  capabilities: CapabilitiesInfo;
  topics: TopicItem[];
  campaigns: CampaignSummary[];
}

export interface ActionBeat {
  action_id: string;
  label: string;
  start_sec: number;
  end_sec?: number;
  duration_sec?: number;
}

export interface ActionPlan {
  beats: ActionBeat[];
  total_duration_sec?: number;
  sequence_hash?: string;
}

export interface BrollInsert {
  item_id?: string;
  title: string;
  start_sec: number;
  end_sec: number;
}

export interface CameraBeat {
  shot_type: string;
  start_sec: number;
  end_sec?: number;
}

export interface DirectorPlan {
  broll_inserts: BrollInsert[];
  camera_beats: CameraBeat[];
}

export interface PlatformScript {
  platform?: string;
  platform_label: string;
  aspect_ratio: string;
  resolution: string;
  scheduled_time: string;
  title: string;
  caption_body: string;
  spoken_script?: string;
  hashtags?: string[];
}

export interface PlatformAsset {
  script: PlatformScript;
  board?: Board | null;
  video_url: string;
  video_path: string;
  cover_url: string;
  action_plan: ActionPlan | null;
  director_plan: DirectorPlan | null;
}

export interface CampaignDetail {
  render_note?: string;
  campaign_id: string;
  topic_id: string;
  topic_title: string;
  created_at: string;
  brand_slogan: string;
  persona_name: string;
  platforms: Record<string, PlatformAsset>;
  showcase_url: string;
}

export interface StudioJob {
  job_id: string;
  kind: 'generate' | 'recompose' | 'board' | 'chat';
  status: 'running' | 'completed' | 'failed';
  created_at: number;
  elapsed_sec?: number;
  note: string;
  result: { campaign_id?: string; platform?: string } | null;
  error: string | null;
}

export interface GenerateRequest {
  draft?: import('../lib/campaign').Draft;
  ai: ReturnType<typeof import('@/lib/ai-settings').jobSettings>;
  skip_video: boolean;
  topic_id: string | null;
  custom_brief: string | null;
  video_platforms: string[];
  avatar_provider: string;
  voice_id: string;
  cinematic_edit: boolean;
}

export interface RecomposeRequest {
  campaign_id: string;
  redrive_avatar: boolean;
}

export interface Library {
  signature: string[];
  traits: string[];
  voice_style: string;
  voices: { id: string; url: string }[];
  actions: { id: string; label: string; url: string; poster?: string }[];
  scenes: { id: string; label: string; description: string; url: string; category?: string; region?: string; badge?: string }[];
}
export interface ShotEdit { text: string; scene: string; action: string }
export interface Shot extends ShotEdit { locked: boolean; clip: string; mode: '' | 'preview' | 'speech' }
export interface Board { revision: number; movie: string; shots: Shot[]; voice: string }
export interface BoardCommand {
  operation: 'save' | 'lock' | 'unlock' | 'preview' | 'speech' | 'fill' | 'join';
  index: number;
  revision: number;
  edit?: ShotEdit;
}
