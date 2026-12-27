export interface User {
  id: number;
  name: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  scope: string;
  expires_at?: string;
}

export interface Preferences {
  user_id?: number;
  diet_type: "any" | "veg" | "non_veg" | "vegan";
  allergies: string[];
  jain_only: boolean;
  max_spice_level: number;
  preferred_city: string | null;
  default_budget: number | null;
  preferred_cuisine: string | null;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg" | string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  quantity: number;
  unit_price: number;
  item_total: number;
  veg_type?: string | null;
  jain_friendly?: boolean | null;
  spice_level?: number | null;
  allergens?: string[] | null;
  prep_minutes?: number | null;
}

export interface Cart {
  cart_id: number | null;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_city: string | null;
  restaurant_is_open: boolean | null;
  items: CartItem[];
  total_items: number;
  subtotal: number;
  delivery_fee: number;
  total: number;
  warnings: { code: string; message: string; dish_id?: string }[];
}

export interface OrderPreview {
  preview_id: number;
  confirmation_id: string;
  confirmation_token: string;
  cart: Cart;
  requires_confirmation: boolean;
  requires_extra_confirmation: boolean;
  approved: boolean;
  extra_approved: boolean;
  approved_at: string | null;
  extra_approved_at: string | null;
  consumed: boolean;
  expires_at: string;
  approval_url: string | null;
  constraints_applied: Record<string, unknown>;
  message: string;
}

export interface OrderConfirmResponse {
  preview_id: number;
  approved: boolean;
  requires_extra_confirmation: boolean;
  extra_approved: boolean;
  approved_at: string | null;
  extra_approved_at: string | null;
  expires_at: string;
  total: number;
  ready_to_place: boolean;
  message: string;
}

export interface OrderItem {
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price: number;
  item_total: number;
}

export type OrderStatus = "PLACED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";

export interface Order {
  id: number;
  restaurant_id: string;
  restaurant_name: string;
  status: OrderStatus;
  subtotal: number;
  delivery_fee: number;
  total: number;
  estimated_prep_minutes: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  placed_at: string | null;
  preparing_at: string | null;
  out_for_delivery_at: string | null;
  delivered_at: string | null;
  cancelled_at: string | null;
  items: OrderItem[];
  simulated: boolean;
}

export interface TrackingStep {
  status: OrderStatus;
  label: string;
  completed: boolean;
  timestamp: string | null;
}

export interface OrderTracking {
  order_id: number;
  restaurant_id: string;
  restaurant_name: string;
  status: OrderStatus;
  total: number;
  estimated_prep_minutes: number | null;
  estimated_delivery_minutes: number | null;
  elapsed_seconds: number;
  can_cancel: boolean;
  simulated: boolean;
  simulation_note: string;
  timeline: TrackingStep[];
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RecommendationDish {
  dish_id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  city?: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  rating: number;
}

export interface ToolCallLog {
  tool: string;
  args: Record<string, unknown>;
  ok: boolean;
  summary: string;
}

export interface GuardrailEvent {
  code: string;
  message: string;
  restaurant_id?: string;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
  provider: string;
  tool_calls: ToolCallLog[];
  recommendations: RecommendationDish[];
  cart: Cart | null;
  order_preview: OrderPreview | null;
  order: Order | null;
  tracking: OrderTracking | null;
  requires_clarification: boolean;
  requires_confirmation: boolean;
  active_constraints: Record<string, unknown>;
  guardrail_events: GuardrailEvent[];
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ChatMessageItem {
  id: number;
  role: "user" | "assistant" | string;
  content: string;
  tool_calls: ToolCallLog[] | null;
  structured_data: Partial<ChatResponse> | null;
  created_at: string;
}

export interface ApiMeta {
  cities: string[];
  cuisines: string[];
  supported_allergens: string[];
  delivery_fee: number;
  high_value_threshold: number;
  preview_expiry_minutes: number;
  mcp_url: string;
  mcp_tools: string[];
  llm_provider: string;
}
