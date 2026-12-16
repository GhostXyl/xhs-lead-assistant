export type Dict = Record<string, any>;
export interface User { id: string; org_id: string; email: string; role: string; status: string; version: number }
export interface Source { id: string; name: string; publisher: string; mode: string; source_type: string; enabled: boolean; commercial_use: string; personal_data: string; retention_days?: number; terms_url?: string; automation_allowed: boolean; allowed_use: string; acquisition_method: string; version: number; reviewed_at?: string }
export interface Company { id: string; legal_name: string; normalized_name: string; country_code: string; region?: string; website?: string; status: string; version: number; facts?: Dict[]; aliases?: Dict[]; identifiers?: Dict[]; leads?: Lead[] }
export interface Score { total_score: number; missing_fields: string[]; breakdown: Dict[]; evidence_ids: string[] }
export interface Lead { id: string; company_id: string; primary_contact_id?: string; origin: string; status: string; version: number; score?: Score; contact?: { id: string; full_name: string; points: Dict[] } }
export interface Rule { id: string; name: string; version: number; definition: Dict; status: string; published_at?: string }
export interface ImportBatch { id: string; source_id: string; original_filename: string; file_sha256: string; mapping: Dict; status: string; counts: Dict; errors: Dict[]; version: number }
export interface FormRecord { id: string; source_id: string; slug: string; name: string; version: number; revision: number; fields: Dict[]; notice_version: string; notice_text: string; status: string; settings: Dict; public_url?: string }
export interface OutreachTask { id: string; lead_id: string; contact_point_id: string; recipient: string; purpose: string; subject: string; body_text: string; status: string; content_sha256?: string; version: number; last_error?: string; delivery_mode: string; ai_run?: Dict; approvals?: Dict[]; attempts?: Dict[] }
export interface Summary { companies: number; leads: number; qualified_leads: number; submissions: number; pending_review: number; local_deliveries: number; suppressions: number; recent_tasks: Dict[] }
