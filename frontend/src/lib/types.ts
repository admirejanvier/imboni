export type Level = "national" | "province" | "district" | "sector" | "cell" | "village";

export type Unit = { level: Level; code: string | null; name: string };

export type Assignment = {
  id: string;
  role: string;
  role_name: string;
  level: Level;
  scope: Unit;
  requires_mfa: boolean;
  active_in_session: boolean;
};

export type Me = {
  id: string;
  username: string;
  display_name: string;
  account_type: "staff" | "citizen";
  mfa: {
    enrolled: boolean;
    verified_in_session: boolean;
    required_by_roles: boolean;
    action_needed: "enrol" | "verify" | null;
  };
  capabilities: string[];
  role_assignments: Assignment[];
};

export type Citizen = {
  id: string;
  given_name: string;
  family_name: string;
  other_names: string;
  full_name: string;
  sex: string;
  date_of_birth: string | null;
  nationality: string;
  village: Unit;
  status: string;
  verification_status: string;
  identifiers: { id_type: string; value: string }[];
  contacts: { kind: string; value: string; is_primary: boolean }[];
  household: { id: string; code: string; relationship: string } | null;
  residency_history?: { village: Unit; start_date: string; end_date: string | null; reason: string }[];
  verifications?: { id: string; method: string; outcome: string; reference: string; verified_by: string; created_at: string }[];
};

export type Step = { position: number; code: string; name: string; handling_level: Level; can_refer: boolean };

export type ServiceType = {
  code: string;
  name: string;
  description: string;
  category: string;
  outcome: "local_decision" | "referral";
  competent_institution: string;
  citizen_can_apply: boolean;
  requires_verified_identity: boolean;
  required_documents: string[];
  form_fields: { name: string; label: string; required?: boolean }[];
  steps: Step[];
  is_demo: boolean;
};

export type ServiceRequest = {
  id: string;
  reference: string;
  service_type: string;
  service_name: string;
  applicant: { id: string; full_name: string };
  village: Unit;
  channel: string;
  status: string;
  current_step: Step | null;
  assigned_to: string | null;
  form_data: Record<string, string>;
  decision_note: string;
  created_at: string;
  closed_at: string | null;
  history?: { action: string; from_status?: string; to_status: string; step?: string | null; actor?: string | null; comment: string; created_at: string }[];
  documents?: { id: string; original_name: string; content_type: string; size: number; uploaded_by: string; created_at: string; latest_review: { outcome: string; comment: string } | null }[];
  referrals?: { id?: string; institution: string; status: string; reason?: string }[];
  can_act?: boolean;
};

export type Case = {
  id: string;
  reference: string;
  case_type: string;
  title: string;
  description: string;
  village: Unit;
  current_level: Level;
  status: string;
  priority: string;
  is_sensitive: boolean;
  reporter: { id: string; full_name: string } | null;
  assigned_to: string | null;
  resolution: string;
  created_at: string;
  notes?: { id: number; author: string; body: string; is_internal: boolean; created_at: string }[];
  events?: { kind: string; actor: string | null; from_value: string; to_value: string; comment: string; created_at: string }[];
  can_act?: boolean;
};

export type Household = {
  id: string; code: string; village: Unit; address_description: string; status: string; member_count: number;
  members: { id: number; citizen: { id: string; full_name: string; sex: string; date_of_birth: string | null }; relationship: string; start_date: string }[];
  created_at: string;
};

export const CASE_TYPES = [
  { value: "complaint", label: "Complaint about a service" }, { value: "incident", label: "Community incident" },
  { value: "infrastructure", label: "Infrastructure problem" }, { value: "land_dispute", label: "Land or boundary dispute" },
  { value: "social_protection", label: "Social protection case" }, { value: "other", label: "Other" },
];

export const PURPOSES: { value: string; label: string }[] = [
  { value: "service_delivery", label: "Processing a service request" },
  { value: "verification", label: "Identity or residence verification" },
  { value: "household_management", label: "Household registration or update" },
  { value: "case_management", label: "Complaint or case handling" },
  { value: "correction", label: "Record correction" },
  { value: "duplicate_resolution", label: "Duplicate record resolution" },
  { value: "social_protection", label: "Social protection case work" },
  { value: "health_coverage", label: "Health insurance coverage verification" },
  { value: "audit", label: "Audit or compliance review" },
];

export const LEVEL_LABEL: Record<Level, string> = {
  national: "National",
  province: "Province",
  district: "District",
  sector: "Sector (Umurenge)",
  cell: "Cell (Akagari)",
  village: "Village (Umudugudu)",
};
