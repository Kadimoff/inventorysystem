/** Space and equipment reservations: public catalog, guest email code, tracking link. */
import { api } from "./api";

export type Choice = { value: string; label: string };

export type Center = {
  slug: string;
  name: string;
  short_name: string;
  description: string;
  address: string;
  room: string;
  contact_email: string;
  contact_phone: string;
  working_hours: string;
};

export type CenterOptions = {
  modes: Choice[];
  purposes: Choice[];
  participant_categories: Choice[];
  experience: Choice[];
  support_needs: Choice[];
  consent_version: string;
};

export type CatalogProduct = {
  id: number;
  name: string;
  description: string;
  category: string;
  unit: string;
  available: number;
  training_required: boolean;
  usage_instructions: string;
  kind: "device" | "consumable";
};

export type CatalogWorkArea = {
  id: number;
  name: string;
  kind: string;
  kind_label: string;
  capacity: number;
  description: string;
};

export type CenterResources = {
  center: Center;
  devices: CatalogProduct[];
  consumables: CatalogProduct[];
  work_areas: CatalogWorkArea[];
};

export type SlotKind = "preferred" | "alternative" | "extra";

export type ReservationItemInput =
  | { product_id: number; quantity: number }
  | { work_area_id: number; quantity: number };

export type ReservationInput = {
  center: string;
  mode: string;
  purpose: string;
  participant_category: string;
  full_name: string;
  phone: string;
  affiliation?: string;
  faculty?: string;
  program?: string;
  course?: number | null;
  group_number?: string;
  team_name?: string;
  team_size?: number | null;
  members?: { full_name: string; contact?: string; is_leader?: boolean }[];
  title: string;
  description: string;
  objective: string;
  expected_outcome: string;
  project_link?: string;
  other_needs?: string;
  items: ReservationItemInput[];
  slots: { kind: SlotKind; start_at: string; end_at: string }[];
  experience: string;
  support_need: string;
  accept_rules: boolean;
  accept_privacy: boolean;
  verification_token?: string;
};

export type ReservationCreated = {
  id: number;
  reference: string;
  status: string;
  status_label: string;
  next_step: string;
  tracking_token: string;
  portal: boolean;
};

export type ReservationItem = {
  kind: "device" | "consumable" | "work_area";
  name: string;
  product_id: number | null;
  work_area_id: number | null;
  quantity: number;
  unit: string;
};

export type ReservationDetails = {
  center: { slug: string; name: string };
  mode: string;
  mode_label: string;
  purpose: string;
  purpose_label: string;
  participant_category: string;
  participant_category_label: string;
  full_name: string;
  email: string;
  phone: string;
  affiliation: string;
  faculty: string;
  program: string;
  course: number | null;
  group_number: string;
  team_name: string;
  team_size: number | null;
  members: { full_name: string; contact: string; is_leader: boolean }[];
  objective: string;
  project_link: string;
  other_needs: string;
  experience: string;
  experience_label: string;
  support_need: string;
  support_need_label: string;
  items: ReservationItem[];
  slots: { kind: SlotKind; kind_label: string; start_at: string; end_at: string }[];
  approved_start_at: string | null;
  approved_end_at: string | null;
  consent_version: string;
};

export type TrackedReservation = {
  reference: string;
  title: string;
  description: string;
  expected_outcome: string;
  status: string;
  status_label: string;
  next_step: string;
  response_note: string;
  submitted_at: string | null;
  closed_at: string | null;
  reservation: ReservationDetails;
  timeline: { status: string; status_label: string; note: string; created_at: string }[];
  can_edit: boolean;
  can_submit: boolean;
  can_withdraw: boolean;
};

type Envelope<T> = { data: T };

const post = <T>(path: string, body: unknown) =>
  api<Envelope<T>>(path, { method: "POST", body: JSON.stringify(body) }).then(
    (response) => response.data,
  );

export const reservationsApi = {
  centers: () =>
    api<Envelope<{ centers: Center[]; options: CenterOptions }>>("/centers/").then(
      (response) => response.data,
    ),
  resources: (slug: string) =>
    api<Envelope<CenterResources>>(
      `/centers/${encodeURIComponent(slug)}/resources/`,
    ).then((response) => response.data),
  requestCode: (email: string) =>
    post<{ challenge_id: number; expires_at: string; debug_otp?: string }>(
      "/reservations/email-code/",
      { email },
    ),
  verifyCode: (challengeId: number, otp: string) =>
    post<{ verification_token: string; expires_in: number }>(
      "/reservations/email-code/verify/",
      { challenge_id: challengeId, otp },
    ),
  create: (input: ReservationInput) =>
    post<ReservationCreated>("/reservations/", input),
  track: (token: string) =>
    api<Envelope<TrackedReservation>>(
      `/track/${encodeURIComponent(token)}/`,
    ).then((response) => response.data),
  update: (token: string, fields: Partial<Record<string, string>>) =>
    api<Envelope<TrackedReservation>>(`/track/${encodeURIComponent(token)}/`, {
      method: "PATCH",
      body: JSON.stringify(fields),
    }).then((response) => response.data),
  submit: (token: string) =>
    post<TrackedReservation>(`/track/${encodeURIComponent(token)}/submit/`, {}),
  withdraw: (token: string) =>
    post<TrackedReservation>(`/track/${encodeURIComponent(token)}/withdraw/`, {}),
  resend: (email: string, reference: string) =>
    post<{ sent: boolean }>("/track/resend/", { email, reference }),
};

/** "2026-12-19T10:00" in Baku time, as the API reads naive times. */
export function bakuLocal(date: string, time: string) {
  return `${date}T${time}`;
}

// Browsers ship incomplete az-AZ data ("M12", "Mon"), so names are spelled here; times are Baku time.
const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avqust", "sentyabr", "oktyabr", "noyabr", "dekabr"];
const WEEKDAYS = ["bazar", "bazar ertəsi", "çərşənbə axşamı", "çərşənbə", "cümə axşamı", "cümə", "şənbə"];

function bakuParts(iso: string) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-US", {
      timeZone: "Asia/Baku",
      year: "numeric",
      month: "numeric",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    })
      .formatToParts(new Date(iso))
      .map((part) => [part.type, part.value]),
  );
  const year = Number(parts.year);
  const month = Number(parts.month);
  const day = Number(parts.day);
  // weekday of the Baku calendar date, independent of the viewer's zone
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay();
  return { year, month, day, weekday, time: `${parts.hour}:${parts.minute}` };
}

/** "21 dekabr, bazar ertəsi, 10:00–12:00" */
export function formatSlot(startIso: string, endIso: string) {
  const start = bakuParts(startIso);
  const end = bakuParts(endIso);
  return `${start.day} ${MONTHS[start.month - 1]}, ${WEEKDAYS[start.weekday]}, ${start.time}–${end.time}`;
}

/** "18 dekabr 2026, 14:05" (Baku time) */
export function formatBakuDateTime(iso: string) {
  const at = bakuParts(iso);
  return `${at.day} ${MONTHS[at.month - 1]} ${at.year}, ${at.time}`;
}
