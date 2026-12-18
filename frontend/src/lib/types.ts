import type { ReservationDetails } from "./reservations";

export type AccountStatus = "pending" | "approved" | "rejected";
export type ApiError = {
  error?: { code: string; message: string; fields?: Record<string, string[]> };
};
export type AuthUser = {
  id: number;
  username: string;
  email: string;
  full_name: string;
  account_status: AccountStatus;
  avatar_url: string;
};
export type AuthPayload = {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
};
export type Paginated<T> = {
  data: T[];
  meta: { limit: number; offset: number; total: number; unread?: number };
};
export type Team = {
  id: number;
  name: string;
  startup_names: string;
  tagline: string;
  description: string;
  industry: string;
  development_stage: string;
  category: string;
  logo_url: string;
  color_hex: string;
  member_count: number;
  is_member?: boolean;
  members?: Array<Record<string, unknown>>;
  devices?: Array<Record<string, unknown>>;
  ideas?: Array<Record<string, unknown>>;
};
export type Product = {
  id: number;
  inventory_code: string;
  name: string;
  description: string;
  category: string;
  tracking_mode: string;
  unit: string;
  image_url: string;
  availability: "available" | "limited" | "unavailable";
};
export type Program = {
  id: number;
  slug: string;
  name: string;
  summary: string;
  description: string;
  cover_url: string;
  eligibility: string;
  format: string;
  location: string;
  application_deadline: string | null;
  status: string;
  application_open: boolean;
  own_application_status?: string | null;
  own_application_id?: number | null;
};
export type Idea = {
  id: number;
  title: string;
  description: string;
  problem: string;
  solution: string;
  target_audience: string;
  value_proposition: string;
  tags: string;
  priority: number;
  score: number;
  status: string;
  team: { id: number; name: string } | null;
  owner_id: number;
};
export type Notification = {
  id: number;
  type: string;
  title: string;
  message: string;
  action_url: string;
  is_read: boolean;
  created_at: string;
};
export type Profile = {
  id: number;
  full_name: string;
  father_name: string;
  student_card_number: string;
  faculty: string;
  specialty: string;
  group_number: string;
  email: string;
  phone: string;
  bio: string;
  avatar_url: string;
  account_status: AccountStatus;
  skills: Array<{ id: number; name: string; level: string }>;
  teams: Array<{ id: number; name: string; role: string; is_primary: boolean }>;
};
export type ProductRequest = {
  id: number;
  status: string;
  note: string;
  review_note: string;
  requested_duration: string;
  team: { id: number; name: string } | null;
  created_at: string;
  items: Array<{ product_id: number; name: string; quantity: number }>;
};
export type Application = {
  id: number;
  program: { id: number; name: string; slug: string };
  team: { id: number; name: string } | null;
  motivation: string;
  executive_summary: string;
  video_url: string;
  status: string;
  admin_note: string;
  has_business_plan: boolean;
  has_pitch_deck: boolean;
  submitted_at: string | null;
  draft_updated_at: string;
};
export type Survey = {
  id: number;
  title: string;
  description: string;
  program: string;
  deadline: string | null;
  completed: boolean;
};

/* ---- electronic applications (müraciətlər) ---- */
export type ApplicationStatus =
  | "draft"
  | "submitted"
  | "in_review"
  | "needs_info"
  | "approved"
  | "rejected"
  | "completed"
  | "withdrawn";
export type ApplicationCategory = {
  value: string;
  label: string;
  description: string;
};
export type ApplicationEvent = {
  status: string;
  status_label: string;
  note: string;
  created_at: string;
};
export type StudentApplication = {
  id: number;
  reference: string;
  category: string;
  category_label: string;
  title: string;
  description: string;
  expected_outcome: string;
  team: { id: number; name: string } | null;
  contact_email: string;
  contact_phone: string;
  attachment_name: string;
  status: ApplicationStatus;
  status_label: string;
  response_note: string;
  submitted_at: string | null;
  reviewed_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  timeline: ApplicationEvent[];
  can_edit: boolean;
  can_submit: boolean;
  can_withdraw: boolean;
  /** set for category "reservation" */
  reservation?: ReservationDetails | null;
};

/* ---- public content ---- */
export type PublicItem = {
  id: number;
  slug: string;
  title: string;
  summary: string;
  content?: string;
  category?: string;
  cover_url?: string;
  published_at?: string | null;
  event_date?: string | null;
  event_location?: string;
  event_status?: string;
  content_type?: string;
};

/* ---- portal additions (canonical lowercase enums from the API) ---- */
export type RequestedDuration = "short" | "semester";
export type TrackingMode = "device" | "stock";
export type ProgramApplicationStatus =
  | "draft"
  | "pending"
  | "approved"
  | "rejected"
  | "waitlisted"
  | "withdrawn";
export type TeamRequest = {
  id: number;
  name: string;
  description: string;
  status: string;
  review_note: string;
  created_at: string;
};
export type SurveyQuestion = {
  id: number;
  text: string;
  type: string;
  choices: string[];
  required: boolean;
};
export type SurveyDetail = {
  id: number;
  title: string;
  description: string;
  completed: boolean;
  questions: SurveyQuestion[];
};
