import type { GraphData, GraphMetrics } from './graph';
import type { RiskTier, TransactionStatus } from './transaction';

export interface DashboardMetrics {
  total_monitored_volume_inr: number;
  total_screened_transactions: number;
  active_high_risk_cases: number;
  network_interception_rate: number;
  active_fraud_clusters?: number;
  accounts_under_watch?: number;
  shared_devices?: number;
  high_centrality_entities?: number;
  largest_cluster?: string;
  blockchain_mode?: 'LIVE' | 'MOCK';
  government_observations?: number;
  government_data_last_imported_at?: string | null;
}

export interface Alert {
  alert_id: string;
  tx_id: string;
  case_id: string;
  timestamp: string;
  sender_account_id: string;
  receiver_account_id: string;
  amount: number;
  currency: string;
  composite_risk_score: number;
  risk_tier: RiskTier;
  status: TransactionStatus;
  recommended_action?: string;
  anchor_status?: string;
}

export interface FraudAnalysis {
  tx_id: string;
  composite_risk_score: number;
  risk_tier: string;
  rule_violations: string[];
  ml_anomaly_score: number;
  graph_metrics: GraphMetrics;
  ai_explanations: string[];
  recommended_action: string;
  feature_snapshot?: FeatureSnapshot;
}

export interface FeatureSnapshot {
  model_version?: string;
  features?: Record<string, number | string | boolean | null>;
}

export interface BlockchainSnapshot {
  case_id: string;
  tx_id: string;
  risk_score: number;
  flagged_timestamp: number;
  evidence_fingerprint: string;
  on_chain_tx_url?: string;
}

export interface CaseTransaction {
  tx_id: string;
  timestamp: string;
  sender_account_id: string;
  receiver_account_id: string;
  amount: number;
  currency: string;
  composite_risk_score: number;
  risk_tier: string;
  status: string;
  sender?: string;
  receiver?: string;
  device_id?: string;
  ip_address?: string;
  channel?: string;
  location?: string;
  source_dataset?: string;
  source_record_id?: string;
}

export interface Case {
  id?: string | number;
  case_id: string;
  tx_id?: string;
  risk_score?: number;
  composite_risk_score?: number;
  risk_tier?: string;
  alert_id?: string;
  timestamp?: string;
  sender_account_id?: string;
  receiver_account_id?: string;
  amount?: number;
  currency?: string;
  triggered_rules?: string[];
  ai_explanations?: string[];
  evidence_hash?: string | null;
  blockchain_tx_hash?: string | null;
  anchor_status?: string;
  anchor_attempts?: number;
  evidence_version?: number;
  fraud_type?: string;
  status?: string;
  description?: string;
  created_at?: string;
  updated_at?: string;
  assigned_to?: string;
  transaction?: CaseTransaction;
  fraud_analysis?: FraudAnalysis;
  graph_data?: GraphData & { metrics?: GraphMetrics; feature_snapshot?: FeatureSnapshot; rule_details?: Array<Record<string, unknown>> };
  blockchain_snapshot?: BlockchainSnapshot;
}

export interface CaseDossier extends Case {
  ai_summary?: string;
  audit_hash?: string;
}

export interface GovernmentObservation {
  id: number;
  dataset_slug: string;
  resource_url: string;
  publisher: string;
  observation_period: string;
  geography: string;
  category: string;
  metric_name: string;
  metric_value: number | string;
  metric_unit: string;
  source_record_id: string;
  imported_at: string;
}

export interface GovernmentCatalogItem {
  slug: string;
  title: string;
  resource_url: string;
  publisher: string;
}

export interface GovernmentBenchmarksResponse {
  catalog: GovernmentCatalogItem[];
  observations: GovernmentObservation[];
  count: number;
  note: string;
}
