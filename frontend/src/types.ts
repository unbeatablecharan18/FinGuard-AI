export type Risk = 'low'|'medium'|'high'|'inconclusive';
export interface Transaction {id:string;account_id:string;recipient_id:string;timestamp:number;amount:number;city:string;device:string;channel:string}
export interface Account {id:string;home_city:string;usual_amount:number;usual_device:string;segment:string}
export interface DemoCase {title:string;transaction:Transaction}
export interface Signal {code:string;weight:number;description:string;evidence_id:string}
export interface GraphEdge {source:string;target:string;amount:number;transaction_id:string;timestamp:number}
export interface Evidence {id:string;tool:string;summary:string;details:Record<string,unknown>;signals:Omit<Signal,'evidence_id'>[];references:string[];limitations:string[]}
export interface Trace {step:number;attempt?:number;agent?:string;tool:string;planner:string;reason:string;eligible_tools:string[];started_at:string;status:'running'|'completed'|'failed';evidence_id?:string;summary?:string;duration_ms?:number;finished_at?:string;error_type?:string}
export interface Review {review_status:string;review_note:string|null;reviewed_at:string|null}
export interface Investigation {
 id:string;transaction_id:string;created_at:string;dataset:string;status:string;risk_level:Risk;risk_points:number;
 recommendation:string;human_review_required:boolean;model_score:number|null;model_probability?:number|null;calibration_scope?:string;agent_roles?:string[];model_threshold:number|null;model_flagged:boolean|null;
 signals:Signal[];evidence:Evidence[];trace:Trace[];failed_tools:Record<string,string>;pending_tools:string[];
 verified:boolean;planner_requested:string;planner_used:string[];limitations:string[];elapsed_ms:number;review:Review;feedback?:Feedback|null;memory?:Memory;recoveries?:Recovery[];recovery_attempts?:number
}
export interface Summary {id:string;transaction_id:string;created_at:string;review_status:string;risk_level:Risk;risk_points:number;verified:boolean;human_review_required:boolean;status:string;recommendation:string;amount:number;account_id:string;recipient_id:string}
export interface Dashboard {accounts:number;transactions:number;investigations:number;risk_counts:Record<Risk,number>;awaiting_review:number;trend:{date:string;count:number;amount:number}[];recent:Summary[]}
export interface Benchmark {model_version:string;roc_auc:number;precision:number;recall:number;f1:number;test_count:number;threshold:number;dataset:string;average_precision:number;score_warning:string;alert_rate:number;cv_mean_roc_auc:number;brier_score:number;raw_test_brier_score:number}
export interface Meta {dataset:string;planner:string;llm_configured:boolean;assistant_llm_configured?:boolean;accounts:number;transactions:number;investigations:number;benchmark:Benchmark;limitations:string}
export type StreamEvent =
 | {type:'heartbeat';time:string}
 | {type:'run_started';sequence:number;time:string;data:{transaction_id:string;planner:string;run_id:string}}
 | {type:'tool_started';sequence:number;time:string;data:Trace}
 | {type:'tool_finished';sequence:number;time:string;data:{trace:Trace;evidence:Evidence|null}}
 | {type:'run_finished';sequence:number;time:string;data:Investigation}
 | {type:'run_cancelled';sequence:number;time:string;data:{run_id:string}}
 | {type:'run_error';sequence:number;time:string;data:{message:string}};
export type Page = 'overview'|'transactions'|'investigations'|'agent'|'simulator'|'assistant'|'notifications';

export interface Session {mode:string;role:"analyst"|"viewer"|"demo"|null;synthetic_creation:boolean;demo_access?:boolean}
export interface Observability {sample_size:number;average_duration_ms:number;tool_checks:number;tool_failures:number;tool_failure_rate:number;active_streams:number;cancelled_since_start:number;model:string;frontend:string}
export interface Feedback {investigation_id:string;category:string;requested_tool:string|null;note:string;created_at:string}
export interface MemoryCase {case_id:string;transaction_id:string;relationship:string;prior_risk:Risk;review_status:string;feedback:string|null;requested_tool:string|null;feedback_at:string|null}
export interface Memory {cases:MemoryCase[];requested_tools:string[];unavailable:boolean}
export interface Recovery {tool:string;reason:string;status:string;step:number;refresh_tools?:string[]}
export interface ShapExplanation {method:string;model_version:string;reference_description:string;coalitions:number;unique_model_evaluations:number;base_probability:number;prediction:number;additivity_residual:number;contributions:{feature:string;observed:number;reference:number;contribution:number}[];limitations:string[]}
export interface Notice {id:number;investigation_id:string;transaction_id:string;severity:Risk;created_at:string;read_at:string|null}
export interface Notifications {items:Notice[];unread:number}
export interface AssistantFact {text:string;case_id:string|null;transaction_id:string|null;evidence_id:string|null}
export interface AssistantAnswer {intent:string;mode:string;answer:string;facts:AssistantFact[];case_ids:string[];limitations:string[]}
