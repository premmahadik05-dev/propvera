export type Role = "admin" | "manager";
export interface User { id: number; name: string; email: string; role: Role; is_active: boolean; created_at: string }
export interface Org { id: number; name: string; approval_threshold_cents: number }

export interface Meta {
  ai: { configured: boolean; provider: string; model: string; message: string };
  categories: string[];
  priorities: string[];
  trades: string[];
}

export interface Property {
  id: number; name: string; address_line1: string; city: string; state: string; postal_code: string; notes: string;
  unit_count: number | null; open_requests: number | null; created_at: string; units?: Unit[];
}
export interface Unit {
  id: number; property_id: number; property_name: string; unit_number: string; bedrooms: number; bathrooms: number;
  notes: string; tenants: { id: number; full_name: string }[];
}
export interface Tenant {
  id: number; full_name: string; email: string; phone: string; status: "active" | "former"; unit_id: number | null;
  unit_number: string | null; property_id: number | null; property_name: string | null; created_at: string;
}
export interface Vendor {
  id: number; name: string; trade: string; contact_name: string; email: string; phone: string; is_active: boolean;
  notes: string; created_at: string;
}

export interface AIResult {
  category: string; priority: string; summary: string; recommended_trade: string; location_in_unit: string;
  affected_item: string; safety_concern: boolean; safety_notes: string; tenant_availability: string;
  access_instructions: string; confidence: string; reasoning: string;
}

export interface MRequest {
  id: number; title: string; status: string; category: string | null; priority: string | null; source: string;
  entry_permission: boolean; unit_id: number; unit_number: string; property_id: number; property_name: string;
  tenant_id: number | null; tenant_name: string | null; ai_status: string; ai_provider: string | null;
  ai_category: string | null; ai_priority: string | null; created_at: string; completed_at: string | null;
  work_orders: { id: number; status: string; vendor_name: string | null }[];
  description?: string; ai_model?: string | null; ai_result?: AIResult | null; ai_error?: string | null;
  ai_ran_at?: string | null; ai_overridden?: boolean | null; reviewed_at?: string | null; review_note?: string;
  tenant_phone?: string | null; tenant_email?: string | null;
}

export interface WOEvent { id: number; from_status: string | null; to_status: string; note: string; actor_name: string; created_at: string }
export interface WorkOrder {
  id: number; status: string; request_id: number; request_title: string; priority: string | null; category: string | null;
  property_name: string; unit_number: string; vendor_id: number | null; vendor_name: string | null;
  estimated_cost_cents: number | null; actual_cost_cents: number | null; scheduled_for: string | null;
  created_at: string; completed_at: string | null;
  instructions?: string; completion_notes?: string; vendor_phone?: string | null; vendor_email?: string | null;
  tenant_name?: string | null; entry_permission?: boolean; events?: WOEvent[]; pending_approval_id?: number | null;
  allowed_transitions?: string[]; approval_required?: boolean;
}

export interface Approval {
  id: number; kind: string; status: string; reason: string;
  payload: { vendor_id: number; vendor_name: string; estimated_cost_cents: number; scheduled_for: string | null; note: string };
  work_order_id: number; request_title: string; property_name: string; unit_number: string; requested_by_name: string;
  decided_by_name: string | null; decided_at: string | null; decision_note: string; created_at: string;
}

export interface AuditEntry { id: number; action: string; entity_type: string; entity_id: number | null; summary: string; actor_name: string; created_at: string }

export interface Page<T> { items: T[]; total: number; page?: number; page_size?: number }
