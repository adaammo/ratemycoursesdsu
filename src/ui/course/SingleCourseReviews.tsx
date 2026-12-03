"use client";

import { useState, useTransition } from "react";
import { Professor, ProfessorStatsResponse, ReviewBase } from "@/lib/types";
import { Star } from "lucide-react";
import { AnimatePresence, easeInOut, motion } from "motion/react";
import { useRouter } from "next/navigation";
import { DeleteReview } from "@/lib/fastapiClient";
import ReviewForm from "@/ui/ReviewForm";
import ReviewAuthor from "@/ui/course/ReviewAuthor";
import { ProfilesByUserId } from "@/lib/supabase/profiles";

export default function SingleCourseReviews({
    reviews,
    stats,
    currentUserId,
    existing_profs,
    profiles = {}
}: {
    reviews: ReviewBase[];
    stats: ProfessorStatsResponse[];
    currentUserId?: string | null;
    existing_profs: Professor[]
    profiles?: ProfilesByUserId
}) {
    const [editingReview, setEditingReview] = useState<ReviewBase | null>(null);
    const [isPending, startTransition] = useTransition();
    const [activeTab, setActiveTab] = useState<"ratings" | "available">("ratings");
    const [error, setError] = useState<string | null>(null);
    const router = useRouter();

    const handleDelete = (reviewId: string) => {
        if (!window.confirm("Delete this review? This cannot be undone.")) {
            return;
        }
        startTransition(async () => {
            const response = await DeleteReview(reviewId);
            if (!response.ok) {
                setError(response.detail + `: ${response.status}`);
                return;
            }
            setError(null);
            router.refresh();
        });
    };

    return (
        <section className="grid grid-cols-[1fr_400px] flex-1 gap-3">
            <div className="flex flex-col gap-2 rounded-md">
                <h3 className="font-bold text-xl">
                    Student Reviews & Ratings
                </h3>
            {error && (
                <p role="alert" className="text-sm text-(--accent)">
                    {error}
                </p>
            )}
                {reviews.map((review) => {
                const isOwner = Boolean(currentUserId && review.user_id === currentUserId);
                return (
                    <div
                        key={review.id + review.course_id}
                        className="flex w-full flex-col gap-4 rounded-xl border border-(--border) bg-(--bg-secondary) p-5 transition-all duration-200 hover:border-(--border-strong) md:p-6"
                    >
                    <div className="flex items-center justify-between gap-3">
                            <ReviewAuthor profile={review.user_id ? profiles[review.user_id] : null} />
                        {isOwner && (
                            <div className="flex gap-2">
                                <button
                                    type="button"
                                    onClick={() => setEditingReview(review)}
                                    className="rounded-lg bg-(--btn-secondary) px-3 py-1.5 text-sm hover:bg-(--btn-secondary-hover)"
                                >
                                    Edit
                                </button>
                                <button
                                    type="button"
                                    disabled={isPending}
                                    onClick={() => handleDelete(review.id)}
                                    className="rounded-lg bg-(--btn-secondary) px-3 py-1.5 text-sm text-(--accent) hover:bg-(--btn-secondary-hover) disabled:opacity-40"
                                >
                                    Delete
                                </button>
                            </div>
                        )}
                    </div>
                        <div className="flex items-center justify-between gap-3">
                            <div className="flex items-center gap-2">
                                <div className="flex items-center gap-1">
                                    {[1, 2, 3, 4, 5].map((value) => (
                                        <Star
                                            key={`value-${value}`}
                                            size={30}
                                            className={
                                                value <= review.rating
                                                    ? "text-(--accent)"
                                                    : "text-(--text-muted)"
                                            }
                                            fill={
                                                value <= review.rating
                                                    ? "var(--accent)"
                                                    : "var(--text-muted)"
                                            }
                                        />
                                    ))}
                                </div>

                                <span className="text-xs font-medium text-(--text-secondary)">
                                    {review.rating}/5
                                </span>
                            </div>

                            <span className="text-xs text-(--text-muted)">
                                {new Date(review.created_at).toLocaleDateString()}
                            </span>
                        </div>
                        <div className="flex flex-col gap-2">
                            <h3 className="text-lg font-semibold tracking-tight text-(--text-primary)">
                                {review.title}
                            </h3>

                            <p className="whitespace-pre-wrap wrap-break-word text-sm leading-7 text-(--text-secondary)">
                                {review.body}
                            </p>
                        </div>

                        <div className="flex flex-wrap items-center gap-3 border-t border-(--border) pt-4">
                            {review.professor && (
                                <span className="text-(--text-muted) text-sm ">
                                    Professor:{" "}
                                    <span className="font-extrabold text-(--text-primary)">
                                        {review.professor}
                                    </span>
                                </span>
                            )}
                            <span className="rounded-md text-sm font-medium">
                                <span className="text-(--text-muted)">
                                    Difficulty:
                                </span>
                                {' '}
                                {review.difficulty}/10
                            </span>

                            {review.grade && (
                                <span className="rounded-md text-sm text-(--text-secondary)">
                                    Grade: {review.grade}
                                </span>
                            )}
                        </div>
                    </div>
                    );
            })}
            </div>
            <div className="flex flex-col">
                <div className="mb-5 flex border-b border-(--border) gap-4">
                    <button
                        onClick={() => setActiveTab("ratings")}
                        className={`cursor-pointer pb-3 font-semibold ${activeTab === "ratings"
                            ? "border-b-2 border-(--accent) text-(--text-primary)"
                            : "text-(--text-muted)"
                            }`}
                    >
                        Professor Stats
                    </button>

                    <button
                        onClick={() => setActiveTab("available")}
                        className={`cursor-pointer pb-3 font-semibold ${activeTab === "available"
                            ? "border-b-2 border-(--accent) text-(--text-primary)"
                            : "text-(--text-muted)"
                            }`}
                    >
                        Available Professors
                    </button>
                </div>

                <div className="flex flex-col h-full justify-between gap-3">
                    {activeTab === "ratings" && stats.map((professor) => (
                        <div
                            key={professor.professor}
                            className="flex flex-col gap-3 rounded-xl border border-(--border) bg-(--bg-secondary) p-4 transition-all duration-200 hover:border-(--border-strong)"
                        >
                            <div className="flex items-center justify-between gap-3">
                                <div className="flex items-center gap-3">
                                    <div>
                                        <p className="font-semibold text-(--text-primary)">
                                            {professor.professor}
                                        </p>

                                        <p className="text-xs text-(--text-muted)">
                                            {professor.review_count}{" "}
                                            {professor.review_count === 1 ? "review" : "reviews"}
                                        </p>
                                    </div>
                                </div>

                                <div className="flex items-center gap-1">
                                    <Star
                                        size={17}
                                        fill="currentColor"
                                        className="text-(--accent)"
                                    />

                                    <span className="font-bold">
                                        {professor.average_rating.toFixed(1)}
                                    </span>

                                    <span className="text-xs text-(--text-muted)">
                                        /5
                                    </span>
                                </div>
                            </div>
                            <div className="grid grid-cols-2 gap-2">
                                <div className="rounded-lg bg-(--bg-tertiary) p-3">
                                    <p className="text-xs text-(--text-muted)">
                                        Difficulty
                                    </p>

                                    <div className="mt-1 flex items-baseline gap-1">
                                        <span className="text-lg font-semibold">
                                            {professor.average_difficulty.toFixed(1)}
                                        </span>
                                        <span className="text-xs text-(--text-muted)">
                                            /10
                                        </span>
                                    </div>
                                </div>
                                <div className="rounded-lg bg-(--bg-tertiary) p-3">
                                    <p className="text-xs text-(--text-muted)">
                                        Rating
                                    </p>

                                    <div className="mt-1 flex items-baseline gap-1">
                                        <span className="text-lg font-semibold">
                                            {professor.average_rating.toFixed(1)}
                                        </span>

                                        <span className="text-xs text-(--text-muted)">
                                            /5
                                        </span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    ))}
                    {activeTab === "available" && existing_profs.map((professor) => (
                        <div
                            key={professor.name}
                            className="flex flex-col gap-3 rounded-xl border border-(--border) bg-(--bg-secondary) p-4"
                        >
                            <div>
                                <h4 className="font-semibold text-(--text-primary)">
                                    {professor.name}
                                </h4>

                                <p className="text-xs text-(--text-muted)">
                                    {professor.sections.length} listed sections
                                </p>
                            </div>

                            {professor.sections.map((section, index) => (
                                <div
                                    key={index}
                                    className="flex flex-col gap-2 rounded-lg bg-(--bg-tertiary) p-3"
                                >
                                    <div className="flex justify-between items-center">
                                        <span className="text-sm font-semibold">
                                            {section.term}
                                        </span>

                                        <span className={`text-xs ${section.enrollment_status === "Open" ? "text-green-500" 
                                        : section.enrollment_status === "Waitlisted"
                                                ? "text-yellow-500"
                                                : "text-(--text-muted)"
                                            }`}>
                                            {section.enrollment_status}
                                        </span>
                                    </div>

                                    <div className="flex flex-col gap-1 text-sm text-(--text-secondary)">
                                        <p>{section.days}</p>
                                        <p>{section.time ?? "No scheduled time"}</p>
                                        <p>{section.location ?? "TBD"}</p>
                                    </div>

                                    {section.additional_days && (
                                        <div className="border-t border-(--border) pt-2">
                                            <p className="text-xs text-(--text-muted)">
                                                Additional meeting
                                            </p>
                                            <p className="text-sm">
                                                {section.additional_days}
                                            </p>
                                            <p className="text-sm">
                                                {section.additional_times}
                                            </p>
                                        </div>
                                    )}
                                </div>
                            ))}
                        </div>
                    ))}
                </div>
            </div>
        <AnimatePresence>
            {editingReview && (
                <motion.div
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.25 }}
                    className="fixed inset-0 z-100 flex items-center justify-center bg-(--bg-primary)/80"
                >
                    <motion.div
                        initial={{ opacity: 0, scale: 0.8 }}
                        animate={{ opacity: 1, scale: 1 }}
                        exit={{ opacity: 0, scale: 0.8 }}
                        transition={{ duration: 0.25, ease: easeInOut }}
                        className="w-full max-w-1/2 h-[calc(100dvh-40px)]"
                    >
                        <ReviewForm
                            course_id={editingReview.course_id}
                            coursePrefix=""
                            courseCode={editingReview.full_code ?? ""}
                            courseName=""
                            reviewId={editingReview.id}
                            initialReview={{
                                rating: editingReview.rating,
                                difficulty: editingReview.difficulty,
                                professor: editingReview.professor,
                                title: editingReview.title,
                                body: editingReview.body,
                                grade: editingReview.grade,
                            }}
                            onClose={(open) => {
                                if (!open) setEditingReview(null);
                            }}
                        />
                    </motion.div>
                </motion.div>
            )}
        </AnimatePresence>
        </section>

    )
}
