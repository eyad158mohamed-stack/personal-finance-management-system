/** RFC 9457 Problem Details from the backend (app/core/errors.py), normalised for the UI. */

export interface FieldError {
  location: string;
  field: string;
  code: string;
  message: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: FieldError[];
  readonly requestId: string | null;
  readonly retryAfter: number | null;

  constructor(init: {
    status: number;
    code: string;
    detail: string;
    fieldErrors?: FieldError[];
    requestId?: string | null;
    retryAfter?: number | null;
  }) {
    super(init.detail);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.fieldErrors = init.fieldErrors ?? [];
    this.requestId = init.requestId ?? null;
    this.retryAfter = init.retryAfter ?? null;
  }

  get isNetwork(): boolean {
    return this.status === 0;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function toFieldErrors(value: unknown): FieldError[] {
  if (!Array.isArray(value)) return [];
  const str = (v: unknown, fallback: string) => (typeof v === "string" ? v : fallback);
  return value.filter(isRecord).map((e) => ({
    location: str(e.location, "body"),
    field: str(e.field, ""),
    code: str(e.code, "invalid"),
    message: str(e.message, "Invalid value."),
  }));
}

/** Builds an ApiError from a non-2xx response body (JSON or not). Never throws. */
export function problemToError(
  status: number,
  body: unknown,
  headers: { requestId?: string | null; retryAfter?: string | null } = {},
): ApiError {
  const problem = isRecord(body) ? body : {};
  const retry = headers.retryAfter ? Number.parseInt(headers.retryAfter, 10) : NaN;
  return new ApiError({
    status,
    code: typeof problem.code === "string" ? problem.code : `http_${status}`,
    detail: typeof problem.detail === "string" ? problem.detail : defaultDetail(status),
    fieldErrors: toFieldErrors(problem.errors),
    requestId: headers.requestId ?? null,
    retryAfter: Number.isFinite(retry) ? retry : null,
  });
}

function defaultDetail(status: number): string {
  if (status >= 500) return "The server ran into a problem. Try again in a moment.";
  if (status === 404) return "That item was not found.";
  return "The request could not be completed.";
}

export const networkError = () =>
  new ApiError({
    status: 0,
    code: "network_error",
    detail: "Can't reach the server. Check your connection and try again.",
  });

/** Plain-language message for a toast or banner. Field errors are shown next to fields. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "rate_limited" && error.retryAfter) {
      const minutes = Math.ceil(error.retryAfter / 60);
      return `Too many attempts. Try again in ${minutes} minute${minutes === 1 ? "" : "s"}.`;
    }
    if (error.code === "validation_error" && error.fieldErrors.length) {
      return error.fieldErrors[0]?.message ?? error.message;
    }
    return error.message;
  }
  return "Something went wrong. Try again.";
}
