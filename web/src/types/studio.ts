export interface PersonaInfo {
  name: string;
  brand_slogan: string;
  role: string;
  portrait_url: string;
}

export interface CapabilitiesInfo {
  musetalk_ready: boolean;
  action_count: number;
  action_ids: string[];
  broll_count: number;
  audio_design_enabled: boolean;
  showcase_url: string;
}

export interface TopicItem {
  id: string;
  title: string;
  category: string;
  summary?: string;
  highlights?: string[];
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
  video_url: string;
  video_path: string;
  cover_url: string;
  action_plan: ActionPlan | null;
  director_plan: DirectorPlan | null;
}

export interface CampaignDetail {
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
  kind: 'generate' | 'recompose';
  status: 'running' | 'completed' | 'failed';
  created_at: number;
  elapsed_sec?: number;
  note: string;
  result: { campaign_id?: string } | null;
  error: string | null;
}

export interface GenerateRequest {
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
