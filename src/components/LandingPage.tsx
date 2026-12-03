"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import type {
  CourseDatabase,
  CoursesResponse
} from "@/lib/types";
import { CallCourseSearchAPI } from "@/lib/fastapiClient";

export default function LandingPage({ courses }: { courses: CoursesResponse }) {
  const [coursePrefix, setCoursePrefix] = useState<string | null>(null);
  const [courseUUID, setCourseUUID] = useState<string | null>(null);
  const [keyword, setKeyword] = useState("");
  const [searchResults, setSearchResults] = useState<CourseDatabase[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchedKeyword, setSearchedKeyword] = useState("");
  const router = useRouter();

  const allCoursePrefix = useMemo(() => Object.keys(courses), [courses]);
  const allCourseNames = coursePrefix ? courses[coursePrefix] : undefined;
  const searchTerm = keyword.trim();
  const normalizedSearchTerm = searchTerm.toLocaleLowerCase();

  useEffect(() => {
    if (!searchTerm) {
      return;
    }

    let isCurrentSearch = true;
    const timeoutId = window.setTimeout(async () => {
      try {
        const response = await CallCourseSearchAPI(searchTerm);
        if (!isCurrentSearch) {
          return;
        }

        if (!response.ok) {
          setSearchResults([]);
          setSearchError("Unable to search courses. Please try again.");
          return;
        }

        setSearchResults(response.courses);
        setSearchedKeyword(normalizedSearchTerm);
      } catch {
        if (!isCurrentSearch) {
          return;
        }
        setSearchResults([]);
        setSearchError("Unable to search courses. Please try again.");
      } finally {
        if (isCurrentSearch) {
          setSearching(false);
        }
      }
    }, 200);

    return () => {
      isCurrentSearch = false;
      window.clearTimeout(timeoutId);
    };
  }, [normalizedSearchTerm, searchTerm]);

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
            onChange={(event) => {
              const value = event.target.value;
              const trimmed = value.trim();
              setKeyword(value);
              if (trimmed !== searchTerm) {
                setSearchResults([]);
                setSearching(Boolean(trimmed));
                setSearchError(null);
                setSearchedKeyword("");
              }
            }}
            placeholder="Try database, systems, or CS 514"
            autoComplete="off"
            className="h-12 w-full rounded-lg border border-(--border-strong) bg-(--bg-tertiary) px-3 text-sm text-(--text-primary) outline-none placeholder:text-(--text-muted) focus:border-(--accent)"
          />

          {searchTerm && (
            <div className="mt-3" aria-live="polite">
              {searching ? (
                <p className="p-3 text-sm text-(--text-secondary)">Searching courses...</p>
              ) : searchError ? (
                <p role="alert" className="p-3 text-sm text-red-300">
                  {searchError}
                </p>
              ) : searchedKeyword !== normalizedSearchTerm ? null : searchResults.length === 0 ? (
                <p className="p-3 text-sm text-(--text-secondary)">
                  No courses match “{keyword.trim()}”.
                </p>
              ) : (
                <ul className="max-h-80 overflow-y-auto rounded-lg border border-(--border-strong)">
                  {searchResults.map((course) => (
                    <li key={course.id} className="border-b border-(--border) last:border-0">
                      <Link
                        href={`/courses/${encodeURIComponent(course.id)}`}
                        className="block p-3 hover:bg-(--bg-tertiary) focus-visible:bg-(--bg-tertiary) focus-visible:outline-none"
                      >
                        <span className="block font-medium text-(--text-primary)">
                          {course.full_code} — {course.course_name}
                        </span>
                        <p className="text-xs text-(--text-muted)">
                          {course.professors.map((professor) => professor.name).join(", ")}
                        </p>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="mt-4 flex flex-col gap-3">
            <label htmlFor="course-prefix" className="font-light">
              Class code
            </label>
            <select
              id="course-prefix"
              value={coursePrefix ?? ""}
              onChange={(event) => {
                setCoursePrefix(event.target.value);
                setCourseUUID(null);
              }}
              className="h-12 w-full rounded-lg border border-(--border-strong) bg-(--bg-tertiary) px-3 text-sm text-(--text-secondary) outline-none"
            >
              <option value="" disabled>
                Select a class code
              </option>
              {allCoursePrefix.sort((a,b) => a.localeCompare(b)).map((prefix) => (
                <option key={prefix} value={prefix}>
                  {prefix}
                </option>
              ))}
            </select>

            <label htmlFor="course-number" className="font-light">
              Course number
            </label>
            <select
              id="course-number"
              value={courseUUID ?? ""}
              onChange={(event) => setCourseUUID(event.target.value || null)}
              disabled={coursePrefix === null}
              className={`h-12 w-full rounded-lg border border-(--border-strong) bg-(--bg-tertiary) px-3 text-sm text-(--text-secondary) outline-none ${coursePrefix === null ? "cursor-not-allowed" : ""}`}
            >
              <option value="" disabled>
                Select a course number
              </option>
              {allCourseNames?.map((course) => (
                <option value={course.id} key={course.id}>
                  {course.full_code} : {course.course_name}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => {
                if (courseUUID) {
                  router.push(`/courses/${encodeURIComponent(courseUUID)}`);
                } else if (coursePrefix) {
                  router.push(`/courses?course_prefix=${encodeURIComponent(coursePrefix)}`);
                }
              }}
              className="w-full cursor-pointer rounded-md bg-(--accent) p-3 text-center font-bold hover:bg-(--accent-hover)"
            >
              View class
            </button>
          </div>
        </div>

        <span className="flex items-center rounded-full border border-(--accent)/10 bg-(--accent)/10 px-4 py-2 text-sm font-medium text-(--text-secondary)">
          Made by SDSU students, for SDSU students
        </span>
      </section>
    </main>
  );
}
