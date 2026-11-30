"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Course } from "@/lib/types";
import { coursesApiUrl } from "@/lib/api";

export default function LandingPage() {
  const [keyword, setKeyword] = useState("");
  const [courses, setCourses] = useState<Course[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [resultKeyword, setResultKeyword] = useState("");

  useEffect(() => {
    const searchTerm = keyword.trim();
    if (!searchTerm) {
      return;
    }

    const controller = new AbortController();
    const timeoutId = window.setTimeout(async () => {
      setIsLoading(true);
      setError("");
      setCourses([]);

      try {
        const response = await fetch(
          coursesApiUrl(`/courses?keyword=${encodeURIComponent(searchTerm)}`),
          { signal: controller.signal },
        );
        if (!response.ok) {
          throw new Error(`Course search failed (${response.status}).`);
        }

        const matchingCourses: Course[] = await response.json();
        setCourses(matchingCourses);
        setResultKeyword(searchTerm);
      } catch (requestError) {
        if (requestError instanceof Error && requestError.name === "AbortError") {
          return;
        }
        setCourses([]);
        setError("Unable to search courses. Please try again.");
        setResultKeyword(searchTerm);
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }, 250);

    return () => {
      window.clearTimeout(timeoutId);
      controller.abort();
    };
  }, [keyword]);

  const searchTerm = keyword.trim();
  const isSearching = Boolean(searchTerm) && (isLoading || resultKeyword !== searchTerm);

  return (
    <main className="relative flex min-h-screen w-full items-center justify-center bg-(--bg-primary) px-4 py-12">
      <div className="pointer-events-none absolute h-full w-full bg-[radial-gradient(circle_at_50%_50%,rgba(166,25,46,0.3),transparent_70%)] animate-[pulse_6s_ease-in-out_infinite] transition-all ease-in-out" />

      <section className="z-2 flex w-full max-w-2xl flex-col items-center justify-center gap-5">
        <h1 className="text-center text-3xl font-semibold tracking-tight text-white sm:text-4xl lg:text-5xl">
          Know before you <span className="text-(--accent)">enroll</span>
        </h1>
        <p className="max-w-lg text-center text-sm font-light text-(--text-secondary) lg:text-lg">
          Read responses from your peers to understand a class before you add it to your schedule
        </p>

        <div className="w-full rounded-md border border-(--border-strong) bg-(--bg-secondary) p-4">
          <label htmlFor="course-search" className="mb-2 block font-light">
            Search courses
          </label>
          <input
            id="course-search"
            type="search"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            placeholder="Try database, systems, or CS 514"
            autoComplete="off"
            className="h-12 w-full rounded-lg border border-(--border-strong) bg-(--bg-tertiary) px-3 text-sm text-(--text-primary) outline-none placeholder:text-(--text-muted) focus:border-(--accent)"
          />

          {searchTerm && (
            <div className="mt-3" aria-live="polite">
              {isSearching && (
                <p className="p-3 text-sm text-(--text-secondary)">Searching courses...</p>
              )}
              {!isSearching && resultKeyword === searchTerm && error && (
                <p className="p-3 text-sm text-red-300">{error}</p>
              )}
              {!isSearching && resultKeyword === searchTerm && !error && courses.length === 0 && (
                <p className="p-3 text-sm text-(--text-secondary)">
                  No courses match “{searchTerm}”.
                </p>
              )}
              {!isSearching && resultKeyword === searchTerm && !error && courses.length > 0 && (
                <ul className="max-h-80 overflow-y-auto rounded-lg border border-(--border-strong)">
                  {courses.map((course) => (
                    <li key={course.full_code} className="border-b border-(--border) last:border-0">
                      <Link
                        href={`/courses/${encodeURIComponent(course.full_code)}`}
                        className="block p-3 hover:bg-(--bg-tertiary) focus-visible:bg-(--bg-tertiary) focus-visible:outline-none"
                      >
                        <span className="block font-medium text-(--text-primary)">
                          {course.full_code} — {course.course_name}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <span className="flex items-center rounded-full border border-(--accent)/10 bg-(--accent)/10 px-4 py-2 text-sm font-medium text-(--text-secondary)">
          Made by SDSU students, for SDSU students
        </span>
      </section>
    </main>
  );
}
