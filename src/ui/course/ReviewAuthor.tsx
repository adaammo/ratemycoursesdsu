import Image from "next/image";
import Link from "next/link";
import { ProfileModel } from "@/lib/types";

const DEFAULT_PFP = "/default-pfp-dark.jpg";

export default function ReviewAuthor({ profile }: { profile?: ProfileModel | null }) {
    if (!profile?.username) {
        return (
            <span className="italic font-light text-xs">
                Anonymous User said
            </span>
        );
    }

    return (
        <Link
            href={`/profile/${encodeURIComponent(profile.username)}`}
            className="flex items-center gap-2 text-xs hover:underline"
        >
            <Image
                src={DEFAULT_PFP}
                alt={`${profile.username}'s profile picture`}
                width={24}
                height={24}
                className="rounded-full object-cover"
            />
            <span>
                <span className="font-semibold text-(--text-primary)">@{profile.username}</span>
                <span className="italic font-light"> said</span>
            </span>
        </Link>
    );
}
