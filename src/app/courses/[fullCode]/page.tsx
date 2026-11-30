"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { coursesApiUrl } from "@/lib/api";
import type { Course } from "@/lib/types";

export default function CoursePage() {
  const params = useParams<{ fullCode: string }>();
  const fullCode = params.fullCode;
  const [course, setCourse] = useState<Course | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function loadCourse() {
      try {
        const response = await fetch(
          coursesApiUrl(`/courses/${encodeURIComponent(fullCode)}`),
          { signal: controller.signal },
        );
        if (!response.ok) {
          throw new Error(`Course lookup failed (${response.status}).`);
        }

        setCourse(await response.json());
      } catch (requestError) {
        if (requestError instanceof Error && requestError.name === "AbortError") {
          return;
        }
        setError("Unable to load this course. Please try again.");
      }
    }

    void loadCourse();
    return () => controller.abort();
  }, [fullCode]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-(--bg-primary) px-4 py-12">
      <section className="w-full max-w-2xl rounded-md border border-(--border-strong) bg-(--bg-secondary) p-6">
        <Link href="/" className="text-sm text-(--text-secondary) hover:text-(--text-primary)">
          ← Back to search
        </Link>
        {error ? (
          <p role="alert" className="mt-6 text-red-300">{error}</p>
        ) : course ? (
          <>
            <p className="mt-6 text-sm font-medium text-(--accent)">{course.full_code}</p>
            <h1 className="mt-2 text-3xl font-semibold text-(--text-primary)">
              {course.course_name}
            </h1>
          </>
        ) : (
          <p className="mt-6 text-(--text-secondary)">Loading course...</p>
        )}
      </section>
    </main>
  );
}
