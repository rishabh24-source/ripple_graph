/** Generated from FastAPI's OpenAPI schema; do not edit manually. */
export type AnalyzeDiffRequest = { "diff": string; "max_depth"?: number };
export type Body_compare_zip_api_v1_projects__project_id__compare_post = { "file": string };
export type Body_upload_project_api_v1_projects_upload_post = { "file": string };
export type ChangeFileResponse = { "added": number; "binary": boolean; "deleted": number; "path": string; "status": string };
export type ChangesResponse = { "files": Array<ChangeFileResponse>; "fingerprint": string; "summary": ChangeSummaryResponse; "truncated": boolean };
export type ChangeSummaryResponse = { "added": number; "deleted": number; "files": number };
export type FileMutationResponse = { "fingerprint": string; "path": string; "sha256"?: string | null; "status": string };
export type FileWriteRequest = { "base_sha256"?: string | null; "content": string };
export type GitImportRequest = { "repository_url": string };
export type HTTPValidationError = { "detail"?: Array<ValidationError> };
export type JobAccepted = { "job_id": string; "status_url": string };
export type JobResponse = { "attempts": number; "created_at": string; "error": {  } | null; "finished_at": string | null; "id": string; "kind": string; "max_attempts": number; "message": string | null; "params": {  }; "progress": number; "project_id": string; "result_ref": {  } | null; "started_at": string | null; "status": "queued" | "running" | "succeeded" | "failed" | "cancelled" };
export type ValidationError = { "loc": Array<string | number>; "msg": string; "type": string };
