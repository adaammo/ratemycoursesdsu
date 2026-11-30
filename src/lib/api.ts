const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function coursesApiUrl(path: string): string {
  return `${apiBaseUrl}${path}`;
}
