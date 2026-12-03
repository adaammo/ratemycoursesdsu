"use server"

import CourseDetails from "@/components/CourseDetails"
import { CallProfessorStatsAPI, CallSingleCourseAPI } from "@/lib/fastapiClient"
import { ServerClient } from "@/lib/supabase/supabaseServer"
import { GetProfilesByUserIds } from "@/lib/supabase/profiles"

export default async function CourseSlug({params} : {params: Promise<{slug: string}>}){
    const course_id = (await params).slug
    const data = await CallSingleCourseAPI(course_id)
    const stats  = await CallProfessorStatsAPI(course_id);
    const serverSupabase = await ServerClient();
    const { data: { user } } = await serverSupabase.auth.getUser();
    const currentUserId = user?.id ?? null;
    if(!data.ok){
        return (
            <div className = "flex flex-col items-center justify-center">
                <p className = "bg-(--btn-primary) border border-(--border) rounded-md px-4 py-2">
                    {data.detail}
                </p>
            </div>
        )
    }
    else if(!stats.ok){
        return (
            <div className = "flex flex-col items-center justify-center">
                <p className = "bg-(--btn-primary) border border-(--border) rounded-md px-4 py-2">
                    {stats.detail}
                </p>
            </div>
        )
    }
    const profiles = await GetProfilesByUserIds(data.data.reviews.map((review) => review.user_id))
    return (
        <CourseDetails info={data.data} stats={stats.stats} currentUserId={currentUserId} profiles={profiles} />
    )
}
