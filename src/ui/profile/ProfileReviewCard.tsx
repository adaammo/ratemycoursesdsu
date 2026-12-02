"use client";

import { useState, useTransition } from "react";
import { ReviewBase } from "@/lib/types";
import { AnimatePresence, easeInOut, motion } from "motion/react";
import { useRouter } from "next/navigation";
import { DeleteReview } from "@/lib/fastapiClient";
import ReviewForm from "@/ui/ReviewForm";

export default function ProfileReviewCard({
    review,
    currentUserId = null,
}: {
    review: ReviewBase;
    currentUserId?: string | null;
}) {
    const isOwner = Boolean(currentUserId && review.user_id === currentUserId);
    const [editing, setEditing] = useState(false);
    const [isPending, startTransition] = useTransition();
    const [error, setError] = useState<string | null>(null);
    const router = useRouter();

    const handleDelete = () => {
        if (!window.confirm("Delete this review? This cannot be undone.")) {
            return;
        }
        startTransition(async () => {
            const response = await DeleteReview(review.id);
            if (!response.ok) {
                setError(response.detail + `: ${response.status}`);
                return;
            }
            setError(null);
            router.refresh();
        });
    };

    return (
        <>
            <div className="flex flex-col gap-3 bg-(--bg-secondary) border border-(--border) rounded-xl p-4">
                <div className="flex justify-between items-center">
                    <span className="text-sm font-bold text-(--accent)">
                        {review.full_code}
                    </span>
                    <div className="flex items-center gap-2">
                        <span className="text-sm text-yellow-400">
                            ★ {review.rating}/5
                        </span>
                        {isOwner && (
                            <div className="flex gap-2">
                                <button
                                    type="button"
                                    onClick={() => setEditing(true)}
                                    className="rounded-lg bg-(--btn-secondary) px-3 py-1.5 text-sm hover:bg-(--btn-secondary-hover)"
                                >
                                    Edit
                                </button>
                                <button
                                    type="button"
                                    disabled={isPending}
                                    onClick={handleDelete}
                                    className="rounded-lg bg-(--btn-secondary) px-3 py-1.5 text-sm text-(--accent) hover:bg-(--btn-secondary-hover) disabled:opacity-40"
                                >
                                    Delete
                                </button>
                            </div>
                        )}
                    </div>
                </div>

                <h3 className="font-bold text-(--text-primary)">
                    {review.title}
                </h3>

                {review.professor && (
                    <p className="text-sm text-(--text-muted)">
                        Professor: {review.professor}
                    </p>
                )}

                <p className="text-sm text-(--text-secondary) leading-relaxed wrap-break-word">
                    {review.body}
                </p>

                <div className="flex justify-between items-center border-t border-(--border) pt-3 text-xs text-(--text-secondary)">
                    <span>Difficulty: {review.difficulty}/10</span>
                    <span>Grade: {review.grade}</span>
                    <span>
                        {new Date(review.created_at).toLocaleDateString()}
                    </span>
                </div>

                {error && (
                    <p role="alert" className="text-sm text-(--accent)">
                        {error}
                    </p>
                )}
            </div>

            <AnimatePresence>
                {editing && (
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
                                course_id={review.course_id}
                                coursePrefix=""
                                courseCode={review.full_code ?? ""}
                                courseName=""
                                reviewId={review.id}
                                initialReview={{
                                    rating: review.rating,
                                    difficulty: review.difficulty,
                                    professor: review.professor,
                                    title: review.title,
                                    body: review.body,
                                    grade: review.grade,
                                }}
                                onClose={(open) => {
                                    if (!open) setEditing(false);
                                }}
                            />
                        </motion.div>
                    </motion.div>
                )}
            </AnimatePresence>
        </>
    );
}
