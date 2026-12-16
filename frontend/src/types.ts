export interface Conversation {
  id: string;
  status: string;
  source_type: string | null;
  source_content_ref: string | null;
  contact_ref: string | null;
  contact_name: string | null;
  assigned_agent_id: string | null;
  human_active: boolean;
  last_user_message_at: string | null;
  last_outbound_at: string | null;
  updated_at: string;
  version: number;
}

export interface Message {
  id: string;
  direction: "INBOUND" | "OUTBOUND";
  type: string;
  content: { text?: string };
  delivery_status: string;
  provider_message_id: string | null;
  created_at: string;
}

export interface Lead {
  id: string;
  conversation_id: string | null;
  product_id: string | null;
  source_type: string;
  source_content_ref: string | null;
  status: string;
  score: number;
  score_reasons: Array<{ rule: string; points: number; reason: string }>;
  extracted_fields: Record<string, string | null>;
  owner_agent_id: string | null;
  next_action: string | null;
  next_action_at: string | null;
  crm_external_id: string | null;
  review_reason: string | null;
  updated_at: string;
  version: number;
}

export interface AiRun {
  id: string;
  message_id: string;
  model: string;
  prompt_version: string;
  knowledge_refs: string[];
  output: {
    reply_text: string;
    confidence: number;
    handoff_required: boolean;
    handoff_reason: string | null;
  };
  status: string;
  latency_ms: number;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  contact_permission: string;
  messages: Message[];
  lead: Lead | null;
  ai_runs: AiRun[];
  send_decisions: Array<{ allowed: boolean; reasons: string[]; actor_type: string; created_at: string }>;
}

export interface KnowledgeItem {
  id: string;
  note_ref: string;
  title: string;
  product_id: string;
  target_audience: string;
  facts: string[];
  faq: Array<{ question: string; answer: string; keywords: string[] }>;
  forbidden_claims: string[];
  lead_goal: string;
  version: number;
  status: string;
  effective_at: string | null;
  expires_at: string | null;
}

export interface Metrics {
  conversations: number;
  leads: number;
  lead_captured: number;
  human_handoffs: number;
  outbox_pending: number;
  outbox_failed: number;
  ai_runs: number;
  policy_denied: number;
  ai_auto_send_enabled: boolean;
}
