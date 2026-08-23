export type NodeStatus = 'normal' | 'flagged' | 'suspicious' | 'critical';
export type NodeType = 'account' | 'device' | 'ip' | 'merchant' | 'unknown';
export type EdgeType = 'TRANSFER' | 'SHARED_DEVICE' | 'SHARED_IP' | 'LINKED';

export interface GraphNode {
  id: string;
  label: string;
  type: NodeType;
  status: NodeStatus;
  metadata?: Record<string, unknown>;
}

export interface GraphEdge {
  id?: string;
  source: string;
  target: string;
  label: string;
  type: EdgeType;
  metadata?: Record<string, unknown>;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  metrics?: GraphMetrics;
  feature_snapshot?: Record<string, unknown>;
  rule_details?: Array<Record<string, unknown>>;
}

export interface GraphMetrics {
  in_degree_centrality: number;
  out_degree_centrality?: number;
  community_cluster_id: string | null;
  shared_device_count: number;
  shared_ip_count?: number;
  betweenness_centrality?: number;
  graph_risk_score?: number;
}
