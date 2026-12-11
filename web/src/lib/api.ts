import { getToken } from "./auth";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(`HTTP ${status}: ${detail}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export interface UserRead {
  id: number;
  keycloak_id: string;
  email: string;
  full_name: string;
  role: "student" | "teacher" | "admin";
  created_at: string;
}

export interface QuizRead {
  id: number;
  title: string;
  topic: string;
  owner_id: number;
  is_published: boolean;
  created_at: string;
}

export interface QuestionRead {
  id: number;
  quiz_id: number;
  prompt: string;
  options: string[];
  correct_index?: number;
  source?: string;
}

export interface QuizDetailRead extends QuizRead {
  questions: QuestionRead[];
}

export interface GenerateQuestionsResponse {
  quiz_id: number;
  source: string;
  warning: string | null;
  questions: QuestionRead[];
}

export interface AttemptRead {
  id: number;
  quiz_id: number;
  student_id: number;
  answers: number[];
  score: number;
  total: number;
  submitted_at: string;
}

export interface QuizResultsSummary {
  quiz_id: number;
  quiz_title: string;
  total_attempts: number;
  average_score: number;
  average_percent: number;
  results: Array<{
    attempt_id: number;
    student_id: number;
    student_name: string;
    student_email: string;
    score: number;
    total: number;
    percent: number;
    submitted_at: string;
  }>;
}

function extractDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (item && typeof item === "object" && "msg" in item) {
            const loc = Array.isArray((item as { loc?: unknown }).loc)
              ? ((item as { loc: unknown[] }).loc.slice(-1)[0] ?? "")
              : "";
            return loc ? `${String(loc)}: ${String((item as { msg: unknown }).msg)}` : String((item as { msg: unknown }).msg);
          }
          return JSON.stringify(item);
        })
        .join("; ");
    }
    return JSON.stringify(detail);
  }
  return fallback;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getToken();
  const headers = new Headers(init.headers);

  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(path, { ...init, headers });

  if (!res.ok) {
    let detail = res.statusText || "Белгісіз қате";
    const text = await res.text();
    if (text) {
      try {
        detail = extractDetail(JSON.parse(text), text);
      } catch {
        detail = text;
      }
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

export function apiGetMe(): Promise<UserRead> {
  return request<UserRead>("/api/auth/me");
}

export function apiListQuizzes(): Promise<QuizRead[]> {
  return request<QuizRead[]>("/api/quizzes");
}

export function apiGetQuiz(quizId: number): Promise<QuizDetailRead> {
  return request<QuizDetailRead>(`/api/quizzes/${quizId}`);
}

export function apiCreateQuiz(payload: { title: string; topic: string }): Promise<QuizRead> {
  return request<QuizRead>("/api/quizzes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function apiGenerateQuestions(
  quizId: number,
  payload: { topic: string; count: number }
): Promise<GenerateQuestionsResponse> {
  return request<GenerateQuestionsResponse>(`/api/quizzes/${quizId}/generate-questions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function apiUpdateQuestion(
  questionId: number,
  payload: { prompt: string; options: string[]; correct_index: number }
): Promise<QuestionRead> {
  return request<QuestionRead>(`/api/questions/${questionId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function apiPublishQuiz(quizId: number): Promise<QuizRead> {
  return request<QuizRead>(`/api/quizzes/${quizId}/publish`, {
    method: "POST",
  });
}

export function apiSubmitAttempt(quizId: number, answers: number[]): Promise<AttemptRead> {
  return request<AttemptRead>(`/api/quizzes/${quizId}/attempts`, {
    method: "POST",
    body: JSON.stringify({ answers }),
  });
}

export function apiGetQuizResults(quizId: number): Promise<QuizResultsSummary> {
  return request<QuizResultsSummary>(`/api/quizzes/${quizId}/results`);
}

export function getQuizResultsCsvUrl(quizId: number): string {
  return `/api/quizzes/${quizId}/results/export`;
}
