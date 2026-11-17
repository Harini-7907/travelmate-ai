export type UserRole = 'viewer' | 'planner' | 'leader' | 'admin';

export type LifecycleStage = 'drafting' | 'voting' | 'locked';

export interface UserProfile {
  id: string;
  email: string;
  displayName: string;
  role: UserRole;
  budgetCeiling: number;
  dietaryTags: string[];
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  components: Record<string, string>;
  timestamp: string;
}

export interface WebSocketEnvelope<TPayload = Record<string, unknown>> {
  event: string;
  tripId: string;
  payload: TPayload;
  ts: number;
}
