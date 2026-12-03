"use server"
import { ProfileModel } from "../types"
import { ServerClient } from "./supabaseServer"

export type ProfilesByUserId = Record<string, ProfileModel>

/**
 * Looks up public profiles for the given user ids.
 * Returns a map keyed by user_id. On failure it logs the error and returns an
 * empty map, so reviews fall back to anonymous attribution instead of breaking the page.
 */
export async function GetProfilesByUserIds(userIds: (string | null)[]): Promise<ProfilesByUserId> {
    const uniqueIds = [...new Set(userIds.filter((id): id is string => Boolean(id)))]
    if (uniqueIds.length === 0) {
        return {}
    }

    const serverSupabase = await ServerClient()
    const { data, error } = await serverSupabase
        .from("profiles")
        .select("user_id, created_at, username")
        .in("user_id", uniqueIds)

    if (error) {
        console.error("PROFILE_LOOKUP_ERROR", error.message)
        return {}
    }

    return Object.fromEntries(
        (data ?? []).map((profile: ProfileModel) => [profile.user_id, profile])
    )
}
